"""Dual-mode auth + shared config for the ACME Research Workspace app.

Locally: uses the `DEFAULT` CLI profile (via DATABRICKS_PROFILE).
In Databricks Apps: uses the auto-injected service principal OAuth credentials.
"""
import os
from functools import lru_cache

from databricks.sdk import WorkspaceClient

# In Databricks Apps the runtime injects DATABRICKS_APP_NAME.
IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

# Resource config. In every deployed environment these come from the bundle:
# the SQL warehouse + Genie space are wired as app resources (injected as env
# vars) and the catalog is passed via a bundle variable (see resources/app.yml).
# Nothing is hardcoded here: the warehouse + Genie ids default to empty, so to
# run the app locally OUTSIDE the bundle, export DATABRICKS_WAREHOUSE_ID and
# GENIE_SPACE_ID (and optionally APP_CATALOG) in your shell first.
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
GENIE_SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")
CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
# The whole demo lives in ONE Unity Catalog schema (all object names are unique,
# so no medallion sub-schemas are needed). Override APP_SCHEMA per deployment.
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")

# White-label brand name shown throughout the UI (title, terminal header, PDF
# exports). Set BRAND_NAME per deployment to rebrand the app for any customer;
# defaults to a neutral placeholder so nothing ships hardcoded to one client.
BRAND_NAME = os.environ.get("BRAND_NAME", "Acme")
# These aliases are kept so route code reads naturally; all resolve to the one
# {catalog}.{schema} now that the medallion layers share a single schema.
_FQN = f"{CATALOG}.{SCHEMA}"
GOLD = SILVER = BRONZE = UDP = _FQN

# Default analyst for the single-page workspace.
DEFAULT_ANALYST_ID = os.environ.get("APP_ANALYST_ID", "AN001")


@lru_cache(maxsize=1)
def get_workspace_client() -> WorkspaceClient:
    """Authenticated WorkspaceClient (cached)."""
    if IS_DATABRICKS_APP:
        return WorkspaceClient()
    profile = os.environ.get("DATABRICKS_PROFILE", "DEFAULT")
    return WorkspaceClient(profile=profile)


def get_workspace_host() -> str:
    """Workspace host URL with https:// prefix."""
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    return get_workspace_client().config.host
