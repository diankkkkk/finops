from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, session
from dotenv import load_dotenv
import os
import logging
import requests
from databricks.sdk import WorkspaceClient
from databricks.sdk.config import Config
from datetime import datetime
from functools import lru_cache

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

# Linked assets, injected by the Asset Bundle (resources/apps.yml).
# Apps rejects empty env values, so unset links arrive as "none" and are treated as empty.
def optional_env(name):
    value = os.getenv(name, "").strip()
    return "" if value.lower() == "none" else value

OPERATIONS_DASHBOARD_ID = optional_env("OPERATIONS_DASHBOARD_ID")
INVESTMENT_OFFICE_DASHBOARD_ID = optional_env("INVESTMENT_OFFICE_DASHBOARD_ID")
LIABILITIES_GENIE_SPACE_ID = optional_env("LIABILITIES_GENIE_SPACE_ID")
INVESTMENT_GENIE_SPACE_ID = optional_env("INVESTMENT_GENIE_SPACE_ID")
LIABILITY_PIPELINE_URL = optional_env("LIABILITY_PIPELINE_URL")
# The bundle builds this link from ${workspace.host}, which is empty when the host comes from the CLI profile
if LIABILITY_PIPELINE_URL.startswith("/"):
    LIABILITY_PIPELINE_URL = f"{databricks_host.rstrip('/')}{LIABILITY_PIPELINE_URL}"
RECONCILIATION_APP_NAME = os.getenv("RECONCILIATION_APP_NAME", "")
PORTFOLIO_REQUESTS_APP_NAME = os.getenv("PORTFOLIO_REQUESTS_APP_NAME", "")

@lru_cache(maxsize=None)
def get_app_url(app_name):
    """Resolve a sibling Databricks App's URL by name"""
    if not app_name:
        return ""
    try:
        return w.apps.get(name=app_name).url or ""
    except Exception as e:
        logger.warning(f"Could not resolve URL for app {app_name}: {e}")
        return ""

def app_url(app_name, path="/"):
    base = get_app_url(app_name)
    return f"{base.rstrip('/')}{path}" if base else ""

@app.context_processor
def inject_workspace_links():
    return {"databricks_host": databricks_host}

def dashboard_url(dashboard_id):
    return f"{databricks_host}/dashboardsv3/{dashboard_id}/published" if dashboard_id else ""

def genie_url(space_id):
    return f"{databricks_host}/genie/rooms/{space_id}" if space_id else ""

def extract_email(email):
    """Extract and format email for display"""
    if not email:
        return "Unknown User"
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()} {last_name.capitalize()}"
    except Exception:
        return local_part

def extract_first_name(email):
    """Extract first name from email"""
    if not email:
        return "Unknown"
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()}"
    except Exception:
        return local_part

# Welcome messages for each business team
BUSINESS_TEAM_WELCOME_MESSAGES = {
    "Actuarial": "Welcome to the Actuarial team! As an actuarial professional, you'll have access to analytical dashboards and data pipelines that help assess risk, calculate cashflows, and support strategic asset allocation.",
    "Operations": "Welcome to the Operations / Valuation team! You now have access to operational dashboards and tools that help with daily break identification and resolution between the Investment Book of Record and the Accounting Book of Record.",
    "PortfolioManagement": "Welcome to the Portfolio Relationship / Management team! You'll have access to dashboards and applications that help you review portfolio change requests and translate to mandate changes for implementation.",
    "InvestmentOffice": "Welcome to the Investment Office / Finance team! You now have access to financial dashboards, reporting tools, and applications that support portfolio analysis and ledger reporting."
}

