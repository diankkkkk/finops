import os
import requests
from dotenv import load_dotenv
from url_helpers import normalize_base_url

# Functino to
def get_dashboard_embedding_oauth_token(external_data, external_viewer_id, dashboard_name):
    # Pull Environment Variables from .env file
    load_dotenv()

    databricks_host = normalize_base_url(os.environ.get('WORKSPACE_URL') or os.environ.get('DATABRICKS_HOST', ''))
    databricks_client_id = os.environ['DATABRICKS_CLIENT_ID']
    databricks_client_secret = os.environ['DATABRICKS_CLIENT_SECRET']
    # Map dashboard names to their respective environment variables
    if dashboard_name == "cap":
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_CAP')
    elif dashboard_name == "ncap":
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_NCAP')
    elif dashboard_name == "agent":
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_AGENT')
    elif dashboard_name == "nps":
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_NPS')
    else:
        # Fallback to default dashboard ID
        dashboard_id = os.environ.get('DATABRICKS_DASHBOARD_ID_AGENT')


    oauth_scopes = "dashboards.query-execution dashboards.lakeview-embedded:read sql.redash-config:read settings:read"
    custom_claim = f'urn:aibi:external_data:{external_data}:{external_viewer_id}:{dashboard_id}'



    # Make M2M OAuth Request to Databricks server to get a Databricks Access Token
    # Extract host from the full URL (remove https:// and trailing slash)
    host = databricks_host.replace('https://', '').replace('http://', '').rstrip('/')
    token_url = f"https://{host}/oidc/v1/token"

    payload = {
        "grant_type": "client_credentials",
        "client_id": databricks_client_id,
        "client_secret": databricks_client_secret,
        "scope": oauth_scopes,
        # This custom claim will be used to filter data in the SQL statement
        "custom_claim": custom_claim
    }

    response = requests.post(token_url, data=payload)
    
    # Check if the request was successful
    if response.status_code != 200:
        raise Exception(f"Failed to get OAuth token. Status: {response.status_code}, Response: {response.text}")

    # No need to worry about token expiration, since the dashboard embedding library will automatically reissue expired tokens
    token_data = response.json()
    
    if "access_token" not in token_data:
        raise Exception(f"No access token in response: {token_data}")

    # Store the access token and its expiration time
    access_token = token_data["access_token"]
    
    print(f"Successfully obtained OAuth token for dashboard: {dashboard_name}")

    return access_token
