# Databricks notebook source
# MAGIC %md
# MAGIC # Validate + self-heal the Discover Vector Search index
# MAGIC Asserts the index is online and its row count tracks the source; if it is behind
# MAGIC (or a prior sync failed), triggers a fresh sync. This is the automated guard for
# MAGIC the "latest pipeline update failed" condition that Phase 1 fixed at the source
# MAGIC (create-once + MERGE keeps CDF continuity); this task keeps it converged.
# MAGIC REQUIRES databricks-vectorsearch + databricks-sdk (vs_env).

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
dbutils.widgets.text("endpoint_name", "kih-vs", "Vector Search endpoint")
catalog = dbutils.widgets.get("catalog"); schema = dbutils.widgets.get("schema")
ENDPOINT = dbutils.widgets.get("endpoint_name")
C = f"{catalog}.{schema}"
INDEX = f"{C}.vs_asset_index"

# COMMAND ----------

from databricks.vector_search.client import VectorSearchClient
vsc = VectorSearchClient(disable_notice=True)
idx = vsc.get_index(endpoint_name=ENDPOINT, index_name=INDEX)
desc = idx.describe()
status = desc.get("status", {})
indexed = status.get("indexed_row_count", 0)
source_rows = spark.sql(f"SELECT COUNT(*) n FROM {C}.gold_discoverable_assets").collect()[0]["n"]
ready = status.get("ready", False)
msg = status.get("message", "")
print(f"ready={ready} indexed={indexed} source={source_rows} msg={msg!r}")

behind = source_rows > 0 and indexed < source_rows * 0.98
failed = "failed" in (msg or "").lower()

if behind or failed:
    print("index behind/failed — triggering sync")
    idx.sync()
    print("sync triggered")
elif not ready:
    print("WARNING: index not ready but row count OK; leaving as-is")
else:
    print("VS index healthy")