def get_databricks_assets(workspace_client, business_team):
    """Get dummy dashboards, apps, Genie spaces, Agent Endpoints, and Lakeflow Designer Pipelines available to the user based on business team"""
    assets = {
        "dashboards": [],
        "apps": [],
        "genie_spaces": [],
        "agent_endpoints": [],
        "lakeflow_designer_pipelines": []
    }
    
    # Dummy dashboards based on business team
    team_dashboards = {
        "Actuarial": [
            # {"name": "Risk Analysis Dashboard", "url": f"{databricks_host}/sql/dashboards/risk-analysis"},
            # {"name": "Premium Calculation Model", "url": f"{databricks_host}/sql/dashboards/premium-calc"},
            # {"name": "Actuarial Reports", "url": f"{databricks_host}/sql/dashboards/actuarial-reports"}
        ],
        "Operations": [
            {"name": "Middle Office Operations Dashboard", "url": dashboard_url(OPERATIONS_DASHBOARD_ID)},
            # {"name": "KPI Monitoring", "url": f"{databricks_host}/sql/dashboards/kpi-monitoring"},
            # {"name": "Process Analytics", "url": f"{databricks_host}/sql/dashboards/process-analytics"}
        ],
        "PortfolioManagement": [
            # {"name": "Portfolio Investment Mandate Overview", "url": dashboard_url("<dashboard-id>")},
            # {"name": "Service Metrics", "url": f"{databricks_host}/sql/dashboards/service-metrics"},
            # {"name": "Client Engagement Tracker", "url": f"{databricks_host}/sql/dashboards/engagement-tracker"}
        ],
        "InvestmentOffice": [
            {"name": "Investment Office Data Hub", "url": dashboard_url(INVESTMENT_OFFICE_DASHBOARD_ID)},
            # {"name": "Budget Analysis", "url": f"{databricks_host}/sql/dashboards/budget-analysis"},
            # {"name": "Revenue Analytics", "url": f"{databricks_host}/sql/dashboards/revenue-analytics"}
        ]
    }
    
    # Dummy apps based on business team
    team_apps = {
        # "Actuarial": [
        #     {"name": "Risk Assessment App", "url": f"{databricks_host}/sql/lakeview/risk-assessment"},
        #     {"name": "Model Calculator", "url": f"{databricks_host}/sql/lakeview/model-calculator"}
        # ],
        "Operations": [
            {"name": "Daily Reconciliation", "url": app_url(RECONCILIATION_APP_NAME, "/?mode=operations")},
            # {"name": "Workflow Optimizer", "url": f"{databricks_host}/sql/lakeview/workflow-optimizer"}
        ],
        "PortfolioManagement": [
            {"name": "Portfolio Requests Portal", "url": app_url(PORTFOLIO_REQUESTS_APP_NAME)},
            # {"name": "Service Request Tracker", "url": f"{databricks_host}/sql/lakeview/service-tracker"}
        ],
        "InvestmentOffice": [
            {"name": "Daily Reconciliation", "url": app_url(RECONCILIATION_APP_NAME, "/?mode=finance")},
            # {"name": "Budget Tracker", "url": f"{databricks_host}/sql/lakeview/budget-tracker"}
        ]
    }
    
    # Dummy Genie spaces
    team_genie_spaces = {
        "Actuarial": [
            {
                "name": "Liabilities Data Genie Space",
                # "description": "AI-powered risk modeling and predictive analytics workspace",
                "url": genie_url(LIABILITIES_GENIE_SPACE_ID)
            },            {
                "name": "Investment Data Genie Space",
                # "description": "AI-powered risk modeling and predictive analytics workspace",
                "url": genie_url(INVESTMENT_GENIE_SPACE_ID)
            }
        ],
        "Operations": [
            {
                "name": "Investment Data Genie Space",
                # "description": "AI-powered risk modeling and predictive analytics workspace",
                "url": genie_url(INVESTMENT_GENIE_SPACE_ID)
            }
        ],
        "PortfolioManagement": [
            {
                "name": "Investment Data Genie Space",
                # "description": "AI-powered risk modeling and predictive analytics workspace",
                "url": genie_url(INVESTMENT_GENIE_SPACE_ID)
            }
        ],
        "InvestmentOffice": [
            {
                "name": "Investment Data Genie Space",
                # "description": "AI-powered risk modeling and predictive analytics workspace",
                "url": genie_url(INVESTMENT_GENIE_SPACE_ID)
            }
        ]
    }
    
    # Dummy Agent Endpoints based on business team
    team_agent_endpoints = {
        "Actuarial": [
            {"name": "Asset Liabilities Management Q&A", "url": f"{databricks_host}/one/chat"},
            # {"name": "Premium Calculator Agent", "url": f"{databricks_host}/serving-endpoints/premium-calc-agent"}
        ],
        "Operations": [
            # {"name": "Operations Agent", "url": f"{databricks_host}/serving-endpoints/operations-agent"},
            # {"name": "KPI Monitor Agent", "url": f"{databricks_host}/serving-endpoints/kpi-monitor-agent"}
        ],
        "PortfolioManagement": [
            # {"name": "Client Service Agent", "url": f"{databricks_host}/serving-endpoints/client-service-agent"},
            # {"name": "Portfolio Advisor Agent", "url": f"{databricks_host}/serving-endpoints/portfolio-advisor-agent"}
        ],
        "InvestmentOffice": [
            # {"name": "Financial Analysis Agent", "url": f"{databricks_host}/serving-endpoints/financial-analysis-agent"},
            # {"name": "Budget Planner Agent", "url": f"{databricks_host}/serving-endpoints/budget-planner-agent"}
        ]
    }
    
    # Dummy Lakeflow Designer Pipelines based on business team
    team_lakeflow_designer_pipelines = {
        "Actuarial": [
            {"name": "Liability Data Aggregation Pipeline", "url": LIABILITY_PIPELINE_URL},
            # {"name": "Premium Calculation Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/premium-calc"}
        ],
        "Operations": [
            # {"name": "Operations Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/operations"},
            # {"name": "KPI Monitoring Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/kpi-monitoring"}
        ],
        "PortfolioManagement": [
            # {"name": "Client Service Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/client-service"},
            # {"name": "Portfolio Analysis Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/portfolio-analysis"}
        ],
        "InvestmentOffice": [
            # {"name": "Financial Reporting Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/financial-reporting"},
            # {"name": "Budget Analysis Pipeline", "url": f"{databricks_host}/lakeflow/pipelines/budget-analysis"}
        ]
    }
    
    # Assign assets based on business team, skipping any not configured for this deployment
    def configured(items):
        return [item for item in items if item.get("url")]

    assets["dashboards"] = configured(team_dashboards.get(business_team, []))
    assets["apps"] = configured(team_apps.get(business_team, []))
    assets["genie_spaces"] = configured(team_genie_spaces.get(business_team, []))
    assets["agent_endpoints"] = configured(team_agent_endpoints.get(business_team, []))
    assets["lakeflow_designer_pipelines"] = configured(team_lakeflow_designer_pipelines.get(business_team, []))
    
    return assets

