from flask import Flask, render_template, request, jsonify, send_file, abort, redirect, Response, stream_with_context
from dotenv import load_dotenv
import os
import logging
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
from databricks.sdk.config import Config
from datetime import datetime
import copy
import json
from io import BytesIO
import pandas as pd
import requests
import threading
import queue

# Note: PDF generation and document analyzer functionality 
# can be added back if needed with appropriate dependencies

# Initialize Flask app
app = Flask(__name__, static_url_path='/static', static_folder='static')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ensure static directory exists
os.makedirs('static/images', exist_ok=True)

# Pull Environment Variables
load_dotenv()

# Initialize WorkspaceClient appropriately for the environment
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

# Rename 'w' to 'workspace_client' for consistency
w = workspace_client
databricks_host = w.config.host

# Deployment-specific settings, injected by the Asset Bundle (resources/apps.yml)
COMPANION_ENDPOINT_NAME = os.getenv("COMPANION_ENDPOINT_NAME", "databricks-claude-opus-4-8")
LLM_ENDPOINT_NAME = os.getenv("LLM_ENDPOINT_NAME", "databricks-meta-llama-3-1-405b-instruct")
UC_CATALOG = os.getenv("UC_CATALOG", "financial_services")
UC_SCHEMA = os.getenv("UC_SCHEMA", "front-to-back-office-collaboration")
UC_SCHEMA_FQN = f"`{UC_CATALOG}`.`{UC_SCHEMA}`"

def extract_email(email):
    if not email:
        return "Unknown User"
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()} {last_name.capitalize()}"
    except Exception:
        return local_part

def extract_first_name(email):
    if not email:
        return "Unknown"
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()}"
    except Exception:
        return local_part

# Function to call the model endpoint
def call_model_endpoint(endpoint_name, messages, max_tokens=300, timeout_minutes=3):
    chat_messages = [
        ChatMessage(
            content=message["content"],
            role=ChatMessageRole[message["role"].upper()]
        ) if isinstance(message, dict) else ChatMessage(content=message, role=ChatMessageRole.USER)
        for message in messages
    ]
    response = w.serving_endpoints.query(
        name=endpoint_name,
        messages=chat_messages,
        max_tokens=max_tokens
    )
    return response.choices[0].message.content


# Helper functions for life insurance data conversion

def safe_float(value, default=0.0):
    """Safely convert value to float with default"""
    try:
        if isinstance(value, str):
            # Remove common text patterns
            value = value.replace('$', '').replace(',', '').replace('%', '')
        return float(value)
    except (ValueError, TypeError):
        return default

def safe_int(value, default=0):
    """Safely convert value to int with default"""
    try:
        return int(safe_float(value, default))
    except (ValueError, TypeError):
        return default



# AI Companion: a Foundation Model API chat endpoint (no separate agent or web search)
COMPANION_SYSTEM_PROMPT = """
You help with recommending and reviewing investment portfolio mandate changes for an insurer's general account and its institutional clients. Base your view on general market outlook for the market and the relevant sectors, and on the expected returns and sector exposures typical of large mutual fund providers; be consistent with them. Structure your response this way: first, present the recommendation concisely with a clear recommended expected return and sector exposure (compare to the requested amount if applicable). Then summarize the reasoning behind it. You don't have live web access, so don't cite specific reports, articles or publication dates.
"""


def companion_reply(messages):
    """Send the conversation to the companion endpoint (OpenAI Chat Completions) and return the reply text."""
    client = w.serving_endpoints.get_open_ai_client()
    response = client.chat.completions.create(
        model=COMPANION_ENDPOINT_NAME,
        messages=[{"role": "system", "content": COMPANION_SYSTEM_PROMPT}] + messages,
        max_tokens=1500,
    )
    content = response.choices[0].message.content
    # Some models return a list of content blocks instead of a string
    if isinstance(content, list):
        content = "".join(block.get("text", "") for block in content if isinstance(block, dict))
    return content or ""


