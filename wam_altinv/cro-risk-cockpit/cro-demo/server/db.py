"""
Databricks SQL connection for Global Risk Cockpit.
Uses the Statement Execution REST API to query Delta Lake tables.
Requires only the `requests` library (already in requirements.txt).
"""
import os
import json
import base64
import time
import urllib.request
import urllib.parse
from typing import Optional, Any

CATALOG      = "serverless_stable_suresh_catalog"
SCHEMA       = "global_risk_cockpit"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "cf2f0bfeff1b2c61")

IS_MOCK = False  # set True at startup when DB is unavailable

_token_cache: dict = {"token": "", "expires_at": 0.0}


def _get_host() -> str:
    host = os.environ.get(
        "DATABRICKS_HOST",
        "fevm-serverless-stable-suresh.cloud.databricks.com",
    )
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/")


def _get_token() -> str:
    global _token_cache
    now = time.time()
    if _token_cache["token"] and now < _token_cache["expires_at"]:
        return _token_cache["token"]

    # Tier 1: Databricks SDK — handles M2M OAuth, PAT, and CLI auth uniformly.
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        auth_headers = w.config.authenticate()
        bearer = auth_headers.get("Authorization", "")
        if bearer.startswith("Bearer "):
            token = bearer.replace("Bearer ", "")
            if token:
                _token_cache = {"token": token, "expires_at": now + 1800}
                return token
    except Exception as e:
        print(f"SDK auth failed: {e}")

    # Tier 2: Manual M2M OAuth (fallback if SDK is unavailable)
    host          = _get_host()
    client_id     = os.environ.get("DATABRICKS_CLIENT_ID", "")
    client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET", "")
    if client_id and client_secret:
        try:
            creds = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
            body  = urllib.parse.urlencode(
                {"grant_type": "client_credentials", "scope": "all-apis"}
            ).encode()
            req = urllib.request.Request(
                f"{host}/oidc/v1/token",
                data=body,
                headers={
                    "Authorization": f"Basic {creds}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                r     = json.loads(resp.read())
                token = r.get("access_token", "")
                if token:
                    _token_cache = {"token": token, "expires_at": now + 3000}
                    return token
        except Exception as e:
            print(f"M2M token failed: {e}")

    # Tier 3: Databricks CLI token (local dev only)
    try:
        import subprocess
        result = subprocess.run(
            ["databricks", "auth", "token", "--profile", "fevm-suresh"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            data  = json.loads(result.stdout)
            token = data.get("access_token") or data.get("token_value", "")
            if token:
                _token_cache = {"token": token, "expires_at": now + 3000}
                return token
    except Exception as e:
        print(f"CLI token fallback failed: {e}")

    return ""


def _coerce(value: Any, type_name: str) -> Any:
    """Coerce string values from JSON_ARRAY response to Python types."""
    if value is None:
        return None
    if type_name in ("LONG", "INT", "INTEGER", "BIGINT", "SMALLINT"):
        return int(value)
    if type_name in ("DOUBLE", "FLOAT", "DECIMAL"):
        return float(value)
    if type_name == "BOOLEAN":
        if isinstance(value, bool):
            return value
        return str(value).lower() in ("true", "1")
    return value


def sql(query: str, params: Optional[dict] = None) -> list:
    """
    Execute a SQL query against the Delta Lake warehouse.
    - query: SQL string with optional :param_name placeholders
    - params: dict of named parameter values
    Returns a list of dicts (one per row).
    """
    try:
        import requests as _req
    except ImportError as e:
        raise RuntimeError(f"requests package not available: {e}")

    host    = _get_host()
    token   = _get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    payload: dict = {
        "statement":   query,
        "warehouse_id": WAREHOUSE_ID,
        "catalog":     CATALOG,
        "schema":      SCHEMA,
        "wait_timeout": "50s",
        "format":      "JSON_ARRAY",
    }
    if params:
        payload["parameters"] = [
            {"name": k, "value": str(v), "type": "STRING"}
            for k, v in params.items()
        ]

    resp = _req.post(
        f"{host}/api/2.0/sql/statements/",
        headers=headers,
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()

    # Poll if still pending (shouldn't happen with 50s wait, but be safe)
    if data["status"]["state"] == "PENDING":
        stmt_id = data["statement_id"]
        for _ in range(20):
            time.sleep(3)
            pr = _req.get(f"{host}/api/2.0/sql/statements/{stmt_id}", headers=headers)
            pr.raise_for_status()
            data = pr.json()
            if data["status"]["state"] not in ("PENDING", "RUNNING"):
                break

    if data["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(f"SQL failed [{data['status']['state']}]: {data['status']}")

    columns  = data.get("manifest", {}).get("schema", {}).get("columns", [])
    col_info = [(c["name"], c.get("type_name", "STRING")) for c in columns]
    rows     = data.get("result", {}).get("data_array", []) or []

    return [
        {name: _coerce(row[i], type_name) for i, (name, type_name) in enumerate(col_info)}
        for row in rows
    ]


def sql_execute(query: str, params: Optional[dict] = None) -> None:
    """Execute a DML statement (INSERT, UPDATE, DELETE). Returns nothing."""
    sql(query, params)


def probe() -> bool:
    """Return True if warehouse is reachable."""
    try:
        sql(f"SELECT 1 AS ok")
        return True
    except Exception as e:
        print(f"DB probe failed: {e}")
        return False


# ── Legacy shims (used by app.py lifespan) ──────────────────────────────────
async def get_pool():
    """Async shim: test connectivity using probe()."""
    if not probe():
        raise RuntimeError("Databricks SQL warehouse unreachable")


async def get_pool_with_retry():
    """Async shim (legacy compat)."""
    await get_pool()


async def close_pool():
    pass  # No persistent connection to close
