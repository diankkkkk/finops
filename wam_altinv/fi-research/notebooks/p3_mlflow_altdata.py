# Databricks notebook source
# MAGIC %md
# MAGIC # P3 · Alt-data ablation — real MLflow runs
# MAGIC
# MAGIC Master Plan 2.0 Phase 3 adds 3 Boeing alternative-data signals (supplier-credit / shipping
# MAGIC stress, air-travel demand, safety-incident sentiment) and evaluates them as an **ablation
# MAGIC against the certified AltSig champion** (`exp_001`, NLP-only, Sharpe 0.978) — see
# MAGIC `gold_altdata_ablation`.
# MAGIC
# MAGIC The Delta table `gold_altdata_ablation` is the app's query layer (drives the Screen-3 panel).
# MAGIC This notebook adds the **real MLflow artifacts** behind it, consistent with
# MAGIC `s3_mlflow_altsig.py` (which logs the 72-run sweep): one MLflow run per ablation config,
# MAGIC logging the alt-data dimensions as params and the backtest results as metrics, tagging the
# MAGIC recommended (+All alt-data) config.
# MAGIC
# MAGIC **Run on a cluster / serverless** — `mlflow` runs on the Databricks runtime and is not
# MAGIC installable in the local pipeline environment (same as the 72-run sweep notebook).

# COMMAND ----------

# MAGIC %pip install -q mlflow==2.19.0
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

CATALOG = "state_street_demo_catalog"
SCHEMA = "fi_demo"
NS = f"{CATALOG}.{SCHEMA}"
EXPERIMENT_PATH = "/Shared/fi_demo/altsig_altdata_ablation"

import mlflow

print("mlflow version:", mlflow.__version__)
mlflow.set_experiment(EXPERIMENT_PATH)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Log one MLflow run per ablation config
# MAGIC
# MAGIC Params: the configuration + whether it uses the alt-data signals. Metrics: Sharpe, the
# MAGIC Sharpe lift over the NLP-only champion, the lead time (days the alert fires before the
# MAGIC Boeing spread blowout), event-recovery %, hit rate and turnover. The `+ All alt-data` run is
# MAGIC tagged `recommended` so it is filterable in the MLflow UI and links from the app.

# COMMAND ----------

ablation = spark.table(f"{NS}.gold_altdata_ablation").orderBy("sort_order").collect()

for r in ablation:
    with mlflow.start_run(run_name=r["config"]):
        mlflow.log_param("config", r["config"])
        mlflow.log_param("uses_alt_data", bool(r["uses_alt_data"]))
        mlflow.log_param("baseline", "exp_001 (NLP-only champion)")
        mlflow.log_metric("sharpe", float(r["sharpe"]))
        mlflow.log_metric("sharpe_lift_vs_champion", float(r["sharpe_lift_vs_champion"]))
        mlflow.log_metric("lead_time_days", float(r["lead_time_days"]))
        mlflow.log_metric("event_recovery_pct", float(r["event_recovery_pct"]))
        mlflow.log_metric("hit_rate", float(r["hit_rate"]))
        mlflow.log_metric("turnover_pct", float(r["turnover_pct"]))
        if r["is_recommended"]:
            mlflow.set_tag("recommended", "true")
        mlflow.set_tag("phase", "P3_altdata_ablation")

print(f"Logged {len(ablation)} alt-data ablation runs to {EXPERIMENT_PATH}")

# COMMAND ----------

# MAGIC %md
# MAGIC The 3 hero signals' daily series live in `gold_altdata_signal_daily`; the live forward flag
# MAGIC (current-window elevated Boeing risk at the demo as_of) is `gold_altdata_forward_flag`. The
# MAGIC signals are synthetic-but-calibrated (lead Boeing's spread ~46d); in production they arrive
# MAGIC via Lakeflow Connect / Delta Sharing from alt-data vendors.
