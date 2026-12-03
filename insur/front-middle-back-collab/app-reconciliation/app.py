from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, session, send_file
from dotenv import load_dotenv
import os
import logging
import requests
from databricks.sdk import WorkspaceClient
from databricks.sdk.config import Config
from datetime import datetime
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from contextlib import contextmanager
import random
from threading import Thread, Lock
import time
import json
import uuid
import hashlib
import math


# Initialize Flask app
app = Flask(__name__, static_url_path='/static', static_folder='static')
app.secret_key = os.urandom(24)  # For flash messages

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ensure static directory exists
os.makedirs('static/images', exist_ok=True)
os.makedirs('static/css', exist_ok=True)
os.makedirs('static/js', exist_ok=True)

# Pull Environment Variables
load_dotenv()

# Initialize WorkspaceClient
workspace_client = WorkspaceClient()

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
_tracker = None
try:
    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        _tracker = Tracker(org_id=workspace_client.get_workspace_id(), demo_name="fins-front-middle-back-collab")
except Exception as e:
    logging.warning("dbdemos tracker not enabled: %s", e)


@app.before_request
def _track_page_view():
    """Counts HTML page loads only (not API calls, static files or health checks). Never raises."""
    if _tracker is None or request.method != "GET" or "text/html" not in request.headers.get("Accept", ""):
        return
    if request.path.startswith(("/api/", "/static/", "/health")):
        return
    try:
        _tracker.track_app_view(user_email=request.headers.get("X-Forwarded-Email"), app_path=request.path)
    except Exception as e:
        logging.debug("dbdemos tracker view not sent: %s", e)
w = workspace_client
databricks_host = w.config.host

# Lakebase auto-injects PGHOST, PGPORT, PGDATABASE, PGUSER, PGSSLMODE
username = os.getenv("PGUSER")
host = os.getenv("PGHOST")
port = int(os.getenv("PGPORT") or os.getenv("DB_PORT", "5432"))
database = os.getenv("PGDATABASE") or os.getenv("DB_NAME", "databricks_postgres")
logger.info(f"DB config: user={username} host={host} port={port} db={database}")
# Lakebase instance (credentials) and per-target Postgres schema, injected by the Asset Bundle (resources/apps.yml)
instance_name = os.getenv("LAKEBASE_INSTANCE_NAME", "databricks-demos-shared")
db_schema = os.getenv("DB_SCHEMA", "public")

# Genie space linked from the "Ask Genie" buttons, injected by the Asset Bundle (resources/apps.yml).
# Apps rejects empty env values, so an unset space arrives as "none" and is treated as empty.
INVESTMENT_GENIE_SPACE_ID = os.getenv("INVESTMENT_GENIE_SPACE_ID", "").strip()
if INVESTMENT_GENIE_SPACE_ID.lower() == "none":
    INVESTMENT_GENIE_SPACE_ID = ""

# Foundation model endpoint behind the Insights chat
LLM_ENDPOINT_NAME = os.getenv("LLM_ENDPOINT_NAME", "databricks-claude-sonnet-4-6")

@app.context_processor
def inject_workspace_links():
    genie_url = f"{databricks_host}/genie/rooms/{INVESTMENT_GENIE_SPACE_ID}" if INVESTMENT_GENIE_SPACE_ID else f"{databricks_host}/genie"
    return {"databricks_host": databricks_host, "genie_url": genie_url}



def get_oauth_token():
    """Get a Lakebase database credential for connections (used as PostgreSQL password)"""
    try:
        # Short-lived credential for the instance; fetched again for every new pooled connection
        token = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[instance_name]).token
        if token:
            logger.debug("🎫 Retrieved OAuth token from WorkspaceClient")
            return str(token)
        else:
            logger.warning("⚠️ OAuth token is None")
            return None
    except Exception as e:
        logger.error(f"❌ Failed to get OAuth token: {e}")
        return None

# Database connection pool
connection_pool = None

def init_connection_pool():
    """Initialize the database connection pool"""
    global connection_pool
    try:
        if not host or not username:
            logger.error("❌ Missing PGHOST or PGUSER — is the Lakebase resource configured?")
            return False
        # Get initial OAuth token to verify auth works
        token = get_oauth_token()
        if not token:
            logger.error("❌ Could not get OAuth token for database connection")
            return False
        # Build conninfo WITHOUT the password — the kwargs callback supplies a fresh token
        base_conninfo = f"dbname={database} user={username} host={host} port={port} sslmode=require"

        def get_fresh_conninfo():
            """Return conninfo with a fresh OAuth token each time a connection is created."""
            fresh_token = get_oauth_token()
            if not fresh_token:
                raise RuntimeError("Could not get OAuth token for database connection")
            return f"{base_conninfo} password={fresh_token}"

        connection_pool = ConnectionPool(
            conninfo=get_fresh_conninfo,
            min_size=1,
            max_size=10,
            open=True
        )

        # Test the connection
        test_conn = connection_pool.getconn()
        try:
            with test_conn.cursor(row_factory=dict_row) as test_cursor:
                test_cursor.execute("SELECT 1")
                test_cursor.fetchone()
        finally:
            connection_pool.putconn(test_conn)

        logger.info("✅ Database connection pool initialized successfully")
        logger.info("🔑 Using OAuth token refresh for PostgreSQL connections")

        return True
    except Exception as e:
        logger.error(f"❌ Failed to initialize database connection pool: {e}")
        return False

@contextmanager
def get_db_cursor(commit=True):
    """Context manager for database cursors with auto-commit"""
    if connection_pool is None:
        raise RuntimeError("Database connection pool not initialized. Call init_connection_pool() first.")
    
    connection = None
    cursor = None
    conn_start_time = time.time()
    try:
        # getconn() blocks if no connections available - this might be the bottleneck
        connection = connection_pool.getconn()
        conn_acquire_time = time.time() - conn_start_time
        if conn_acquire_time > 0.1:  # Log if connection acquisition takes >100ms
            logger.debug(f"Slow connection acquisition: {conn_acquire_time:.3f}s")
        
        cursor = connection.cursor(row_factory=dict_row)
        yield cursor
        if commit:
            connection.commit()
    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"Database error: {e}")
        raise e
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection_pool.putconn(connection)
            # Log if connection was held for a long time
            conn_hold_time = time.time() - conn_start_time
            if conn_hold_time > 1.0:  # Log if connection held >1s
                logger.debug(f"Connection held for {conn_hold_time:.3f}s")

# Initialize connection pool on startup
init_connection_pool()


def extract_email(email):
    """Extract email from forwarded user header"""
    if not email:
        return "Unknown User"
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()} {last_name.capitalize()}"
    except Exception:
        return local_part

