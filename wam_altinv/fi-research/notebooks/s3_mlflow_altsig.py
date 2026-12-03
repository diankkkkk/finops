# Databricks notebook source
# MAGIC %md
# MAGIC # S3 · AltSig Factor Model — real MLflow experiment + UC model
# MAGIC
# MAGIC Screen 3 ("Alternative Signal Engine") capability pillar is **MLflow experiment tracking +
# MAGIC UC lineage**. The Delta tables (`gold_experiment_runs`, `gold_factor_model_*`) are the app's
# MAGIC query layer; this notebook adds the *real* MLflow artifacts behind them:
# MAGIC
# MAGIC 1. Logs the **72-run parameter sweep** (universe × lookback × objective × NLP on/off) to a
# MAGIC    real MLflow experiment — Sharpe / max-drawdown / turnover / information-ratio per run.
# MAGIC 2. Registers the **recommended config (`exp_001`)** as the UC model
# MAGIC    `state_street_demo_catalog.fi_demo.fi_altsig_factor_model` with a **Champion** alias and
# MAGIC    certification tags.
# MAGIC
# MAGIC The registered model is a `pyfunc` wrapper around the with-AltSig factor coefficients
# MAGIC (`gold_factor_model_params`, variant `altsig`): it predicts issuer OAS (bps) from the
# MAGIC systematic factors **plus** the alt signals (covenant z-score, management tone, OAS momentum,
# MAGIC cross-source agreement) that recover the Boeing credit-event move the baseline misses.
# MAGIC
# MAGIC **Run on a cluster / serverless** — `mlflow` runs on the Databricks runtime and is not
# MAGIC installable in the local pipeline environment.

# COMMAND ----------

# MAGIC %pip install -q mlflow==2.19.0
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

CATALOG = "state_street_demo_catalog"
SCHEMA = "fi_demo"
NS = f"{CATALOG}.{SCHEMA}"

MODEL_NAME = f"{NS}.fi_altsig_factor_model"
EXPERIMENT_PATH = "/Shared/fi_demo/altsig_factor_sweep"
CHAMPION_ALIAS = "Champion"

print(f"Namespace        : {NS}")
print(f"Experiment       : {EXPERIMENT_PATH}")
print(f"UC model         : {MODEL_NAME}")

# COMMAND ----------

import mlflow
import pandas as pd

print("mlflow version:", mlflow.__version__)

# UC model registry — register models into Unity Catalog (3-level name).
mlflow.set_registry_uri("databricks-uc")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Log the 72-run parameter sweep to MLflow
# MAGIC
# MAGIC One MLflow run per row of `gold_experiment_runs`. We log the sweep dimensions as params and
# MAGIC the backtest results as metrics, and tag the certified winner so it's filterable in the UI.

# COMMAND ----------

runs_pdf = spark.table(f"{NS}.gold_experiment_runs").toPandas()
print(f"Loaded {len(runs_pdf)} experiment runs")
assert len(runs_pdf) == 72, f"expected 72 runs, got {len(runs_pdf)}"

recommended = runs_pdf[runs_pdf["is_recommended"]].iloc[0]
print("Recommended config (exp_001):")
print(recommended[["run_id", "universe", "lookback_days", "objective",
                   "nlp_signals", "sharpe", "turnover_pct", "information_ratio"]].to_string())

# COMMAND ----------

mlflow.set_experiment(EXPERIMENT_PATH)

# Map each synthetic run_id -> the real MLflow run_id we create, so we can attach
# the registered model to the certified run later.
mlflow_run_ids = {}

for _, r in runs_pdf.iterrows():
    run_name = f"{r['run_id']}_{r['universe']}_{r['lookback_days']}d_{r['objective']}"
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.log_params({
            "config_id": r["run_id"],
            "universe": r["universe"],
            "lookback_days": int(r["lookback_days"]),
            "objective": r["objective"],
            "nlp_signals": bool(r["nlp_signals"]),
        })
        mlflow.log_metrics({
            "sharpe": float(r["sharpe"]),
            "max_drawdown": float(r["max_drawdown"]),
            "turnover_pct": float(r["turnover_pct"]),
            "information_ratio": float(r["information_ratio"]),
        })
        mlflow.set_tags({
            "within_turnover_constraint": str(bool(r["within_turnover_constraint"])),
            "catches_ba_blowout": str(bool(r["catches_ba_blowout"])),
            "status": r["status"],
            "is_recommended": str(bool(r["is_recommended"])),
            "alt_signal": "covenant_tone_fomc_sentiment",
        })
        mlflow_run_ids[r["run_id"]] = run.info.run_id

