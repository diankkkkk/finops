# genie_embedding.py - Following Databricks Genie API best practices
import os
import time
import requests
import pandas as pd
import streamlit as st
from databricks.sdk.core import Config

# Config
DATABRICKS_HOST = os.environ.get("DATABRICKS_HOST", "").rstrip("/")
DEFAULT_SPACE_ID = os.environ.get("DATABRICKS_GENIE_SPACE_ID", "")

# The app authenticates to Genie as its own service principal. The Apps runtime
# injects the SP OAuth credentials as env vars and Config() picks them up, so no
# per-user token is needed (the SP is granted CAN RUN on the Genie space).
_cfg = Config()

# Best practices from Databricks docs
INITIAL_POLL_INTERVAL = 5  # Poll every 5-10 seconds as recommended
MAX_POLL_DURATION = 600  # 10 minutes max as recommended
BACKOFF_THRESHOLD = 120  # Apply exponential backoff after 2 minutes as recommended

def get_genie_space_id(app: str | None) -> str:
    """Get the appropriate Genie space ID based on app type."""
    if app == "cap":
        return os.environ.get("DATABRICKS_GENIE_SPACE_ID_CAP", DEFAULT_SPACE_ID)
    if app == "ncap":
        return os.environ.get("DATABRICKS_GENIE_SPACE_ID_NCAP", DEFAULT_SPACE_ID)
    return DEFAULT_SPACE_ID

def _api_call(method, url, **kwargs):
    """Make an authenticated Genie API call as the app's service principal."""
    headers = {**_cfg.authenticate(), "Content-Type": "application/json"}
    return requests.request(method, url, headers=headers, **kwargs)

# --- Genie API functions following official documentation ---

def new_genie_conversation(space_id: str, content: str, databricks_host: str = DATABRICKS_HOST) -> dict:
    """
    Start a new Genie conversation.
    
    Follows Databricks docs Step 4:
    POST /api/2.0/genie/spaces/{space_id}/start-conversation
    Authorization: Bearer <token>
    {"content": "<your question>"}
    """
    url = f'{databricks_host}/api/2.0/genie/spaces/{space_id}/start-conversation'
    payload = {"content": content}
    
    response = _api_call('POST', url, json=payload)
    
    if response.status_code != 200:
        if response.status_code == 403:
            raise Exception(
                "Genie request was denied (403). The app service principal needs "
                "CAN RUN on the Genie space and CAN USE on the SQL warehouse. "
                f"Original error: {response.text}"
            )
        raise Exception(f"API request failed: {response.status_code}, {response.text}")
    
    data = response.json()
    
    # Response includes conversation_id and message_id as documented
    return get_genie_message(
        space_id=space_id,
        conversation_id=data['conversation_id'],
        message_id=data['message_id'],
        databricks_host=databricks_host,
    )

def continue_genie_conversation(space_id: str, content: str, conversation_id: str, databricks_host: str = DATABRICKS_HOST) -> dict:
    """
    Continue an existing conversation.
    
    Follows Databricks docs Step 7:
    POST /api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages
    Authorization: Bearer <token>
    {"content": "follow-up question"}
    """
    url = f"{databricks_host}/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages"
    payload = {"content": content}
    
    response = _api_call('POST', url, json=payload)
    
    if response.status_code != 200:
        raise Exception(f"API request failed: {response.status_code}, {response.text}")
    
    data = response.json()
    return get_genie_message(
        space_id=space_id,
        conversation_id=conversation_id,
        message_id=data['message_id'],
        databricks_host=databricks_host,
    )

