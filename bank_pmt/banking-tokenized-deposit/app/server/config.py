"""Dual-mode configuration for the Atlas Global Bank Tokenized Deposit Control Tower.

Runs inside Databricks Apps (service-principal identity) or locally (CLI profile).
"""
import os
from functools import lru_cache
from databricks.sdk import WorkspaceClient

IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

# ---- Lakebase (Postgres OLTP) — Atlas operational state ----
LAKEBASE_INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "cfo-treasury-tokens-db")
PGDATABASE = os.environ.get("PGDATABASE", "atlas_control_tower")
PGPORT = os.environ.get("PGPORT", "5432")
PGSSLMODE = os.environ.get("PGSSLMODE", "require")

# ---- Lakehouse (UC Delta) — governed intelligence layer ----
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
SCHEMA = os.environ.get("TD_SCHEMA", "gold")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "19878da49c41243d")

# ---- Foundation Model (Mosaic AI) — AML investigator / Genie fallback ----
SERVING_ENDPOINT = os.environ.get("SERVING_ENDPOINT", "databricks-claude-sonnet-5")

# ---- Genie (optional; graceful fallback when unset) ----
GENIE_SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")

# Fixed demo anchor date — everything "today" == this date.
DEMO_DATE = os.environ.get("TD_DEMO_DATE", "2026-09-15")

DEFAULT_PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE",
                                 os.environ.get("DATABRICKS_PROFILE", "fe-vm-naeem-serverless-demo"))


@lru_cache(maxsize=1)
def get_workspace_client() -> WorkspaceClient:
    if IS_DATABRICKS_APP:
        return WorkspaceClient()
    return WorkspaceClient(profile=DEFAULT_PROFILE)


def get_workspace_host() -> str:
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        if host:
            return host
    return get_workspace_client().config.host


def get_oauth_token() -> str:
    headers = get_workspace_client().config.authenticate()
    if headers and "Authorization" in headers:
        return headers["Authorization"].replace("Bearer ", "")
    return ""


def get_pg_user() -> str:
    u = os.environ.get("PGUSER")
    if u:
        return u
    return get_workspace_client().current_user.me().user_name