print(f"Logged {len(mlflow_run_ids)} MLflow runs to {EXPERIMENT_PATH}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. The AltSig factor model (pyfunc)
# MAGIC
# MAGIC A linear factor model over the systematic factors + alt signals, with coefficients taken
# MAGIC from `gold_factor_model_params` (variant `altsig`). Predicts issuer OAS in bps.

# COMMAND ----------

params_pdf = spark.table(f"{NS}.gold_factor_model_params").toPandas()
altsig_coefs = (params_pdf[params_pdf["model_variant"] == "altsig"]
                .set_index("factor_name")["coefficient"].astype(float).to_dict())
print("AltSig coefficients:")
for k, v in altsig_coefs.items():
    print(f"  {k:<24} {v}")

FEATURE_COLS = [
    "rating_level", "sector", "macro_bbb_oas",
    "covenant_zscore", "mgmt_tone", "oas_momentum_7d", "cross_source_agreement",
]

# COMMAND ----------

class AltSigFactorModel(mlflow.pyfunc.PythonModel):
    """Linear with-AltSig factor model: predicts issuer OAS (bps).

    pred = intercept + sum(coef_f * feature_f) over the systematic factors
    (rating_level, sector, macro_bbb_oas) and the alt signals (covenant_zscore,
    mgmt_tone, oas_momentum_7d, cross_source_agreement).
    """

    def __init__(self, coefficients, feature_cols):
        self.coef = coefficients
        self.feature_cols = feature_cols

    def predict(self, context, model_input, params=None):
        df = model_input.copy()
        pred = float(self.coef.get("intercept", 0.0))
        out = pred
        for f in self.feature_cols:
            out = out + df[f].astype(float) * float(self.coef.get(f, 0.0))
        return out.round(2)

# COMMAND ----------

from mlflow.models.signature import infer_signature

# Representative input row (Boeing-like, mid-event): BBB- industrial under credit stress.
input_example = pd.DataFrame([{
    "rating_level": 8.0,        # BBB- (numeric rating ladder)
    "sector": 4.0,             # Industrials bucket
    "macro_bbb_oas": 145.0,    # prevailing BBB OAS, bps
    "covenant_zscore": -1.8,   # covenant headroom compressed
    "mgmt_tone": -0.6,         # deteriorating management tone
    "oas_momentum_7d": 22.0,   # spread widening momentum, bps
    "cross_source_agreement": 0.9,  # high agreement on the flag
}])

_model = AltSigFactorModel(altsig_coefs, FEATURE_COLS)
example_pred = _model.predict(None, input_example)
print("Example prediction (OAS bps):", float(example_pred.iloc[0]))
signature = infer_signature(input_example, example_pred)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Register `exp_001` as the UC model + Champion alias
# MAGIC
# MAGIC We log the model under the certified run (`exp_001`) and register it to Unity Catalog, then
# MAGIC promote that version to the **Champion** alias and stamp certification tags.

# COMMAND ----------

certified_run_id = mlflow_run_ids[recommended["run_id"]]

with mlflow.start_run(run_id=certified_run_id):
    logged = mlflow.pyfunc.log_model(
        artifact_path="altsig_factor_model",
        python_model=AltSigFactorModel(altsig_coefs, FEATURE_COLS),
        signature=signature,
        input_example=input_example,
        registered_model_name=MODEL_NAME,
    )
    # Also persist the coefficients as a readable param set on the certified run.
    mlflow.log_dict(altsig_coefs, "altsig_coefficients.json")

print("Logged + registered:", logged.model_uri)

# COMMAND ----------

from mlflow.tracking import MlflowClient

client = MlflowClient()

# The version just registered is the latest version of the UC model.
versions = client.search_model_versions(f"name = '{MODEL_NAME}'")
latest = max(versions, key=lambda v: int(v.version))
print(f"Registered version: {latest.version}")

# Champion alias -> the certified version.
client.set_registered_model_alias(MODEL_NAME, CHAMPION_ALIAS, latest.version)

# Certification tags on the model version.
certified_by = recommended.get("certified_by") or "Quant Research Lead"
certified_date = str(recommended.get("certified_date") or "")
client.set_model_version_tag(MODEL_NAME, latest.version, "certified", "true")
client.set_model_version_tag(MODEL_NAME, latest.version, "certified_by", certified_by)
client.set_model_version_tag(MODEL_NAME, latest.version, "certified_date", certified_date)
client.set_model_version_tag(MODEL_NAME, latest.version, "config_id", recommended["run_id"])
client.set_model_version_tag(MODEL_NAME, latest.version, "universe", recommended["universe"])
client.set_model_version_tag(MODEL_NAME, latest.version, "objective", recommended["objective"])
client.set_model_version_tag(MODEL_NAME, latest.version, "lookback_days", str(int(recommended["lookback_days"])))
client.set_model_version_tag(MODEL_NAME, latest.version, "nlp_signals", str(bool(recommended["nlp_signals"])))
client.set_model_version_tag(MODEL_NAME, latest.version, "sharpe", str(float(recommended["sharpe"])))
client.set_model_version_tag(MODEL_NAME, latest.version, "catches_ba_blowout", "true")

# Model-level description.
client.update_registered_model(
    MODEL_NAME,
    description=("With-AltSig credit factor model. Certified config exp_001 "
                 f"({recommended['universe']}, {int(recommended['lookback_days'])}d lookback, "
                 f"{recommended['objective']} objective, NLP on). Predicts issuer OAS (bps) and "
                 "recovers the Boeing credit-event move the baseline misses."),
)

print(f"Champion alias -> version {latest.version}; certification tags set.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Verify — load Champion by alias and score

# COMMAND ----------

champion = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}@{CHAMPION_ALIAS}")
pred = champion.predict(input_example)
print(f"Champion ({MODEL_NAME}@{CHAMPION_ALIAS}) prediction (OAS bps):", float(pred.iloc[0]))

print("\nDone:")
print(f"  - Experiment : {EXPERIMENT_PATH}  ({len(mlflow_run_ids)} runs)")
print(f"  - UC model   : {MODEL_NAME}  (version {latest.version}, @{CHAMPION_ALIAS})")
