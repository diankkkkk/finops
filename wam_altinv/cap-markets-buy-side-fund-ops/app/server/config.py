"""Configuration and authentication for Databricks SQL Warehouse and Lakebase."""

import os
import logging
from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)

# Detect if running inside Databricks Apps
IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

# SQL Warehouse ID
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")

# Catalog and schema
CATALOG = os.environ.get("CATALOG_NAME", "fund_ops_demo_catalog")
SCHEMA = os.environ.get("SCHEMA_NAME", "fund_ops_demo")

# Lakebase toggle
USE_LAKEBASE = os.environ.get("USE_LAKEBASE", "true").lower() == "true"

# Dashboard embed
DASHBOARD_ID = os.environ.get("DASHBOARD_ID", "")
WORKSPACE_ID = os.environ.get("WORKSPACE_ID", "")

# Genie
GENIE_SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")

# Cache workspace client to avoid repeated creation
_workspace_client = None


def _get_workspace_client() -> WorkspaceClient:
    """Get or create a cached WorkspaceClient."""
    global _workspace_client
    if _workspace_client is None:
        if IS_DATABRICKS_APP:
            logger.info("Creating WorkspaceClient for Databricks App environment")
            _workspace_client = WorkspaceClient()
        else:
            profile = os.environ.get("DATABRICKS_CLI_PROFILE", "")
            logger.info(f"Creating WorkspaceClient with profile: {profile}")
            _workspace_client = WorkspaceClient(profile=profile)
        logger.info(f"WorkspaceClient host: {_workspace_client.config.host}")
        logger.info(f"WorkspaceClient auth_type: {_workspace_client.config.auth_type}")
    return _workspace_client


def get_workspace_host() -> str:
    """Get workspace host URL with https:// prefix."""
    # First try env var
    host = os.environ.get("DATABRICKS_HOST", "")
    if host:
        if not host.startswith("http"):
            host = f"https://{host}"
        return host

    # Fall back to SDK config
    try:
        w = _get_workspace_client()
        host = w.config.host or ""
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    except Exception as e:
        logger.error(f"Could not get workspace host: {e}")
        return ""


def get_auth_headers() -> dict:
    """Get authorization headers -- works locally and in Databricks Apps.

    Returns a dict like {"Authorization": "Bearer <token>"}.
    """
    # Direct token (local dev or injected)
    token = os.environ.get("DATABRICKS_TOKEN")
    if token:
        return {"Authorization": f"Bearer {token}"}

    # OAuth via SDK (Databricks Apps service principal)
    try:
        w = _get_workspace_client()

        # Direct token on config
        if w.config.token:
            return {"Authorization": f"Bearer {w.config.token}"}

        # SDK authenticate returns headers dict directly
        headers = w.config.authenticate()
        if headers:
            return headers
    except Exception as e:
        logger.error(f"Could not get auth headers: {e}")

    return {}
