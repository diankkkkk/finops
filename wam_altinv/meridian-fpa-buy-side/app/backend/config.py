"""Runtime config for the Meridian FP&A app.

In a deployed Databricks App, the platform injects DATABRICKS_HOST, the app's OAuth
credentials, and any resource env vars (warehouse id, genie space). For local dev we fall
back to the `meridian` CLI profile. All names are overridable via env.
"""
import os
from databricks.sdk.core import Config

# Workspace host — injected by the Apps platform as DATABRICKS_HOST; used to build deep-links
# from the app UI into the underlying Databricks assets (UC schema, Genie, warehouse, SQL editor).
HOST = (os.getenv("DATABRICKS_HOST", "") or "").rstrip("/")

CATALOG = os.getenv("MERIDIAN_CATALOG", "wam_altinv")
SCHEMA = os.getenv("MERIDIAN_SCHEMA", "meridian_fpa_buy_side")
WAREHOUSE_ID = os.getenv("MERIDIAN_WAREHOUSE_ID", "")
GENIE_SPACE_ID = os.getenv("MERIDIAN_GENIE_SPACE_ID", "")
AGENT_ENDPOINT = os.getenv("MERIDIAN_AGENT_ENDPOINT", "")
MAS_ENDPOINT = os.getenv("MERIDIAN_MAS_ENDPOINT", "")  # Investor Day Supervisor serving endpoint
PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE", "meridian2")

# Are we running inside a deployed Databricks App? (platform sets DATABRICKS_APP_PORT)
IS_APP = bool(os.getenv("DATABRICKS_APP_PORT"))


def sdk_config() -> Config:
    """Unified auth: app service principal when deployed, CLI profile locally."""
    if IS_APP or os.getenv("DATABRICKS_CLIENT_ID"):
        return Config()          # picks up injected env / SP oauth
    return Config(profile=PROFILE)


def host() -> str:
    """The workspace URL (https://…), for building deep-links into workspace assets.
    Prefers the injected DATABRICKS_HOST; falls back to the resolved SDK config host."""
    if HOST:
        return HOST if HOST.startswith("http") else f"https://{HOST}"
    try:
        h = (sdk_config().host or "").rstrip("/")
        return h
    except Exception:
        return ""


def http_path() -> str:
    return f"/sql/1.0/warehouses/{WAREHOUSE_ID}"


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"
