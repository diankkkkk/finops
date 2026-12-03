"""Thin SQL layer over the Databricks serverless warehouse, with a small TTL cache.

The hub's only data is a tiny governed registry table, so a short connection pool + result
cache keeps navigation instant. Read paths are cached; the demo registry rarely changes.
"""
import threading
import time
from queue import Queue, Empty, Full

from databricks import sql as dbsql
from . import config

_POOL_SIZE = 2
_pool: "Queue" = Queue(maxsize=_POOL_SIZE)


def _new_connection():
    cfg = config.sdk_config()
    host = cfg.host.replace("https://", "").rstrip("/")
    return dbsql.connect(server_hostname=host, http_path=config.http_path(),
                         credentials_provider=lambda: cfg.authenticate)


def _acquire():
    try:
        return _pool.get_nowait()
    except Empty:
        return _new_connection()


def _release(conn, ok: bool):
    if not ok:
        try: conn.close()
        except Exception: pass
        return
    try:
        _pool.put_nowait(conn)
    except Full:
        try: conn.close()
        except Exception: pass


def _execute(sql_text: str) -> list[dict]:
    for attempt in (0, 1):
        conn = _acquire()
        try:
            with conn.cursor() as cur:
                cur.execute(sql_text)
                cols = [c[0] for c in cur.description]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            _release(conn, ok=True)
            return rows
        except Exception:
            _release(conn, ok=False)
            if attempt == 1:
                raise
    return []


_CACHE_TTL = 300
_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def query(sql_text: str) -> list[dict]:
    now = time.time()
    with _lock:
        hit = _cache.get(sql_text)
        if hit and now - hit[0] < _CACHE_TTL:
            return hit[1]
    rows = _execute(sql_text)
    with _lock:
        _cache[sql_text] = (now, rows)
    return rows
