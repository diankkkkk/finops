"""Databricks SQL access layer — pooled connection, fast-fail, cached reads.

Design goals (learned the hard way):
  * Reuse ONE connection per thread instead of opening a fresh TLS+auth session
    on every query (that was the main cause of slow page navigation).
  * Fail FAST when the warehouse is cold or unreachable (default connector retry
    budget is ~900s) so the UI degrades gracefully in seconds, not minutes.
  * Cache read queries with a short TTL so re-visiting a page is instant.
"""
import os
import time
import threading
import pandas as pd

from databricks.sdk.core import Config
from databricks import sql

import config

_tl = threading.local()
_cache = {}
_cache_lock = threading.Lock()
DEFAULT_TTL = 60  # seconds

# Circuit breaker: once SQL fails, short-circuit to fallback for this many
# seconds so the UI stays snappy instead of waiting on the retry budget per query.
_BREAKER_COOLDOWN = 20
_down_until = 0.0

# Allow a COLD serverless warehouse to start + run (can take ~30-45s) while still
# bounding genuine failures (a dead host fails in ~60s, not ~900s).
_FAST_FAIL = dict(
    _socket_timeout=150,
    _retry_stop_after_attempts_count=3,
    _retry_delay_max=6,
    _retry_stop_after_attempts_duration=60.0,
)


def _cfg():
    profile = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    return Config(profile=profile) if profile else Config()


def _new_connection():
    cfg = _cfg()
    host = cfg.host.replace("https://", "").rstrip("/")
    return sql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{config.WAREHOUSE_ID}",
        credentials_provider=lambda: cfg.authenticate,
        **_FAST_FAIL,
    )


def _conn():
    """Thread-local persistent connection, lazily (re)created."""
    c = getattr(_tl, "conn", None)
    if c is None:
        c = _tl.conn = _new_connection()
    return c


def _reset():
    c = getattr(_tl, "conn", None)
    if c is not None:
        try:
            c.close()
        except Exception:
            pass
    _tl.conn = None


def _run(sql_text):
    """Execute once on the pooled connection, reconnecting once on failure."""
    for attempt in (1, 2):
        try:
            cur = _conn().cursor()
            try:
                cur.execute(sql_text)
                cols = [d[0] for d in cur.description] if cur.description else []
                rows = cur.fetchall() if cols else []
                return pd.DataFrame([list(r) for r in rows], columns=cols)
            finally:
                cur.close()
        except Exception as e:  # noqa
            _reset()
            if attempt == 2:
                raise e
    return pd.DataFrame()


def query(sql_text: str, ttl: int = DEFAULT_TTL) -> pd.DataFrame:
    """Run a read query (cached). Returns empty DataFrame on any error."""
    global _down_until
    now = time.time()
    if ttl:
        with _cache_lock:
            hit = _cache.get(sql_text)
            if hit and now - hit[0] < ttl:
                return hit[1].copy()
    if now < _down_until:  # circuit open → instant fallback
        return pd.DataFrame()
    try:
        df = _run(sql_text)
        _down_until = 0.0
    except Exception as e:  # noqa
        _down_until = time.time() + _BREAKER_COOLDOWN
        print(f"[db.query] {type(e).__name__}: {str(e)[:140]} (fallback for {_BREAKER_COOLDOWN}s)")
        df = pd.DataFrame()
    if ttl and not df.empty:
        with _cache_lock:
            _cache[sql_text] = (now, df.copy())
    return df


def try_query(sql_text):
    """Like query() but surfaces the error instead of masking it as an empty result.
    Returns (DataFrame, error_str_or_None) so tool calls can distinguish a genuinely
    empty table from a failed query. Bypasses the cache/circuit-breaker on purpose."""
    try:
        return _run(sql_text), None
    except Exception as e:  # noqa
        return pd.DataFrame(), f"{type(e).__name__}: {str(e)[:200]}"


def scalar(sql_text, default=None, ttl: int = DEFAULT_TTL):
    df = query(sql_text, ttl=ttl)
    if df.empty or df.shape[1] == 0:
        return default
    val = df.iloc[0, 0]
    return default if val is None else val


def execute(sql_text: str) -> bool:
    """Run a write/DDL statement (no cache). Returns success bool."""
    global _down_until
    if time.time() < _down_until:
        return False
    try:
        _run(sql_text)
        _down_until = 0.0
        return True
    except Exception as e:  # noqa
        _down_until = time.time() + _BREAKER_COOLDOWN
        print(f"[db.execute] {type(e).__name__}: {str(e)[:140]}")
        return False


def health(ttl: int = 30) -> bool:
    return scalar("SELECT 1", default=None, ttl=ttl) == 1


def invalidate(prefix: str = None):
    """Drop cached results (optionally only those whose SQL contains `prefix`)."""
    with _cache_lock:
        if prefix is None:
            _cache.clear()
        else:
            for k in [k for k in _cache if prefix in k]:
                _cache.pop(k, None)


def log_audit_event(user, action, entity_type, entity_id,
                    before_json="", after_json="", agent_run_id=""):
    def esc(s):
        return str(s).replace("'", "''")
    sql_text = (
        f"INSERT INTO {config.FQ}.audit_trail SELECT "
        f"uuid(), current_timestamp(), '{esc(user)}', '{esc(action)}', "
        f"'{esc(entity_type)}', '{esc(entity_id)}', '{esc(before_json)}', "
        f"'{esc(after_json)}', '{esc(agent_run_id)}'"
    )
    return execute(sql_text)
