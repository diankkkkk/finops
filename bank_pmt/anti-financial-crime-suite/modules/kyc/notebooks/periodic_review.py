# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — perpetual-KYC periodic review (KYC-041, AMLR Art. 26)
# MAGIC The ongoing-monitoring half of CDD: re-runs due diligence for every customer whose risk-calibrated
# MAGIC `next_review_date` has fallen due. NOT a whole-book pass — it selects only the DUE subset from
# MAGIC `gold.v_cdd_current` (a completed CDD whose next_review_date <= today, with no review already in
# MAGIC flight) and re-CDDs each via the shared `run_re_cdd` spine (rescore → re-screen → decide → append a
# MAGIC new cdd_records row). Append-only: each review is a NEW row, never a mutation of the onboarding row.
# MAGIC Fail-closed: a customer whose re-CDD raises stays in the due set (its review row is left in_progress),
# MAGIC surfaced in the run summary — never silently skipped. Schedule: daily (the due set is usually small).
# MAGIC Run AFTER the onboarding pipeline has populated cdd_records with next_review_date values.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("kyc_schema", "gold", "Schema holding the KYC UC functions")
# The model the compliance gate judges each re-review's evidence with, and the warehouse the agent's
# additional evidence checks execute on — the same endpoint and warehouse the onboarding batch uses.
dbutils.widgets.text("compliance_endpoint", "databricks-claude-sonnet-4-5", "Compliance gate endpoint")
dbutils.widgets.text("warehouse_name", "AFC Suite KYC warehouse", "SQL warehouse for evidence checks")
# Where the review traces land, for the Agent Ledger to extract from.
dbutils.widgets.text("batch_mlflow_experiment", "", "MLflow experiment for the headless traces")
dbutils.widgets.text("trace_schema", "audit", "UC schema holding the trace tables")
dbutils.widgets.text("batch_trace_table_prefix", "kyc_batch", "Table prefix for the headless traces")
# The Lakebase instance holding the reviewer's work list and the LangGraph checkpoints.
dbutils.widgets.text("lakebase_instance", "kyc-onboarding-db", "Lakebase instance for the review queue")
catalog = dbutils.widgets.get("catalog")
kyc_schema = dbutils.widgets.get("kyc_schema")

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
# Where the reviewer's work list and the LangGraph checkpoints live. A re-review that escalates is queued
# there and its human-review step suspended, so a reviewer's decision resumes the same graph and the ledger
# shows one journey. A run without it still decides every case, and says loudly that none reached a reviewer.
os.environ["LAKEBASE_INSTANCE_NAME"] = dbutils.widgets.get("lakebase_instance")

# kyc + risk_engine + agent_framework provided by the wheels on this job's serverless env.
from kyc.orchestration.re_cdd import run_re_cdd

# COMMAND ----------
# The DUE set: latest CDD per customer (v_cdd_current) that is complete, past its review date, and has
# no review already open. The "no open review" guard is also enforced inside run_re_cdd (belt + braces).
due = spark.sql(f"""
    SELECT customer_id, next_review_date
    FROM {catalog}.gold.v_cdd_current
    WHERE cdd_status = 'complete' AND next_review_date IS NOT NULL
      AND next_review_date <= current_date()
    ORDER BY next_review_date
""").collect()
print(f"{len(due)} customer(s) due for periodic review as of today")

# COMMAND ----------
reviewed, skipped, failures = 0, 0, []
for row in due:
    cid = row["customer_id"]
    try:
        cdd_id = run_re_cdd(
            spark, catalog, cid,
            cdd_trigger_type="periodic_review", score_trigger_type="periodic_review",
            rescore_reason="Scheduled perpetual-KYC periodic review (AMLR Art. 26)",
            kyc_schema=kyc_schema)
        if cdd_id is None:
            skipped += 1  # a review was already open — left for its in-flight run
        else:
            reviewed += 1
    except Exception as exc:  # noqa: BLE001 - collect, fail loud at the end (fail-closed per customer)
        failures.append((cid, str(exc)))

# COMMAND ----------
print(f"periodic review: {reviewed} re-CDD'd, {skipped} skipped (review already open), "
      f"{len(failures)} failed")
for cid, msg in failures[:10]:
    print(f"  FAILED {cid}: {msg}")
if failures:
    # Fail loud: a due customer that could not be reviewed is a control gap, not a no-op. The rows that
    # did succeed are already written (append-only); the failed ones stay due for the next run.
    raise RuntimeError(
        f"periodic_review: {len(failures)}/{len(due)} due customers failed to re-CDD (fail-closed)")

# COMMAND ----------
dbutils.notebook.exit(f"reviewed={reviewed} skipped={skipped}")
