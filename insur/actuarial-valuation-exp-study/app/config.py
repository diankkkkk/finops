import json
import os
from databricks.sdk import WorkspaceClient

# Workspace and resource settings, read from the environment (set by resources/actuarial_app.yml).
_w = WorkspaceClient()

def _workspace_host():
    # Databricks Apps sets DATABRICKS_HOST without a scheme; fall back to the SDK's resolved host.
    host = os.getenv('DATABRICKS_HOST') or _w.config.host
    if not host.startswith('http'):
        host = f'https://{host}'
    return host.rstrip('/')

DATABRICKS_HOST = _workspace_host()
WORKSPACE_ID = os.getenv('DATABRICKS_WORKSPACE_ID') or str(_w.get_workspace_id())

DASHBOARD_IDS = {'va': os.getenv('VA_DASHBOARD_ID', ''), 'ltc': os.getenv('LTC_DASHBOARD_ID', '')}
LLM_ENDPOINT = os.getenv('LLM_ENDPOINT', 'databricks-meta-llama-3-1-8b-instruct')

def workspace_url(path):
    return f'{DATABRICKS_HOST}/{path.lstrip("/")}'

# Genie spaces and multi-agent supervisor endpoints are created by demo_setup (setup/agents.py), which writes
# their IDs to APP_CONFIG_PATH. Env vars override the file. Re-read until the file exists, so the app picks
# the IDs up if it started before setup finished.
_agent_config = None

def _load_agent_config():
    global _agent_config
    if _agent_config is None and os.getenv('APP_CONFIG_PATH'):
        try:
            _agent_config = json.load(_w.files.download(os.environ['APP_CONFIG_PATH']).contents)
        except Exception:
            return {}
    return _agent_config or {}

def genie_space_id(app):
    return os.getenv(f'{app.upper()}_GENIE_SPACE_ID') or _load_agent_config().get('genie_space_ids', {}).get(app, '')

def mas_endpoint(app):
    return os.getenv(f'{app.upper()}_MAS_ENDPOINT') or _load_agent_config().get('mas_endpoints', {}).get(app, '')