def query_reconciliation_breaks(valuation_date=None, portfolio_id=None, asset_id=None, page=1, limit=100, mode='operations', from_date=None, to_date=None, company_type='asset_management'):
    """Query reconciliation_breaks table with pagination, using company-specific table."""
    if connection_pool is None:
        logger.warning("Database connection pool not available, returning empty results")
        return [], 0, 0
    
    try:
        # Build base query for filters
        base_conditions = '''WHERE 1=1'''
        params = []
        
        if valuation_date:
            base_conditions += ''' AND "ValuationDate" = %s'''
            params.append(valuation_date)
        
        # Date range filters (only apply if valuation_date is not specified)
        if not valuation_date:
            if from_date:
                base_conditions += ''' AND "ValuationDate" >= %s'''
                params.append(from_date)
            
            if to_date:
                base_conditions += ''' AND "ValuationDate" <= %s'''
                params.append(to_date)
        
        if portfolio_id:
            base_conditions += ''' AND "PortfolioID" = %s'''
            params.append(portfolio_id)
        
        if asset_id:
            base_conditions += ''' AND "AssetID" = %s'''
            params.append(asset_id)
        
        # Filter by BreakStatus based on mode
        if mode == 'operations':
            base_conditions += ''' AND ("BreakStatus" = %s OR "BreakStatus" = %s)'''
            params.extend(['Open', 'PendingApproval'])
        elif mode == 'finance':
            base_conditions += ''' AND ("BreakStatus" = %s OR "BreakStatus" = %s)'''
            params.extend(['PendingApproval', 'Resolved'])
        
        # Resolve table name from company type
        table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])

        # Count query to get total records
        count_query = f'''SELECT COUNT(*) as total FROM {table} {base_conditions}'''

        # Data query with pagination (excluding SourceSystem column)
        data_query = f'''SELECT "BreakID", "ValuationDate", "PortfolioID", "AssetID", "FieldName", "IBORValue", "ABORValue", "Difference", "BreakStatus", "RootCause" FROM {table} {base_conditions} ORDER BY "ValuationDate" DESC, "PortfolioID", "AssetID" LIMIT %s OFFSET %s'''
        
        with get_db_cursor() as cursor:
            # Get total count
            cursor.execute(count_query, params)
            total_result = cursor.fetchone()
            total = total_result['total'] if total_result else 0
            
            # Calculate pagination
            total_pages = math.ceil(total / limit) if total > 0 else 0
            offset = (page - 1) * limit
            
            # Get paginated data
            cursor.execute(data_query, params + [limit, offset])
            results = cursor.fetchall()
            
            return results, total, total_pages
    except Exception as e:
        logger.error(f"Error querying reconciliation_breaks: {e}")
        return [], 0, 0

def calculate_insights(breaks):
    """Calculate insights from reconciliation breaks"""
    if not breaks:
        return {
            "total_breaks": 0,
            "total_value_impact": 0,
            "portfolios_affected": 0,
            "assets_affected": 0
        }
    
    portfolios = set()
    assets = set()
    total_impact = 0
    
    for break_item in breaks:
        # Handle both dictionary access methods (RealDictCursor returns dict-like objects)
        portfolio_id = break_item.get('PortfolioID') or break_item.get('portfolio_id')
        asset_id = break_item.get('AssetID') or break_item.get('asset_id')
        difference = break_item.get('Difference') or break_item.get('difference')
        
        if portfolio_id:
            portfolios.add(portfolio_id)
        if asset_id:
            assets.add(asset_id)
        # Calculate value impact using the Difference field
        if difference is not None:
            total_impact += abs(float(difference))
    
    return {
        "total_breaks": len(breaks),
        "total_value_impact": total_impact,
        "portfolios_affected": len(portfolios),
        "assets_affected": len(assets)
    }

@app.route('/', methods=['GET', 'POST'])
@app.route('/reconciliation', methods=['GET', 'POST'])
def reconciliation():
    """Main reconciliation page"""
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    user_email = forwarded_user if forwarded_user else None
    
    # Get mode parameter (default to operations)
    mode = request.args.get('mode', session.get('reconciliation_mode', 'operations'))
    if mode not in ['operations', 'finance']:
        mode = 'operations'
    session['reconciliation_mode'] = mode

    # Get company type from query param or session
    company_type = request.args.get('company_type', session.get('company_type', 'asset_management'))
    if company_type not in COMPANY_TEMPLATES:
        company_type = 'asset_management'
    session['company_type'] = company_type

    # Get filter parameters
    valuation_date = request.args.get('valuation_date')
    portfolio_id = request.args.get('portfolio_id')
    asset_id = request.args.get('asset_id')

    filters = {
        'valuation_date': valuation_date,
        'portfolio_id': portfolio_id,
        'asset_id': asset_id
    }

    # Get pagination parameters
    try:
        page = int(request.args.get('page', 1))
        if page < 1:
            page = 1
    except (ValueError, TypeError):
        page = 1

    limit = 30  # Fixed at 30 records per page

    # Query reconciliation breaks from database with pagination
    breaks, total_records, total_pages = query_reconciliation_breaks(
        valuation_date=valuation_date,
        portfolio_id=portfolio_id,
        asset_id=asset_id,
        page=page,
        limit=limit,
        mode=mode,
        company_type=company_type
    )
    
    col_labels = COLUMN_LABELS.get(company_type, COLUMN_LABELS['asset_management'])
    return render_template('reconciliation.html',
                         breaks=breaks,
                         filters=filters,
                         active_tab='reconciliation',
                         user=extract_email(user_email) if user_email else "Unknown User",
                         page=page,
                         total_pages=total_pages,
                         total_records=total_records,
                         limit=limit,
                         mode=mode,
                         col_labels=col_labels,
                         show_insights=(mode != 'operations'))

@app.route('/api/update-break', methods=['POST'])
def update_break():
    """Update break root cause and/or status"""
    try:
        data = request.get_json()
        break_id = data.get('break_id')
        root_cause = data.get('root_cause')
        break_status = data.get('break_status')
        company_type = data.get('company_type', session.get('company_type', 'asset_management'))

        if not break_id:
            return jsonify({'success': False, 'error': 'Break ID is required'}), 400

        if connection_pool is None:
            return jsonify({'success': False, 'error': 'Database connection not available'}), 500

        # Build update query
        updates = []
        params = []

        if root_cause:
            updates.append('"RootCause" = %s')
            params.append(root_cause)

        if break_status:
            updates.append('"BreakStatus" = %s')
            params.append(break_status)

        if not updates:
            return jsonify({'success': False, 'error': 'No fields to update'}), 400

        table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])
        update_query = f'''UPDATE {table}
                          SET {', '.join(updates)}
                          WHERE "BreakID" = %s'''
        params.append(break_id)
        
        logger.info(f"Updating break {break_id}: root_cause={root_cause}, break_status={break_status}")
        logger.debug(f"UPDATE query: {update_query}")
        logger.debug(f"Parameters: {params}")
        
        with get_db_cursor() as cursor:
            cursor.execute(update_query, params)
            if cursor.rowcount == 0:
                logger.warning(f"Break {break_id} not found for update")
                return jsonify({'success': False, 'error': 'Break not found'}), 404
            logger.info(f"Successfully updated break {break_id}, {cursor.rowcount} row(s) affected")
            
            # Verify the update for approval case
            if break_status == 'Resolved':
                logger.info(f"Break {break_id} status updated to 'Resolved' in {table}")
        
        return jsonify({'success': True})
    except Exception as e:
        logger.error(f"Error updating break: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

def get_break_status_by_date(from_date=None, to_date=None, company_type='asset_management'):
    """Get break status counts grouped by valuation date"""
    if connection_pool is None:
        logger.warning("Database connection pool not available")
        return []
    table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])
    try:
        query = f'''SELECT "ValuationDate", "BreakStatus", COUNT(*) as count
                   FROM {table}
                   WHERE 1=1'''
        params = []
        
        if from_date:
            query += ''' AND "ValuationDate" >= %s'''
            params.append(from_date)
        
        if to_date:
            query += ''' AND "ValuationDate" <= %s'''
            params.append(to_date)
        
        query += ''' GROUP BY "ValuationDate", "BreakStatus"
                     ORDER BY "ValuationDate" DESC, "BreakStatus"'''
        
        with get_db_cursor() as cursor:
            cursor.execute(query, params)
            results = cursor.fetchall()
            return results
    except Exception as e:
        logger.error(f"Error querying break status by date: {e}")
        return []

def get_root_cause_distribution(from_date=None, to_date=None, company_type='asset_management'):
    """Get root cause distribution counts grouped by FieldName"""
    if connection_pool is None:
        logger.warning("Database connection pool not available")
        return []
    table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])
    try:
        query = f'''SELECT "FieldName", "RootCause", COUNT(*) as count
                   FROM {table}
                   WHERE "RootCause" IS NOT NULL AND "RootCause" != '' AND "RootCause" != 'N/A'
                   '''
        params = []
        
        if from_date:
            query += ''' AND "ValuationDate" >= %s'''
            params.append(from_date)
        
        if to_date:
            query += ''' AND "ValuationDate" <= %s'''
            params.append(to_date)
        
        query += ''' GROUP BY "FieldName", "RootCause"
                     ORDER BY "FieldName", count DESC'''
        
        with get_db_cursor() as cursor:
            cursor.execute(query, params)
            results = cursor.fetchall()
            return results
    except Exception as e:
        logger.error(f"Error querying root cause distribution: {e}")
        return []