@app.route('/api/ai_companion/chat', methods=['POST'])
def ai_companion_chat():
    """Handle AI Companion chat requests for the portfolio modification page."""
    data = request.json
    user_message = data.get('message', '')
    conversation_history = data.get('history', [])  # Optional conversation history

    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    messages = list(conversation_history) + [{"role": "user", "content": user_message}]
    try:
        return jsonify({"success": True, "response": companion_reply(messages)})
    except Exception as e:
        logger.error(f"Error in AI Companion chat: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/warmup', methods=['POST'])
def warmup():
    """No-op kept for the page's warmup ping: pay-per-token Foundation Model endpoints don't scale to zero."""
    return jsonify({"status": "ready"}), 202


@app.route('/api/ai_companion/chat/stream', methods=['POST'])
def ai_companion_chat_stream():
    """
    Streaming version of the AI Companion chat endpoint.
    Emits Server-Sent Events: text_delta with the reply, then done (or error).
    """
    data = request.json
    user_message = data.get('message', '')
    conversation_history = data.get('history', [])

    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    messages = list(conversation_history) + [{"role": "user", "content": user_message}]

    def generate():
        """
        Runs the model call in a background thread; emits ': keepalive' comments every
        5 s so the HTTP connection stays alive regardless of how long the model takes.
        """
        result_queue = queue.Queue()

        def fetch():
            try:
                result_queue.put(('ok', companion_reply(messages)))
            except Exception as exc:
                result_queue.put(('err', str(exc)))

        t = threading.Thread(target=fetch, daemon=True)
        t.start()

        while t.is_alive():
            try:
                result = result_queue.get(timeout=5)
                break
            except queue.Empty:
                yield ": keepalive\n\n"
        else:
            try:
                result = result_queue.get_nowait()
            except queue.Empty:
                yield f"data: {json.dumps({'type': 'error', 'message': 'No response'})}\n\n"
                yield f"data: {json.dumps({'type': 'done'})}\n\n"
                return

        status, payload = result
        if status == 'err':
            logger.error(f"AI Companion error: {payload}")
            yield f"data: {json.dumps({'type': 'error', 'message': payload})}\n\n"
        elif not payload:
            yield f"data: {json.dumps({'type': 'error', 'message': 'The model returned no text.'})}\n\n"
        else:
            yield f"data: {json.dumps({'type': 'text_delta', 'text': payload})}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return Response(
        stream_with_context(generate()),
        content_type='text/event-stream',
        headers={
            'X-Accel-Buffering': 'no',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive'
        }
    )


def get_pending_requests(portfolio_id=None):
    """Get mock pending modification requests"""
    # Mock data for pending requests
    pending_requests = [
        {
            "request_id": "REQ001",
            "portfolio_id": None,  # Will be matched to selected client
            "request_description": "I would like to increase the asset portfolio duration by 0.5 to better match with liabilities.",
            "new_expected_return": None,
            "new_max_telecom": None,
            "new_max_financial": None,
            "request_date": "2026-01-20",
            "status": "pending"
        },
        {
            "request_id": "REQ002",
            "portfolio_id": None,  # Will be matched to selected client
            "request_description": "I would like to increase my expected return target from the current level to better align with my long-term investment goals.",
            "new_expected_return": 8.5,
            "new_max_telecom": None,
            "new_max_financial": None,
            "request_date": "2026-01-15",
            "status": "pending"
        },
        {
            "request_id": "REQ003",
            "portfolio_id": None,
            "request_description": "Please reduce my maximum telecom exposure limit. I'm concerned about concentration risk in the telecommunications sector.",
            "new_expected_return": None,
            "new_max_telecom": 5.0,
            "new_max_financial": None,
            "request_date": "2026-01-16",
            "status": "pending"
        },
        {
            "request_id": "REQ004",
            "portfolio_id": None,
            "request_description": "I want to increase my maximum financial sector exposure to take advantage of current market conditions.",
            "new_expected_return": None,
            "new_max_telecom": None,
            "new_max_financial": 25.0,
            "request_date": "2026-01-17",
            "status": "pending"
        },
        {
            "request_id": "REQ005",
            "portfolio_id": None,
            "request_description": "I'd like to adjust multiple parameters: increase expected return to 9%, reduce telecom exposure to 4%, and increase financial exposure to 22%.",
            "new_expected_return": 9.0,
            "new_max_telecom": 4.0,
            "new_max_financial": 22.0,
            "request_date": "2026-01-18",
            "status": "pending"
        },
        {
            "request_id": "REQ006",
            "portfolio_id": None,
            "request_description": "Given the recent market volatility, I would prefer a more conservative approach. Please reduce my expected return target.",
            "new_expected_return": 6.5,
            "new_max_telecom": None,
            "new_max_financial": None,
            "request_date": "2026-01-19",
            "status": "pending"
        }
    ]
    
    # Filter by portfolio_id if provided
    if portfolio_id:
        # In a real scenario, you would filter by portfolio_id
        # For mock data, return all requests
        pass
    
    return pending_requests