def get_genie_message(space_id: str, conversation_id: str, message_id: str, databricks_host: str = DATABRICKS_HOST) -> dict:
    """
    Poll Genie until the message is completed.
    
    Follows Databricks docs Step 5 & Best Practices:
    - Poll every 5-10 seconds
    - Limit polling to 10 minutes
    - Use exponential backoff after 2 minutes
    - "Only POST requests count toward throughput limit. GET requests used to poll results are not subject to this limit."
    """
    url = f"{databricks_host}/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}"
    
    start_time = time.time()
    poll_interval = INITIAL_POLL_INTERVAL
    
    while True:
        elapsed_time = time.time() - start_time
        
        # Best practice: Limit polling to 10 minutes
        if elapsed_time > MAX_POLL_DURATION:
            raise Exception(f"Genie query timeout after {MAX_POLL_DURATION} seconds. The query may still be running - check status manually in the Genie space.")
        
        response = _api_call('GET', url)
        
        if response.status_code != 200:
            raise Exception(f"API request failed: {response.status_code}, {response.text}")
        
        data = response.json()
        state = data.get('status')
        
        if state == 'COMPLETED':
            attachments = data.get('attachments', [])
            if not attachments:
                return {'message_id': message_id, 'conversation_id': conversation_id, 'content': ''}
            
            att = attachments[0]
            
            # Text response
            if 'text' in att:
                return {
                    'message_id': message_id,
                    'conversation_id': conversation_id,
                    'attachment_id': att.get('attachment_id'),
                    'content': att['text'].get('content', '')
                }
            
            # Query response - retrieve results per Step 6
            if 'query' in att:
                query_result = get_genie_message_query_result(
                    space_id, conversation_id, message_id,
                    att['attachment_id'], databricks_host
                )
                return {
                    'message_id': message_id,
                    'conversation_id': conversation_id,
                    'attachment_id': att['attachment_id'],
                    'query_result': query_result
                }
            
            return {'message_id': message_id, 'conversation_id': conversation_id, 'content': ''}
        
        elif state in ['SUBMITTED', 'FILTERING_CONTEXT', 'FETCHING_METADATA', 'ASKING_AI', 'PENDING_WAREHOUSE', 'EXECUTING_QUERY']:
            # Best practice: Use exponential backoff after 2 minutes
            if elapsed_time > BACKOFF_THRESHOLD:
                poll_interval = min(poll_interval * 1.5, 30)  # Cap at 30 seconds
            
            time.sleep(poll_interval)
        
        elif state == 'FAILED':
            error_detail = data.get('error', 'Unknown error')
            raise Exception(f"Genie generation failed: {error_detail}")
        
        elif state == 'CANCELLED':
            raise Exception("Genie query was cancelled")
        
        else:
            # Unknown state - return what we have
            return {'message_id': message_id, 'conversation_id': conversation_id, 'status': state}

def get_genie_message_query_result(space_id: str, conversation_id: str, message_id: str, attachment_id: str, databricks_host: str = DATABRICKS_HOST) -> str:
    """
    Poll query results until SUCCEEDED.
    
    Follows Databricks docs Step 6:
    GET /api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}/query-result/{attachment_id}
    """
    url = f"{databricks_host}/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}/query-result/{attachment_id}"
    
    start_time = time.time()
    poll_interval = INITIAL_POLL_INTERVAL
    
    while True:
        elapsed_time = time.time() - start_time
        
        # Best practice: Limit polling to 10 minutes
        if elapsed_time > MAX_POLL_DURATION:
            raise Exception(f"Query execution timeout after {MAX_POLL_DURATION} seconds")
        
        response = _api_call('GET', url)
        
        if response.status_code != 200:
            raise Exception(f"API request failed: {response.status_code}, {response.text}")
        
        body = response.json()
        
        # Handle response structure as documented
        try:
            stmt = body['statement_response']
        except:
            stmt = body
        
        state = stmt.get('status', {}).get('state')
        
        if state == 'SUCCEEDED':
            data = stmt.get('result', {})
            rows = data.get('data_array', [])
            
            meta = stmt.get('manifest', {})
            columns = [col['name'] for col in meta.get('schema', {}).get('columns', [])]
            
            if not rows:
                df = pd.DataFrame([{"Message": "No data available"}])
            else:
                df = pd.DataFrame(rows, columns=columns)
                
                # Handle duplicate columns
                if df.columns.duplicated().any():
                    df.columns = [
                        f"{col}_{i}" if is_dup else col
                        for i, (col, is_dup) in enumerate(zip(df.columns, df.columns.duplicated()), 1)
                    ]
            
            return df.to_json(orient='records')
        
        elif state in ['RUNNING', 'PENDING']:
            # Best practice: Use exponential backoff after 2 minutes
            if elapsed_time > BACKOFF_THRESHOLD:
                poll_interval = min(poll_interval * 1.5, 30)
            
            time.sleep(poll_interval)
        
        elif state == 'FAILED':
            error_detail = stmt.get('error', {})
            raise Exception(f"Query execution failed: {error_detail}")
        
        elif state == 'CANCELLED':
            raise Exception("Query execution was cancelled")
        
        else:
            raise Exception(f"Unexpected query state: {state}")

# Backwards compatibility - keep old function name
def get_genie_message_query_result_updated(space_id: str, conversation_id: str, message_id: str, attachment_id: str, databricks_host: str = DATABRICKS_HOST) -> str:
    """Deprecated: Use get_genie_message_query_result instead."""
    return get_genie_message_query_result(space_id, conversation_id, message_id, attachment_id, databricks_host)