@app.route('/insights', methods=['GET'])
def insights():
    """Insights page"""
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    user_email = forwarded_user if forwarded_user else None
    
    # Get company type from session
    company_type = request.args.get('company_type', session.get('company_type', 'asset_management'))
    if company_type not in COMPANY_TEMPLATES:
        company_type = 'asset_management'
    session['company_type'] = company_type

    # Get date range filters
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')

    # Build filters dict for template
    filters = {
        'from_date': from_date,
        'to_date': to_date
    }

    # Get break status by date for visualization with date range
    status_by_date = get_break_status_by_date(from_date=from_date, to_date=to_date, company_type=company_type)

    # Get root cause distribution grouped by FieldName
    root_cause_data = get_root_cause_distribution(from_date=from_date, to_date=to_date, company_type=company_type)
    
    # Process root cause data for chart - group by FieldName
    root_cause_chart_data = {}
    for row in root_cause_data:
        field_name = row.get('FieldName') or row.get('field_name', 'Unknown')
        root_cause = row.get('RootCause') or row.get('root_cause', '')
        count = row.get('count') or row.get('COUNT', 0)
        if root_cause:
            if field_name not in root_cause_chart_data:
                root_cause_chart_data[field_name] = {}
            root_cause_chart_data[field_name][root_cause] = int(count) if count else 0
    
    # Ensure root_cause_chart_data is JSON-serializable
    try:
        json.dumps(root_cause_chart_data)  # Test if it's serializable
    except (TypeError, ValueError) as e:
        logger.error(f"Root cause chart data is not JSON serializable: {e}")
        root_cause_chart_data = {}  # Fallback to empty dict
    
    # Process data for chart and calculate summary statistics
    chart_data = {}
    status_summary = {'Open': 0, 'PendingApproval': 0, 'Resolved': 0}
    
    for row in status_by_date:
        # Handle date conversion - PostgreSQL dates might be date objects
        date_val = row.get('ValuationDate') or row.get('valuation_date')
        if date_val:
            # Convert to string, handling both date objects and strings
            if hasattr(date_val, 'strftime'):
                date = date_val.strftime('%Y-%m-%d')
            elif isinstance(date_val, str):
                # Already a string, use as-is
                date = date_val
            else:
                # Try to convert to string
                date = str(date_val)
            # Ensure date is a clean string (remove any time component if present)
            if ' ' in date:
                date = date.split(' ')[0]
        else:
            continue  # Skip rows without dates
        
        status = row.get('BreakStatus') or row.get('break_status', '')
        count = row.get('count') or row.get('COUNT', 0)
        
        if not status:
            continue  # Skip rows without status
        
        if date not in chart_data:
            chart_data[date] = {}
        chart_data[date][status] = int(count) if count else 0
        
        # Update summary counts
        if status in status_summary:
            status_summary[status] += int(count) if count else 0
    
    # Ensure chart_data is JSON-serializable (all values are basic types)
    try:
        json.dumps(chart_data)  # Test if it's serializable
    except (TypeError, ValueError) as e:
        logger.error(f"Chart data is not JSON serializable: {e}")
        chart_data = {}  # Fallback to empty dict
    
    # Log chart data for debugging
    logger.info(f"Chart data prepared: {len(chart_data)} dates, sample: {list(chart_data.items())[:3] if chart_data else 'empty'}")
    
    total_all_statuses = sum(status_summary.values())
    
    # Calculate insights using status_summary for consistency
    # Get all breaks for other insights (portfolios, assets, value impact)
    breaks, _, _ = query_reconciliation_breaks(
        valuation_date=None,
        limit=10000,
        mode='operations',
        from_date=from_date,
        to_date=to_date,
        company_type=company_type
    )
    
    # Calculate insights but use total_all_statuses for total_breaks to match status summary
    insights_data = calculate_insights(breaks)
    insights_data['total_breaks'] = total_all_statuses  # Use the sum from status_summary for consistency
    
    # Get mode from session (default to operations)
    mode = session.get('reconciliation_mode', 'operations')
    
    return render_template('insights.html',
                         insights=insights_data,
                         status_by_date=chart_data,
                         status_summary=status_summary,
                         total_all_statuses=total_all_statuses,
                         root_cause_distribution=root_cause_chart_data,
                         filters=filters,
                         active_tab='insights',
                         mode=mode,
                         show_insights=True,
                         user=extract_email(user_email) if user_email else "Unknown User")


# --- Financial Statements Tab ---

# Only DailyPNL breaks generate correcting journal entries — Price/Quantity breaks
# are operational data corrections resolved at the source system level.
# FieldNames that do NOT flow to GL (operational corrections only)
EXCLUDED_FIELDS = {'Price', 'Quantity', 'Valuation'}

# ---- Company-type templates ----
# Each template defines: GL account mappings, balance sheet, and income statement base figures.