def get_role_data_access(business_team):
    """Get data access information for a specific business team/role
    
    Returns a list of dictionaries, each containing:
    - 'table_name': str - The full table name (e.g., 'business_user_journey.investment_portfolios.positions_secure')
    - 'permissions': list[str] - List of permissions (e.g., ['READ'])
    - 'description': str (optional) - Optional description of the table
    
    Example:
        [
            {
                'table_name': 'business_user_journey.investment_portfolios.positions_secure',
                'permissions': ['READ'],
                'description': 'Secure positions data'
            },
            {
                'table_name': 'business_user_journey.investment_portfolios.portfolio_metadata',
                'permissions': ['READ']
            }
        ]
    """
    # Default empty data access - populate this with role-specific data tables and permissions
    data_access = {
        "Actuarial": [
            {
                'table_name': 'asset_holdings',
                'permissions': ['READ with no access to private holding details'],
                'description': 'Asset holdings details'
            },
            {
                'table_name': 'portfolios',
                'permissions': ['READ with access to insurance portfolio data only'],
                'description': 'Portfolio metadata and information'
            },
            {
                'table_name': 'positions',
                'permissions': ['READ'],
                'description': 'Current and historical portfolio positions'
            },
            {
                'table_name': 'liability',
                'permissions': ['READ', 'WRITE'],
                'description': 'Liability data for actuarial calculations'
            }
        ],
        "PortfolioManagement": [
            {
                'table_name': 'portfolios',
                'permissions': ['READ'],
                'description': 'Portfolio metadata and information'
            },
            {
                'table_name': 'positions',
                'permissions': ['READ'],
                'description': 'Current and historical portfolio positions'
            },
            {
                'table_name': 'asset_holdings',
                'permissions': ['READ'],
                'description': 'Asset holdings details'
            }
        ],
        "Operations": [
            {
                'table_name': 'positions',
                'permissions': ['READ'],
                'description': 'Current and historical portfolio positions'
            },
            {
                'table_name': 'transactions',
                'permissions': ['READ'],
                'description': 'Portfolio transaction history'
            },
            {
                'table_name': 'asset_holdings',
                'permissions': ['READ with no access to private holding details'],
                'description': 'Asset holdings details'
            }
        ],
        "InvestmentOffice": [
            {
                'table_name': 'asset_holdings',
                'permissions': ['READ with no access to private holding details'],
                'description': 'Asset holdings details'
            },
            {
                'table_name': 'portfolios',
                'permissions': ['READ'],
                'description': 'Portfolio metadata and information'
            },
            {
                'table_name': 'positions',
                'permissions': ['READ'],
                'description': 'Current and historical portfolio positions'
            },
            {
                'table_name': 'transactions',
                'permissions': ['READ'],
                'description': 'Portfolio transaction history'
            },
        ]
    }
    
    # Return data access for the specified team, or empty list if not found
    return data_access.get(business_team, [])

