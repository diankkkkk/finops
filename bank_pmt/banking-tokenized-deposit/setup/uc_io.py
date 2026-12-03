#!/usr/bin/env python3
"""Shared Unity Catalog I/O for the setup pipeline.

Reads and writes UC tables via the SQL Statement Execution API — no local CSV, no
DBFS. All demo data lands in UC tables under ${TD_CATALOG}. The generators use this
to write straight to UC and to read reference data back from UC.
"""
import os
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")


def client():
    return WorkspaceClient(profile=PROFILE)


def _exec(w, stmt):
    r = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=stmt, catalog=CATALOG, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status and r.status.error else str(r.status.state))
    return r


def read_rows(w, table, order_by=None):
    """Read a UC table into a list of dicts (string cells, column order preserved).
    Pass order_by (a column name) for deterministic row order."""
    q = f"SELECT * FROM {table}" + (f" ORDER BY {order_by}" if order_by else "")
    r = _exec(w, q)
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in (r.result.data_array or [])]


def _sql_val(v):
    if v is None or v == "":
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str) and v.lower() in ("true", "false"):
        return v.upper()
    e = str(v).replace("'", "''")
    try:
        float(e)
        return e
    except ValueError:
        return f"'{e}'"


def write_rows(w, rows, table, batch_size=300, truncate=True):
    """Replace a UC table's contents with `rows` (list of dicts) — idempotent.
    TRUNCATEs first so re-running setup never doubles the data."""
    if truncate:
        _exec(w, f"TRUNCATE TABLE {table}")
    if not rows:
        return 0
    keys = list(rows[0].keys())  # fixed column set; ragged rows get NULL for missing keys
    cols = ", ".join(f"`{c}`" for c in keys)
    for i in range(0, len(rows), batch_size):
        vals = ", ".join("(" + ", ".join(_sql_val(row.get(k)) for k in keys) + ")"
                         for row in rows[i:i + batch_size])
        _exec(w, f"INSERT INTO {table} ({cols}) VALUES {vals}")
    return len(rows)