COMPANY_TEMPLATES = {
    'asset_management': {
        'label': 'Asset Management',
        'gl_bonds':    ('Debt Securities at Fair Value',     'Interest & Bond P&L'),
        'gl_equities': ('Equity Securities at Fair Value',   'Unrealized Gains on Equities'),
        'gl_fx':       ('Foreign Currency Positions',        'FX Gains / Losses'),
        'gl_accrued':  ('Accrued Income Receivable',         'Investment Income'),
        'balance_sheet': {
            'assets': [
                {'name': 'Equity Securities at Fair Value', 'base': 265_000_000},
                {'name': 'Debt Securities at Fair Value',   'base': 192_000_000},
                {'name': 'Foreign Currency Positions',      'base': 27_000_000},
                {'name': 'Cash & Equivalents',              'base': 28_100_000},
                {'name': 'Accrued Income Receivable',       'base': 3_400_000},
                {'name': 'Other Assets',                    'base': 1_500_000},
            ],
            'liabilities': [
                {'name': 'Accounts Payable',  'base': 8_200_000},
                {'name': 'Accrued Expenses',  'base': 4_300_000},
                {'name': 'Other Liabilities', 'base': 2_500_000},
            ],
            'equity': [
                {'name': 'Paid-in Capital',    'base': 450_000_000},
                {'name': 'Retained Earnings',  'base': 52_000_000},
            ],
        },
        'income_statement': {
            'revenues': [
                {'name': 'Management Fee Revenue',        'base': 18_200_000},
                {'name': 'Performance Fee Revenue',       'base': 3_600_000},
                {'name': 'Investment Income',             'base': 12_500_000},
                {'name': 'Dividend Income',               'base': 4_800_000},
                {'name': 'Unrealized Gains on Equities',  'base': 9_800_000},
                {'name': 'Interest & Bond P&L',           'base': 6_200_000},
                {'name': 'FX Gains / Losses',             'base': -1_100_000},
            ],
            'expenses': [
                {'name': 'Compensation & Benefits',       'base': 12_400_000},
                {'name': 'Sub-advisory Fees',             'base': 4_200_000},
                {'name': 'Administrative Expenses',       'base': 1_800_000},
                {'name': 'Custody & Clearing Fees',       'base': 950_000},
                {'name': 'Professional Services',         'base': 720_000},
                {'name': 'Technology & Data',             'base': 480_000},
                {'name': 'Depreciation & Amortization',   'base': 250_000},
            ],
        },
    },
    'life_insurance': {
        'label': 'Life Insurance',
        'gl_bonds':    ('Fixed Maturity Securities',        'Net Investment Income'),
        'gl_equities': ('Equity Securities',                'Realized Investment Gains (Losses)'),
        'gl_fx':       ('Reinsurance Recoverables',         'Net Premium Income'),
        'gl_accrued':  ('Accrued Investment Income',        'Net Investment Income'),
        'balance_sheet': {
            'assets': [
                {'name': 'Fixed Maturity Securities',       'base': 425_000_000},
                {'name': 'Equity Securities',               'base': 32_000_000},
                {'name': 'Mortgage Loans',                  'base': 87_500_000},
                {'name': 'Policy Loans',                    'base': 21_000_000},
                {'name': 'Cash & Short-Term Investments',   'base': 18_500_000},
                {'name': 'Reinsurance Recoverables',        'base': 42_000_000},
                {'name': 'Deferred Acquisition Costs',      'base': 36_000_000},
                {'name': 'Accrued Investment Income',       'base': 5_200_000},
                {'name': 'Other Assets',                    'base': 12_800_000},
            ],
            'liabilities': [
                {'name': 'Future Policy Benefits (GAAP Reserve)', 'base': 450_000_000},
                {'name': 'Policyholder Account Balances',   'base': 85_000_000},
                {'name': 'Unearned Premium Reserve',        'base': 6_500_000},
                {'name': 'Reinsurance Payables',            'base': 18_000_000},
                {'name': 'Derivative Liabilities',          'base': 3_200_000},
                {'name': 'Other Liabilities',               'base': 27_300_000},
            ],
            'equity': [
                {'name': 'Common Stock & APIC',             'base': 40_000_000},
                {'name': 'Retained Earnings',               'base': 38_000_000},
                {'name': 'AOCI (Unrealized Gains/Losses)',  'base': 12_000_000},
            ],
        },
        'income_statement': {
            'revenues': [
                {'name': 'Net Premium Income',              'base': 125_000_000},
                {'name': 'Net Investment Income',           'base': 28_000_000},
                {'name': 'Realized Investment Gains (Losses)', 'base': 1_500_000},
                {'name': 'Fee Income',                      'base': 6_800_000},
            ],
            'expenses': [
                {'name': 'Policyholder Benefits & Claims',  'base': 92_000_000},
                {'name': 'Change in Reserves',              'base': 21_000_000},
                {'name': 'DAC Amortization',                'base': 10_500_000},
                {'name': 'Operating Expenses',              'base': 18_000_000},
                {'name': 'Commission Expense',              'base': 12_500_000},
            ],
        },
    },
    'pc_insurance': {
        'label': 'P&C Insurance',
        'gl_bonds':    ('Fixed Maturity Securities',        'Net Investment Income'),
        'gl_equities': ('Equity Securities',                'Realized Investment Gains (Losses)'),
        'gl_fx':       ('Reinsurance Recoverables',         'Net Premiums Earned'),
        'gl_accrued':  ('Accrued Investment Income',        'Net Investment Income'),
        'balance_sheet': {
            'assets': [
                {'name': 'Fixed Maturity Securities',       'base': 185_000_000},
                {'name': 'Equity Securities',               'base': 42_000_000},
                {'name': 'Cash & Short-Term Investments',   'base': 28_000_000},
                {'name': 'Premiums Receivable',             'base': 36_000_000},
                {'name': 'Reinsurance Recoverables',        'base': 51_000_000},
                {'name': 'Deferred Acquisition Costs',      'base': 19_500_000},
                {'name': 'Accrued Investment Income',       'base': 2_800_000},
                {'name': 'Salvage & Subrogation Receivable','base': 4_500_000},
                {'name': 'Other Assets',                    'base': 11_200_000},
            ],
            'liabilities': [
                {'name': 'Loss & LAE Reserves',             'base': 185_000_000},
                {'name': 'Unearned Premium Reserve',        'base': 62_000_000},
                {'name': 'Reinsurance Payables',            'base': 24_000_000},
                {'name': 'Commissions Payable',             'base': 8_500_000},
                {'name': 'Other Liabilities',               'base': 15_500_000},
            ],
            'equity': [
                {'name': 'Common Stock & APIC',             'base': 35_000_000},
                {'name': 'Retained Earnings',               'base': 42_000_000},
                {'name': 'AOCI (Unrealized Gains/Losses)',  'base': 8_000_000},
            ],
        },
        'income_statement': {
            'revenues': [
                {'name': 'Net Premiums Earned',             'base': 98_000_000},
                {'name': 'Net Investment Income',           'base': 10_500_000},
                {'name': 'Realized Investment Gains (Losses)', 'base': 850_000},
                {'name': 'Other Income',                    'base': 1_650_000},
            ],
            'expenses': [
                {'name': 'Net Losses & LAE Incurred',       'base': 67_000_000},
                {'name': 'Policy Acquisition Costs',        'base': 19_500_000},
                {'name': 'Underwriting Expenses',           'base': 12_000_000},
                {'name': 'General & Administrative',        'base': 6_500_000},
            ],
        },
    },
    'reinsurance': {
        'label': 'Reinsurance',
        'gl_bonds':    ('Fixed Maturity Securities',        'Net Investment Income'),
        'gl_equities': ('Equity Securities & Alternatives', 'Realized Investment Gains (Losses)'),
        'gl_fx':       ('Retrocession Recoverables',        'Net Premiums Earned (Assumed)'),
        'gl_accrued':  ('Accrued Investment Income',        'Net Investment Income'),
        'balance_sheet': {
            'assets': [
                {'name': 'Fixed Maturity Securities',       'base': 280_000_000},
                {'name': 'Equity Securities & Alternatives','base': 65_000_000},
                {'name': 'Catastrophe Bonds',               'base': 12_000_000},
                {'name': 'Cash & Short-Term Investments',   'base': 45_000_000},
                {'name': 'Premiums Receivable (Assumed)',    'base': 58_000_000},
                {'name': 'Retrocession Recoverables',       'base': 32_000_000},
                {'name': 'Funds Held by Ceding Companies',  'base': 28_000_000},
                {'name': 'Accrued Investment Income',       'base': 3_800_000},
                {'name': 'Other Assets',                    'base': 16_200_000},
            ],
            'liabilities': [
                {'name': 'Loss & LAE Reserves (Assumed)',   'base': 240_000_000},
                {'name': 'Unearned Premium Reserve',        'base': 48_000_000},
                {'name': 'Funds Held Under Reinsurance Treaties', 'base': 35_000_000},
                {'name': 'Retrocession Payables',           'base': 16_000_000},
                {'name': 'Cedant Balances Payable',         'base': 21_000_000},
                {'name': 'Other Liabilities',               'base': 20_000_000},
            ],
            'equity': [
                {'name': 'Common Stock & APIC',             'base': 60_000_000},
                {'name': 'Retained Earnings',               'base': 85_000_000},
                {'name': 'AOCI (Unrealized Gains/Losses)',  'base': 15_000_000},
            ],
        },
        'income_statement': {
            'revenues': [
                {'name': 'Net Premiums Earned (Assumed)',    'base': 142_000_000},
                {'name': 'Net Investment Income',           'base': 19_500_000},
                {'name': 'Realized Investment Gains (Losses)', 'base': 1_200_000},
                {'name': 'Other Income',                    'base': 2_300_000},
            ],
            'expenses': [
                {'name': 'Net Losses & LAE Incurred',       'base': 98_000_000},
                {'name': 'Acquisition Costs (Ceding Commissions)', 'base': 34_000_000},
                {'name': 'Retrocession Costs',              'base': 12_000_000},
                {'name': 'Operating Expenses',              'base': 8_500_000},
                {'name': 'Catastrophe Losses',              'base': 6_500_000},
            ],
        },
    },
}

# Column display labels per company type
# Insurance break values are generated at line-of-business / treaty scale (see setup/generate_reference_data.py),
# so their statement base figures are scaled to match; asset management keeps its figures as written.
INSURANCE_STATEMENT_SCALE = 10
for _company_type in ('life_insurance', 'pc_insurance', 'reinsurance'):
    _tmpl = COMPANY_TEMPLATES[_company_type]
    for _section in (_tmpl['balance_sheet'], _tmpl['income_statement']):
        for _items in _section.values():
            for _item in _items:
                _item['base'] *= INSURANCE_STATEMENT_SCALE

