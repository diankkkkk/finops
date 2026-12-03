# Databricks notebook source
# MAGIC %md
# MAGIC # 99 - Teardown
# MAGIC
# MAGIC Removes everything the **setup job** created that `databricks bundle destroy`
# MAGIC does **not** manage, so the demo can be rebuilt from zero and
# MAGIC `setup → teardown → setup` ends in a clean, working state.
# MAGIC
# MAGIC What this notebook removes (all idempotent — safe to re-run):
# MAGIC 1. The **Genie Space** (id read from `_app_config` before the tables go).
# MAGIC 2. The two **Vector Search indexes** `employees_vsi` / `documents_vsi`.
# MAGIC 3. The **Vector Search endpoint** — only when `drop_endpoint=true` AND the
# MAGIC    endpoint is not a shared/protected one (so a shared endpoint is never
# MAGIC    deleted out from under other demos).
# MAGIC 4. Every **table/view** in the demo schema (seed tables, `employees_reserved`,
# MAGIC    `_app_config`, and any index securables), leaving an empty schema so the
# MAGIC    bundle can drop it cleanly.
# MAGIC
# MAGIC ### Full teardown order
# MAGIC ```
# MAGIC databricks bundle run teardown_pipeline -t dev   # this notebook: Genie + VS + tables
# MAGIC databricks bundle destroy               -t dev   # app, job, dashboard, schema, volume
# MAGIC ```
# MAGIC Run this notebook **before** `bundle destroy` (destroy deletes this job too).

# COMMAND ----------

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "billable_brilliance")
dbutils.widgets.text("vs_endpoint", "one-env-shared-endpoint-0")
dbutils.widgets.dropdown("drop_endpoint", "false", ["true", "false"])

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VS_ENDPOINT = dbutils.widgets.get("vs_endpoint")
DROP_ENDPOINT = dbutils.widgets.get("drop_endpoint").lower() == "true"

CATALOG_SCHEMA = f"{CATALOG}.{SCHEMA}"
EMPLOYEES_INDEX = f"{CATALOG_SCHEMA}.employees_vsi"
DOCUMENTS_INDEX = f"{CATALOG_SCHEMA}.documents_vsi"

# Never delete a shared/managed endpoint even if drop_endpoint=true — these are
# used by other demos. Only a dedicated endpoint should ever be torn down.
PROTECTED_ENDPOINT_PREFIXES = ("one-env", "shared", "dbdemos")

print(f"Target schema : {CATALOG_SCHEMA}")
print(f"VS endpoint   : {VS_ENDPOINT}")
print(f"drop_endpoint : {DROP_ENDPOINT}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Delete the Genie Space (read its id before dropping tables)

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

genie_space_id = None
try:
    rows = spark.sql(
        f"SELECT value FROM {CATALOG_SCHEMA}._app_config WHERE key = 'genie_space_id'"
    ).collect()
    if rows:
        genie_space_id = rows[0][0]
except Exception as e:
    print(f"Could not read _app_config (may already be gone): {e}")

if genie_space_id:
    try:
        w.api_client.do("DELETE", f"/api/2.0/genie/spaces/{genie_space_id}")
        print(f"Deleted Genie Space {genie_space_id}")
    except Exception as e:
        print(f"Genie Space {genie_space_id} not deleted (may already be gone): {e}")
else:
    print("No genie_space_id recorded; nothing to delete.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: Delete the Vector Search indexes

# COMMAND ----------

# MAGIC %pip install databricks-vectorsearch
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# Re-read widgets after the Python restart above.
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VS_ENDPOINT = dbutils.widgets.get("vs_endpoint")
DROP_ENDPOINT = dbutils.widgets.get("drop_endpoint").lower() == "true"
CATALOG_SCHEMA = f"{CATALOG}.{SCHEMA}"
EMPLOYEES_INDEX = f"{CATALOG_SCHEMA}.employees_vsi"
DOCUMENTS_INDEX = f"{CATALOG_SCHEMA}.documents_vsi"
PROTECTED_ENDPOINT_PREFIXES = ("one-env", "shared", "dbdemos")

from databricks.vector_search.client import VectorSearchClient

vsc = VectorSearchClient(disable_notice=True)

for index_name in (EMPLOYEES_INDEX, DOCUMENTS_INDEX):
    try:
        vsc.delete_index(endpoint_name=VS_ENDPOINT, index_name=index_name)
        print(f"Deleted index {index_name}")
    except Exception as e:
        print(f"Index {index_name} not deleted (may already be gone): {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: Optionally delete the Vector Search endpoint (guarded)

# COMMAND ----------

if not DROP_ENDPOINT:
    print(f"drop_endpoint=false — leaving endpoint '{VS_ENDPOINT}' in place.")
elif any(VS_ENDPOINT.startswith(p) for p in PROTECTED_ENDPOINT_PREFIXES):
    print(f"Endpoint '{VS_ENDPOINT}' is shared/protected — refusing to delete it.")
else:
    try:
        vsc.delete_endpoint(name=VS_ENDPOINT)
        print(f"Deleted Vector Search endpoint '{VS_ENDPOINT}'")
    except Exception as e:
        print(f"Endpoint '{VS_ENDPOINT}' not deleted (may already be gone): {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: Drop every table/view in the demo schema
# MAGIC
# MAGIC Leaves an empty schema so `databricks bundle destroy` can drop the schema
# MAGIC and volume without orphaned objects blocking it.

# COMMAND ----------

try:
    tables = spark.sql(f"SHOW TABLES IN {CATALOG_SCHEMA}").collect()
except Exception as e:
    tables = []
    print(f"Schema {CATALOG_SCHEMA} not found (may already be gone): {e}")

for row in tables:
    obj = f"{CATALOG_SCHEMA}.{row['tableName']}"
    for kind in ("TABLE", "VIEW"):
        try:
            spark.sql(f"DROP {kind} IF EXISTS {obj}")
        except Exception:
            pass
    print(f"Dropped {obj}")

print("Teardown of job-created resources complete.")
print("Next: run `databricks bundle destroy` to remove the app, job, dashboard, schema, and volume.")
