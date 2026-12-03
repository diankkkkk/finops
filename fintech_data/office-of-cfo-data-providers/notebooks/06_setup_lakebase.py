# Databricks notebook source
# MAGIC %md
# MAGIC # Setup Lakebase Postgres for Beacon CFO Pulse
# MAGIC
# MAGIC One-off bootstrap that:
# MAGIC 1. Connects to the `beacon-cfo-pulse-db` Lakebase instance
# MAGIC 2. Runs DDL (`lakebase/01_ddl.sql`) — schema + table
# MAGIC 3. Seeds curated pending approvals (`lakebase/02_seed.sql`), including the
# MAGIC    Stratus Asset Management Group anchor cases for the demo

# COMMAND ----------

# MAGIC %pip install -q --upgrade "psycopg[binary]" "databricks-sdk>=0.81.0"
# MAGIC %restart_python

# COMMAND ----------

import os, uuid
import psycopg
from databricks.sdk import WorkspaceClient

# Parameters (defaults keep the notebook runnable interactively; the job passes bundle vars).
dbutils.widgets.text("lakebase_instance", "beacon-cfo-pulse-db")
dbutils.widgets.text("bundle_root", "")  # ${workspace.file_path} when run from the bundle

INSTANCE_NAME = dbutils.widgets.get("lakebase_instance")
BUNDLE_ROOT = dbutils.widgets.get("bundle_root")
DDL_PATH  = "../lakebase/01_ddl.sql"
SEED_PATH = "../lakebase/02_seed.sql"

# COMMAND ----------

w = WorkspaceClient()

# Lakebase Autoscaling (Database Projects) — uses w.postgres, not w.database.
# The instance name doubles as the project id; the default branch is `production`
# and its read/write compute endpoint is `primary`.
BRANCH = f"projects/{INSTANCE_NAME}/branches/production"
ENDPOINT = f"{BRANCH}/endpoints/primary"

ep = w.postgres.get_endpoint(name=ENDPOINT)
host = ep.status.hosts.host
print(f"state: {ep.status.current_state}, host: {host}")

# Generate a short-lived OAuth token (1-hour expiry) scoped to the endpoint
cred = w.postgres.generate_database_credential(endpoint=ENDPOINT)
print(f"credential issued (length={len(cred.token)})")

# COMMAND ----------

# Connect as the current user (works for both human and SP identities)
me = w.current_user.me()
pg_user = me.user_name if me.user_name else me.display_name
print(f"pg user: {pg_user}")

conn_str = (
    f"host={host} port=5432 dbname=databricks_postgres "
    f"user={pg_user} password={cred.token} sslmode=require"
)

# COMMAND ----------

# Read SQL files (resolve absolute paths in workspace context)
def read_sql(rel: str) -> str:
    # In bundle deployment, notebooks live at <bundle_root>/files/notebooks/ and SQL files at
    # <bundle_root>/files/lakebase/. bundle_root is passed as ${workspace.file_path}; fall back to
    # a relative path for interactive runs.
    candidates = [rel]
    if BUNDLE_ROOT:
        candidates.append(rel.replace("../", f"{BUNDLE_ROOT}/"))
    for p in candidates:
        try:
            with open(p) as f:
                return f.read()
        except FileNotFoundError:
            continue
    raise FileNotFoundError(f"Could not locate {rel}")

ddl_sql  = read_sql(DDL_PATH)
seed_sql = read_sql(SEED_PATH)
print(f"ddl: {len(ddl_sql)} chars, seed: {len(seed_sql)} chars")

# COMMAND ----------

# Run DDL then seed in a single connection
with psycopg.connect(conn_str, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute(ddl_sql)
        print("✓ DDL applied")
        cur.execute(seed_sql)
        print("✓ Seed applied")
        cur.execute("SELECT COUNT(*), SUM(CASE WHEN decision='pending' THEN 1 ELSE 0 END) FROM beacon_cfo.pricing_approval_workflow;")
        total, pending = cur.fetchone()
        print(f"  rows: {total} total, {pending} pending")

# COMMAND ----------

dbutils.notebook.exit(f"OK: Lakebase {INSTANCE_NAME} schema beacon_cfo seeded")