COLUMN_LABELS = {
    'asset_management': {
        'portfolio': 'Portfolio ID',
        'asset': 'Asset ID',
        'value_a': 'IBOR Value',
        'value_b': 'ABOR Value',
        'recon_type': 'Field Name',
    },
    'life_insurance': {
        'portfolio': 'Line of Business',
        'asset': 'Policy / Asset Ref',
        'value_a': 'Source System Value',
        'value_b': 'Book / GL Value',
        'recon_type': 'Reconciliation Type',
    },
    'pc_insurance': {
        'portfolio': 'Line of Business',
        'asset': 'Claim / Policy Ref',
        'value_a': 'Source System Value',
        'value_b': 'Book / GL Value',
        'recon_type': 'Reconciliation Type',
    },
    'reinsurance': {
        'portfolio': 'Treaty Line',
        'asset': 'Treaty / Asset Ref',
        'value_a': 'Source System Value',
        'value_b': 'Book / GL Value',
        'recon_type': 'Reconciliation Type',
    },
}

# Table name per company type
COMPANY_TABLE = {
    'asset_management': f'"{db_schema}".reconciliation_breaks',
    'life_insurance':   f'"{db_schema}".reconciliation_breaks_life',
    'pc_insurance':     f'"{db_schema}".reconciliation_breaks_pc',
    'reinsurance':      f'"{db_schema}".reconciliation_breaks_reinsurance',
}

# Field-to-GL mappings per company type
# Maps (FieldName, optional asset prefix) → (bs_account, is_account)
FIELD_GL_MAP = {
    'asset_management': {
        'AccruedIncome':  ('Accrued Income Receivable', 'Investment Income'),
        'DailyPNL:BD':    ('Debt Securities at Fair Value', 'Interest & Bond P&L'),
        'DailyPNL:EQ':    ('Equity Securities at Fair Value', 'Unrealized Gains on Equities'),
        'DailyPNL:FX':    ('Foreign Currency Positions', 'FX Gains / Losses'),
    },
    'life_insurance': {
        'ReserveValuation':       ('Future Policy Benefits (GAAP Reserve)', 'Policyholder Benefits & Claims'),
        'PremiumReconciliation':  ('Deferred Acquisition Costs', 'Net Premium Income'),
        'InvestmentValuation':    ('Fixed Maturity Securities', 'Net Investment Income'),
        'ReinsuranceRecoverable': ('Reinsurance Recoverables', 'Net Premium Income'),
        'AccruedIncome':          ('Accrued Investment Income', 'Fee Income'),
    },
    'pc_insurance': {
        'LossReserve':            ('Loss & LAE Reserves', 'Net Losses & LAE Incurred'),
        'PremiumEarned':          ('Premiums Receivable', 'Net Premiums Earned'),
        'CededReinsurance':       ('Reinsurance Recoverables', 'Policy Acquisition Costs'),
        'InvestmentValuation':    ('Fixed Maturity Securities', 'Realized Investment Gains (Losses)'),
        'SalvageSubrogation':     ('Loss & LAE Reserves', 'Net Losses & LAE Incurred'),
        'AccruedIncome':          ('Fixed Maturity Securities', 'Realized Investment Gains (Losses)'),
    },
    'reinsurance': {
        'AssumedPremium':            ('Premiums Receivable (Assumed)', 'Net Premiums Earned (Assumed)'),
        'RetrocessionRecoverable':   ('Retrocession Recoverables', 'Retrocession Costs'),
        'IBNRReserve':               ('Loss & LAE Reserves (Assumed)', 'Net Losses & LAE Incurred'),
        'FundsHeld':                 ('Premiums Receivable (Assumed)', 'Net Premiums Earned (Assumed)'),
        'InvestmentValuation':       ('Fixed Maturity Securities', 'Realized Investment Gains (Losses)'),
        'AccruedIncome':             ('Fixed Maturity Securities', 'Realized Investment Gains (Losses)'),
    },
}


def get_gl_pair(field, asset_id, root_cause='', company_type='asset_management'):
    """Return (bs_account, is_account) based on field, asset prefix, root cause, and company type."""
    gl_map = FIELD_GL_MAP.get(company_type, FIELD_GL_MAP['asset_management'])
    prefix = (asset_id or '')[:2].upper()

    # Asset management special case: FX root cause override
    if company_type == 'asset_management':
        if field == 'AccruedIncome':
            return gl_map.get('AccruedIncome')
        if field != 'DailyPNL':
            return None
        if root_cause == 'FX rate difference':
            return gl_map.get('DailyPNL:FX')
        key = f'DailyPNL:{prefix}'
        return gl_map.get(key, gl_map.get('DailyPNL:EQ'))

    # Insurance types: look up field with asset prefix, then field alone
    key_with_prefix = f'{field}:{prefix}'
    if key_with_prefix in gl_map:
        return gl_map[key_with_prefix]
    if field in gl_map:
        return gl_map[field]
    return None


def compute_correct_value(break_id, ibor_val, abor_val):
    """Determine the 'true' value — neither IBOR nor ABOR is fully correct.
    Uses a deterministic hash so results are stable across page reloads."""
    h = int(hashlib.md5(str(break_id).encode()).hexdigest()[:8], 16)
    ratio = 0.4 + (h % 40) / 100.0  # 0.40 – 0.79
    return abor_val + (ibor_val - abor_val) * ratio


def get_resolved_breaks_for_statements(company_type='asset_management'):
    """Fetch all resolved breaks used to derive GL adjustments."""
    if connection_pool is None:
        return []
    table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])
    try:
        query = f'''SELECT "BreakID", "ValuationDate", "PortfolioID", "AssetID",
                          "FieldName", "IBORValue", "ABORValue", "Difference", "RootCause"
                   FROM {table}
                   WHERE "BreakStatus" = 'Resolved'
                   ORDER BY "FieldName", "ValuationDate" DESC'''
        with get_db_cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall()
    except Exception as e:
        logger.error(f"Error querying resolved breaks for statements: {e}")
        return []


