# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — batch score the seeded world
# MAGIC Scores every customer per segment lane with the deterministic champion and writes one
# MAGIC append-only `gold.customer_risk_profiles` row each (trigger = onboarding). Idempotent
# MAGIC re-runs simply append a fresh baseline generation (append-only history, not an overwrite).
# MAGIC Runs the config-driven scorer directly (in-engine) — the served endpoint exists for online
# MAGIC scoring (KYC onboarding), the batch pass uses the same scorer object.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")

# `risk_engine` is provided by the afc-risk-engine wheel installed on this job's serverless
# environment (see risk_engine_batch_job.yml environments.dependencies) — no sys.path shim needed.
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer
from risk_engine.orchestration.batch_score import batch_score

# COMMAND ----------
cfg = load_config(spark, catalog)
scorer = DeterministicWeightedScorer(
    cfg.factors_by_segment, cfg.category_weights_by_segment, risk_factors_version=cfg.risk_factors_version)

totals = {"scored": 0}
for segment in ["retail_sme", "wealth", "corporate"]:
    res = batch_score(spark, catalog, scorer, segment=segment, config=cfg)
    print(f"  {segment}: scored {res['scored']}")
    totals["scored"] += res["scored"]

print(f"BATCH SCORE COMPLETE — {totals['scored']} customers scored into {catalog}.gold.customer_risk_profiles")