def get_clients(conn):
    """Get client portfolio data from Databricks Unity Catalog"""
    logger.info("DEBUG: get_clients() called")
    logger.info(f"DEBUG: Connection object type: {type(conn)}")
    logger.info(f"DEBUG: Connection object: {conn}")
    
    # Query the portfolios table from Unity Catalog using SQL connector
    query = f"""
        WITH mv_begin AS (
        SELECT
            `PortfolioID`,
            SUM(CAST(`MarketValUSD` AS FLOAT)) AS mv_usd_begin
        FROM
            {UC_SCHEMA_FQN}.positions
        WHERE
            `PositionType` = 'EOD'
            AND `PositionDate` = '2025-10-01'
            AND `MarketValUSD` IS NOT NULL
        GROUP BY
            `PortfolioID`
        ),
        mv_end AS (
        SELECT
            `PortfolioID`,
            SUM(CAST(`MarketValUSD` AS FLOAT)) AS mv_usd_end
        FROM
            {UC_SCHEMA_FQN}.positions
        WHERE
            `PositionType` = 'EOD'
            AND `PositionDate` = '2026-1-31'
            AND `MarketValUSD` IS NOT NULL
        GROUP BY
            `PortfolioID`
        )
        SELECT 
            port.ClientID,
            port.ClientName,
            port.PortfolioID,
            port.AllowedAssets,
            port.Benchmark,
            port.ExpectedReturn,
            port.ClientType,
            port.MaxTelecom,
            port.MaxFinancials,
            e.mv_usd_end AS TotalAssets,
            (try_divide((try_divide(e.mv_usd_end, b.mv_usd_begin) - 1) * 365, 121))*100 AS YTDReturn
        FROM {UC_SCHEMA_FQN}.portfolios port
        JOIN mv_begin b
        ON b.`PortfolioID` = port.`PortfolioID`
        JOIN mv_end e
        ON b.`PortfolioID` = e.`PortfolioID`
        ORDER BY port.PortfolioID
    """
    
    try:
        logger.info("DEBUG: Creating cursor...")
        cursor = conn.cursor()
        logger.info(f"DEBUG: Cursor created: {type(cursor)}")
        
        logger.info("DEBUG: Executing query...")
        logger.info(f"DEBUG: Query length: {len(query)} characters")
        cursor.execute(query)
        logger.info("DEBUG: Query executed successfully")
        
        # Fetch column names
        logger.info("DEBUG: Fetching column names...")
        columns = [desc[0] for desc in cursor.description]
        logger.info(f"DEBUG: Found {len(columns)} columns: {columns}")
        
        # Fetch all rows
        logger.info("DEBUG: Fetching rows...")
        rows = cursor.fetchall()
        logger.info(f"DEBUG: Fetched {len(rows)} rows")
        
        # Parse results into list of dictionaries
        clients = []
        numeric_fields = ['ExpectedReturn', 'MaxTelecom', 'MaxFinancials', 'TotalAssets', 'YTDReturn']
        
        for row in rows:
            client_dict = {}
            for i, col_name in enumerate(columns):
                value = row[i]
                # Convert numeric fields to float if they're not already numeric
                if col_name in numeric_fields:
                    if not isinstance(value, (int, float)):
                        try:
                            if value is not None:
                                client_dict[col_name] = float(value)
                            else:
                                client_dict[col_name] = 0.0
                        except (ValueError, TypeError):
                            client_dict[col_name] = 0.0
                    else:
                        client_dict[col_name] = float(value) if value is not None else 0.0
                else:
                    client_dict[col_name] = value
            clients.append(client_dict)
        
        logger.info(f"DEBUG: Parsed {len(clients)} client records")
    except Exception as e:
        logger.error("DEBUG: Error during query execution!")
        logger.error(f"DEBUG: Exception type: {type(e).__name__}")
        logger.error(f"DEBUG: Exception message: {str(e)}")
        import traceback
        logger.error(f"DEBUG: Full traceback:\n{traceback.format_exc()}")
        raise
    finally:
        if 'cursor' in locals():
            cursor.close()
            logger.info("DEBUG: Cursor closed")
        conn.close()
        logger.info("DEBUG: Connection closed")
    
    # If no data found, return empty lists
    if not clients:
        logger.warning("No data found in portfolios table")
        return [], []
    
    client_names = [client.get("ClientName") or client.get("client_name") for client in clients]
    return client_names, clients




