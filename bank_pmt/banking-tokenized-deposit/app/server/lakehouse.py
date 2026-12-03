"""Lakehouse (UC Delta) reads via the Databricks SQL Statement Execution API.

Tables are fully qualified (gold.* / reference.*) inside statements, so we do not
pin a schema — only the catalog — on the warehouse session.
"""
import os
import time
import threading
from databricks.sdk.service.sql import StatementState
from .config import get_workspace_client, WAREHOUSE_ID, CATALOG

_w = get_workspace_client()

# ---- in-memory result cache -------------------------------------------------
# The demo dataset is deterministic (fixed DEMO_DATE, seeded synthetic data), so
# a statement's result never changes within a run. Caching keyed on the exact
# SQL text means the serverless warehouse is queried once per statement and every
# subsequent page load / navigation is served from memory. Set QUERY_CACHE_TTL=0
# to disable (e.g. if the underlying data is ever refreshed live).
CACHE_TTL = float(os.environ.get("QUERY_CACHE_TTL", "1800"))  # seconds
_cache: dict[str, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()


def sql(statement: str, use_cache: bool = True) -> list[dict]:
    """Run a SQL statement on the serverless warehouse, return list of dict rows.

    Results are cached in memory by statement text (see CACHE_TTL). Callers get a
    fresh copy each time, so mutating returned rows never pollutes the cache.
    """
    if use_cache and CACHE_TTL > 0:
        with _cache_lock:
            hit = _cache.get(statement)
        if hit and (time.time() - hit[0]) < CACHE_TTL:
            return [dict(r) for r in hit[1]]

    resp = _w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=statement,
        catalog=CATALOG,
        wait_timeout="30s",
    )
    while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        resp = _w.statement_execution.get_statement(resp.statement_id)
    if resp.status.state != StatementState.SUCCEEDED:
        msg = resp.status.error.message if resp.status and resp.status.error else "unknown"
        raise RuntimeError(f"Lakehouse query failed: {msg}")

    cols = [c.name for c in resp.manifest.schema.columns] if resp.manifest and resp.manifest.schema else []
    data = resp.result.data_array if resp.result and resp.result.data_array else []
    rows = [dict(zip(cols, row)) for row in data]

    if use_cache and CACHE_TTL > 0:
        with _cache_lock:
            _cache[statement] = (time.time(), rows)
    return [dict(r) for r in rows]


def warm_warehouse() -> None:
    """Best-effort: spin the serverless warehouse up so the first real query is fast."""
    sql("SELECT 1", use_cache=False)


# ---- casting helpers (Statement Execution returns all values as strings) ----
def f(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def i(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default
