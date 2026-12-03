# Databricks notebook source
# MAGIC %md
# MAGIC # Ingest Cost Feeds — Auto Loader → Bronze
# MAGIC
# MAGIC Incrementally ingests the raw provider-native files landed by `01b_generate_cost_feeds`
# MAGIC using **Auto Loader** (`cloudFiles`) with schema inference, schema evolution, and
# MAGIC checkpointing in the Volume — the canonical file-ingestion pattern.
# MAGIC
# MAGIC | Source | Format | Bronze table |
# MAGIC |---|---|---|
# MAGIC | `aws_cur/` | parquet | `bronze_aws_cur` |
# MAGIC | `azure_cost/` | csv (header) | `bronze_azure_cost` |
# MAGIC | `gcp_billing/` | json | `bronze_gcp_billing` |
# MAGIC
# MAGIC Workday is no longer here — it lands as a native Delta object (`bronze_workday_get_workers`)
# MAGIC via the Workday HCM Lakeflow Connector and is conformed by `01h_conform_workday`.
# MAGIC
# MAGIC Uses `trigger(availableNow=True)` so it drains all currently-landed files and stops —
# MAGIC batch semantics with streaming incrementality. Checkpoints let a re-run pick up only
# MAGIC new drops; for a clean, deterministic demo rebuild we reset checkpoints + tables first.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")

CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")
VOLUME = "cost_feeds"
VOL_ROOT = f"/Volumes/{CATALOG}/{BRONZE}/{VOLUME}"
CHK_ROOT = f"{VOL_ROOT}/_checkpoints"

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md
# MAGIC ## Reset for deterministic rebuild
# MAGIC The setup job is idempotent; clear prior checkpoints + bronze tables so a re-run
# MAGIC performs a full, reproducible reload of the freshly-generated files.

# COMMAND ----------

BRONZE_TABLES = ["bronze_aws_cur", "bronze_azure_cost", "bronze_gcp_billing"]
for t in BRONZE_TABLES:
    spark.sql(f"DROP TABLE IF EXISTS `{CATALOG}`.`{BRONZE}`.`{t}`")
try:
    dbutils.fs.rm(CHK_ROOT, recurse=True)
except Exception as e:
    print(f"(no checkpoints to clear: {e})")
dbutils.fs.mkdirs(CHK_ROOT)
print("reset complete")

# COMMAND ----------

def autoload(name: str, subdir: str, fmt: str, extra_opts: dict, add_cols: dict):
    """Auto Loader batch-drain (availableNow) from Volume subdir into a bronze Delta table."""
    reader = (spark.readStream.format("cloudFiles")
              .option("cloudFiles.format", fmt)
              .option("cloudFiles.schemaLocation", f"{CHK_ROOT}/{name}/_schema")
              .option("cloudFiles.schemaEvolutionMode", "addNewColumns"))
    for k, v in extra_opts.items():
        reader = reader.option(k, v)
    df = reader.load(f"{VOL_ROOT}/{subdir}")
    # ingestion lineage columns
    df = (df.withColumn("_ingested_at", F.current_timestamp())
            .withColumn("_source_file", F.col("_metadata.file_path")))
    for col, expr in add_cols.items():
        df = df.withColumn(col, expr)
    q = (df.writeStream
         .format("delta")
         .option("checkpointLocation", f"{CHK_ROOT}/{name}/_chk")
         .option("mergeSchema", "true")
         .trigger(availableNow=True)
         .toTable(f"`{CATALOG}`.`{BRONZE}`.`{name}`"))
    q.awaitTermination()
    n = spark.table(f"`{CATALOG}`.`{BRONZE}`.`{name}`").count()
    print(f"  ✓ {name}: {n} rows")
    return n

# COMMAND ----------

# MAGIC %md ## AWS CUR (parquet)

# COMMAND ----------

autoload("bronze_aws_cur", "aws_cur", "parquet",
         extra_opts={}, add_cols={"cloud_provider": F.lit("AWS")})

# COMMAND ----------

# MAGIC %md ## Azure Cost Management (csv)

# COMMAND ----------

autoload("bronze_azure_cost", "azure_cost", "csv",
         extra_opts={"header": "true", "cloudFiles.inferColumnTypes": "true"},
         add_cols={"cloud_provider": F.lit("Azure")})

# COMMAND ----------

# MAGIC %md ## GCP Billing (json)

# COMMAND ----------

autoload("bronze_gcp_billing", "gcp_billing", "json",
         extra_opts={"cloudFiles.inferColumnTypes": "true"},
         add_cols={"cloud_provider": F.lit("GCP")})

# COMMAND ----------

# MAGIC %md ## Verify

# COMMAND ----------

for t in BRONZE_TABLES:
    print(f"  {t:24s}: {spark.table(f'`{CATALOG}`.`{BRONZE}`.`{t}`').count()} rows")

dbutils.notebook.exit(f"OK: 3 cloud cost feeds ingested via Auto Loader into {BRONZE}.bronze_*")