@app.route('/')
def index():
    """Redirect root to Portfolio Modification"""
    return redirect('/modify_portfolio')

@app.route("/view_pdf", methods=["POST"])
def view_pdf():
    """PDF generation not available - feature disabled"""
    return jsonify({"error": "PDF generation is currently unavailable"}), 501

@app.route('/document', methods=['GET', 'POST'])
def document():
    """Document analyzer for extracting information from PDF and GitHub forms"""
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    return render_template('document.html', user=extract_email(forwarded_user), result=None)

@app.route('/analyze_pdf', methods=['POST'])
def analyze_underwriting_pdf():
    """PDF analysis not available - feature disabled"""
    return jsonify({"error": "PDF analysis is currently unavailable"}), 501

@app.route('/analyze_form', methods=['POST'])
def analyze_github_form():
    """Form analysis not available - feature disabled"""
    return jsonify({"error": "Form analysis is currently unavailable"}), 501

# Old PDF generation and document analyzer code has been removed
# Can be re-enabled if needed by installing xhtml2pdf, PyMuPDF, and Pillow


@app.route('/modify_portfolio', methods=['GET', 'POST'])
def modify_portfolio():
    """Handle customer requests for modifying portfolio parameters"""
    from databricks import sql
    
    # Get user token from request headers for Databricks authentication
    user_token = request.headers.get('X-Forwarded-Access-Token')
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    warehouse_id = os.getenv('DATABRICKS_WAREHOUSE_ID', '')
    server_host = os.getenv("DATABRICKS_HOST", databricks_host).replace("https://", "")
    
    # Connect to Databricks SQL
    if not user_token:
        logger.error("ERROR: User token is None or empty!")
        return render_template('modify_portfolio.html',
                             user=extract_email(forwarded_user),
                             first_name=extract_first_name(forwarded_user),
                             clients=[],
                             data={})
    
    try:
        conn = sql.connect(
            server_hostname=server_host,
            http_path=f"/sql/1.0/warehouses/{warehouse_id}",
            access_token=user_token
        )
        logger.info(f"Connected to Databricks: host={server_host}, warehouse={warehouse_id}")
    except Exception as e:
        logger.error(f"Failed to connect to Databricks: {e}")
        return render_template('modify_portfolio.html',
                             user=extract_email(forwarded_user),
                             first_name=extract_first_name(forwarded_user),
                             clients=[],
                             data={})
    
    # Get clients using user token for authentication
    client_names, clients_data = get_clients(conn)
    
    # Get pending requests
    pending_requests = get_pending_requests()
    
    # Initialize data structure
    data = {
        "client_name": "",
        "client_loaded": False,
        "portfolio_id": "",
        "benchmark": "",
        "expected_return": 0.0,
        "portfolio_manager": "",
        "max_allocation_financial": 0.0,
        "max_allocation_telecom": 0.0,
        "total_assets": 0.0,
        "ytd_return": 0.0,
        "selected_request_id": "",
        "new_expected_return": "",
        "new_max_telecom": "",
        "new_max_financial": "",
        "modification_request": "",
        "response_generated": False,
        "response_text": "",
        "generated_time": "",
        "word_count": 0
    }
    
    if request.method == 'POST':
        action = request.form.get("action", "")
        client_name = request.form.get("client_name", "")
        
        if action == "select_client":
            # Load client information
            client_info = next((c for c in clients_data if c["ClientName"] == client_name), None)
            if client_info:
                # Debug: Log types of numeric fields before assignment
                logger.info("DEBUG: select_client - Checking numeric field types:")
                numeric_fields_to_check = ['ExpectedReturn', 'MaxTelecom', 'MaxFinancials', 'TotalAssets', 'YTDReturn']
                for field in numeric_fields_to_check:
                    value = client_info.get(field)
                    logger.info(f"DEBUG:   {field}: type={type(value).__name__}, value={value}, repr={repr(value)}")
                
                data = {
                    "client_name": client_info["ClientName"],
                    "client_loaded": True,
                    "portfolio_id": client_info["PortfolioID"],
                    "benchmark": client_info["Benchmark"],
                    "expected_return": client_info["ExpectedReturn"],
                    "portfolio_manager": client_info["ClientType"],
                    "max_allocation_financial": client_info["MaxFinancials"],
                    "max_allocation_telecom": client_info["MaxTelecom"],
                    "total_assets": client_info["TotalAssets"],
                    "ytd_return": client_info["YTDReturn"],
                    "selected_request_id": "",
                    "new_expected_return": "",
                    "new_max_telecom": "",
                    "new_max_financial": "",
                    "modification_request": "",
                    "response_generated": False,
                    "response_text": "",
                    "generated_time": "",
                    "word_count": 0
                }
        
        elif action == "select_request":
            # Load request details and populate form
            request_id = request.form.get("request_id", "")
            selected_request = next((r for r in pending_requests if r["request_id"] == request_id), None)
            
            # Load client information
            client_info = next((c for c in clients_data if c["ClientName"] == client_name), None)
            if client_info and selected_request:
                data = {
                    "client_name": client_info["ClientName"],
                    "client_loaded": True,
                    "portfolio_id": client_info["PortfolioID"],
                    "benchmark": client_info["Benchmark"],
                    "expected_return": client_info["ExpectedReturn"],
                    "portfolio_manager": client_info["ClientType"],
                    "max_allocation_financial": client_info["MaxFinancials"],
                    "max_allocation_telecom": client_info["MaxTelecom"],
                    "total_assets": client_info["TotalAssets"],
                    "ytd_return": client_info["YTDReturn"],
                    "selected_request_id": request_id,
                    "new_expected_return": str(selected_request["new_expected_return"]) if selected_request["new_expected_return"] is not None else "",
                    "new_max_telecom": str(selected_request["new_max_telecom"]) if selected_request["new_max_telecom"] is not None else "",
                    "new_max_financial": str(selected_request["new_max_financial"]) if selected_request["new_max_financial"] is not None else "",
                    "modification_request": selected_request["request_description"],
                    "response_generated": False,
                    "response_text": "",
                    "generated_time": "",
                    "word_count": 0
                }
        
        elif action == "submit":
            # Submit modification request
            request_id = request.form.get("request_id", "")
            modification_request = request.form.get("modification_request", "")
            new_expected_return = request.form.get("new_expected_return", "")
            new_max_telecom = request.form.get("new_max_telecom", "")
            new_max_financial = request.form.get("new_max_financial", "")
            
            # Load client information again
            client_info = next((c for c in clients_data if c["ClientName"] == client_name), None)
            if client_info:
                # Create confirmation message
                changes = []
                if new_expected_return:
                    changes.append(f"Expected Return: {client_info['ExpectedReturn']}% → {new_expected_return}%")
                if new_max_telecom:
                    changes.append(f"Max Telecom Exposure: {client_info['MaxTelecom']}% → {new_max_telecom}%")
                if new_max_financial:
                    changes.append(f"Max Financial Exposure: {client_info['MaxFinancials']}% → {new_max_financial}%")
                
                confirmation_message = f"""Your portfolio modification request has been successfully submitted.

The following changes have been processed:
{chr(10).join(['• ' + change for change in changes])}

These modifications will be implemented and you will receive a confirmation once the changes are in effect. If you have any questions, please don't hesitate to contact your portfolio manager."""
                
                data = {
                    "client_name": client_info["ClientName"],
                    "client_loaded": True,
                    "portfolio_id": client_info["PortfolioID"],
                    "benchmark": client_info["Benchmark"],
                    "expected_return": client_info["ExpectedReturn"],
                    "portfolio_manager": client_info["ClientType"],
                    "max_allocation_financial": client_info["MaxFinancials"],
                    "max_allocation_telecom": client_info["MaxTelecom"],
                    "total_assets": client_info["TotalAssets"],
                    "ytd_return": client_info["YTDReturn"],
                    "selected_request_id": request_id,
                    "new_expected_return": new_expected_return,
                    "new_max_telecom": new_max_telecom,
                    "new_max_financial": new_max_financial,
                    "modification_request": modification_request,
                    "submitted": True,
                    "confirmation_message": confirmation_message,
                    "submitted_time": datetime.now().strftime("%B %d, %Y at %I:%M %p")
                }
    
    # Close connection
    conn.close()
    
    return render_template('modify_portfolio.html',
                         user=extract_email(forwarded_user),
                         first_name=extract_first_name(forwarded_user),
                         clients=client_names,
                         pending_requests=pending_requests,
                         data=data)


