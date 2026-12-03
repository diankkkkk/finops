from flask import Flask, render_template, request, jsonify, request
from genie_embedding import new_genie_conversation, get_genie_space_id, get_databricks_oauth_token, continue_genie_conversation
from dashboard_embedding import get_dashboard_embedding_oauth_token
from url_helpers import build_dashboard_embed_url, normalize_base_url
from dotenv import load_dotenv
import os
import logging
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState, ResultData
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
from datetime import datetime
import copy
from config.queries import QueryConfig
from dbdemos_tracker import Tracker

# Initialize Flask app
app = Flask(__name__)

# Initialize tracker for usage analytics
_tracker = None
_tracker_initialized = False

def _get_tracker():
    """Get or create the tracker instance."""
    global _tracker, _tracker_initialized
    if not _tracker_initialized:
        try:
            workspace_client = WorkspaceClient()
            org_id = workspace_client.get_workspace_id()
            _tracker = Tracker(org_id=org_id, demo_name="ins-distribution-demo", demo_catalog_id="118")
            _tracker_initialized = True
        except Exception as e:
            logging.warning(f"Failed to initialize tracker: {e}")
            _tracker_initialized = True  # Don't retry on failure
    return _tracker

# File extensions to ignore when tracking (static resources)
STATIC_EXTENSIONS = {'.js', '.css', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.woff', '.woff2', '.ttf', '.eot', '.map'}

def _is_static_resource(path: str) -> bool:
    """Check if path is a static resource that should not be tracked."""
    dot_pos = path.rfind('.')
    if dot_pos != -1:
        ext = path[dot_pos:].lower()
        return ext in STATIC_EXTENSIONS
    return False

@app.before_request
def track_request():
    """Track each request for usage analytics."""
    path = request.path
    if not _is_static_resource(path):
        tracker = _get_tracker()
        if tracker:
            try:
                user_email = request.headers.get('X-Forwarded-Email')
                tracker.track_app_view(user_email=user_email, app_path=path)
            except Exception as e:
                logging.debug(f"Tracking error: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)

# Initialize Query Configuration
query_config = QueryConfig()

# Pull Environment Variables
load_dotenv()
databricks_host = normalize_base_url(os.environ.get('WORKSPACE_URL') or os.environ.get('DATABRICKS_HOST', ''))

w = WorkspaceClient()
_workspace_id = None

def get_workspace_id():
    """Workspace ID for dashboard embed URLs (env override, else looked up once from the workspace)."""
    global _workspace_id
    if _workspace_id is None:
        _workspace_id = os.environ.get('DATABRICKS_WORKSPACE_ID') or str(w.get_workspace_id())
    return _workspace_id

@app.route('/genie')
def home():
    forwarded_email = request.headers.get('X-Forwarded-Email')
    name = extract_email(forwarded_email)
    first_name = extract_first_name(forwarded_email)
    app = request.args.get('app', 'va')
    title_name = 'Insurance Distribution Optimization'
    return render_template('genie.html', user=name, first_name=first_name, app=app, title_name=title_name)

@app.route('/analytics')
@app.route('/')
def analytics():
    """
    Render the Analytics page with an embedded Databricks dashboard.
    """
    # Pass the dashboard URL to the template for embedding
    app = request.args.get('app', 'va')  # Get app from query params, default to 'va'
    if app == 'cap':
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_CAP')
    elif app == 'ncap':
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_NCAP')
    else:
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_AGENT')
    dashboard_name = 'Distribution Optimization'
    
    # Get the access token using dashboard embedding OAuth
    try:
        # Extract user info for the OAuth token
        forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
        user_email = extract_email(forwarded_user) if forwarded_user else "default_user"
        
        # Get OAuth token for dashboard embedding
        access_token = get_dashboard_embedding_oauth_token(
            external_data="insurance",  # You can customize this
            external_viewer_id=user_email,
            dashboard_name=app
        )
        
        # Get workspace ID from environment variables
        workspace_id = get_workspace_id()

        # Include only the workspace ID in the dashboard URL (o= parameter)
        dashboard_url = build_dashboard_embed_url(databricks_host, dashboard_id, workspace_id)

        logging.info(f"Analytics route: Dashboard URL created with workspace ID for app {app}")
    except Exception as e:
        # Fallback to URL without workspace ID if OAuth fails
        dashboard_url = build_dashboard_embed_url(databricks_host, dashboard_id)
        logging.error(f"Analytics route: Failed to get OAuth token for app {app}: {e}")
        logging.warning(f"Analytics route: Dashboard will require manual authentication")
    
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    return render_template('analytics.html', 
                           dashboard_url=dashboard_url, 
                           user=extract_email(forwarded_user), 
                           first_name=extract_first_name(forwarded_user),
                           dashboard_name = dashboard_name,
                           app = app)

@app.route('/nps')
def nps():
    """
    Render the NPS page with an embedded Databricks dashboard.
    """
    dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_NPS')
    dashboard_name = 'Net Promoter Score Dashboard'
    
    # Get the access token using dashboard embedding OAuth
    try:
        # Extract user info for the OAuth token
        forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
        user_email = extract_email(forwarded_user) if forwarded_user else "default_user"
        
        # Get OAuth token for dashboard embedding
        access_token = get_dashboard_embedding_oauth_token(
            external_data="insurance",  # You can customize this
            external_viewer_id=user_email,
            dashboard_name="nps"
        )
        
        # Get workspace ID from environment variables
        workspace_id = get_workspace_id()

        # Include only the workspace ID in the dashboard URL (o= parameter)
        dashboard_url = build_dashboard_embed_url(databricks_host, dashboard_id, workspace_id)

        logging.info(f"NPS route: Dashboard URL created with workspace ID")
    except Exception as e:
        # Fallback to URL without workspace ID if OAuth fails
        dashboard_url = build_dashboard_embed_url(databricks_host, dashboard_id)
        logging.error(f"NPS route: Failed to get OAuth token: {e}")
        logging.warning(f"NPS route: Dashboard will require manual authentication")
    
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    return render_template('analytics.html', 
                           dashboard_url=dashboard_url, 
                           user=extract_email(forwarded_user), 
                           first_name=extract_first_name(forwarded_user),
                           dashboard_name=dashboard_name,
                           app='nps')

@app.route('/debug/headers')
def debug_headers():
    """
    Debug endpoint to inspect available headers for authentication.
    """
    headers = dict(request.headers)
    return jsonify({
        "message": "Available headers for debugging",
        "headers": headers,
        "x_forwarded_access_token": request.headers.get('X-Forwarded-Access-Token'),
        "x_forwarded_preferred_username": request.headers.get('X-Forwarded-Preferred-Username'),
        "x_forwarded_email": request.headers.get('X-Forwarded-Email'),
        "authorization": request.headers.get('Authorization'),
        "cookie": request.headers.get('Cookie')
    })

@app.route('/api/openai/chat', methods=['POST'])
def openai_chat():
    """
    Handle chat requests using OpenAI's Chat Completion API.
    """
    data = request.json  # Get JSON payload from frontend
    user_message = data.get('question', '')  # User's input message

    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    try:
        ai_message = run_chain(user_message)
        return jsonify({"content": ai_message})  # Send AI response back to frontend
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/genie/start_conversation', methods=['POST'])
def genie_start_conversation():
    """
    Start a new conversation with Genie.
    """
    data = request.json  # Get JSON payload from the frontend

    question = data.get('question', '')
    app = data.get('app', '')

    if not question:
        return jsonify({"error": "No question provided"}), 400

    try:
        # Log the incoming request
        logging.info(f"Received question: {question}")

        # Get Databricks OAuth token
        token = get_databricks_oauth_token()
        logging.info("Obtained Databricks OAuth token")

        # Get Genie Space ID for the user's company
        space_id = get_genie_space_id(app)
        logging.info(f"Using app: {app}")
        logging.info(f"Using Genie Space ID: {space_id}")

        # Start a new conversation with Genie
        first_response = new_genie_conversation(
            space_id=space_id,
            content=question,
            token=token,
            databricks_host=databricks_host
        )

        # Log the response from Genie
        logging.info(f"Genie response: {first_response}")
        
        # Handle both text and query responses
        if 'query_result' in first_response:
            answer = first_response['query_result']
            return jsonify({
                "content": answer,
                "conversation_id": first_response.get('conversation_id'),
                "message_id": first_response.get('message_id')
            })
        elif 'content' in first_response:
            answer = first_response['content']
            return jsonify({
                "content": answer,
                "conversation_id": first_response.get('conversation_id'),
                "message_id": first_response.get('message_id')
            })
        else:
            answer = str(first_response)
            return jsonify({
                "content": answer,
                "conversation_id": first_response.get('conversation_id'),
                "message_id": first_response.get('message_id')
            })

    except Exception as e:
        logging.error(f"Error starting conversation with Genie: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/genie/continue_conversation', methods=['POST'])
def genie_continue_conversation():
    data = request.get_json()
    followup_message = data.get('question', '')
    app = data.get('app', '')
    conversation_id = data.get('conversation_id', '')

    if not followup_message or not conversation_id:
        return jsonify({"error": "Missing required parameters"}), 400

    try:
        # Get Genie Space ID for the user's company
        databricks_genie_space_id = get_genie_space_id(app)
        logging.info(f"Using Genie Space ID: {databricks_genie_space_id}")

        # Get Databricks OAuth token
        token = get_databricks_oauth_token()
        logging.info("Obtained Databricks OAuth token")

        # Continue the conversation with Genie
        response = continue_genie_conversation(
            space_id=databricks_genie_space_id,
            content=followup_message,
            conversation_id=conversation_id,
            token=token,
            databricks_host=databricks_host
        )
        # Log the response from Genie
        logging.info(f"Genie response: {response}")
        
        # Return response with conversation state
        if 'query_result' in response:
            return jsonify({
                "content": response['query_result'],
                "conversation_id": response.get('conversation_id'),
                "message_id": response.get('message_id')
            })
        elif 'content' in response:
            return jsonify({
                "content": response['content'],
                "conversation_id": response.get('conversation_id'),
                "message_id": response.get('message_id')
            })
        else:
            return jsonify({
                "content": str(response),
                "conversation_id": response.get('conversation_id'),
                "message_id": response.get('message_id')
            })
    except Exception as e:
        logging.error(f"Error continuing conversation with Genie: {e}")
        return jsonify({"error": str(e)}), 500

model_payoff = [
    {"productType": "DBIB", "Payoffs": "{:,}".format(19794000000)},
    {"productType": "DBRP", "Payoffs": "{:,}".format(3435000000)},
    {"productType": "DBRU", "Payoffs": "{:,}".format(-4000000)},
    {"productType": "DBWB", "Payoffs": "{:,}".format(3191000000)},
    {"productType": "IBRP", "Payoffs": "{:,}".format(10000000)},
    {"productType": "IBSU", "Payoffs": "{:,}".format(95000000)},
    {"productType": "MBRP", "Payoffs": "{:,}".format(8000000)},
    {"productType": "WBRP", "Payoffs": "{:,}".format(17000000)},
    {"productType": "WBRU", "Payoffs": "{:,}".format(9000000)},
    {"productType": "WBSU", "Payoffs": "{:,}".format(28000000)}
]

review_log = []

@app.route('/broker-agent')
def broker_agent():
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    full_name = extract_email(forwarded_user)
    # Create a simple copy without deepcopy since we're just modifying a simple field
    final_data = [item.copy() for item in model_payoff]
    for item in final_data:
        item['Payoffs'] = ""
    return render_template('broker-agent.html', data=model_payoff, final_data=final_data, review_log=review_log, user=full_name, user_name=full_name)


@app.route('/approval')
def approval():
    forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
    full_name = extract_email(forwarded_user)
    
    return render_template('approval.html', 
                         review_log=review_log, 
                         user=full_name, 
                         user_name=full_name)

@app.route('/api/approve_assignment', methods=['POST'])
def approve_assignment():
    """
    Handle agent assignment approval and log the activity.
    """
    try:
        data = request.json
        forwarded_user = request.headers.get('X-Forwarded-Preferred-Username')
        full_name = extract_email(forwarded_user)
        
        # Extract data from the request
        customer = data.get('Customer', 'N/A')
        request_date = data.get('Request', 'N/A')
        location = data.get('Location', 'N/A')
        product = data.get('Product', 'N/A')
        amount = data.get('Amount', 'N/A')
        original_agent = data.get('Agent', 'N/A')
        assignment_date = data.get('Assignment', 'N/A')
        score = data.get('Score', 'N/A')
        assigned_agent = data.get('Assigned Agent', 'N/A')
        
        # Create a descriptive action message
        action_message = f"Approved assignment: {customer} ({product}) - {original_agent} → {assigned_agent}"
        
        # Add to review log
        new_log_entry = {
            'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'user_name': full_name,
            'action': action_message,
            'details': {
                'customer': customer,
                'product': product,
                'amount': amount,
                'original_agent': original_agent,
                'assigned_agent': assigned_agent,
                'score': score,
                'location': location
            }
        }
        review_log.append(new_log_entry)
        
        logging.info(f"Assignment approved by {full_name}: {action_message}")
        
        return jsonify({
            "status": "success",
            "message": f"Assignment approved successfully. {customer} assigned to {assigned_agent}.",
            "review_log": review_log
        })
        
    except Exception as e:
        logging.error(f"Error approving assignment: {e}")
        return jsonify({
            "status": "error",
            "message": f"Failed to approve assignment: {str(e)}"
        }), 500

@app.route('/api/agent_data', methods=['GET'])
def get_agent_data():
    """
    API endpoint to get agent data asynchronously.
    """
    logging.info("API endpoint /api/agent_data called")
    try:
        agent_sql = query_config.get_agent_data_sql()
        logging.info(f"Executing SQL query: {agent_sql}")
        sql_result = execute_sql_query(agent_sql, query_config.get_warehouse_id())
        logging.info(f"SQL result status: {sql_result.get('status', 'unknown')}")
        
        if sql_result["status"] == "success":
            # Convert raw data array to list of dictionaries for template
            raw_data = sql_result["data"]
            if raw_data and len(raw_data) > 0:
                # Get column names from the columns parameter
                columns = []
                if "columns" in sql_result and sql_result["columns"]:
                    columns = [col.name for col in sql_result["columns"]]
                else:
                    # Fallback to generic column names if columns not available
                    columns = [f"column_{i}" for i in range(len(raw_data[0]))]
                
                # Convert to list of dictionaries
                agent_data = []
                for row in raw_data:
                    row_dict = {}
                    for i, value in enumerate(row):
                        if i < len(columns):
                            row_dict[columns[i]] = value
                    agent_data.append(row_dict)
                
                # Extract unique agent names for the filter
                agent_names = []
                expertise_list = []
                location_list = []
                if agent_data:
                    agent_names = list(set([agent.get('agent_name', '') for agent in agent_data if agent.get('agent_name')]))
                    agent_names.sort()  # Sort alphabetically
                    
                    # Extract unique expertise values from the data
                    expertise_set = set()
                    for agent in agent_data:
                        expertise = agent.get('expertise', '')
                        if expertise:
                            # Split by comma and clean up each expertise
                            expertise_items = [item.strip() for item in expertise.split(',')]
                            expertise_set.update(expertise_items)
                    expertise_list = sorted(list(expertise_set))  # Sort alphabetically
                    
                    # Extract unique location values from the data
                    location_set = set()
                    for agent in agent_data:
                        location = agent.get('location', '')
                        if location:
                            location_set.add(location)
                    location_list = sorted(list(location_set))  # Sort alphabetically
                
                return jsonify({
                    "status": "success",
                    "data": agent_data,
                    "agent_names": agent_names,
                    "expertise_list": expertise_list,
                    "location_list": location_list
                })
            else:
                return jsonify({
                    "status": "success",
                    "data": [],
                    "agent_names": [],
                    "expertise_list": [],
                    "location_list": []
                })
        else:
            return jsonify({
                "status": "error",
                "message": f"Failed to fetch agent data: {sql_result}"
            }), 500
            
    except Exception as e:
        logging.error(f"Error fetching agent data: {e}")
        return jsonify({
            "status": "error",
            "message": f"Error fetching agent data: {str(e)}"
        }), 500

@app.route('/api/matching_data', methods=['GET'])
def get_matching_data():
    """
    API endpoint to get matching data asynchronously.
    """
    logging.info("API endpoint /api/matching_data called")
    try:
        matching_sql = query_config.get_matching_data_sql()
        
        logging.info(f"Executing SQL query: {matching_sql}")
        matching_result = execute_sql_query(matching_sql, query_config.get_warehouse_id())
        logging.info(f"SQL result status: {matching_result.get('status', 'unknown')}")
        if matching_result["status"] == "success":
            # Convert raw data array to list of dictionaries for template
            raw_matching_data = matching_result["data"]
            if raw_matching_data and len(raw_matching_data) > 0:
                # Get column names from the columns parameter
                matching_columns = []
                if "columns" in matching_result and matching_result["columns"]:
                    matching_columns = [col.name for col in matching_result["columns"]]
                else:
                    # Fallback to generic column names if columns not available
                    matching_columns = [f"column_{i}" for i in range(len(raw_matching_data[0]))]
                
                # Convert to list of dictionaries
                matching_data = []
                for row in raw_matching_data:
                    row_dict = {}
                    for i, value in enumerate(row):
                        if i < len(matching_columns):
                            row_dict[matching_columns[i]] = value
                    matching_data.append(row_dict)
                
                return jsonify({
                    "status": "success",
                    "data": matching_data
                })
            else:
                return jsonify({
                    "status": "success",
                    "data": []
                })
        else:
            return jsonify({
                "status": "error",
                "message": f"Failed to fetch matching data: {matching_result}"
            }), 500
            
    except Exception as e:
        logging.error(f"Error fetching matching data: {e}")
        return jsonify({
            "status": "error",
            "message": f"Error fetching matching data: {str(e)}"
        }), 500

@app.route('/api/request_queue_data', methods=['GET'])
def get_request_queue_data():
    """
    API endpoint to get request queue data asynchronously.
    """
    logging.info("API endpoint /api/request_queue_data called")
    try:
        request_queue_sql = query_config.get_request_queue_sql()
        
        logging.info(f"Executing SQL query: {request_queue_sql}")
        sql_result = execute_sql_query(request_queue_sql, query_config.get_warehouse_id())
        logging.info(f"SQL result status: {sql_result.get('status', 'unknown')}")
        
        if sql_result["status"] == "success":
            # Convert raw data array to list of dictionaries for template
            raw_data = sql_result["data"]
            if raw_data and len(raw_data) > 0:
                # Get column names from the columns parameter
                columns = []
                if "columns" in sql_result and sql_result["columns"]:
                    columns = [col.name for col in sql_result["columns"]]
                else:
                    # Fallback to generic column names if columns not available
                    columns = [f"column_{i}" for i in range(len(raw_data[0]))]
                
                # Convert to list of dictionaries
                request_queue_data = []
                for row in raw_data:
                    row_dict = {}
                    for i, value in enumerate(row):
                        if i < len(columns):
                            row_dict[columns[i]] = value
                    request_queue_data.append(row_dict)
                
                # Extract unique agent names for the filter
                agent_names = []
                if request_queue_data:
                    agent_names = list(set([request.get('agent_name', '') for request in request_queue_data if request.get('agent_name')]))
                    agent_names.sort()  # Sort alphabetically
                
                return jsonify({
                    "status": "success",
                    "data": request_queue_data,
                    "agent_names": agent_names
                })
            else:
                return jsonify({
                    "status": "success",
                    "data": [],
                    "agent_names": []
                })
        else:
            return jsonify({
                "status": "error",
                "message": f"Failed to fetch request queue data: {sql_result}"
            }), 500
            
    except Exception as e:
        logging.error(f"Error fetching request queue data: {e}")
        return jsonify({
            "status": "error",
            "message": f"Error fetching request queue data: {str(e)}"
        }), 500

@app.route('/api/generate_email', methods=['POST'])
def generate_email():
    """
    API endpoint to generate email content using GenAI for a selected request.
    """
    try:
        data = request.json
        request_data = data.get('request_data', {})
        
        if not request_data:
            return jsonify({"error": "No request data provided"}), 400
        
                               # Check if this is a renewal request and randomly pick a personalization event
        life_events = []
        if request_data.get('request_type') == 'Renewal':
            product_type = request_data.get('product_type', '').lower()
            if 'business liability' not in product_type and 'general liability' not in product_type:
                # Try to fetch real life events from DB using customer_id
                customer_id = request_data.get('customer_id', '')
                if customer_id:
                    try:
                        life_events_sql = query_config.get_life_events_sql(customer_id=customer_id)
                        life_events_result = execute_sql_query(life_events_sql, query_config.get_warehouse_id())
                        if life_events_result.get('status') == 'success' and life_events_result.get('data'):
                            life_events = [row[0] for row in life_events_result['data'] if row and row[0]]
                            logging.info(f"Fetched life events from DB for customer {customer_id}: {life_events}")
                    except Exception as e:
                        logging.warning(f"Failed to fetch life events from DB: {e}")

                # Fall back to random selection if no DB events found
                if not life_events:
                    import random
                    personalization_events = [
                        'Recently bought a new car',
                        'Recently bought a house',
                        'Recently married',
                        'Recently had a Child'
                    ]
                    life_events = [random.choice(personalization_events)]
                    logging.info(f"Using random personalization event for renewal: {life_events[0]}")
            else:
                logging.info(f"Skipping personalization event for business liability product: {product_type}")
        
        # Add life events to request data only for non-business liability products
        if life_events:
            request_data['life_events'] = life_events
        else:
            # Ensure life_events is not present for business liability products
            request_data.pop('life_events', None)
        
        # Convert request data to JSON string format
        import json
        json_string = json.dumps(request_data)
        
        # Log the final request data being sent to LLM
        logging.info(f"Final request data for LLM: {request_data}")
        logging.info(f"Life events in request data: {request_data.get('life_events', 'None')}")
        
        # Call run_chain function with the JSON string
        email_content = run_chain(json_string)
        
        return jsonify({
            "status": "success",
            "email_content": email_content,
            "personalization_event": life_events[0] if life_events else None
        })
        
    except Exception as e:
        logging.error(f"Error generating email: {e}")
        return jsonify({
            "status": "error",
            "error": str(e),
            "personalization_event": life_events[0] if life_events else None
        }), 500

def execute_sql_query(sql_query="SELECT * FROM distribution_demo.insurer_captive.dim_agent", warehouse_id=None):
    if warehouse_id is None:
        warehouse_id = query_config.get_warehouse_id()
    """
    Execute a SQL query using Databricks Statement Execution API.
    
    Args:
        sql_query (str): SQL query to execute
        warehouse_id (str): Databricks warehouse ID
        timeout_seconds (int): Timeout for immediate response
    
    Returns:
        dict: JSON array of results or error information
    """
    try:
        logging.info(f"Executing SQL query: {sql_query}")
        
        # Execute the statement
        statement = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=sql_query
        )
        # Check if the statement completed immediately
        if statement.status.state == StatementState.SUCCEEDED:
            logging.info("Query completed immediately")
            
            # Get the result data
            result_data = statement.result.data_array
            
            # Return the data as JSON array
            return {
                    "status": "success",
                    "data": result_data,
                    "columns": statement.manifest.schema.columns,
                    "row_count": statement.result.row_count
            }
        
        elif statement.status.state in [StatementState.RUNNING, StatementState.PENDING]:
            logging.info(f"Query is still running, statement_id: {statement.statement_id}")
            return {
                "status": "running",
                "statement_id": statement.statement_id,
                "message": "Query is still executing. Use statement_id to poll for results."
            }
        
        elif statement.status.state == StatementState.FAILED:
            logging.error(f"Query failed: {statement.status.error}")
            return {
                "status": "error",
                "error": statement.status.error.message if statement.status.error else "Unknown error"
            }
        
        else:
            logging.warning(f"Unexpected statement state: {statement.status.state}")
            return {
                "status": "unknown",
                "state": statement.status.state,
                "statement_id": statement.statement_id
            }
            
    except Exception as e:
        logging.error(f"Error executing SQL query: {e}")
        return {
            "status": "error",
            "error": str(e)
        }

def poll_sql_result(statement_id, warehouse_id=None):
    """
    Poll for results of a long-running SQL query.

    Args:
        statement_id (str): Statement ID from execute_sql_query
        warehouse_id (str): Databricks warehouse ID

    Returns:
        dict: JSON array of results or status information
    """
    if warehouse_id is None:
        warehouse_id = query_config.get_warehouse_id()
    try:
        logging.info(f"Polling for statement_id: {statement_id}")
        
        # Get statement status
        statement = w.statement_execution.get_statement(statement_id)
        
        if statement.status.state == StatementState.SUCCEEDED:
            logging.info("Query completed, retrieving results")
            
            # Get the result data directly from statement
            result_data = statement.result.data_array
            
            # Return the data as JSON array
            return {
                "status": "success",
                "data": result_data,
                "columns": statement.manifest.schema.columns,
                "row_count": statement.result.row_count
            }
        
        elif statement.status.state in [StatementState.RUNNING, StatementState.PENDING]:
            return {
                "status": "running",
                "statement_id": statement_id,
                "message": "Query is still executing. Continue polling."
            }
        
        elif statement.status.state in [StatementState.FAILED, StatementState.CANCELLED, StatementState.CLOSED]:
            logging.error(f"Query failed: {statement.status.error}")
            return {
                "status": "error",
                "error": statement.status.error.message if statement.status.error else "Unknown error"
            }
        
        else:
            return {
                "status": "unknown",
                "state": statement.status.state,
                "statement_id": statement_id
            }
            
    except Exception as e:
        logging.error(f"Error polling SQL result: {e}")
        return {
            "status": "error",
            "error": str(e)
        }

def extract_email(email):
    try:
        local_part = email.split('@')[0]
        first_name, last_name = local_part.split('.')
        return f"{first_name.capitalize()} {last_name.capitalize()}"
    except Exception:
        return local_part
    
def extract_first_name(email):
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

# Function to run the chain
def run_chain(question, **kwargs):
    #formatted_prompt = prompt_template.format(**kwargs)
    email_template = """
        Subject: Health Insurance Quote for Daniel Ray

        Dear Daniel Ray,

        Thank you for your interest in health insurance coverage. I've reviewed your requirements and prepared a comprehensive quote based on your profile and location information.

        Your Quote Summary:

        Health Coverage: $30500.00 annually
        Location: Philadelphia, PA
        Request Date: 2025-06-20
        Premium: $305.00 annually
        Comprehensive Protection: Included
        This quote is valid for 30 days. Please let me know if you have any questions or would like to discuss additional coverage options.

        Best regards,
        Your Insurance Agent"""
    question_template = '{"customer": "Daniel Ray", "request_date": "2025-06-20", "location": "Philadelphia, PA", "amount": "305.00", "product_type": "Health"}'
    
    # Check if the input is a JSON string (from broker-agent)
    try:
        import json
        parsed_data = json.loads(question)
        # If it's valid JSON, use it as customer data
        customer_data = parsed_data
        customer_name = customer_data.get('customer', 'Customer')
        product_type = customer_data.get('product_type', 'Insurance')
        location = customer_data.get('location', 'Location')
        amount = customer_data.get('amount', '0')
        request_date = customer_data.get('request_date', 'Date')
        
        # Calculate coverage based on premium amount (typically 10-100x the premium)
        try:
            premium_amount = float(amount.replace('$', '').replace(',', ''))
            # Calculate coverage: for most insurance types, coverage is 10-100x the premium
            if product_type.lower() in ['auto', 'health']:
                coverage_multiplier = 50  # Auto/Health: 50x premium
            elif product_type.lower() in ['life', 'homeowners']:
                coverage_multiplier = 100  # Life/Homeowners: 100x premium
            elif product_type.lower() in ['business liability', 'commercial']:
                coverage_multiplier = 25  # Business: 25x premium
            else:
                coverage_multiplier = 50  # Default: 50x premium
            
            coverage_amount = premium_amount * coverage_multiplier
            coverage_formatted = f"${coverage_amount:,.0f}"
        except:
            coverage_formatted = f"${float(amount.replace('$', '').replace(',', '')) * 50:,.0f}" if amount and amount != 'N/A' else "$0"
        
        # Check if this is a renewal with life events (skip for business liability products)
        life_events_info = ""
        product_type = customer_data.get('product_type', '').lower()
        
        # Log what we're checking for debugging
        logging.info(f"run_chain - Product type: {product_type}")
        logging.info(f"run_chain - Request type: {customer_data.get('request_type')}")
        logging.info(f"run_chain - Life events: {customer_data.get('life_events')}")
        logging.info(f"run_chain - Is business liability: {'Business Liability' in product_type or 'General Liability' in product_type}")
        
        if (customer_data.get('request_type') == 'Renewal' and 
            customer_data.get('life_events') and 
            'business liability' not in product_type and 
            'general liability' not in product_type):
            
            life_events = customer_data.get('life_events', [])
            if life_events:
                # Map life events to appropriate insurance types for policy combination offers
                event_insurance_mapping = {
                    'Recently bought a new car': 'car insurance',
                    'Recently bought a house': "homeowner's insurance",
                    'Recently married': 'insurance policies for married couples',
                    'Recently had a Child': 'life insurance or additional coverage'
                }
                
                # Get the most relevant insurance type for the first life event
                primary_event = life_events[0] if life_events else None
                insurance_type = event_insurance_mapping.get(primary_event, 'additional insurance policies')
                
                life_events_info = f"""
        
        Additional Information: This is a renewal request. Include the following general offer in the email: "I also want to let you know that we are offering up to 30% premium discount for combining multiple policies with Haven Insurance such as combining your {insurance_type} with this one. Please don't hesitate to reach out to me to explore this option further." 
        Do not mention specific life events or congratulate the customer. Keep it as a general business offer."""
        
        logging.info(f"run_chain - Life events info added: {life_events_info}")
        
        system_content = f"""
        You are an insurance agent. You are given assigned a quote request for a customer and are about to write an email for the customer. Here is an example email you wrote: {email_template} for a customer with the following information: {question_template}. 
        
        Now write a similar email for a customer with the customer information:
        - Customer: {customer_name}
        - Product Type: {product_type}
        - Location: {location}
        - Premium: ${amount} annually
        - Coverage: {coverage_formatted} annually
        - Request Date: {request_date}
        - Request Type: {customer_data.get('request_type', 'N/A')}{life_events_info}
        
        Stick to the format of the example email. Generate a professional insurance quote email with a subject line and body. Do not include any introductory text like "Here is a professional insurance quote email for [Customer]:" - start directly with the subject line.
        """
        
        logging.info(f"run_chain - Final system content length: {len(system_content)}")
        logging.info(f"run_chain - Life events info in system content: {'life_events_info' in system_content}")
        user_content = f"Generate an insurance quote email for {customer_name} for {product_type} coverage with {coverage_formatted} coverage and ${amount} premium. Start directly with the subject line, no introductory text."
        
    except (json.JSONDecodeError, TypeError):
        # If it's not JSON, treat it as a regular question
        system_content = f"""
        You are an insurance agent. You are given assigned a quote request for a customer and are about to write an email for the customer. Here is an example email you wrote: {email_template} for a customer with the following information: {question_template}. Stick to the format of the example email, you might have to come up with values if they are not provided in the question or request..
        """
        user_content = f"Question: {question}"
    
    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content}
    ]
    response = call_model_endpoint(os.environ.get("MODEL_ENDPOINT", "databricks-gpt-5-4-mini"), messages)
    return response



if __name__ == '__main__':
    app.run(debug=True)