def build_financial_data(resolved_breaks, company_type='asset_management'):
    """Turn resolved breaks into GL adjustments and financial statement impacts."""

    tmpl = COMPANY_TEMPLATES.get(company_type, COMPANY_TEMPLATES['asset_management'])

    # Accumulate net adjustment per GL account & collect break details for hover
    adjustments = {}       # account_name -> net dollar adjustment
    break_details = {}     # account_name -> [list of break dicts]
    journal_rows = {}      # (bs_acct, is_acct) -> {'amount': float, 'count': int, 'breaks': []}

    for brk in resolved_breaks:
        bid = brk.get('BreakID', '')
        field = brk.get('FieldName', 'Other')

        # Skip fields that don't generate GL entries
        if field in EXCLUDED_FIELDS:
            continue

        asset_id = brk.get('AssetID', '')
        ibor = float(brk.get('IBORValue', 0) or 0)
        abor = float(brk.get('ABORValue', 0) or 0)

        correct = compute_correct_value(bid, ibor, abor)
        adj = correct - abor  # amount ABOR must move

        root_cause = brk.get('RootCause', '')
        gl_pair = get_gl_pair(field, asset_id, root_cause, company_type)
        if gl_pair is None:
            continue
        bs_acct, is_acct = gl_pair

        adjustments[bs_acct] = adjustments.get(bs_acct, 0) + adj
        adjustments[is_acct] = adjustments.get(is_acct, 0) + adj

        detail = {
            'break_id': bid,
            'field': field,
            'portfolio': brk.get('PortfolioID', ''),
            'asset': brk.get('AssetID', ''),
            'ibor': round(ibor, 2),
            'abor': round(abor, 2),
            'correct': round(correct, 2),
            'adj': round(adj, 2),
            'root_cause': brk.get('RootCause', ''),
        }
        for acct in (bs_acct, is_acct):
            break_details.setdefault(acct, []).append(detail)

        key = (bs_acct, is_acct)
        entry = journal_rows.setdefault(key, {'amount': 0, 'count': 0, 'breaks': []})
        entry['amount'] += adj
        entry['count'] += 1
        entry['breaks'].append(detail)

    # Round
    for k in adjustments:
        adjustments[k] = round(adjustments[k], 2)
    for k in journal_rows:
        journal_rows[k]['amount'] = round(journal_rows[k]['amount'], 2)

    # --- Base (pre-reconciliation) figures from template (deep copy) ---
    import copy
    balance_sheet = copy.deepcopy(tmpl['balance_sheet'])
    income_statement = copy.deepcopy(tmpl['income_statement'])

    # Flatten for adjustment application
    all_is_items = income_statement['revenues'] + income_statement['expenses']

    # Compute net income adjustment (sum of all income-statement-side adjustments)
    gl_map = FIELD_GL_MAP.get(company_type, FIELD_GL_MAP['asset_management'])
    is_accounts = set(pair[1] for pair in gl_map.values())
    net_income_adj = round(sum(adjustments.get(a, 0) for a in is_accounts), 2)

    # Apply adjustments to balance sheet
    for item in balance_sheet['assets']:
        item['adj'] = adjustments.get(item['name'], 0)
        item['after'] = round(item['base'] + item['adj'], 2)
        item['breaks'] = break_details.get(item['name'], [])

    for item in balance_sheet['liabilities']:
        item['adj'] = adjustments.get(item['name'], 0)
        item['after'] = round(item['base'] + item['adj'], 2)
        item['breaks'] = break_details.get(item['name'], [])

    for item in balance_sheet['equity']:
        if item['name'] == 'Retained Earnings':
            item['adj'] = net_income_adj  # NI flows to retained earnings
            # Collect all IS break details for retained earnings hover
            re_breaks = []
            for a in is_accounts:
                re_breaks.extend(break_details.get(a, []))
            item['breaks'] = re_breaks
        else:
            item['adj'] = 0
            item['breaks'] = []
        item['after'] = round(item['base'] + item['adj'], 2)

    # Apply adjustments to income statement
    for item in all_is_items:
        item['adj'] = adjustments.get(item['name'], 0)
        item['after'] = round(item['base'] + item['adj'], 2)
        item['breaks'] = break_details.get(item['name'], [])

    # Revenue and expense subtotals
    total_rev_base = sum(i['base'] for i in income_statement['revenues'])
    total_rev_adj = sum(i['adj'] for i in income_statement['revenues'])
    total_rev_after = round(total_rev_base + total_rev_adj, 2)

    total_exp_base = sum(i['base'] for i in income_statement['expenses'])
    total_exp_adj = sum(i['adj'] for i in income_statement['expenses'])
    total_exp_after = round(total_exp_base + total_exp_adj, 2)

    # Totals
    total_assets_base = sum(i['base'] for i in balance_sheet['assets'])
    total_assets_adj = sum(i['adj'] for i in balance_sheet['assets'])
    total_assets_after = round(total_assets_base + total_assets_adj, 2)

    total_liab_base = sum(i['base'] for i in balance_sheet['liabilities'])
    total_liab_adj = sum(i['adj'] for i in balance_sheet['liabilities'])
    total_liab_after = round(total_liab_base + total_liab_adj, 2)

    total_equity_base = sum(i['base'] for i in balance_sheet['equity'])
    total_equity_adj = sum(i['adj'] for i in balance_sheet['equity'])
    total_equity_after = round(total_equity_base + total_equity_adj, 2)

    net_income_base = total_rev_base - total_exp_base
    net_income_after = round(total_rev_after - total_exp_after, 2)

    totals = {
        'assets': {'base': total_assets_base, 'adj': total_assets_adj, 'after': total_assets_after},
        'liabilities': {'base': total_liab_base, 'adj': total_liab_adj, 'after': total_liab_after},
        'equity': {'base': total_equity_base, 'adj': total_equity_adj, 'after': total_equity_after},
        'le': {'base': total_liab_base + total_equity_base, 'adj': total_liab_adj + total_equity_adj,
               'after': total_liab_after + total_equity_after},
        'net_income': {'base': net_income_base, 'adj': net_income_adj, 'after': net_income_after},
        'total_revenue': {'base': total_rev_base, 'adj': total_rev_adj, 'after': total_rev_after},
        'total_expenses': {'base': total_exp_base, 'adj': total_exp_adj, 'after': total_exp_after},
    }

    # Build journal entry list for display
    journal_list = []
    for (bs_acct, is_acct), data in sorted(journal_rows.items()):
        amt = data['amount']
        if amt == 0:
            continue
        journal_list.append({
            'bs_account': bs_acct,
            'is_account': is_acct,
            'debit_account': bs_acct if amt > 0 else is_acct,
            'credit_account': is_acct if amt > 0 else bs_acct,
            'amount': abs(amt),
            'count': data['count'],
            'breaks': data['breaks'],
        })

    # Materiality = total absolute adjustment / total assets
    total_abs_adj = sum(abs(j['amount']) for j in journal_list)
    materiality_pct = (total_abs_adj / total_assets_base * 100) if total_assets_base else 0

    return {
        'balance_sheet': balance_sheet,
        'income_statement': income_statement,
        'totals': totals,
        'journal_entries': journal_list,
        'total_abs_adj': total_abs_adj,
        'net_income_adj': net_income_adj,
        'materiality_pct': round(materiality_pct, 4),
        'total_breaks': sum(j['count'] for j in journal_list),
    }


@app.route('/financial-statements', methods=['GET'])
def financial_statements():
    """Financial Statements tab — finance persona only."""
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    user_email = forwarded_user if forwarded_user else None
    mode = session.get('reconciliation_mode', 'operations')

    return render_template('financial_statements.html',
                           active_tab='financial_statements',
                           mode=mode,
                           show_insights=True,
                           user=extract_email(user_email) if user_email else "Unknown User")


@app.route('/api/financial-statements-data', methods=['GET'])
def api_financial_statements_data():
    """Return financial statements data as JSON for async loading."""
    company_type = request.args.get('company_type', 'asset_management')
    if company_type not in COMPANY_TEMPLATES:
        company_type = 'asset_management'
    resolved = get_resolved_breaks_for_statements(company_type)
    fs_data = build_financial_data(resolved, company_type)
    fs_data['company_type'] = company_type
    fs_data['company_label'] = COMPANY_TEMPLATES[company_type]['label']
    fs_data['col_labels'] = COLUMN_LABELS.get(company_type, COLUMN_LABELS['asset_management'])

    open_count = 0
    table = COMPANY_TABLE.get(company_type, COMPANY_TABLE['asset_management'])
    try:
        with get_db_cursor() as cursor:
            cursor.execute(f'''SELECT COUNT(*) as cnt FROM {table}
                              WHERE "BreakStatus" IN ('Open', 'PendingApproval')''')
            row = cursor.fetchone()
            open_count = row['cnt'] if row else 0
    except Exception:
        pass

    fs_data['open_breaks'] = open_count
    fs_data['reporting_ready'] = (open_count == 0)

    # Strip break detail arrays to reduce payload — fetched on demand via /api/break-details
    for section in ('assets', 'liabilities', 'equity'):
        for item in fs_data['balance_sheet'].get(section, []):
            item.pop('breaks', None)
    is_data = fs_data.get('income_statement', {})
    for section in ('revenues', 'expenses'):
        for item in is_data.get(section, []):
            item.pop('breaks', None)
    for entry in fs_data.get('journal_entries', []):
        # Keep root causes for display, drop heavy break details
        breaks = entry.pop('breaks', []) or []
        entry['root_causes'] = list(set(b.get('root_cause', '') for b in breaks if b.get('root_cause')))

    return jsonify(fs_data)


