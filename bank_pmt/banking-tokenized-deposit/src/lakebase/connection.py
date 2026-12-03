"""Lakebase (managed PostgreSQL) connection for Atlas Global Bank operational state.

Fresh-per-connection OAuth tokens via the provisioned-instance credential API:
    w.database.generate_database_credential(instance_names=[INSTANCE])
Works both inside a Databricks App (service-principal identity) and locally
(CLI profile). The app imports `pool` / `query` / `execute` from here.
"""
import os
import uuid
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from databricks.sdk import WorkspaceClient

LAKEBASE_INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "cfo-treasury-tokens-db")
PGDATABASE = os.environ.get("PGDATABASE", "atlas_control_tower")
PGPORT = os.environ.get("PGPORT", "5432")
PGSSLMODE = os.environ.get("PGSSLMODE", "require")
IS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))


def _client() -> WorkspaceClient:
    if IS_APP:
        return WorkspaceClient()
    return WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo"))


_w = _client()


def _host() -> str:
    h = os.environ.get("PGHOST")
    if h:
        return h
    return _w.database.get_database_instance(name=LAKEBASE_INSTANCE).read_write_dns


def _user() -> str:
    u = os.environ.get("PGUSER")
    if u:
        return u
    return _w.current_user.me().user_name


PGHOST = _host()
PGUSER = _user()


class OAuthConnection(psycopg.Connection):
    @classmethod
    def connect(cls, conninfo="", **kwargs):
        cred = _w.database.generate_database_credential(
            request_id=str(uuid.uuid4()), instance_names=[LAKEBASE_INSTANCE]
        )
        kwargs["password"] = cred.token
        return super().connect(conninfo, **kwargs)


pool = ConnectionPool(
    conninfo=(f"dbname={PGDATABASE} user={PGUSER} host={PGHOST} "
              f"port={PGPORT} sslmode={PGSSLMODE}"),
    connection_class=OAuthConnection,
    min_size=1, max_size=8,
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