# Account-level group IDs differ per workspace/account, so they're injected by the Asset Bundle (resources/apps.yml).
# See MANUAL_DEPLOY.md for how to provision the groups.
BUSINESS_TEAM_GROUPS = {
    "Actuarial": {"name": "bu_demo_actuary", "id": optional_env("ACTUARY_GROUP_ID")},
    "Operations": {"name": "bu_demo_operations", "id": optional_env("OPERATIONS_GROUP_ID")},
    "PortfolioManagement": {"name": "bu_demo_client", "id": optional_env("CLIENT_GROUP_ID")},
    "InvestmentOffice": {"name": "bu_demo_finance", "id": optional_env("FINANCE_GROUP_ID")}
}

# Private asset access group
PRIVATE_GROUP = {"name": "bu_demo_private", "id": optional_env("PRIVATE_GROUP_ID")}

# Data and Business Ontology - default terms
DEFAULT_ONTOLOGY_TERMS = [
    {
        "term": "Exposure",
        "definition": "The total market of assets tied to a given classification (e.g., sector, issuer, geography). Used for risk measurement."
    },
    {
        "term": "Total gross return",
        "definition": "The portfolio’s gain or loss over a period including price change and income (dividends and coupons), gross of fees and expenses."
    },
    {
        "term": "Investment book of record",
        "definition": "A portfolio record view focused on supporting the investment lifecycle with timely position and cash information."
    },
    {
        "term": "Accounting book of record",
        "definition": "A portfolio record view focused on accounting treatment and financial reporting."
    },
    {
        "term": "Sector exposure",
        "definition": "The percentage of the portfolio’s total market value (in base currency) that is invested in holdings tagged to a given sector; calculate it by summing market value for holdings in that sector and dividing by total portfolio market value."
    },
    {
        "term": "Duration",
        "definition": "A portfolio-level interest-rate sensitivity measure computed by taking each holding’s share of portfolio market value and weighting its duration contribution."
    }
        
]

# In-memory storage for ontology terms (in production, this would be a database)
ontology_terms = DEFAULT_ONTOLOGY_TERMS.copy()

# All groups that need to be managed (for removal)
ALL_GROUPS = [
    {"name": "bu_demo_actuary", "id": BUSINESS_TEAM_GROUPS["Actuarial"]["id"]},
    {"name": "bu_demo_operations", "id": BUSINESS_TEAM_GROUPS["Operations"]["id"]},
    {"name": "bu_demo_client", "id": BUSINESS_TEAM_GROUPS["PortfolioManagement"]["id"]},
    {"name": "bu_demo_finance", "id": BUSINESS_TEAM_GROUPS["InvestmentOffice"]["id"]},
    {"name": "bu_demo_private", "id": PRIVATE_GROUP["id"]}
]

# Removed get_user_id_from_email and find_group_id - using forwarded_user and hardcoded group IDs directly

