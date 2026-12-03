"""Runtime config for the Buy-Side CFO Demo Hub.

In a deployed Databricks App the platform injects DATABRICKS_HOST + the app's OAuth
credentials + resource env vars (the warehouse id). Locally we fall back to a CLI profile.
Every value is env-overridable; nothing is hardcoded to a workspace.
"""
import os
from databricks.sdk.core import Config

# Workspace host — injected as DATABRICKS_HOST when deployed; used to deep-link into the
# governed UC schema behind the hub.
HOST = (os.getenv("DATABRICKS_HOST", "") or "").rstrip("/")

CATALOG = os.getenv("HUB_CATALOG", "wam_altinv")
SCHEMA = os.getenv("HUB_SCHEMA", "buy_side_cfo_hub")
WAREHOUSE_ID = os.getenv("HUB_WAREHOUSE_ID", "")
PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE", "")

# Are we running inside a deployed Databricks App? (platform sets DATABRICKS_APP_PORT)
IS_APP = bool(os.getenv("DATABRICKS_APP_PORT"))


def sdk_config() -> Config:
    """Unified auth: app service principal when deployed, CLI profile locally."""
    if IS_APP or os.getenv("DATABRICKS_CLIENT_ID"):
        return Config()          # injected env / SP oauth
    return Config(profile=PROFILE) if PROFILE else Config()


def host() -> str:
    """Workspace URL (https://…) for deep-links; prefers DATABRICKS_HOST, falls back to SDK."""
    if HOST:
        return HOST if HOST.startswith("http") else f"https://{HOST}"
    try:
        return (sdk_config().host or "").rstrip("/")
    except Exception:
        return ""


def http_path() -> str:
    return f"/sql/1.0/warehouses/{WAREHOUSE_ID}"


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"
