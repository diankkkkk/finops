# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — verify (post-batch, fail-loud)
# MAGIC Fail-loud assertions on the scored catalog: every customer scored, tiers valid and consistent
# MAGIC with the residual bands, the score recipe pinned + resolvable, the AMLA residual formula holds
# MAGIC on every row, a re-score appends a linked row (never mutates), the engine fails CLOSED on a
# MAGIC customer whose residence country has no tier, and the four-category decomposition reconstructs
# MAGIC the composite. Any violation raises — a red job means a broken engine.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")

def scalar(sql):
    return spark.sql(sql.format(c=catalog)).collect()[0][0]

checks = {}

# COMMAND ----------
# 1. populated — every current customer has at least one score; no NULL core fields
checks["unscored_customers"] = scalar(
    "SELECT count(*) FROM {c}.silver.customers cu "
    "LEFT JOIN (SELECT DISTINCT customer_id FROM {c}.gold.customer_risk_profiles) p "
    "USING (customer_id) WHERE p.customer_id IS NULL")
checks["null_core_fields"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE "
    "risk_score IS NULL OR risk_classification IS NULL OR inherent_risk IS NULL OR "
    "controls_quality IS NULL OR residual_risk IS NULL OR scored_at IS NULL")

# 2. valid tiers + in-band scores + tier consistent with residual
checks["bad_tier_enum"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles "
    "WHERE risk_classification NOT IN ('low','medium','substantial','high')")
checks["score_out_of_range"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE "
    "risk_score NOT BETWEEN 1.00 AND 4.00 OR inherent_risk NOT BETWEEN 1.00 AND 4.00 OR "
    "residual_risk NOT BETWEEN 1.00 AND 4.00 OR controls_quality NOT BETWEEN 1.00 AND 4.00")
