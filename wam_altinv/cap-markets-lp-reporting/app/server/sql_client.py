"""SQL warehouse client (the fallback path; Lakebase is primary in the sibling).

Uses the Databricks SDK when running as an app (OAuth via the app's service
principal), falling back to the CLI locally so the same code runs in both.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess

from server.config import WAREHOUSE_ID

logger = logging.getLogger(__name__)
PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")


def _via_sdk(statement: str):
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    r = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=statement, wait_timeout="50s")
    if r.status and r.status.state and r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.state.value}: {r.status.error}")
    cols = [c.name for c in r.manifest.schema.columns] if r.manifest else []
    rows = [list(x) for x in (r.result.data_array or [])] if r.result else []
    return cols, rows


def _via_cli(statement: str):
    payload = json.dumps({"warehouse_id": WAREHOUSE_ID, "statement": statement,
                          "wait_timeout": "50s"})
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=120).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:250]}")
    cols = [c["name"] for c in d["manifest"]["schema"]["columns"]]
    return cols, (d.get("result", {}).get("data_array") or [])


# In a deployed Databricks App the SDK auto-authenticates via the app service
# principal; there is no CLI or profile there. Locally the CLI path is the
# fallback. DATABRICKS_APP_NAME is set only in the app runtime.
IN_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

def execute_sql(statement: str) -> tuple[list[str], list[list]]:
    if IN_APP:
        return _via_sdk(statement)          # must work; no CLI fallback in the app
    try:
        return _via_sdk(statement)
    except Exception as e:
        logger.info("SDK path unavailable (%s); using CLI", type(e).__name__)
        return _via_cli(statement)


def rows_as_dicts(cols, rows) -> list[dict]:
    return [dict(zip(cols, r)) for r in rows]


def query(statement: str) -> list[dict]:
    cols, rows = execute_sql(statement)
    return rows_as_dicts(cols, rows)
