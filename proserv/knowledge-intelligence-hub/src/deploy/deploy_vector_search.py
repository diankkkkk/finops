# Databricks notebook source
# MAGIC %md
# MAGIC # Deploy the Firm Knowledge Vector Search index
# MAGIC Builds semantic discovery over cleared, sanitized assets.
# MAGIC
# MAGIC Steps:
# MAGIC   1. Build a managed Delta source table `vs_asset_source` from
# MAGIC      `gold_discoverable_assets`, with a single `search_text` column
# MAGIC      (title + practice + industry + geography + content type + engagement)
# MAGIC      plus the columns discovery needs for entitlement filtering and
# MAGIC      rendering. Change Data Feed is enabled so the index can sync.
# MAGIC   2. Ensure a Vector Search endpoint exists.
# MAGIC   3. Create or sync a Delta Sync index with Databricks-managed embeddings
# MAGIC      (databricks-bge-large-en) over `search_text`.
# MAGIC
# MAGIC Outputs `vs_index_name` and `vs_endpoint_name` as task values.
# MAGIC REQUIRES databricks-vectorsearch + databricks-sdk (sdk_latest env).

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
dbutils.widgets.text("endpoint_name", "kih-vs", "Vector Search endpoint")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
ENDPOINT = dbutils.widgets.get("endpoint_name")

SOURCE = f"{catalog}.{schema}.vs_asset_source"
INDEX = f"{catalog}.{schema}.vs_asset_index"
EMBEDDING_MODEL = "databricks-bge-large-en"

print(f"catalog={catalog} schema={schema}")
print(f"source={SOURCE}")
print(f"index={INDEX}")

# COMMAND ----------
# MAGIC %md ## 1. Build the managed source table (CDF enabled)

# COMMAND ----------

# One concatenated search_text column drives semantic matching. Keep the
# structured columns alongside it for entitlement filtering + card rendering.
#
# IMPORTANT: do NOT `CREATE OR REPLACE TABLE` here. Replacing the source drops and
# recreates the Delta table, which resets its history and severs Change Data Feed
# continuity — the TRIGGERED Delta-Sync index then fails its incremental update
# ("latest pipeline update failed"). Instead we create the managed source ONCE
# (CDF enabled) and MERGE each run: upsert changed rows, delete rows that are no
# longer discoverable. That keeps a stable table identity + continuous CDF so the
# triggered sync stays healthy.
spark.sql(f"""
CREATE OR REPLACE TEMP VIEW _vs_asset_src AS
SELECT
  asset_id,
  title,
  CONCAT_WS(' . ',
    COALESCE(title, ''),
    COALESCE(practice, ''),
    COALESCE(industry, ''),
    COALESCE(geography, ''),
    COALESCE(content_type, ''),
    COALESCE(engagement_name, '')
  ) AS search_text,
  content_type,
  format,
  practice,
  industry,
  geography,
  CAST(confidentiality_tier AS INT) AS confidentiality_tier,
  source_system,
  native_file_type,
  preview_uri,
  author_name,
  engagement_name,
  CAST(reuse_count AS INT) AS reuse_count,
  CAST(freshness_score AS DOUBLE) AS freshness_score
FROM {catalog}.{schema}.gold_discoverable_assets
""")

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {SOURCE} (
  asset_id STRING, title STRING, search_text STRING, content_type STRING, format STRING,
  practice STRING, industry STRING, geography STRING, confidentiality_tier INT,
  source_system STRING, native_file_type STRING, preview_uri STRING, author_name STRING,
  engagement_name STRING, reuse_count INT, freshness_score DOUBLE
) TBLPROPERTIES (delta.enableChangeDataFeed = true)
""")

# Upsert + prune, matching on the stable primary key. UPDATE/INSERT * match by
# column name (the temp view and target share identical columns).
spark.sql(f"""
MERGE INTO {SOURCE} t
USING _vs_asset_src s
ON t.asset_id = s.asset_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
WHEN NOT MATCHED BY SOURCE THEN DELETE
""")
cnt = spark.sql(f"SELECT COUNT(*) AS n FROM {SOURCE}").collect()[0]["n"]
print(f"vs_asset_source rows: {cnt}")

# COMMAND ----------
# MAGIC %md ## 2. Ensure the Vector Search endpoint exists

# COMMAND ----------

from databricks.vector_search.client import VectorSearchClient

vsc = VectorSearchClient(disable_notice=True)

existing = [e["name"] for e in vsc.list_endpoints().get("endpoints", [])]
if ENDPOINT not in existing:
    print(f"creating endpoint {ENDPOINT}")
    vsc.create_endpoint(name=ENDPOINT, endpoint_type="STANDARD")
    vsc.wait_for_endpoint(ENDPOINT, verbose=True)
else:
    print(f"endpoint {ENDPOINT} already exists")

# COMMAND ----------
# MAGIC %md ## 3. Create or sync the Delta Sync index (managed embeddings)

# COMMAND ----------

import time

def index_exists(name):
    try:
        vsc.get_index(endpoint_name=ENDPOINT, index_name=name)
        return True
    except Exception:
        return False

def wait_ready(name, timeout_s=1200):
    """Poll until the index reports ready, regardless of create-vs-sync path."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        idx = vsc.get_index(endpoint_name=ENDPOINT, index_name=name)
        desc = idx.describe()
        st = desc.get("status", {})
        state = st.get("detailed_state", "")
        ready = st.get("ready", False)
        rows = st.get("indexed_row_count")
        print(f"  state={state} ready={ready} rows={rows}")
        if ready:
            return idx
        time.sleep(20)
    raise TimeoutError(f"index {name} not ready after {timeout_s}s")

if index_exists(INDEX):
    print(f"index {INDEX} already exists")
    idx = wait_ready(INDEX)
    # Only trigger a sync once it is actually ready (avoids 'not ready' 400).
    try:
        idx.sync()
        print("sync triggered")
    except Exception as e:
        print(f"sync skipped ({e})")
else:
    print(f"creating delta-sync index {INDEX}")
    vsc.create_delta_sync_index(
        endpoint_name=ENDPOINT,
        index_name=INDEX,
        source_table_name=SOURCE,
        pipeline_type="TRIGGERED",
        primary_key="asset_id",
        embedding_source_column="search_text",
        embedding_model_endpoint_name=EMBEDDING_MODEL,
    )
    wait_ready(INDEX)

print(f"index ready: {INDEX}")

# COMMAND ----------

dbutils.jobs.taskValues.set(key="vs_index_name", value=INDEX)
dbutils.jobs.taskValues.set(key="vs_endpoint_name", value=ENDPOINT)
print("done")