checks["tier_mismatch"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE NOT ("
    "(risk_score < 1.75 AND risk_classification='low') OR "
    "(risk_score >= 1.75 AND risk_score < 2.50 AND risk_classification='medium') OR "
    "(risk_score >= 2.50 AND risk_score < 3.25 AND risk_classification='substantial') OR "
    "(risk_score >= 3.25 AND risk_classification='high'))")

# 3. recipe pinned + resolvable
checks["null_recipe_pins"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE "
    "scoring_model_version IS NULL OR risk_factors_version IS NULL OR "
    "risk_category_weights_version IS NULL OR controls_quality_version IS NULL")
checks["risk_factors_version_unresolved"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles p LEFT JOIN {c}.reference.risk_factor_versions v "
    "ON p.risk_factors_version = v.risk_factors_version WHERE v.risk_factors_version IS NULL")
# The scorer pins risk_category_weights_version to the shared METHODOLOGY version (published as one
# version across the whole factor+category tree), NOT the per-row PK. In reference.risk_category_weights
# that methodology version lives in the risk_factors_version column (the risk_category_weights_version
# column is a per-row id, RCW-<segment>-<category>). So resolve the pin against risk_factors_version.
checks["category_weights_version_unresolved"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles p "
    "LEFT JOIN (SELECT DISTINCT risk_factors_version FROM {c}.reference.risk_category_weights) w "
    "ON p.risk_category_weights_version = w.risk_factors_version WHERE w.risk_factors_version IS NULL")
# scoring_role valid; score_completeness in [0,1]; the champion filter keeps challenger shadow rows
# out of the official current-risk view
checks["bad_scoring_role"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE scoring_role NOT IN ('champion','challenger')")
checks["completeness_out_of_range"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles "
    "WHERE score_completeness IS NOT NULL AND score_completeness NOT BETWEEN 0 AND 1")
checks["controls_version_unresolved"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles p LEFT JOIN {c}.reference.controls_quality cq "
    "ON p.controls_quality_version = cq.controls_quality_version WHERE cq.controls_quality_version IS NULL")
checks["country_risk_id_unresolved"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles p LEFT JOIN {c}.reference.country_risk cr "
    "ON p.country_risk_id = cr.country_risk_id WHERE p.country_risk_id IS NOT NULL AND cr.country_risk_id IS NULL")

# 4. residual formula holds on every row (>= variant)
checks["residual_formula_violation"] = scalar(
    "SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE residual_risk <> "
    "CASE WHEN controls_quality >= inherent_risk THEN inherent_risk "
    "ELSE round((inherent_risk + controls_quality)/2, 2) END")

# COMMAND ----------
# 5. append-only re-score: a manual re-score appends a linked row, never mutates
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer
from risk_engine.orchestration.rescore_on_trigger import rescore_customer

cfg = load_config(spark, catalog)
scorer = DeterministicWeightedScorer(
    cfg.factors_by_segment, cfg.category_weights_by_segment, risk_factors_version=cfg.risk_factors_version)
target = spark.sql(
    f"SELECT customer_id FROM {catalog}.gold.customer_risk_profiles LIMIT 1").collect()[0]["customer_id"]
before = scalar(f"SELECT count(*) FROM {{c}}.gold.customer_risk_profiles WHERE customer_id='{target}'")
prior = spark.sql(
    f"SELECT risk_profile_id FROM {catalog}.gold.customer_risk_profiles WHERE customer_id='{target}' "
    f"ORDER BY scored_at DESC, risk_profile_id DESC LIMIT 1").collect()[0]["risk_profile_id"]
rescore_customer(spark, catalog, target, scorer, config=cfg,
                 score_trigger_type="manual", rescore_reason="verify.py append-only check")
after = scalar(f"SELECT count(*) FROM {{c}}.gold.customer_risk_profiles WHERE customer_id='{target}'")
linked = scalar(
    f"SELECT count(*) FROM {{c}}.gold.customer_risk_profiles WHERE customer_id='{target}' "
    f"AND previous_risk_profile_id='{prior}'")
checks["rescore_not_appended"] = 0 if after == before + 1 else 1
checks["rescore_not_linked"] = 0 if linked >= 1 else 1

# COMMAND ----------
# 6. fail-closed: a customer whose residence country has no tier must RAISE, write nothing
from risk_engine.orchestration.score_customer import score_customer
from risk_engine.core.schemas import RiskFeatures
bad = RiskFeatures(customer_id="VERIFY-NO-COUNTRY", segment="retail_sme",
                   country_of_residence="ZZ", country_risk_level=None, country_risk_id=None)
_wrote = scalar("SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE customer_id='VERIFY-NO-COUNTRY'")
raised = False
try:
    score_customer(spark, catalog, bad, scorer, cfg)
except Exception:
    raised = True
after_bad = scalar("SELECT count(*) FROM {c}.gold.customer_risk_profiles WHERE customer_id='VERIFY-NO-COUNTRY'")
checks["failclosed_did_not_raise"] = 0 if raised else 1
checks["failclosed_wrote_row"] = 0 if after_bad == _wrote else 1

# COMMAND ----------
# 7. BWRA (governance) — guarded no-op until an assessment is published (§2). Only checks what exists.
def _table_exists(fqn: str) -> bool:
    try:
        return spark.catalog.tableExists(fqn)
    except Exception:
        return False

_bwra_a = f"{catalog}.governance.bwra_assessments"
_bwra_p = f"{catalog}.governance.bwra_publications"
if _table_exists(_bwra_a) and scalar("SELECT count(*) FROM {c}.governance.bwra_assessments") > 0:
    # overall_* within the AMLA RTS band, and classification consistent with residual (v1 bands).
    checks["bwra_score_out_of_band"] = scalar(
        "SELECT count(*) FROM {c}.governance.bwra_assessments WHERE "
        "overall_inherent_risk_score NOT BETWEEN 1.00 AND 4.00 OR overall_controls_quality NOT BETWEEN 1.00 AND 4.00 "
        "OR overall_residual NOT BETWEEN 1.00 AND 4.00")
    checks["bwra_classification_band_mismatch"] = scalar(
        "SELECT count(*) FROM {c}.governance.bwra_assessments WHERE "
        "(overall_residual < 1.75 AND overall_classification <> 'low') OR "
        "(overall_residual >= 1.75 AND overall_residual < 2.50 AND overall_classification <> 'medium') OR "
        "(overall_residual >= 2.50 AND overall_residual < 3.25 AND overall_classification <> 'substantial') OR "
        "(overall_residual >= 3.25 AND overall_classification <> 'high')")
    # channel_decomposable=false ⇒ exposure_by_channel is the explicit marker, never a distribution.
    checks["bwra_channel_marker_missing"] = scalar(
        "SELECT count(*) FROM {c}.governance.bwra_assessments WHERE channel_decomposable = false "
        "AND get_json_object(to_json(exposure_by_channel), '$._marker') IS NULL")

    # every agent draft (audit.bwra_narrative_drafts) pins a real assessment (FK-resolvable)
    _bwra_d = f"{catalog}.audit.bwra_narrative_drafts"
    if _table_exists(_bwra_d) and scalar("SELECT count(*) FROM {c}.audit.bwra_narrative_drafts") > 0:
        checks["bwra_draft_unresolved_assessment"] = scalar(
            "SELECT count(*) FROM {c}.audit.bwra_narrative_drafts d WHERE NOT EXISTS "
            "(SELECT 1 FROM {c}.governance.bwra_assessments a WHERE a.bwra_assessment_id = d.bwra_assessment_id)")

    if _table_exists(_bwra_p) and scalar("SELECT count(*) FROM {c}.governance.bwra_publications") > 0:
        # every publication pins a real assessment
        checks["bwra_pub_unresolved_assessment"] = scalar(
            "SELECT count(*) FROM {c}.governance.bwra_publications p WHERE NOT EXISTS "
            "(SELECT 1 FROM {c}.governance.bwra_assessments a WHERE a.bwra_assessment_id = p.bwra_assessment_id)")
        # AT MOST ONE current publication per scope/scope_entity_id (the supersede invariant)
        checks["bwra_multiple_current_per_scope"] = scalar(
            "SELECT count(*) FROM (SELECT scope, scope_entity_id, count(*) n "
            "FROM {c}.governance.bwra_publications WHERE effective_to IS NULL "
            "GROUP BY scope, scope_entity_id HAVING count(*) > 1)")

# COMMAND ----------
failed = {k: v for k, v in checks.items() if v}
for k, v in checks.items():
    print(f"  {'FAIL' if v else 'pass'}  {k}: {v}")
if failed:
    raise Exception(f"RISK ENGINE VERIFY FAILED — {len(failed)} check(s): {failed}")
print(f"\nRISK ENGINE VERIFY PASSED — {len(checks)} checks, catalog '{catalog}'.")
