# Databricks notebook source
# MAGIC %md
# MAGIC # Credit Trader — Lakebase Seed (Bundle Job)
# MAGIC
# MAGIC Runs in-workspace as a serverless notebook job. Uses the Databricks SDK
# MAGIC for OAuth (no CLI). Seeds the Lakebase `credit_trader` database with
# MAGIC synthetic clients, dealers, securities, RFQs, trades, briefings, citations.

# COMMAND ----------

# MAGIC %pip install -q 'psycopg[binary]>=3.2.0'
# COMMAND ----------
dbutils.library.restartPython()  # noqa: F821

# COMMAND ----------
import os
import random
import sys
from pathlib import Path

import psycopg
from psycopg import sql as _sql
from databricks.sdk import WorkspaceClient

ROOT = Path("/Workspace") / os.environ.get("BUNDLE_ROOT", "")
# When run from a bundle, the notebook's working directory is the bundle root;
# `data/builders.py` is one level up from `scripts/`.
for candidate in [Path("/Workspace") / os.environ.get("BUNDLE_ROOT", ""), Path("..").resolve(), Path(".").resolve()]:
    data_dir = candidate / "data"
    if data_dir.exists():
        sys.path.insert(0, str(data_dir))
        break

from builders import (  # type: ignore[import-not-found]
    CLIENTS, DEALERS, build_securities, build_rfqs, build_trades,
    build_briefings, build_citations,
)

# COMMAND ----------
# Parameters (override via job parameters or widgets)
dbutils.widgets.text("project", "credit-trader")  # noqa: F821
dbutils.widgets.text("branch", "production")  # noqa: F821
dbutils.widgets.text("endpoint", "primary")  # noqa: F821
dbutils.widgets.text("database", "credit_trader")  # noqa: F821
dbutils.widgets.text("num_rfqs", "4000")  # noqa: F821
dbutils.widgets.text("num_clients", "40")  # noqa: F821
dbutils.widgets.text("num_dealers", "18")  # noqa: F821
dbutils.widgets.text("num_securities", "250")  # noqa: F821
dbutils.widgets.text("seed", "42")  # noqa: F821

PROJECT = dbutils.widgets.get("project")  # noqa: F821
BRANCH = dbutils.widgets.get("branch")  # noqa: F821
ENDPOINT = dbutils.widgets.get("endpoint")  # noqa: F821
DATABASE = dbutils.widgets.get("database")  # noqa: F821
NUM_RFQS = int(dbutils.widgets.get("num_rfqs"))  # noqa: F821
NUM_CLIENTS = int(dbutils.widgets.get("num_clients"))  # noqa: F821
NUM_DEALERS = int(dbutils.widgets.get("num_dealers"))  # noqa: F821
NUM_SECURITIES = int(dbutils.widgets.get("num_securities"))  # noqa: F821
SEED = int(dbutils.widgets.get("seed"))  # noqa: F821

random.seed(SEED)

# COMMAND ----------
# SDK-based auth (no CLI) — REST calls against /api/2.0/postgres
w = WorkspaceClient()
api = w.api_client

branch_path = f"projects/{PROJECT}/branches/{BRANCH}"
endpoint_path = f"{branch_path}/endpoints/{ENDPOINT}"

endpoints = api.do("GET", f"/api/2.0/postgres/{branch_path}/endpoints")
ep_list = endpoints if isinstance(endpoints, list) else endpoints.get("endpoints", [])
if not ep_list:
    raise RuntimeError(f"No endpoints found under {branch_path}")
HOST = ep_list[0]["status"]["hosts"]["host"]

cred = api.do("POST", f"/api/2.0/postgres/{endpoint_path}/generate-database-credential")
TOKEN = cred["token"]
USER = w.current_user.me().user_name

print(f"Host: {HOST}")
print(f"User: {USER}")

# COMMAND ----------
def connect(dbname: str):
    return psycopg.connect(
        host=HOST, port=5432, dbname=dbname, user=USER,
        password=TOKEN, sslmode="require",
    )

# Ensure database exists
with connect("postgres") as conn:
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,))
        if cur.fetchone():
            print(f"Database '{DATABASE}' already exists")
        else:
            cur.execute(_sql.SQL("CREATE DATABASE {}").format(_sql.Identifier(DATABASE)))
            print(f"Created database '{DATABASE}'")

# Run schema DDL
schema_path = Path("data") / "schema_pg.sql"
if not schema_path.exists():
    schema_path = Path("/Workspace") / os.environ.get("BUNDLE_ROOT", "") / "data" / "schema_pg.sql"
ddl = schema_path.read_text()
with connect(DATABASE) as conn:
    with conn.cursor() as cur:
        cur.execute(ddl)
    conn.commit()
print("Schema applied")

# COMMAND ----------
# Build synthetic data
clients_data = [
    {"id": i + 1, "name": n, "segment": s, "region": r, "tier": t}
    for i, (n, s, r, t) in enumerate(CLIENTS[:NUM_CLIENTS])
]
dealers_data = [
    {"id": i + 1, "name": n, "region": r}
    for i, (n, r) in enumerate(DEALERS[:NUM_DEALERS])
]
securities = build_securities(NUM_SECURITIES)
rfqs = build_rfqs(NUM_RFQS, clients_data, dealers_data, securities)
trades = build_trades(rfqs)
briefings = build_briefings()
citations = build_citations()
print(f"Built: {len(clients_data)} clients, {len(dealers_data)} dealers, "
      f"{len(securities)} securities, {len(rfqs)} RFQs, {len(trades)} trades")

# COMMAND ----------
def insert_many(conn, table, columns, rows):
    if not rows:
        return
    placeholders = ", ".join(["%s"] * len(columns))
    cols_sql = ", ".join(f'"{c}"' for c in columns)
    stmt = f"INSERT INTO {table} ({cols_sql}) VALUES ({placeholders})"
    with conn.cursor() as cur:
        cur.executemany(stmt, [tuple(r.get(c) for c in columns) for r in rows])
    print(f"  {table}: {len(rows)} rows")


with connect(DATABASE) as conn:
    with conn.cursor() as cur:
        cur.execute("TRUNCATE clients, dealers, securities, rfqs, trades, briefings, citations RESTART IDENTITY CASCADE")
    insert_many(conn, "clients", ["id", "name", "segment", "region", "tier"], clients_data)
    insert_many(conn, "dealers", ["id", "name", "region"], dealers_data)
    insert_many(conn, "securities",
                ["cusip", "issuer", "security_name", "sector", "rating_bucket",
                 "rating", "coupon", "maturity_years", "product_type"], securities)
    insert_many(conn, "rfqs",
                ["id", "rfq_id", "trade_date", "client_id", "dealer_id", "cusip",
                 "security_name", "side", "notional", "quoted_spread_bps", "status",
                 "trader_name", "product_category", "venue", "rating_bucket", "sector"], rfqs)
    insert_many(conn, "trades",
                ["id", "rfq_id_fk", "trade_date", "cusip", "side", "notional",
                 "exec_spread_bps", "pnl_bps"], trades)
    insert_many(conn, "briefings",
                ["id", "persona", "briefing_date", "headline", "body", "generated_at"], briefings)
    insert_many(conn, "citations",
                ["id", "source", "ref_id", "snippet", "venue"], citations)
    conn.commit()

print("\n[OK] Lakebase seed complete.")
