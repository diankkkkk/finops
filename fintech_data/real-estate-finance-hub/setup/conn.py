"""Shared Databricks connection helpers for the setup + teardown scripts.

Portable across workspaces: everything comes from env / the active CLI profile,
with no workspace-specific defaults and no secrets baked in.

  DATABRICKS_CONFIG_PROFILE  → which ~/.databrickscfg profile to auth with
  RFH_WAREHOUSE_ID           → serverless SQL warehouse to run statements on

Inside a Databricks job (the bundle's seed/teardown job) neither is needed — the
SDK picks up the job's ambient auth, and the warehouse id is passed via env.
"""
import os

from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE")
WAREHOUSE_ID = os.environ.get("RFH_WAREHOUSE_ID", "")

# When a profile is set (local dev) use it; otherwise fall back to ambient auth
# (env vars / job identity), which is how this runs inside the deployed bundle.
_cfg = Config(profile=PROFILE) if PROFILE else Config()


def get_workspace_client():
    """SDK client for the Files API (seed upload), Volumes, Lakeview, etc."""
    return WorkspaceClient(config=_cfg)


def get_connection():
    # Re-read at call time so a script that sets RFH_WAREHOUSE_ID from a --flag
    # after import (e.g. 01_build_data.py) is still honored.
    warehouse_id = os.environ.get("RFH_WAREHOUSE_ID", WAREHOUSE_ID)
    if not warehouse_id:
        raise RuntimeError(
            "RFH_WAREHOUSE_ID is not set — point it at a serverless SQL warehouse "
            "in the target workspace (env var, --warehouse-id, or app.yaml).")
    host = _cfg.host.replace("https://", "").rstrip("/")
    return sql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{warehouse_id}",
        credentials_provider=lambda: _cfg.authenticate,
    )


def run(cur, statement, label=None):
    if label:
        print(f"  • {label}")
    cur.execute(statement)


def run_many(statements):
    conn = get_connection()
    cur = conn.cursor()
    try:
        for s in statements:
            s = s.strip()
            if not s:
                continue
            cur.execute(s)
    finally:
        cur.close()
        conn.close()
