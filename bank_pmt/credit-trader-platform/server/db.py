"""Lakebase Postgres query helper.

Local dev: uses the Databricks CLI to mint OAuth tokens for the configured
Lakebase Provisioned instance.
Databricks Apps: uses the SDK's `w.database.generate_database_credential` which
inherits the app's service-principal auth.

Connections are pooled via psycopg_pool; the pool is rebuilt before the OAuth
token expires (~1h TTL) so callers never see auth errors.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from typing import Any
from urllib.parse import quote_plus

from psycopg_pool import ConnectionPool

from .config import get_workspace_client, IS_DATABRICKS_APP

DB_INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "credit-trader-lb")
DB_NAME = os.environ.get("LAKEBASE_DATABASE", "credit_trader")
DB_HOST = os.environ.get("LAKEBASE_HOST")
DB_USER = os.environ.get("LAKEBASE_USER")

# Refresh OAuth token slightly before its 1h expiry.
_TOKEN_TTL_SECONDS = 50 * 60

_lock = threading.Lock()
_pool: ConnectionPool | None = None
_pool_created_at: float = 0.0
_host: str | None = None
_user: str | None = None


def _databricks_cli(args: list[str]) -> Any:
    profile = os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc")
    cmd = ["databricks", *args, "--profile", profile, "--output", "json"]
    out = subprocess.check_output(cmd, text=True)
    return json.loads(out)


def _resolve_host() -> str:
    if DB_HOST:
        return DB_HOST
    if IS_DATABRICKS_APP:
        h = os.environ.get("DATABASE_HOST")
        if not h:
            raise RuntimeError("LAKEBASE_HOST/DATABASE_HOST not set in Apps runtime")
        return h
    instances = _databricks_cli(["database", "list-database-instances"])
    for inst in instances:
        if inst.get("name") == DB_INSTANCE:
            return inst["read_write_dns"]
    raise RuntimeError(f"Lakebase instance '{DB_INSTANCE}' not found")


def _resolve_user() -> str:
    if DB_USER:
        return DB_USER
    if IS_DATABRICKS_APP:
        return get_workspace_client().current_user.me().user_name
    me = _databricks_cli(["current-user", "me"])
    return me["userName"]


def _generate_token() -> str:
    if IS_DATABRICKS_APP:
        w = get_workspace_client()
        # Newer SDKs expose `w.database`. Fall back to a raw API call if not.
        if hasattr(w, "database"):
            cred = w.database.generate_database_credential(
                instance_names=[DB_INSTANCE],
                request_id=str(uuid.uuid4()),
            )
            return cred.token  # type: ignore[union-attr]
        return _generate_token_rest(w)
    cred = _databricks_cli(
        [
            "database",
            "generate-database-credential",
            "--json",
            json.dumps({"instance_names": [DB_INSTANCE], "request_id": str(uuid.uuid4())}),
        ]
    )
    return cred["token"]


def _generate_token_rest(w: Any) -> str:
    """Fallback: call the credential endpoint directly via the SDK's auth."""
    import urllib.request

    host = w.config.host.rstrip("/")
    auth = w.config.authenticate()
    body = json.dumps(
        {"instance_names": [DB_INSTANCE], "request_id": str(uuid.uuid4())}
    ).encode()
    req = urllib.request.Request(
        url=f"{host}/api/2.0/database/credentials",
        data=body,
        method="POST",
        headers={
            "Authorization": auth["Authorization"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode())["token"]


def _build_pool() -> ConnectionPool:
    global _host, _user
    if _host is None:
        _host = _resolve_host()
    if _user is None:
        _user = _resolve_user()
    token = _generate_token()
    conninfo = (
        f"host={_host} port=5432 dbname={DB_NAME} "
        f"user={_user} password={quote_plus(token)} sslmode=require"
    )
    return ConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=8,
        timeout=10,
        kwargs={"autocommit": True},
    )


def _get_pool() -> ConnectionPool:
    global _pool, _pool_created_at
    with _lock:
        now = time.time()
        if _pool is None or now - _pool_created_at > _TOKEN_TTL_SECONDS:
            if _pool is not None:
                try:
                    _pool.close()
                except Exception:
                    pass
            _pool = _build_pool()
            _pool_created_at = now
        return _pool


def query(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Execute a SELECT and return rows as a list of dicts."""
    pool = _get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
            return [dict(zip(cols, row)) for row in rows]
