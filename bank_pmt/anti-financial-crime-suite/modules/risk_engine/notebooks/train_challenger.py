# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — train + evaluate the learned challenger
# MAGIC The learning pipeline: build the training frame from realized outcomes → fit a learned scorer
# MAGIC → evaluate it head-to-head against the current champion on a temporal holdout → register it as
# MAGIC a **challenger** (never auto-promoted). This is the machine that turns the institution's own
# MAGIC closed cases into a better model over time.
# MAGIC
# MAGIC **On synthetic data this is a REHEARSAL.** `v_risk_training_labels` is empty until the
# MAGIC investigations/reporting modules produce closed outcomes, so there is nothing real to learn
# MAGIC from. Set `mode=rehearsal` to run the whole pipeline on a throwaway synthetic frame — it proves
# MAGIC the plumbing (train → evaluate → the promote/reject gate) end-to-end and the resulting model is
# MAGIC DISCARDED, not registered. Set `mode=production` once real outcomes exist; it reads the labels
# MAGIC view and, if the challenger wins, registers it as a challenger for independent-validation
# MAGIC sign-off before any promotion.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.dropdown("mode", "rehearsal", ["rehearsal", "production"], "Mode")
catalog = dbutils.widgets.get("catalog")
mode = dbutils.widgets.get("mode")

# `risk_engine` is provided by the afc-risk-engine wheel installed on this job's serverless
# environment (see risk_engine_train_job.yml environments.dependencies) — no sys.path shim needed.
from decimal import Decimal
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer
from risk_engine.training.train import train_scorer
from risk_engine.training import evaluate as ev
from risk_engine.training.dataset import synthetic_rehearsal_frame, FEATURE_COLUMNS

print("catalog:", catalog, "| mode:", mode)

# COMMAND ----------
# MAGIC %md ### 1. Build the training frame

# COMMAND ----------
if mode == "production":
    # Real path: how many labelled scores do we actually have? Fail loud with a clear message if none.
    n_labels = spark.sql(f"SELECT count(*) n FROM {catalog}.gold.v_risk_training_labels").collect()[0]["n"]
    n_pos = spark.sql(
        f"SELECT count(*) n FROM {catalog}.gold.v_risk_training_labels WHERE label_adverse = 1"
    ).collect()[0]["n"]
    print(f"labelled scores: {n_labels} ({n_pos} adverse)")
    if n_labels == 0:
        raise RuntimeError(
            "v_risk_training_labels is empty — no realized outcomes yet. The learned challenger is "
            "not trainable until the investigations/reporting modules have produced closed cases/SARs. "
            "Run mode=rehearsal to exercise the pipeline in the meantime."
        )
    # NOTE: assembling the real frame re-derives each scored customer's normalized features from the
    # pinned snapshots via the feature-extraction layer. Built here (Spark + extract available); the
    # trainer/evaluator themselves are Spark-free and unit-tested. Left explicit so the production
    # wiring is reviewed before first real training run.
    raise NotImplementedError(
        "production frame assembly: join v_risk_training_labels to re-derived features here before "
        "first real run — reviewed separately when real outcomes exist."
    )
else:
    frame = synthetic_rehearsal_frame()
    print(f"REHEARSAL frame: {frame.n} rows, {frame.positives} adverse (fabricated — model discarded)")

# COMMAND ----------
# MAGIC %md ### 2. Train the learned scorer

# COMMAND ----------
version = f"rehearsal-{frame.n}" if mode == "rehearsal" else "lr-pending"
challenger = train_scorer(frame, scoring_model_version=version)
print("learned category weights:", {k: float(v) for k, v in challenger._category_weights.items()})
if challenger.negative_coef_factors:
    print("WARNING orientation disagreements (factors the data pulled the 'wrong' way):",
          challenger.negative_coef_factors)

# COMMAND ----------
# MAGIC %md ### 3. Evaluate head-to-head vs the champion (temporal holdout)

# COMMAND ----------
cfg = load_config(spark, catalog)
champion = DeterministicWeightedScorer(cfg.factors_by_segment, cfg.category_weights_by_segment,
                                       risk_factors_version=cfg.risk_factors_version)
names = frame.feature_names

def _row_to_features(row):
    from risk_engine.core.schemas import RiskFeatures
    g = {n: v for n, v in zip(names, row)}
    lvl = ("high" if g["geography.country_of_residence"] >= 0.99 else
           "medium" if g["geography.country_of_residence"] >= 0.34 else "low")
    return RiskFeatures(
        customer_id="EVAL", segment="retail_sme", country_of_residence="XX",
        country_risk_level=lvl, country_risk_id="CR-XX",
        pep_status=("pep" if g["customer.pep_status"] >= 0.5 else "none"),
        sanctions_proximity=g["customer.sanctions_proximity"] >= 0.5,
        adverse_media_count=int(round(g["customer.adverse_media"] * 4)),
        product_risk_input=Decimal(str(1 + 3 * g["product.product_risk"])),
        non_face_to_face=False, third_party_introduced=False, correspondent_banking=False,
        has_nominees=None, has_indirect_control=None, bo_count=None,
    )

def _score(scorer, row):
    r = scorer.score(_row_to_features(row), risk_factors_version=cfg.risk_factors_version,
                     risk_category_weights_version=cfg.risk_category_weights_version,
                     controls_quality=cfg.controls_quality,
                     controls_quality_version=cfg.controls_quality_version)
    return float(r.residual_risk)

res = ev.evaluate(frame, lambda r: _score(champion, r), lambda r: _score(challenger, r))
print(f"holdout: {res.n_test} rows, base rate {res.base_rate:.3f}")
print(f"champion   AUC {res.champion_auc:.3f}  AP {res.champion_ap:.3f}")
print(f"challenger AUC {res.challenger_auc:.3f}  AP {res.challenger_ap:.3f}")
for w in res.warnings:
    print("  warning:", w)
print("RECOMMENDATION:", "PROMOTE (pending sign-off)" if res.recommend_promote else "KEEP CHAMPION")
print("  reason:", res.reason)

# COMMAND ----------
# MAGIC %md ### 4. Register (production only) — never in rehearsal

# COMMAND ----------
if mode == "rehearsal":
    print("REHEARSAL COMPLETE — pipeline proven end-to-end. Model DISCARDED (not registered, not "
          "promoted). Re-run with mode=production once v_risk_training_labels has real outcomes.")
else:
    # Production: register the learned scorer as a CHALLENGER model version in UC (alias 'challenger',
    # never 'champion'). Promotion to champion is a separate, human-signed-off step after independent
    # validation — the evaluate() recommendation is an input to that decision, not the decision.
    raise NotImplementedError(
        "production challenger registration: log the LearnedRiskScorer as a pyfunc under "
        "{catalog}.gold.risk_scorer alias 'challenger', then shadow-score a sample with "
        "scoring_role='challenger'. Wired when the first real training run is approved."
    )
