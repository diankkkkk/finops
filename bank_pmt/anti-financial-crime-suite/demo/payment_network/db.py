"""Lakebase (Postgres) connection for the Payment Network scene — official Apps pattern.

Connection pool with a per-connection OAuth token (psycopg_pool + OAuthConnection). Works in
both modes:
  - Databricks App: WorkspaceClient() uses the app service principal; PGHOST/PGUSER/PGDATABASE
    come from app.yaml env (autoscaling Lakebase can't be attached as an app DB resource).
  - Local dev: WorkspaceClient(profile=$DATABRICKS_PROFILE); set PGHOST/PGUSER/PGDATABASE/
    ENDPOINT_NAME in the environment.

The Lakebase credential is minted via the REST API (POST /api/2.0/postgres/credentials) using the
caller's OAuth bearer, NOT the SDK's `w.postgres.*` helper — the app runtime's databricks-sdk is
older and lacks that attribute. Tokens are minted fresh per new/recycled connection; max_lifetime
recycles before the 1-hour token expiry, so no background refresh task is needed.
"""
from __future__ import annotations

import os

import psycopg
import requests
from psycopg_pool import ConnectionPool
from databricks.sdk import WorkspaceClient

IS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))
_w = WorkspaceClient() if IS_APP else WorkspaceClient(profile=os.environ.get("DATABRICKS_PROFILE", "afc"))

ENDPOINT_NAME = os.environ.get(
    "ENDPOINT_NAME", "projects/afc-screening-rt/branches/production/endpoints/primary"
)
PGDATABASE = os.environ.get("PGDATABASE", "afc_demo")
PGPORT     = os.environ.get("PGPORT", "5432")
PGSSLMODE  = os.environ.get("PGSSLMODE", "require")


def _workspace_host() -> str:
    host = os.environ.get("DATABRICKS_HOST") or _w.config.host
    return host if host.startswith("http") else f"https://{host}"


def _bearer_token() -> str:
    # SP OAuth in-app, U2M OAuth locally — both surface via config.authenticate().
    header = _w.config.authenticate()["Authorization"]
    return header.split(" ", 1)[1]


def _resolve_host() -> str:
    """The Lakebase host of the screening endpoint.

    Resolved from this scene's own ENDPOINT_NAME, NOT the ambient PGHOST: the app shares one process
    (and one env) with other Lakebase-backed scenes — the Agent Ledger's database binding injects a
    generic PGHOST pointing at a DIFFERENT instance. Reading that shared PGHOST would connect
    screening to the ledger host, where afc_demo does not exist. Deriving the host from ENDPOINT_NAME
    keeps the screening connection correct regardless of what else is bound, and portable across
    workspaces (no hardcoded host). PGHOST is honoured only when ENDPOINT_NAME is unset (standalone).
    """
    if ENDPOINT_NAME:
        # The host of the SAME endpoint the credential is minted for (ENDPOINT_NAME's branch); the
        # database (afc_demo) lives on this branch endpoint.
        branch = ENDPOINT_NAME.rsplit("/endpoints/", 1)[0]  # projects/<instance>/branches/<branch>
        resp = requests.get(
            f"{_workspace_host()}/api/2.0/postgres/{branch}/endpoints",
            headers={"Authorization": f"Bearer {_bearer_token()}"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        endpoints = data if isinstance(data, list) else data.get("endpoints", [])
        return endpoints[0]["status"]["hosts"]["host"]
    host = os.environ.get("PGHOST", "").strip()
    if host and not host.startswith("${"):
        return host
    raise RuntimeError("Cannot resolve the screening Lakebase host: set ENDPOINT_NAME or PGHOST")


def _resolve_user() -> str:
    """The Postgres role to connect as — always this app's own service principal.

    Uses DATABRICKS_CLIENT_ID (the SP client id the Apps runtime injects) rather than the ambient
    PGUSER, which a co-hosted scene's database binding may set for a different instance. Falls back
    to PGUSER, then the SDK client id, for standalone/local runs where DATABRICKS_CLIENT_ID is unset.
    """
    client_id = os.environ.get("DATABRICKS_CLIENT_ID")
    if client_id:
        return client_id
    user = os.environ.get("PGUSER", "").strip()
    if user and not user.startswith("${"):
        return user
    return _w.config.client_id


def _mint_lakebase_credential() -> str:
    resp = requests.post(
        f"{_workspace_host()}/api/2.0/postgres/credentials",
        headers={"Authorization": f"Bearer {_bearer_token()}"},
        json={"endpoint": ENDPOINT_NAME},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["token"]


class OAuthConnection(psycopg.Connection):
    """Mints a fresh Lakebase OAuth credential each time the pool opens a connection."""

    @classmethod
    def connect(cls, conninfo="", **kwargs):
        kwargs["password"] = _mint_lakebase_credential()
        return super().connect(conninfo, **kwargs)


_pool: ConnectionPool | None = None


def _get_pool() -> ConnectionPool:
    """Build the pool on first use, reading PGHOST/PGUSER lazily.

    Lazy on purpose: this module is imported when the shell app mounts the Screening scene, which
    happens even on deployments where the Lakebase env is not (yet) wired. Reading PGHOST/PGUSER at
    import would raise KeyError and crash the whole app's boot; deferring the read means a missing
    Lakebase config only fails the Screening data calls (surfaced as a 503), not every other scene.
    Also opens the pool here, so the scene works whether or not this module's lifespan is run (it is
    mounted in-process under the shell, whose lifespan does not open it).
    """
    global _pool
    if _pool is None:
        host = _resolve_host()
        user = _resolve_user()
        _pool = ConnectionPool(
            conninfo=f"dbname={PGDATABASE} user={user} host={host} port={PGPORT} sslmode={PGSSLMODE}",
            connection_class=OAuthConnection,
            min_size=1, max_size=10,
            max_lifetime=2700,   # 45 min — recycle before the 1-hour OAuth token expires
            open=False,
        )
        _pool.open()
    return _pool


def query(sql: str, params: tuple = ()) -> list[dict]:
    with _get_pool().connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