def generate_modification_response(client_info, modification_request, new_expected_return, new_max_telecom, new_max_financial):
    """Generate a professional response to customer modification request"""
    greeting = f"Dear {client_info['ClientName']},"
    portfolio_id = client_info["PortfolioID"]
    current_expected_return = client_info["ExpectedReturn"]
    current_max_telecom = client_info["MaxTelecom"]
    current_max_financial = client_info["MaxFinancials"]
    total_assets = client_info["TotalAssets"]
    ytd_return = client_info["YTDReturn"]
    benchmark = client_info["Benchmark"]
    portfolio_manager = client_info["ClientType"]
    
    # Build modification summary
    modifications = []
    if new_expected_return:
        modifications.append(f"Expected Return: {current_expected_return}% → {new_expected_return}%")
    if new_max_telecom:
        modifications.append(f"Maximum Telecom Exposure: {current_max_telecom}% → {new_max_telecom}%")
    if new_max_financial:
        modifications.append(f"Maximum Financial Exposure: {current_max_financial}% → {new_max_financial}%")
    
    modification_summary = "\n".join([f"• {mod}" for mod in modifications])
    
    # Create prompt for LLM
    system_prompt = """You are a professional portfolio manager responding to a client's request to modify their portfolio parameters. 
    Be professional, clear, and acknowledge their request. Explain the implications of the changes and confirm next steps."""
    
    user_prompt = f"""Client Request:
{modification_request}

Current Portfolio Information:
• Portfolio ID: {portfolio_id}
• Current Expected Return: {current_expected_return}%
• Current Maximum Telecom Exposure: {current_max_telecom}%
• Current Maximum Financial Exposure: {current_max_financial}%
• Total Assets: ${total_assets:,.2f}
• Annualized Return: {ytd_return}%
• Benchmark: {benchmark}

Requested Modifications:
{modification_summary}

Please write a professional response that:
1. Acknowledges the client's request
2. Confirms the requested changes
3. Explains any implications or considerations
4. Outlines next steps for implementation
5. Maintains a professional and helpful tone

Sign the response as "{portfolio_manager}"."""
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
        ]
        
    try:
        response = call_model_endpoint(LLM_ENDPOINT_NAME, messages, max_tokens=800)
        return response
    except Exception as e:
        logger.error(f"Error generating modification response: {e}")
        # Fallback response
        return f"""{greeting}

Thank you for your request to modify your portfolio parameters. I've reviewed your request and will proceed with the following changes:

{modification_summary}

These modifications will be implemented and I will confirm once the changes are in effect. If you have any questions or would like to discuss these changes further, please don't hesitate to reach out.

Best regards,
{portfolio_manager}"""

if __name__ == '__main__':
    app.run(debug=True)