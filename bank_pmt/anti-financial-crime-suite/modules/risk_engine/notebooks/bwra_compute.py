# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — compute a Business-Wide Risk Assessment (BWRA, AMLR Art. 10 / RSK-001)
# MAGIC Aggregates the customer book's champion risk scores into ONE append-only
# MAGIC `governance.bwra_assessments` row: firm-wide inherent/controls/residual + tier distribution +
# MAGIC exposure breakdowns by customer/geography/product/channel. Read-only over the scores — it does
# MAGIC NOT change any customer score. Ratifying a snapshot into the effective-dated governance record
# MAGIC (governance.bwra_publications) is a DEFERRED workstream — an agent-assembled narrative + human
# MAGIC MLRO sign-off (the rule-7 machine/human split). Fail-closed on an empty scored book.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("scope", "entity", "entity | group")
dbutils.widgets.text("scope_entity_id", "ENTITY", "opaque id of the assessed entity/group")
dbutils.widgets.dropdown("trigger_type", "manual",
                         ["scheduled_annual", "scheduled_quarterly", "material_change", "manual"], "trigger")
dbutils.widgets.text("input_as_of", "", "max champion scored_at to aggregate (blank = latest)")
catalog = dbutils.widgets.get("catalog")
scope = dbutils.widgets.get("scope")
scope_entity_id = dbutils.widgets.get("scope_entity_id")
trigger_type = dbutils.widgets.get("trigger_type")
input_as_of_arg = dbutils.widgets.get("input_as_of").strip()

# risk_engine is provided by the afc-risk-engine wheel on this job's serverless env.
from risk_engine.reference_config import load_config
from risk_engine.bwra import read, write
from risk_engine.bwra.aggregate import aggregate_bwra

# COMMAND ----------
# The population boundary: an explicit input_as_of, else the latest champion scored_at.
input_as_of = input_as_of_arg or read.max_scored_at(spark, catalog)
if input_as_of is None:
    raise RuntimeError(
        "bwra_compute: no champion scores exist in customer_risk_profiles — run afc_risk_engine_batch "
        "first (fail-closed; a BWRA over an empty book is meaningless)")

cfg = load_config(spark, catalog)  # the compute-time REFERENCE recipe versions
scores = read.read_champion_scores(spark, catalog, input_as_of=input_as_of)
unscored = read.count_unscored(spark, catalog, input_as_of=input_as_of)
print(f"Aggregating {len(scores)} champion scores as of {input_as_of} ({unscored} unscored customers)")

agg = aggregate_bwra(
    scores,
    current_customers_without_score=unscored,
    controls_quality_version=cfg.controls_quality_version,
    risk_factors_version=cfg.risk_factors_version,
    risk_category_weights_version=cfg.risk_category_weights_version,
)

# COMMAND ----------
aid = write.write_assessment(
    spark, catalog, agg,
    scope=scope, scope_entity_id=scope_entity_id, input_as_of=input_as_of,
    trigger_type=trigger_type, computed_by="afc_risk_engine_bwra",
    rescore_reason=f"{trigger_type} BWRA compute",
)
print(f"BWRA COMPUTED — bwra_assessment_id={aid}")
print(f"  overall_residual={agg['overall_residual']} ({agg['overall_classification']}) · "
      f"{agg['customers_assessed']} assessed / {agg['current_customers_without_score']} unscored · "
      f"channel_decomposable={agg['channel_decomposable']} · "
      f"methodology_homogeneous={agg['methodology_homogeneous']}")

# COMMAND ----------
# exit() in its OWN cell — dbutils.notebook.exit() terminates immediately and can truncate stdout from
# the cell it runs in, so the summary prints above must be in a PRIOR cell to be shown.
dbutils.notebook.exit(aid)