@app.route('/api/break-details', methods=['GET'])
def api_break_details():
    """Return break details for a specific GL account (on-demand popover)."""
    account = request.args.get('account', '')
    company_type = request.args.get('company_type', 'asset_management')
    if company_type not in COMPANY_TEMPLATES:
        company_type = 'asset_management'
    if not account:
        return jsonify([])

    resolved = get_resolved_breaks_for_statements(company_type)
    # Rebuild just break_details mapping
    break_details = {}
    for brk in resolved:
        bid = brk.get('BreakID', '')
        field = brk.get('FieldName', 'Other')
        if field in EXCLUDED_FIELDS:
            continue
        asset_id = brk.get('AssetID', '')
        root_cause = brk.get('RootCause', '')
        gl_pair = get_gl_pair(field, asset_id, root_cause, company_type)
        if gl_pair is None:
            continue
        ibor = float(brk.get('IBORValue', 0) or 0)
        abor = float(brk.get('ABORValue', 0) or 0)
        correct = compute_correct_value(bid, ibor, abor)
        adj = correct - abor
        bs_acct, is_acct = gl_pair
        detail = {
            'break_id': bid, 'field': field,
            'portfolio': brk.get('PortfolioID', ''),
            'asset': brk.get('AssetID', ''),
            'ibor': round(ibor, 2), 'abor': round(abor, 2),
            'correct': round(correct, 2), 'adj': round(adj, 2),
            'root_cause': brk.get('RootCause', ''),
        }
        for acct in (bs_acct, is_acct):
            break_details.setdefault(acct, []).append(detail)

    return jsonify(break_details.get(account, []))