def get_user_id_from_email(workspace_client, user_email):
    """Get user ID from email using Databricks SDK"""
    try:
        users = workspace_client.users.list(filter=f'userName eq "{user_email}"')
        logger.info(f"Searching for user ID for email: {user_email}")
        for user in users:
            # Check user_name (this is typically the email in Databricks)
            if hasattr(user, 'user_name') and user.user_name == user_email:
                logger.info(f"Found user ID: {user.id} for email: {user_email}")
                return user.id
            # Check emails list
            if hasattr(user, 'emails') and user.emails:
                for email in user.emails:
                    if email == user_email:
                        logger.info(f"Found user ID: {user.id} for email: {user_email}")
                        return user.id
            # Check display_name (sometimes email is stored here)
            if hasattr(user, 'display_name') and user.display_name == user_email:
                logger.info(f"Found user ID: {user.id} for email: {user_email}")
                return user.id
        logger.warning(f"User {user_email} not found in workspace")
        return None
    except Exception as e:
        logger.error(f"Error getting user ID: {e}", exc_info=True)
        return None

def get_member_email(workspace_client, member_id):
    """Get member email from member ID"""
    try:
        users = workspace_client.users.list()
        for user in users:
            if str(user.id) == str(member_id):
                # Try to get email from user_name or emails list
                if hasattr(user, 'user_name'):
                    return user.user_name
                if hasattr(user, 'emails') and user.emails:
                    return user.emails[0]
                if hasattr(user, 'display_name'):
                    return user.display_name
        return None
    except Exception as e:
        logger.warning(f"Could not get email for member ID {member_id}: {e}")
        return None

def remove_user_from_group(workspace_client, group_name, user_id, group_id=None):
    """Remove a user from a Databricks group using account-level SCIM API"""
    try:
        logger.info(f"Removing user from group: {group_name}")
        
        if not group_id:
            logger.warning(f"Group ID not provided for {group_name}, skipping removal")
            return True  # Return True since we can't remove without group ID
        
        if not user_id:
            logger.warning(f"User ID not provided, skipping removal from {group_name}")
            return True
        
        logger.info(f"Using group {group_name} with ID: {group_id}")
        
        # Get access token from workspace client
        headers = workspace_client.config.authenticate()
        
        # Use account-level SCIM API to remove user from group
        url = f"{databricks_host}/api/2.0/account/scim/v2/Groups/{group_id}"
        
        # SCIM Patch request body
        payload = {
            "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
            "Operations": [
                {
                    "op": "remove",
                    "path": f"members[value eq \"{user_id}\"]",
                }
            ]
        }
        
        logger.info(f"Attempting to remove user ID {user_id} from group {group_name} (group_id: {group_id})")
        logger.info(f"PATCH {url}")
        
        try:
            response = requests.patch(url, headers=headers, json=payload)
            
            if response.status_code == 200 or response.status_code == 204:
                logger.info(f"Successfully removed user ID {user_id} from group {group_name}")
                return True
            else:
                logger.error(f"Failed to remove user: Status {response.status_code}, Response: {response.text}")
                return False
                
        except requests.exceptions.RequestException as req_error:
            logger.error(f"Request failed: {req_error}")
            return False
            
    except Exception as e:
        logger.error(f"Error removing user from group {group_name}: {type(e).__name__}: {e}", exc_info=True)
        return False

def add_user_to_group(workspace_client, group_name, user_id, group_id=None):
    """Add a user to a Databricks group using account-level SCIM API"""
    try:
        logger.info(f"Adding user to group: {group_name}")
        
        if not group_id:
            logger.error(f"Group ID not provided for {group_name}, cannot add user")
            return False
        
        if not user_id:
            logger.error(f"User ID not provided, cannot add user to {group_name}")
            return False
        
        logger.info(f"Using group {group_name} with ID: {group_id}")
        
        # Get authentication headers from workspace client
        headers = workspace_client.config.authenticate()
        
        # Use account-level SCIM API to add user to group
        url = f"{databricks_host}/api/2.0/account/scim/v2/Groups/{group_id}"
        
        # SCIM Patch request body
        payload = {
            "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
            "Operations": [
                {
                    "op": "add",
                    "path": "members",
                    "value": [{
                        "value": user_id}]                }
            ]
        }
        
        logger.info(f"Attempting to add user ID {user_id} to group {group_name} (group_id: {group_id})")
        logger.info(f"PATCH {url}")
        
        try:
            response = requests.patch(url, headers=headers, json=payload)
            
            if response.status_code == 200 or response.status_code == 204:
                logger.info(f"Successfully added user ID {user_id} to group {group_name}")
                return True
            else:
                logger.error(f"Failed to add user: Status {response.status_code}, Response: {response.text}")
                error_text = response.text.lower()
                # Check if user is already in the group
                if any(phrase in error_text for phrase in ["already a member", "already exists", "duplicate", "already in"]):
                    logger.info(f"User ID {user_id} is already a member of {group_name}")
                    return True
                return False
                
        except requests.exceptions.RequestException as req_error:
            logger.error(f"Request failed: {req_error}")
            return False
            
    except Exception as e:
        logger.error(f"Error adding user to group {group_name}: {type(e).__name__}: {e}", exc_info=True)
        return False

