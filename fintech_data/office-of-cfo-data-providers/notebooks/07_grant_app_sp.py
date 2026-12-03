# Databricks notebook source
# MAGIC %md
# MAGIC # Grant office-of-cfo-data-providers App SP (UC gold/bronze tables + Lakebase Postgres)
# MAGIC
# MAGIC Runs at the tail of the data setup job. Notebooks 02-04 retrain ML models
# MAGIC with `mode("overwrite").option("overwriteSchema", "true")` which drops and
# MAGIC recreates the `_scores` / `_forecast` tables — UC grants don't survive
# MAGIC schema replacement, so the app SP loses SELECT on those tables and the
# MAGIC frontend tables silently empty.
# MAGIC
# MAGIC This notebook re-grants after each rebuild so the app keeps working. It grants:
# MAGIC - **UC**: USE CATALOG + USE SCHEMA (destroyed when teardown drops schemas `CASCADE`)
# MAGIC   plus table-level SELECT on the gold/bronze tables the app reads.
# MAGIC - **Lakebase Postgres**: a `SERVICE_PRINCIPAL` role for the app SP on the
# MAGIC   Lakebase Autoscaling project, plus USAGE/DML on the `beacon_cfo` schema. Apps
# MAGIC   cannot bind an Autoscaling project as a resource, so the SP authenticates via
# MAGIC   OAuth and needs an explicit Postgres role — this is what makes the pricing
# MAGIC   approval workflow endpoints work.

# COMMAND ----------

# MAGIC %pip install -q --upgrade "psycopg[binary]" "databricks-sdk>=0.81.0"
# MAGIC %restart_python

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
dbutils.widgets.text("app_name", "office-of-cfo-data-providers")
dbutils.widgets.text("lakebase_instance", "beacon-cfo-pulse-db")
dbutils.widgets.text("pg_schema", "beacon_cfo")
# Optional override; if blank, the SP is looked up from the deployed app (preferred).
dbutils.widgets.text("app_sp_id", "")

CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")
BRONZE = dbutils.widgets.get("bronze_schema")
APP_NAME = dbutils.widgets.get("app_name")
INSTANCE_NAME = dbutils.widgets.get("lakebase_instance")
PG_SCHEMA = dbutils.widgets.get("pg_schema")

# Resolve the app's service principal dynamically — the app SP changes across
# (re)deploys, so hardcoding an ID silently grants the wrong principal and the app
# gets INSUFFICIENT_PERMISSIONS. Prefer the live app's SP; fall back to an explicit override.
from databricks.sdk import WorkspaceClient
w = WorkspaceClient()

SP = dbutils.widgets.get("app_sp_id").strip()
if not SP:
    app = w.apps.get(name=APP_NAME)
    SP = app.service_principal_client_id
    print(f"resolved app SP from '{APP_NAME}': {SP}")
else:
    print(f"using provided app_sp_id: {SP}")

GOLD_TABLES = [
    "product_pl_monthly", "product_tco_monthly", "product_cost_detail_monthly",
    "fpa_expense_monthly", "revenue_assurance_monthly", "support_cost_client_monthly",
    "usage_vs_entitlement", "client_profitability",
    "vendor_margin_attribution", "overage_anomaly_scores",
    "client_propensity_scores", "vendor_cost_forecast",
    "genie_product_pl", "genie_usage_revenue", "genie_renewal_strategy",
    "fpa_ai_insights", "client_ai_recommendations",
]

BRONZE_TABLES = [
    "product_catalog", "client_master", "contracts_clm", "entitlements",
    "api_gateway_logs", "vendor_content_costs", "gl_revenue", "cloud_costs",
]

# COMMAND ----------

# Schema-level access first: the SP needs USE CATALOG + USE SCHEMA to resolve any table.
# These grants are dropped when teardown removes the schemas CASCADE, so re-granting them here
# is what makes a teardown -> rebuild cycle leave the app working.
for stmt in (
    f"GRANT USE CATALOG ON CATALOG `{CATALOG}` TO `{SP}`",
    f"GRANT USE SCHEMA ON SCHEMA `{CATALOG}`.`{GOLD}` TO `{SP}`",
    f"GRANT USE SCHEMA ON SCHEMA `{CATALOG}`.`{BRONZE}` TO `{SP}`",
):
    try:
        spark.sql(stmt)
        print(f"  ✓ {stmt.split('TO')[0].strip()}")
    except Exception as e:
        print(f"  ! {stmt.split('TO')[0].strip()}: {e}")

