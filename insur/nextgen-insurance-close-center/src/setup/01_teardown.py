# Databricks notebook source
# DBTITLE 1,Header
# MAGIC %md
# MAGIC # NextGen Life — Teardown
# MAGIC Idempotent. Safe to re-run even if objects have already been removed.
# MAGIC
# MAGIC **Steps:**
# MAGIC 1. Drop all tables/views in the target schema
# MAGIC 2. Revoke app SP grants (best-effort)
# MAGIC 3. Optionally drop the schema itself (`drop_schema=true`)

# COMMAND ----------

# DBTITLE 1,Parameters
dbutils.widgets.text("catalog",      "the-premiums_catalog", "Target catalog")
dbutils.widgets.text("schema",       "close_demo",           "Target schema")
dbutils.widgets.text("warehouse_id", "092eec37d1de3b03",     "SQL Warehouse ID")
dbutils.widgets.text("app_name",     "next-gen-life-github", "App name (for SP revoke)")
dbutils.widgets.dropdown("drop_schema", "false", ["true", "false"], "Drop schema after clearing?")

CATALOG      = dbutils.widgets.get("catalog")
SCHEMA       = dbutils.widgets.get("schema")
WAREHOUSE_ID = dbutils.widgets.get("warehouse_id")
APP_NAME     = dbutils.widgets.get("app_name")
DROP_SCHEMA  = dbutils.widgets.get("drop_schema").lower() == "true"

print(f"Teardown target: `{CATALOG}`.{SCHEMA}  drop_schema={DROP_SCHEMA}")

# COMMAND ----------

# DBTITLE 1,Helpers
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

w = WorkspaceClient()

def run_sql(stmt: str, label: str = "") -> bool:
    """Execute SQL via Statement Execution API. Returns True on success."""
    try:
        resp = w.statement_execution.execute_statement(
            warehouse_id=WAREHOUSE_ID, statement=stmt, wait_timeout="30s"
        )
        ok = resp.status.state == StatementState.SUCCEEDED
        icon = "\u2713" if ok else "\u2717"
        print(f"  {icon} {label or stmt[:80]}")
        if not ok and resp.status.error:
            print(f"      {resp.status.error.message}")
        return ok
    except Exception as e:
        print(f"  \u2717 {label or stmt[:80]} \u2192 {e}")
        return False

def list_tables_in_schema() -> list:
    """Return list of table/view names in the target schema (empty list if schema gone)."""
    try:
        return [t.name for t in w.tables.list(catalog_name=CATALOG, schema_name=SCHEMA)]
    except Exception:
        return []

# COMMAND ----------

# DBTITLE 1,Step 1 — Drop all tables and views
print("\n=== Step 1: Drop tables & views ===")

objects = list_tables_in_schema()
if not objects:
    print("  (schema is empty or does not exist — nothing to drop)")
else:
    print(f"  Found {len(objects)} objects to drop")
    for name in objects:
        # DROP TABLE IF NOT EXISTS handles both tables and views safely
        # Try view first (cheaper metadata check), then table
        run_sql(
            f"DROP VIEW IF EXISTS `{CATALOG}`.{SCHEMA}.{name}",
            f"DROP VIEW {name}"
        )
        run_sql(
            f"DROP TABLE IF EXISTS `{CATALOG}`.{SCHEMA}.{name}",
            f"DROP TABLE {name}"
        )

# Verify
remaining = list_tables_in_schema()
if remaining:
    print(f"  \u26a0 {len(remaining)} objects still remain: {remaining}")
else:
    print("  \u2713 Schema is empty")

# COMMAND ----------

# DBTITLE 1,Step 2 — Revoke app SP grants (best-effort)
print("\n=== Step 2: Revoke SP grants (best-effort) ===")
try:
    app = w.apps.get(APP_NAME)
    sp  = app.service_principal_client_id
    print(f"  App SP client_id: {sp}")

    for stmt, label in [
        (f"REVOKE SELECT     ON SCHEMA  `{CATALOG}`.{SCHEMA} FROM `{sp}`", "REVOKE SELECT"),
        (f"REVOKE USE SCHEMA ON SCHEMA  `{CATALOG}`.{SCHEMA} FROM `{sp}`", "REVOKE USE SCHEMA"),
        (f"REVOKE USE CATALOG ON CATALOG `{CATALOG}` FROM `{sp}`",         "REVOKE USE CATALOG"),
    ]:
        run_sql(stmt, label)

except Exception as e:
    print(f"  Skipped SP revoke: {e}")
    print(f"  (App may not exist yet or SP already cleaned up)")

# COMMAND ----------

# DBTITLE 1,Step 3 — Optionally drop schema
print("\n=== Step 3: Drop schema ===")
if DROP_SCHEMA:
    run_sql(
        f"DROP SCHEMA IF EXISTS `{CATALOG}`.{SCHEMA} CASCADE",
        f"DROP SCHEMA {CATALOG}.{SCHEMA} CASCADE"
    )
else:
    print("  Skipped (drop_schema=false). Schema preserved for next setup run.")

print("\n=== Teardown complete ===")