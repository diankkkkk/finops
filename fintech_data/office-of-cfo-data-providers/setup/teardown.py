# Databricks notebook source
# MAGIC %md
# MAGIC # Teardown — Beacon CFO Pulse
# MAGIC
# MAGIC Removes every **data-plane** object the setup job creates, so the demo can be rebuilt from
# MAGIC zero. Idempotent and safe to re-run (all drops are `IF EXISTS`; a missing Lakebase instance is
# MAGIC tolerated). No manual steps.
# MAGIC
# MAGIC **What this drops** (everything `00`–`08` create):
# MAGIC - The 4 UC schemas (`bronze`, `silver`, `gold`, `audit`) — `CASCADE`, so all tables, views,
# MAGIC   the `cost_feeds` volume, and the 3 registered UC models under them go with them.
# MAGIC - The `beacon_cfo` schema inside the Lakebase Postgres instance.
# MAGIC
# MAGIC **What this does NOT drop** (managed elsewhere — see `MANUAL_DEPLOY.md`):
# MAGIC - The job / DLT pipeline / app → removed with `databricks bundle destroy`.
# MAGIC - The catalog itself (shared, user-owned) and the Lakebase **instance** (a manual prerequisite).
# MAGIC - The 3 Genie spaces (created manually; delete in the UI if desired).
# MAGIC
# MAGIC Run order to rebuild: `databricks bundle destroy` → (this teardown) → `databricks bundle deploy`
# MAGIC → `databricks bundle run beacon_data_setup`.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
dbutils.widgets.text("silver_schema", "beacon_silver")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("audit_schema", "beacon_audit")
dbutils.widgets.text("lakebase_instance", "beacon-cfo-pulse-db")
dbutils.widgets.text("lakebase_pg_schema", "beacon_cfo")

CATALOG = dbutils.widgets.get("catalog")
SCHEMAS = [dbutils.widgets.get(w) for w in
           ("bronze_schema", "silver_schema", "gold_schema", "audit_schema")]
LAKEBASE_INSTANCE = dbutils.widgets.get("lakebase_instance")
PG_SCHEMA = dbutils.widgets.get("lakebase_pg_schema")

print(f"catalog: {CATALOG}")
print(f"schemas to drop: {SCHEMAS}")
print(f"lakebase: {LAKEBASE_INSTANCE} schema {PG_SCHEMA}")

# COMMAND ----------

# MAGIC %md ## 1. Drop UC schemas (CASCADE → tables, views, volumes, registered models)

# COMMAND ----------

for schema in SCHEMAS:
    spark.sql(f"DROP SCHEMA IF EXISTS `{CATALOG}`.`{schema}` CASCADE")
    print(f"  dropped  {CATALOG}.{schema}")

# Verify nothing beacon_* remains
remaining = [r["databaseName"] for r in
             spark.sql(f"SHOW SCHEMAS IN `{CATALOG}` LIKE 'beacon_*'").collect()]
print(f"remaining beacon_* schemas: {remaining or 'none'}")

# COMMAND ----------

# MAGIC %md ## 2. Drop the Lakebase Postgres schema
# MAGIC Tolerates a missing/stopped instance (nothing to clean up in that case).

# COMMAND ----------

try:
    import uuid
    import psycopg  # available in the ml_env; falls back gracefully if absent
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    # Lakebase Autoscaling (Database Projects) — uses w.postgres, not w.database.
    endpoint = f"projects/{LAKEBASE_INSTANCE}/branches/production/endpoints/primary"
    ep = w.postgres.get_endpoint(name=endpoint)
    cred = w.postgres.generate_database_credential(endpoint=endpoint)
    me = w.current_user.me()
    pg_user = me.user_name if me.user_name else me.display_name
    conn_str = (f"host={ep.status.hosts.host} port=5432 dbname=databricks_postgres "
                f"user={pg_user} password={cred.token} sslmode=require")
    with psycopg.connect(conn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(f"DROP SCHEMA IF EXISTS {PG_SCHEMA} CASCADE;")
    print(f"  dropped Lakebase schema {PG_SCHEMA} on {LAKEBASE_INSTANCE}")
except Exception as e:
    print(f"  (skipped Lakebase teardown: {type(e).__name__}: {e})")

# COMMAND ----------

dbutils.notebook.exit(
    f"OK: torn down beacon_* schemas in {CATALOG} + Lakebase {PG_SCHEMA}. "
    "Run `databricks bundle destroy` to remove the job/pipeline/app.")
