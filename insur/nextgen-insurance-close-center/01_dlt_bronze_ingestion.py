# Databricks notebook source
# MAGIC %md
# MAGIC <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&display=swap" rel="stylesheet">
# MAGIC <div style="display:flex;align-items:center;justify-content:space-between;background:#1B2133;padding:16px 28px;border-bottom:3px solid #FF3621;border-radius:6px 6px 0 0;font-family:'DM Sans',sans-serif">
# MAGIC   <div style="display:flex;align-items:center;gap:18px">
# MAGIC     <img src="https://www.databricks.com/wp-content/uploads/2021/10/DB_logo_white.png" height="28"/>
# MAGIC     <div style="width:1px;height:28px;background:rgba(255,255,255,0.25)"></div>
# MAGIC     <div>
# MAGIC       <div style="color:#fff;font-size:18px;font-weight:600">NextGen Life Insurance Co.</div>
# MAGIC       <div style="color:#C4C4C4;font-size:13px;font-style:italic">Protecting futures, powered by data</div>
# MAGIC     </div>
# MAGIC   </div>
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">01 · DLT Bronze Ingestion</div>
# MAGIC </div>
# MAGIC
# MAGIC %md
# MAGIC ## DLT Pipeline — Bronze Layer: Raw Ingestion
# MAGIC
# MAGIC This notebook defines the **bronze Delta Live Tables** that simulate Auto Loader ingestion
# MAGIC from five source systems into the `the-premiums_catalog.close_demo` schema.
# MAGIC
# MAGIC | Source System | Simulation | Bronze Table |
# MAGIC |---|---|---|
# MAGIC | FAST / CSC (Policy Admin) | Delta read | `bronze_policy_transactions` |
# MAGIC | SAP (General Ledger) | Delta read | `bronze_gl_entries` |
# MAGIC | AXIS (Actuarial) | Delta read | `bronze_actuarial_reserves` |
# MAGIC | Internal Ceded Ledger | Delta read | `bronze_reinsurance_ceded_claims` |
# MAGIC | Reinsurer Bordereaux | Delta read | `bronze_reinsurer_bordereaux` |
# MAGIC | Bloomberg / Custodian | Delta read | `bronze_investment_accruals` |
# MAGIC
# MAGIC > **Deploy as DLT pipeline**: Pipelines → Create → select this notebook →
# MAGIC > catalog = `the-premiums_catalog`, target schema = `close_demo`, cluster = existing.

# COMMAND ----------

# DBTITLE 1,Config from pipeline settings
import dlt
from pyspark.sql import functions as F
from pyspark.sql.types import *

# Read source location from pipeline configuration (set in pipeline.yml)
# Falls back to pipeline's own catalog/target if source_catalog not configured
SOURCE_CATALOG = spark.conf.get("source_catalog", "")
SOURCE_SCHEMA  = spark.conf.get("source_schema", "")
assert SOURCE_CATALOG, "ERROR: pipeline config 'source_catalog' is required"
assert SOURCE_SCHEMA,  "ERROR: pipeline config 'source_schema' is required"
SOURCE = f"`{SOURCE_CATALOG}`.{SOURCE_SCHEMA}"  # backtick-quoted for hyphenated catalog

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Bronze Tables — Source Ingestion with Quality Checks</div>

# COMMAND ----------

@dlt.table(
    name        = "bronze_policy_transactions",
    comment     = "Raw policy admin events from FAST/CSC — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "FAST-CSC"},
)
@dlt.expect_or_drop("valid_policy_id",    "policy_id IS NOT NULL")
@dlt.expect_or_drop("positive_premium",   "premium > 0")
@dlt.expect("valid_effective_date",       "effective_date IS NOT NULL")
def bronze_policy_transactions():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.policy_transactions")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("FAST-CSC"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )


@dlt.table(
    name        = "bronze_gl_entries",
    comment     = "Raw GL postings from SAP — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "SAP-S4HANA"},
)
@dlt.expect_or_drop("valid_gl_id",        "gl_id IS NOT NULL")
@dlt.expect_or_drop("non_null_amount",    "amount IS NOT NULL")
@dlt.expect("valid_account",              "account_code IS NOT NULL")
def bronze_gl_entries():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.gl_entries")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("SAP-S4HANA"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )


@dlt.table(
    name        = "bronze_actuarial_reserves",
    comment     = "Raw reserve outputs from AXIS — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "AXIS-v9.1"},
)
@dlt.expect_or_drop("valid_cohort",       "cohort_id IS NOT NULL")
@dlt.expect_or_drop("positive_bel",      "bel >= 0")
def bronze_actuarial_reserves():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.actuarial_reserves")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("AXIS-v9.1"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )


@dlt.table(
    name        = "bronze_reinsurance_ceded_claims",
    comment     = "Raw ceded claims from internal ledger — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "Internal-Ceded"},
)
@dlt.expect_or_drop("valid_claim_id",     "claim_id IS NOT NULL")
@dlt.expect_or_drop("valid_treaty",       "treaty_id IS NOT NULL")
@dlt.expect_or_drop("positive_ceded",     "ceded_amount >= 0")
def bronze_reinsurance_ceded_claims():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.reinsurance_ceded_claims")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("Internal-Ceded"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )


@dlt.table(
    name        = "bronze_reinsurer_bordereaux",
    comment     = "Reinsurer settlement bordereaux — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "Reinsurer-Bordereaux"},
)
@dlt.expect_or_drop("valid_brd_id",       "bordereaux_id IS NOT NULL")
@dlt.expect_or_drop("valid_brd_treaty",   "treaty_id IS NOT NULL")
@dlt.expect_or_drop("positive_settled",   "settled_amount >= 0")
def bronze_reinsurer_bordereaux():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.reinsurer_bordereaux")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("Reinsurer-Bordereaux"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )


@dlt.table(
    name        = "bronze_investment_accruals",
    comment     = "Investment accruals from Bloomberg/custodian feed — NextGen Life Insurance Co.",
    table_properties = {"quality": "bronze", "source_system": "Bloomberg-Custodian"},
)
@dlt.expect_or_drop("valid_asset_id",     "asset_id IS NOT NULL")
@dlt.expect("positive_book_value",        "book_value > 0")
def bronze_investment_accruals():
    return (
        spark.readStream
             .format("delta")
             .option("ignoreChanges", "true")
             .table(f"{SOURCE}.investment_accruals")
             .withColumn("_ingestion_ts",    F.current_timestamp())
             .withColumn("_source_system",   F.lit("Bloomberg-Custodian"))
             .withColumn("_pipeline_version",F.lit("v1.0"))
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### Pipeline DAG (Bronze)
# MAGIC ```
# MAGIC FAST-CSC ──────────────► bronze_policy_transactions
# MAGIC SAP-S4HANA ─────────────► bronze_gl_entries
# MAGIC AXIS-v9.1 ──────────────► bronze_actuarial_reserves
# MAGIC Internal-Ceded ─────────► bronze_reinsurance_ceded_claims
# MAGIC Reinsurer-Bordereaux ───► bronze_reinsurer_bordereaux
# MAGIC Bloomberg-Custodian ────► bronze_investment_accruals
# MAGIC ```
# MAGIC **Next step → `02_dlt_silver_reconciliation` builds recon logic on top of bronze.**