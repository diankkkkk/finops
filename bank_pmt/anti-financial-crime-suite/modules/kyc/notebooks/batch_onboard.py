# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — batch onboard the seeded prospects (headless)
# MAGIC Runs the three-sub-pass onboarding pipeline over every prospect: screen + write, read the
# MAGIC Risk Engine tier, decide, and write the cdd_records verdict. Idempotent (skips customers
# MAGIC whose CDD already completed). Run AFTER: afc_data_model_setup → afc_synthetic_seed → afc_data_model_seed_reference → kyc setup (UC
# MAGIC functions) → afc_risk_engine_batch (so v_customers_current has tiers to read).

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("kyc_schema", "gold", "Schema holding the KYC UC functions")
# full_refresh (default "false"): DESTRUCTIVE — purges the batch's own silver-backed KYC gold output
# and regenerates the whole population (drops rows a superseded pass wrote, e.g. old manual identity
# verifications). Live walk-ins (minted KYC-* ids) and transaction screens are preserved.
dbutils.widgets.dropdown("full_refresh", "false", ["false", "true"], "Full refresh (purge + rebuild)")
# max_prospects (0 = the whole book): caps the cohort so a dev iteration decides a real, complete subset
# through the identical pipeline — the agent spends several LLM turns and a dozen checks per case.
dbutils.widgets.text("max_prospects", "0", "Cap the cohort (0 = all)")
# The model the compliance gate judges each case's assembled evidence with. Exported as the env var the
# gate reads, so the batch and the intake app run the same gate against the same policy.
dbutils.widgets.text("compliance_endpoint", "databricks-claude-sonnet-4-5", "Compliance gate endpoint")
# The warehouse the agent's evidence checks run on (resolved by name at runtime).
dbutils.widgets.text("warehouse_name", "AFC Suite KYC warehouse", "SQL warehouse for evidence checks")
# Where the review traces land, for the Agent Ledger to extract from.
dbutils.widgets.text("batch_mlflow_experiment", "", "MLflow experiment for the headless traces")
dbutils.widgets.text("trace_schema", "audit", "UC schema holding the trace tables")
dbutils.widgets.text("batch_trace_table_prefix", "kyc_batch", "Table prefix for the headless traces")
# The Lakebase instance holding the reviewer's work list and the LangGraph checkpoints.
dbutils.widgets.text("lakebase_instance", "kyc-onboarding-db", "Lakebase instance for the review queue")
catalog = dbutils.widgets.get("catalog")
kyc_schema = dbutils.widgets.get("kyc_schema")
full_refresh = dbutils.widgets.get("full_refresh") == "true"
max_prospects = int(dbutils.widgets.get("max_prospects") or 0)

import os
os.environ["KYC_COMPLIANCE_ENDPOINT"] = dbutils.widgets.get("compliance_endpoint")
os.environ["DATABRICKS_WAREHOUSE_NAME"] = dbutils.widgets.get("warehouse_name")
os.environ["CATALOG"] = catalog
os.environ["KYC_SCHEMA"] = kyc_schema
# The headless runs trace to their OWN experiment and trace tables: MLflow 3 links an experiment to one
# UC trace location permanently, so they cannot share the intake app's. The Agent Ledger reads both.
os.environ["KYC_BATCH_MLFLOW_EXPERIMENT"] = dbutils.widgets.get("batch_mlflow_experiment")
os.environ["KYC_TRACE_SCHEMA"] = dbutils.widgets.get("trace_schema")
os.environ["KYC_BATCH_TRACE_TABLE_PREFIX"] = dbutils.widgets.get("batch_trace_table_prefix")
# Where the reviewer's work list and the LangGraph checkpoints live. Needed by the review pass that runs AFTER
# the verdicts are written: it queues each escalated case and suspends its human-review step there, so a
# reviewer's decision resumes the same graph and the ledger shows one journey. A run without it still decides
# every case correctly, and says loudly that none of them reached a reviewer.
os.environ["LAKEBASE_INSTANCE_NAME"] = dbutils.widgets.get("lakebase_instance")

# `kyc` is provided by the afc-kyc wheel installed on this job's serverless environment
# (see kyc_batch_job.yml environments.dependencies) — no repo-root sys.path shim needed.
from kyc.orchestration.batch_onboard import batch_onboard

# COMMAND ----------
summary = batch_onboard(spark, catalog, kyc_schema=kyc_schema, full_refresh=full_refresh,
                        max_prospects=max_prospects)
if summary.get("purged"):
    print(f"full_refresh purged (silver population only): {summary['purged']}")
print(f"onboarded {summary['prospects']} prospects (set-based)")
print(f"decisions: {summary['decisions']}")

# COMMAND ----------
# MAGIC %md ## Sample of the decisions just written
# COMMAND ----------
display(spark.sql(f"""
    SELECT c.segment, r.cdd_decision, r.cdd_type, count(*) AS n
    FROM {catalog}.gold.cdd_records r
    JOIN {catalog}.silver.customers c ON c.customer_id = r.customer_id
    WHERE r.cdd_trigger_type = 'onboarding'
    GROUP BY c.segment, r.cdd_decision, r.cdd_type
    ORDER BY c.segment, r.cdd_decision
"""))