# COMMAND ----------

for t in GOLD_TABLES:
    try:
        spark.sql(f"GRANT SELECT ON TABLE `{CATALOG}`.`{GOLD}`.`{t}` TO `{SP}`")
        print(f"  ✓ {GOLD}.{t}")
    except Exception as e:
        print(f"  ! {GOLD}.{t}: {e}")

for t in BRONZE_TABLES:
    try:
        spark.sql(f"GRANT SELECT ON TABLE `{CATALOG}`.`{BRONZE}`.`{t}` TO `{SP}`")
        print(f"  ✓ {BRONZE}.{t}")
    except Exception as e:
        print(f"  ! {BRONZE}.{t}: {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Lakebase Postgres access for the app SP
# MAGIC
# MAGIC The app connects to the Lakebase **Autoscaling** project via OAuth as its service
# MAGIC principal. That SP needs (1) a Postgres role on the project and (2) privileges on
# MAGIC the `beacon_cfo` schema seeded by `06_setup_lakebase.py`. Both steps are idempotent.

# COMMAND ----------

import socket
import psycopg
from databricks.sdk.service import postgres as pg

BRANCH = f"projects/{INSTANCE_NAME}/branches/production"
ENDPOINT = f"{BRANCH}/endpoints/primary"

# 1) Create a SERVICE_PRINCIPAL Postgres role for the app SP (idempotent).
#    role_id must match ^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$ — the SP client_id starts with a
#    digit, so use a descriptive role_id and carry the client_id in postgres_role.
role_id = "app-" + APP_NAME.replace("_", "-").lower()
try:
    w.postgres.create_role(
        parent=BRANCH,
        role_id=role_id,
        role=pg.Role(spec=pg.RoleRoleSpec(
            identity_type=pg.RoleIdentityType.SERVICE_PRINCIPAL,
            postgres_role=SP,
            auth_method=pg.RoleAuthMethod.LAKEBASE_OAUTH_V1,
        )),
    ).wait()
    print(f"  ✓ created Postgres role '{role_id}' for SP {SP}")
except Exception as e:
    # Already exists / concurrent create → fine; anything else is surfaced but non-fatal.
    print(f"  · Postgres role '{role_id}' not created ({type(e).__name__}: {str(e)[:120]}) — assuming it exists")

# 2) Connect as the current user (schema owner) and grant the SP role privileges on beacon_cfo.
ep = w.postgres.get_endpoint(name=ENDPOINT)
host = ep.status.hosts.host
cred = w.postgres.generate_database_credential(endpoint=ENDPOINT)
me = w.current_user.me()
pg_user = me.user_name if me.user_name else me.display_name
conn_str = (
    f"host={host} hostaddr={socket.gethostbyname(host)} port=5432 dbname=databricks_postgres "
    f"user={pg_user} password={cred.token} sslmode=require"
)

grants = [
    f'GRANT USAGE ON SCHEMA {PG_SCHEMA} TO "{SP}"',
    f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {PG_SCHEMA} TO "{SP}"',
    f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {PG_SCHEMA} TO "{SP}"',
    f'ALTER DEFAULT PRIVILEGES IN SCHEMA {PG_SCHEMA} GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{SP}"',
]
with psycopg.connect(conn_str, autocommit=True, connect_timeout=30) as conn:
    with conn.cursor() as cur:
        for g in grants:
            cur.execute(g)
            print(f"  ✓ {g[:70]}")

# COMMAND ----------

dbutils.notebook.exit(
    f"OK: granted UC (USE CATALOG + USE SCHEMA, SELECT on "
    f"{len(GOLD_TABLES)+len(BRONZE_TABLES)} tables) and Lakebase Postgres "
    f"(role + {PG_SCHEMA} privileges) to app SP {SP}")