@app.route('/', methods=['GET', 'POST'])
@app.route('/role-assignment', methods=['GET', 'POST'])
def role_assignment():
    """Role assignment page"""
    # X-Forwarded-Preferred-Username can be the display name, which doesn't match userName in the SCIM lookup
    forwarded_user = request.headers.get('X-Forwarded-Email') or request.headers.get('X-Forwarded-Preferred-Username')
    user_email = forwarded_user if forwarded_user else None
    
    # Check if we should preserve assignment success state (from query parameter)
    preserve_success = request.args.get('success') == 'true'
    
    # Initialize data structure
    data = {
        "user_email": user_email,
        "business_team": "",
        "private_asset_access": False,
        "assignment_success": False,
        "assignment_message": "",
        "assigned_groups": [],
        "assets": {"dashboards": [], "apps": [], "genie_spaces": [], "agent_endpoints": [], "lakeflow_designer_pipelines": []},
        "welcome_message": "",
        "data_access": []
    }
    
    # If preserving success state, restore from session
    if preserve_success and 'assignment_success' in session and session.get('assignment_success'):
        data["assignment_success"] = True
        data["business_team"] = session.get('business_team', '')
        data["private_asset_access"] = session.get('private_asset_access', False)
        data["assigned_groups"] = session.get('assigned_groups', [])
        data["assets"] = session.get('assets', {"dashboards": [], "apps": [], "genie_spaces": [], "agent_endpoints": [], "lakeflow_designer_pipelines": []})
        data["welcome_message"] = session.get('welcome_message', '')
        data["data_access"] = session.get('data_access', [])
        data["data_access"] = session.get('data_access', [])
    
    if request.method == 'POST':
        business_team = request.form.get("business_team", "")
        # For PortfolioManagement, use the form value; for other teams, default to "yes"
        if business_team == "PortfolioManagement":
            private_asset_access = request.form.get("private_asset_access") == "yes"
        else:
            # For other teams, assume private access is needed (default to "yes")
            private_asset_access = True
        
        if not user_email:
            flash("Error: User identity not found. Please ensure you are authenticated.", "error")
            data["assignment_message"] = "Error: User identity not found."
        elif not business_team:
            flash("Please select a business team.", "error")
            data["assignment_message"] = "Please select a business team."
        else:
            try:
                # Use forwarded user directly (no lookup needed)
                user_identifier = user_email
                logger.info(f"Using user identifier directly: {user_identifier}")
                
                # Get user ID once at the beginning
                user_id = get_user_id_from_email(w, user_identifier)
                logger.info(f"Retrieved user ID for {user_identifier}: {user_id}")
                
                if not user_id:
                    flash(f"Error: User {user_identifier} not found in Databricks workspace.", "error")
                    data["assignment_message"] = f"Error: User {user_identifier} not found."
                else:
                    # First, remove user from all groups to ensure clean state
                    logger.info(f"Removing user {user_identifier} (ID: {user_id}) from all groups before assignment")
                    removal_failures = []
                    
                    for group_info in ALL_GROUPS:
                        group_name = group_info["name"]
                        group_id = group_info["id"]
                        if not group_id:
                            logger.warning(f"Group ID not configured for {group_name}, skipping removal")
                            continue
                        logger.info(f"Processing removal for: {group_name} (ID: {group_id})")
                        if not remove_user_from_group(w, group_name, user_id, group_id):
                            removal_failures.append(group_name)
                            logger.warning(f"Failed to remove user from {group_name}, but continuing...")
                    
                    if removal_failures:
                        logger.warning(f"Some removals failed: {removal_failures}, but continuing with assignment")
                    
                    assigned_groups = []
                    failed_groups = []
                    
                    # Add to business team group
                    if business_team in BUSINESS_TEAM_GROUPS:
                        group_info = BUSINESS_TEAM_GROUPS[business_team]
                        group_name = group_info["name"]
                        group_id = group_info["id"]
                        if not group_id:
                            logger.error(f"Group ID not configured for {group_name}")
                            failed_groups.append(group_name)
                        else:
                            logger.info(f"Adding user {user_identifier} (ID: {user_id}) to business team group: {group_name} (ID: {group_id})")
                            if add_user_to_group(w, group_name, user_id, group_id):
                                assigned_groups.append(group_name)
                                logger.info(f"Successfully added to {group_name}")
                            else:
                                failed_groups.append(group_name)
                                logger.error(f"Failed to add to {group_name}")
                    
                    # Add to private asset access group
                    # Only PortfolioManagement users who explicitly selected "yes"; every other team
                    # has no access to private holding details
                    should_add_private = False
                    if business_team == "PortfolioManagement":
                        # Only add if user explicitly selected "yes"
                        should_add_private = private_asset_access
                    elif business_team == "Actuarial":
                        should_add_private = False
                        logger.info(f"User selected {business_team} team - not adding to private asset group")
                    if should_add_private:
                        group_name = PRIVATE_GROUP["name"]
                        group_id = PRIVATE_GROUP["id"]
                        if not group_id:
                            logger.error(f"Group ID not configured for {group_name}")
                            failed_groups.append(group_name)
                        else:
                            logger.info(f"Adding user {user_identifier} (ID: {user_id}) to private asset group: {group_name} (ID: {group_id})")
                            if add_user_to_group(w, group_name, user_id, group_id):
                                assigned_groups.append(group_name)
                                logger.info(f"Successfully added to {group_name}")
                            else:
                                failed_groups.append(group_name)
                                logger.error(f"Failed to add to {group_name}")
                
                    # Determine success status
                    if assigned_groups and not failed_groups:
                        # All groups assigned successfully
                        flash(f"Successfully assigned to groups: {', '.join(assigned_groups)}", "success")
                        data["assignment_success"] = True
                        data["assignment_message"] = f"Successfully assigned to groups: {', '.join(assigned_groups)}"
                        data["assigned_groups"] = assigned_groups
                        
                        # Fetch Databricks assets for the assigned business team
                        try:
                            assets = get_databricks_assets(w, business_team)
                            data["assets"] = assets
                            data["welcome_message"] = BUSINESS_TEAM_WELCOME_MESSAGES.get(business_team, f"Welcome to the {business_team} team!")
                            # Get role-based data access
                            data["data_access"] = get_role_data_access(business_team)
                        except Exception as e:
                            logger.error(f"Error fetching assets: {e}")
                            data["assets"] = {"dashboards": [], "apps": [], "genie_spaces": [], "agent_endpoints": []}
                            data["welcome_message"] = BUSINESS_TEAM_WELCOME_MESSAGES.get(business_team, f"Welcome to the {business_team} team!")
                            data["data_access"] = get_role_data_access(business_team)
                    elif assigned_groups and failed_groups:
                        # Partial success
                        flash(f"Partially successful. Assigned to: {', '.join(assigned_groups)}. Failed: {', '.join(failed_groups)}", "warning")
                        data["assignment_success"] = False
                        data["assignment_message"] = f"Partially successful. Assigned to: {', '.join(assigned_groups)}. Failed: {', '.join(failed_groups)}"
                        data["assigned_groups"] = assigned_groups
                    elif not assigned_groups:
                        # All failed
                        flash(f"Failed to assign to groups: {', '.join(failed_groups)}. Please check the logs for details.", "error")
                        data["assignment_success"] = False
                        data["assignment_message"] = f"Failed to assign to groups: {', '.join(failed_groups)}. Please check the logs for details."
                    else:
                        # Should not happen, but handle it
                        flash("Unexpected error during assignment.", "error")
                        data["assignment_message"] = "Unexpected error during assignment."
                
                data["business_team"] = business_team
                data["private_asset_access"] = private_asset_access
                
                # Store assignment success state in session
                if data["assignment_success"]:
                    session['assignment_success'] = True
                    session['business_team'] = business_team
                    session['private_asset_access'] = private_asset_access
                    session['assigned_groups'] = data.get("assigned_groups", [])
                    session['assets'] = data.get("assets", {"dashboards": [], "apps": [], "genie_spaces": [], "agent_endpoints": [], "lakeflow_designer_pipelines": []})
                    session['welcome_message'] = data.get("welcome_message", '')
                    session['data_access'] = data.get("data_access", [])
                    
            except Exception as e:
                logger.error(f"Error during role assignment: {e}")
                flash(f"Error during role assignment: {str(e)}", "error")
                data["assignment_message"] = f"Error: {str(e)}"
    
    # Display name mapping for dropdown
    BUSINESS_TEAM_DISPLAY_NAMES = {
        "Actuarial": "Actuarial",
        "Operations": "Operations / Valuation",
        "PortfolioManagement": "Portfolio Relationship / Management",
        "InvestmentOffice": "Investment Office / Finance"
    }
    
    # Order teams: Actuarial, PortfolioManagement, Operations, InvestmentOffice
    business_teams_ordered = ["Actuarial", "PortfolioManagement", "Operations",  "InvestmentOffice"]
    
    # Get data access for current business team if assigned
    current_business_team = data.get("business_team", "")
    if current_business_team and not data.get("data_access"):
        data["data_access"] = get_role_data_access(current_business_team)
    
    return render_template('role_assignment.html',
                         data=data,
                         user=extract_email(forwarded_user),
                         first_name=extract_first_name(forwarded_user),
                         business_teams=business_teams_ordered,
                         business_team_display_names=BUSINESS_TEAM_DISPLAY_NAMES,
                         business_team=data.get("business_team", ""),
                         ontology_terms=ontology_terms)

