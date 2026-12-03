"""Thin SQL query layer over the Databricks serverless warehouse.

Two performance layers sit in front of the warehouse (the data is static, read-only
synthetic FP&A data, so both are safe):

  1. A small connection pool — opening a fresh Databricks SQL connection costs ~0.7–2.8s,
     so we keep warm connections and reuse them instead of reconnecting per request.
  2. A TTL result cache keyed on the exact SQL text — identical SQL returns identical
     rows between data reloads, so the first caller warms the cache and everyone else is
     instant. Read paths (`query_with_sql`) are cached; mutations (`query`) are not and
     clear the cache so write-backs (assumption edits, agent decisions, sign-off) are
     immediately visible.

Every read returns {rows, sql} so the UI can show the "glass box" — the exact SQL behind
every number.
"""
import threading
import time
from queue import Queue, Empty, Full

from databricks import sql as dbsql
from . import config

# --- connection pool -------------------------------------------------------------------
_POOL_SIZE = 4
_pool: "Queue" = Queue(maxsize=_POOL_SIZE)
_pool_lock = threading.Lock()


def _new_connection():
    cfg = config.sdk_config()
    host = cfg.host.replace("https://", "").rstrip("/")
    return dbsql.connect(
        server_hostname=host,
        http_path=config.http_path(),
        credentials_provider=lambda: cfg.authenticate,
    )


def _acquire():
    """Borrow a warm connection from the pool, or open a new one if the pool is empty."""
    try:
        return _pool.get_nowait()
    except Empty:
        return _new_connection()


def _release(conn, ok: bool):
    """Return a healthy connection to the pool; drop it if the query errored."""
    if not ok:
        try:
            conn.close()
        except Exception:
            pass
        return
    try:
        _pool.put_nowait(conn)
    except Full:
        try:
            conn.close()
        except Exception:
            pass


def _execute(sql_text: str, params: dict | None) -> list[dict]:
    """Run a query on a pooled connection, retrying once on a stale/broken connection."""
    for attempt in (0, 1):
        conn = _acquire()
        try:
            with conn.cursor() as cur:
                cur.execute(sql_text, params or {})
                cols = [c[0] for c in cur.description]
                rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            _release(conn, ok=True)
            return rows
        except Exception:
            # A pooled connection may have gone stale; drop it and retry fresh once.
            _release(conn, ok=False)
            if attempt == 1:
                raise
    return []


# --- TTL result cache ------------------------------------------------------------------
_CACHE_TTL = 300  # seconds; data is static between reloads, so 5 min is plenty
_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def clear_cache() -> None:
    """Drop all cached results — called after any write-back so reads reflect the change."""
    with _cache_lock:
        _cache.clear()


def query(sql_text: str, params: dict | None = None) -> list[dict]:
    """Uncached execute — used for mutations. Clears the read cache so the write is visible."""
    rows = _execute(sql_text, params)
    clear_cache()
    return rows


def query_with_sql(sql_text: str, params: dict | None = None) -> dict:
    """Return {rows, sql}, served from a TTL cache when the same SQL was seen recently.

    Only parameter-free queries are cached (params-bearing calls are rare and dynamic);
    everything the pages read on navigation is parameter-free static data.
    """
    if params is None:
        key = sql_text
        now = time.time()
        with _cache_lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < _CACHE_TTL:
                return hit[1]
        result = {"rows": _execute(sql_text, None), "sql": sql_text.strip()}
        with _cache_lock:
            _cache[key] = (now, result)
        return result
    return {"rows": _execute(sql_text, params), "sql": sql_text.strip()}