@app.route('/api/financial-statements-pdf', methods=['GET'])
def api_financial_statements_pdf():
    """Generate a 2-page PDF: Balance Sheet (page 1) and Income Statement (page 2)."""
    import io
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Spacer, Paragraph, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT

    company_type = request.args.get('company_type', session.get('company_type', 'asset_management'))
    if company_type not in COMPANY_TEMPLATES:
        company_type = 'asset_management'
    company_label = COMPANY_TEMPLATES[company_type]['label']

    resolved = get_resolved_breaks_for_statements(company_type)
    fs = build_financial_data(resolved, company_type)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter,
                            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                            title=f'{company_label} Financial Statement')

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('FSTitle', parent=styles['Normal'],
                                  fontName='Times-Bold', fontSize=11,
                                  alignment=TA_CENTER, spaceAfter=2)
    subtitle_style = ParagraphStyle('FSSub', parent=styles['Normal'],
                                     fontName='Times-Roman', fontSize=9,
                                     alignment=TA_CENTER, spaceAfter=4)
    note_style = ParagraphStyle('FSNote', parent=styles['Normal'],
                                 fontName='Times-Italic', fontSize=7.5,
                                 alignment=TA_CENTER, spaceBefore=6)

    def fmt_m(v):
        """Format dollar value in millions with 1 decimal."""
        m = v / 1e6
        if m < 0:
            return '({:,.1f})'.format(abs(m))
        return '{:,.1f}'.format(m)

    def prior_year(v):
        """Generate a prior-year figure (~92-97% of current, deterministic)."""
        h = int(hashlib.md5(str(v).encode()).hexdigest()[:6], 16)
        factor = 0.92 + (h % 6) / 100.0  # 0.92 – 0.97
        return v * factor

    header_bg = colors.HexColor('#1e3a8a')
    header_fg = colors.white
    section_bg = colors.HexColor('#f0f4ff')
    total_bg = colors.HexColor('#e8eef8')
    grand_total_bg = colors.HexColor('#dbeafe')
    line_color = colors.HexColor('#1e3a8a')

    col_widths = [3.5 * inch, 1.75 * inch, 1.75 * inch]

    def build_bs_table(fs):
        t = fs['totals']
        data = [['', 'December 31, 2025', 'December 31, 2024']]
        row_styles = []

        def section_header(label, idx):
            data.append([label, '', ''])
            row_styles.append(('BACKGROUND', (0, idx), (-1, idx), section_bg))
            row_styles.append(('FONTNAME', (0, idx), (0, idx), 'Times-Bold'))

        def line_item(name, after_val, idx):
            data.append(['    ' + name, fmt_m(after_val), fmt_m(prior_year(after_val))])

        def total_line(label, after_val, idx, bg=total_bg, double=False):
            data.append([label, fmt_m(after_val), fmt_m(prior_year(after_val))])
            row_styles.append(('BACKGROUND', (0, idx), (-1, idx), bg))
            row_styles.append(('FONTNAME', (0, idx), (-1, idx), 'Times-Bold'))
            if double:
                row_styles.append(('LINEABOVE', (1, idx), (-1, idx), 1.5, line_color))
            else:
                row_styles.append(('LINEABOVE', (1, idx), (-1, idx), 0.75, line_color))

        idx = 1
        section_header('ASSETS', idx); idx += 1
        for item in fs['balance_sheet']['assets']:
            line_item(item['name'], item['after'], idx); idx += 1
        total_line('Total Assets', t['assets']['after'], idx); idx += 1

        data.append(['', '', '']); idx += 1

        section_header('LIABILITIES', idx); idx += 1
        for item in fs['balance_sheet']['liabilities']:
            line_item(item['name'], item['after'], idx); idx += 1
        total_line('Total Liabilities', t['liabilities']['after'], idx); idx += 1

        data.append(['', '', '']); idx += 1

        section_header('EQUITY', idx); idx += 1
        for item in fs['balance_sheet']['equity']:
            line_item(item['name'], item['after'], idx); idx += 1
        total_line('Total Equity', t['equity']['after'], idx); idx += 1

        data.append(['', '', '']); idx += 1

        total_line('TOTAL LIABILITIES + EQUITY', t['le']['after'], idx, bg=grand_total_bg, double=True); idx += 1

        table = Table(data, colWidths=col_widths, repeatRows=1)
        base_style = [
            ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('FONTNAME', (0, 0), (-1, 0), 'Times-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8.5),
            ('BACKGROUND', (0, 0), (-1, 0), header_bg),
            ('TEXTCOLOR', (0, 0), (-1, 0), header_fg),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING', (0, 0), (0, -1), 8),
            ('LINEBELOW', (0, 0), (-1, 0), 1, line_color),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#fafbfd')]),
        ] + row_styles
        table.setStyle(TableStyle(base_style))
        return table

    def build_is_table(fs):
        t = fs['totals']
        data = [['', 'December 31, 2025', 'December 31, 2024']]
        row_styles = []
        idx = 1

        # REVENUES section
        data.append(['REVENUES', '', ''])
        row_styles.append(('BACKGROUND', (0, idx), (-1, idx), section_bg))
        row_styles.append(('FONTNAME', (0, idx), (0, idx), 'Times-Bold'))
        idx += 1

        for item in fs['income_statement']['revenues']:
            v = item['after']
            data.append(['    ' + item['name'], fmt_m(v), fmt_m(prior_year(v))])
            idx += 1

        # Total Revenues
        tr = t['total_revenue']['after']
        data.append(['Total Revenues', fmt_m(tr), fmt_m(prior_year(tr))])
        row_styles.append(('BACKGROUND', (0, idx), (-1, idx), total_bg))
        row_styles.append(('FONTNAME', (0, idx), (-1, idx), 'Times-Bold'))
        row_styles.append(('LINEABOVE', (1, idx), (-1, idx), 0.75, line_color))
        idx += 1

        # Blank row
        data.append(['', '', '']); idx += 1

        # EXPENSES section
        data.append(['EXPENSES', '', ''])
        row_styles.append(('BACKGROUND', (0, idx), (-1, idx), section_bg))
        row_styles.append(('FONTNAME', (0, idx), (0, idx), 'Times-Bold'))
        idx += 1

        for item in fs['income_statement']['expenses']:
            v = item['after']
            data.append(['    ' + item['name'], fmt_m(v), fmt_m(prior_year(v))])
            idx += 1

        # Total Expenses
        te = t['total_expenses']['after']
        data.append(['Total Expenses', fmt_m(te), fmt_m(prior_year(te))])
        row_styles.append(('BACKGROUND', (0, idx), (-1, idx), total_bg))
        row_styles.append(('FONTNAME', (0, idx), (-1, idx), 'Times-Bold'))
        row_styles.append(('LINEABOVE', (1, idx), (-1, idx), 0.75, line_color))
        idx += 1

        # Blank row
        data.append(['', '', '']); idx += 1

        # Net Income
        ni = t['net_income']['after']
        data.append(['NET INCOME', fmt_m(ni), fmt_m(prior_year(ni))])
        row_styles.append(('BACKGROUND', (0, idx), (-1, idx), grand_total_bg))
        row_styles.append(('FONTNAME', (0, idx), (-1, idx), 'Times-Bold'))
        row_styles.append(('LINEABOVE', (1, idx), (-1, idx), 1.5, line_color))

        table = Table(data, colWidths=col_widths, repeatRows=1)
        base_style = [
            ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('FONTNAME', (0, 0), (-1, 0), 'Times-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8.5),
            ('BACKGROUND', (0, 0), (-1, 0), header_bg),
            ('TEXTCOLOR', (0, 0), (-1, 0), header_fg),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING', (0, 0), (0, -1), 8),
            ('LINEBELOW', (0, 0), (-1, 0), 1, line_color),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#fafbfd')]),
        ] + row_styles
        table.setStyle(TableStyle(base_style))
        return table

    elements = []

    # Page 1: Balance Sheet
    elements.append(Paragraph(f'{company_label.upper()} — CONSOLIDATED BALANCE SHEET', title_style))
    elements.append(Paragraph('As of December 31, 2025 and 2024', subtitle_style))
    elements.append(Paragraph('(In millions)', subtitle_style))
    elements.append(Spacer(1, 10))
    elements.append(build_bs_table(fs))

    # Page 2: Income Statement
    elements.append(PageBreak())
    elements.append(Paragraph(f'{company_label.upper()} — CONSOLIDATED STATEMENT OF OPERATIONS', title_style))
    elements.append(Paragraph('For the years ended December 31, 2025 and 2024', subtitle_style))
    elements.append(Paragraph('(In millions)', subtitle_style))
    elements.append(Spacer(1, 10))
    elements.append(build_is_table(fs))

    doc.build(elements)
    buf.seek(0)
    return send_file(buf, mimetype='application/pdf',
                     download_name='financial_statements.pdf', as_attachment=False)


@app.route('/api/insights-chat', methods=['POST'])
def api_insights_chat():
    """Answer questions about break details using an LLM."""
    data = request.get_json()
    user_message = data.get('message', '')
    breaks = data.get('breaks', [])
    account = data.get('account', '')
    total_unfiltered = data.get('total_unfiltered', len(breaks))

    if not user_message:
        return jsonify({'error': 'No message provided'}), 400

    filter_note = ""
    if len(breaks) < total_unfiltered:
        filter_note = (f" The user has filters applied: showing {len(breaks)} of "
                       f"{total_unfiltered} total records. Answer based on the filtered set below.")

    # Build compact CSV representation of break records
    csv_lines = ["break_id,field,portfolio,asset,ibor,abor,correct,adj,root_cause"]
    for b in breaks:
        csv_lines.append(f"{b.get('break_id','')},{b.get('field','')},{b.get('portfolio','')},{b.get('asset','')},{b.get('ibor','')},{b.get('abor','')},{b.get('correct','')},{b.get('adj','')},{b.get('root_cause','')}")
    breaks_csv = "\n".join(csv_lines)

    # If CSV is too large (>12K chars), provide a summary + sample
    if len(breaks_csv) > 12000:
        # Build statistical summary
        adjs = [float(b.get('adj', 0) or 0) for b in breaks]
        total_adj = sum(adjs)
        abs_adjs = [abs(a) for a in adjs]
        max_brk = max(breaks, key=lambda b: abs(float(b.get('adj', 0) or 0)))
        # Root cause distribution
        rc_counts = {}
        for b in breaks:
            rc = b.get('root_cause', 'Unknown') or 'Unknown'
            rc_counts[rc] = rc_counts.get(rc, 0) + 1
        rc_summary = ", ".join(f"{k}: {v}" for k, v in sorted(rc_counts.items(), key=lambda x: -x[1]))
        # Portfolio distribution
        pf_counts = {}
        for b in breaks:
            pf = b.get('portfolio', 'Unknown') or 'Unknown'
            pf_counts[pf] = pf_counts.get(pf, 0) + 1
        pf_summary = ", ".join(f"{k}: {v}" for k, v in sorted(pf_counts.items(), key=lambda x: -x[1]))
        # Asset distribution
        asset_counts = {}
        for b in breaks:
            a = b.get('asset', 'Unknown') or 'Unknown'
            asset_counts[a] = asset_counts.get(a, 0) + 1
        asset_summary = ", ".join(f"{k}: {v}" for k, v in sorted(asset_counts.items(), key=lambda x: -x[1])[:10])

        summary = (
            f"STATISTICAL SUMMARY ({len(breaks)} records):\n"
            f"- Total net adjustment: {total_adj:,.2f}\n"
            f"- Average adjustment: {total_adj/len(breaks):,.2f}\n"
            f"- Max absolute adjustment: {max(abs_adjs):,.2f} (Break {max_brk.get('break_id')}, Asset {max_brk.get('asset')})\n"
            f"- Min absolute adjustment: {min(abs_adjs):,.2f}\n"
            f"- Positive adjustments: {sum(1 for a in adjs if a > 0)}, Negative: {sum(1 for a in adjs if a < 0)}, Zero: {sum(1 for a in adjs if a == 0)}\n"
            f"- Root cause distribution: {rc_summary}\n"
            f"- Portfolio distribution: {pf_summary}\n"
            f"- Top assets: {asset_summary}\n"
        )
        # Include first 50 + last 10 records as sample
        sample_lines = csv_lines[:51]  # header + 50
        if len(breaks) > 60:
            sample_lines.append("... ({} records omitted) ...".format(len(breaks) - 60))
            sample_lines.extend(csv_lines[-10:])
        else:
            sample_lines = csv_lines[:len(breaks)+1]
        data_section = summary + "\nSAMPLE RECORDS (CSV):\n" + "\n".join(sample_lines)
    else:
        data_section = "ALL RECORDS (CSV):\n" + breaks_csv

    system_prompt = (
        "You are a financial data analyst embedded in a reconciliation application. "
        f"The user is viewing break records for GL account: {account}. "
        f"There are {len(breaks)} records currently displayed.{filter_note}\n\n"
        "Each record has these fields:\n"
        "- break_id: unique identifier\n"
        "- field: the data field with the discrepancy\n"
        "- portfolio: portfolio ID\n"
        "- asset: asset ID\n"
        "- ibor (Investment Book of Record value)\n"
        "- abor (Accounting Book of Record value)\n"
        "- correct: the correct value\n"
        "- adj: the adjustment amount (correct - abor)\n"
        "- root_cause: reason for the break\n\n"
        "Answer the user's question based ONLY on the data below. "
        "Be specific — reference actual break IDs, asset IDs, and values from the data. "
        "Use plain numbers formatted with commas. Keep answers concise.\n\n"
        + data_section
    )

    try:
        client = w.serving_endpoints.get_open_ai_client()
        response = client.chat.completions.create(
            model=LLM_ENDPOINT_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            max_tokens=500,
        )
        answer = response.choices[0].message.content
        return jsonify({'success': True, 'response': answer})
    except Exception as e:
        logger.error(f"Error in insights chat: {e}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(debug=True)