@app.route('/add_ontology_term', methods=['POST'])
def add_ontology_term():
    """Add a new term to the Data and Business Ontology"""
    global ontology_terms
    try:
        term = request.form.get('term', '').strip()
        definition = request.form.get('definition', '').strip()
        
        if not term or not definition:
            flash("Both term and definition are required.", "error")
            return redirect('/role-assignment?success=true')
        
        # Add new term to the list
        ontology_terms.append({
            "term": term,
            "definition": definition
        })
        
        flash(f"Successfully added term '{term}' to Data and Business Ontology.", "success")
    except Exception as e:
        logger.error(f"Error adding ontology term: {e}")
        flash(f"Error adding term: {str(e)}", "error")
    
    # Preserve assignment success state
    return redirect('/role-assignment?success=true')

@app.route('/update_ontology_term', methods=['POST'])
def update_ontology_term():
    """Update an existing term in the Data and Business Ontology"""
    global ontology_terms
    try:
        term_index = request.form.get('term_index', '')
        term = request.form.get('term', '').strip()
        definition = request.form.get('definition', '').strip()
        
        if not term_index or term_index == '':
            flash("Term index is required for update.", "error")
            return redirect('/role-assignment?success=true')
        
        term_index = int(term_index)
        
        if term_index < 0 or term_index >= len(ontology_terms):
            flash("Invalid term index.", "error")
            return redirect('/role-assignment?success=true')
        
        if not term or not definition:
            flash("Both term and definition are required.", "error")
            return redirect('/role-assignment?success=true')
        
        # Update the term
        old_term = ontology_terms[term_index]["term"]
        ontology_terms[term_index] = {
            "term": term,
            "definition": definition
        }
        
        flash(f"Successfully updated term '{old_term}' to '{term}' in Data and Business Ontology.", "success")
    except ValueError:
        flash("Invalid term index format.", "error")
    except Exception as e:
        logger.error(f"Error updating ontology term: {e}")
        flash(f"Error updating term: {str(e)}", "error")
    
    # Preserve assignment success state
    return redirect('/role-assignment?success=true')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

