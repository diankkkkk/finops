"""Lakebase (Postgres OLTP) connection pool with fresh-per-connection OAuth tokens.

Uses the provisioned-instance credential API:
    w.database.generate_database_credential(instance_names=[INSTANCE])
The pool refreshes tokens on connect/recycle. Reads degrade gracefully if the
Lakebase instance is unreachable so the demo never hard-fails.
"""
import os
import uuid
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import (
    get_workspace_client, get_pg_user, LAKEBASE_INSTANCE,
    PGDATABASE, PGPORT, PGSSLMODE,
)

_w = get_workspace_client()


def _resolve_host() -> str:
    host = os.environ.get("PGHOST")
    if host:
        return host
    inst = _w.database.get_database_instance(name=LAKEBASE_INSTANCE)
    return inst.read_write_dns


PGHOST = _resolve_host()
PGUSER = get_pg_user()


class OAuthConnection(psycopg.Connection):
    @classmethod
    def connect(cls, conninfo="", **kwargs):
        cred = _w.database.generate_database_credential(
            request_id=str(uuid.uuid4()), instance_names=[LAKEBASE_INSTANCE]
        )
        kwargs["password"] = cred.token
        return super().connect(conninfo, **kwargs)


pool = ConnectionPool(
    conninfo=(
        f"dbname={PGDATABASE} user={PGUSER} host={PGHOST} "
        f"port={PGPORT} sslmode={PGSSLMODE}"
    ),
    connection_class=OAuthConnection,
    min_size=1,
    max_size=8,
    max_lifetime=2700,  # recycle before the 1-hour OAuth token expiry
    open=False,
    kwargs={"row_factory": dict_row},
)


def query(sql: str, params=None):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


def execute(sql: str, params=None, returning=False):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            row = cur.fetchone() if returning else None
        conn.commit()
    return row
