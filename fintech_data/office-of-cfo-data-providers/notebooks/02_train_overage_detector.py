# Databricks notebook source
# MAGIC %md
# MAGIC # Train Overage Anomaly Detector
# MAGIC
# MAGIC Reads `gold.usage_vs_entitlement` and trains an Isolation Forest to score
# MAGIC client × product × month observations as "needs CFO attention" anomalies.
# MAGIC
# MAGIC - Registers the model to UC Model Registry as `{catalog}.{gold}.overage_anomaly_detector`
# MAGIC - Scores all rows and writes `{catalog}.{gold}.overage_anomaly_scores` for the app

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")

# COMMAND ----------

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
from mlflow.models.signature import infer_signature
from pyspark.sql import functions as F

mlflow.set_registry_uri("databricks-uc")
MODEL_NAME = f"{CATALOG}.{GOLD}.overage_anomaly_detector"

# COMMAND ----------

# Pull training data from gold.usage_vs_entitlement
src = spark.table(f"`{CATALOG}`.`{GOLD}`.usage_vs_entitlement")
print(f"Source rows: {src.count():,}")

pdf = (src.select(
    "client_id", "product_id", "month", "segment", "tier", "region",
    "product_family", "utilization_pct", "overage_calls", "leakage_revenue_usd",
    "blocked_overage_calls", "actual_calls", "entitled_calls",
).toPandas())

pdf["log_actual_calls"] = np.log1p(pdf["actual_calls"].astype(float))
pdf["log_entitled_calls"] = np.log1p(pdf["entitled_calls"].astype(float))
pdf["log_overage"] = np.log1p(pdf["overage_calls"].astype(float))
pdf["log_blocked"] = np.log1p(pdf["blocked_overage_calls"].astype(float))

NUM_FEATURES = [
    "utilization_pct", "log_actual_calls", "log_entitled_calls",
    "log_overage", "log_blocked",
]
CAT_FEATURES = ["segment", "tier", "region", "product_family"]
FEATURES = NUM_FEATURES + CAT_FEATURES

X = pdf[FEATURES].fillna({c: 0.0 for c in NUM_FEATURES} | {c: "Unknown" for c in CAT_FEATURES})

# COMMAND ----------

preprocess = ColumnTransformer([
    ("num", StandardScaler(), NUM_FEATURES),
    ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_FEATURES),
])

pipe = Pipeline([
    ("preprocess", preprocess),
    ("model", IsolationForest(
        n_estimators=200,
        contamination=0.08,    # ~8% of usage observations are anomalous (matches data gen)
        random_state=42,
        n_jobs=-1,
    )),
])

with mlflow.start_run(run_name="overage_anomaly_detector") as run:
    pipe.fit(X)

    # Score in-sample for the demo's "investigate queue"
    pdf["anomaly_score"] = -pipe.named_steps["model"].score_samples(
        pipe.named_steps["preprocess"].transform(X)
    )  # higher = more anomalous
    pdf["is_anomaly"] = pipe.predict(X) == -1

    mlflow.log_param("contamination", 0.08)
    mlflow.log_param("n_estimators", 200)
    mlflow.log_metric("share_flagged", float(pdf["is_anomaly"].mean()))
    mlflow.log_metric("rows_scored", int(len(pdf)))

    signature = infer_signature(X.head(50), pdf[["anomaly_score", "is_anomaly"]].head(50))
    mlflow.sklearn.log_model(
        sk_model=pipe,
        artifact_path="model",
        registered_model_name=MODEL_NAME,
        signature=signature,
        input_example=X.head(3),
    )
    run_id = run.info.run_id

print(f"Trained. Run ID: {run_id}. Share flagged: {pdf['is_anomaly'].mean():.2%}")

# COMMAND ----------

# Write scored predictions back to UC
out = pdf[["client_id", "product_id", "month", "anomaly_score", "is_anomaly"]].copy()
out["model_run_id"] = run_id
out["model_name"] = MODEL_NAME

(spark.createDataFrame(out)
    .write.mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(f"`{CATALOG}`.`{GOLD}`.overage_anomaly_scores"))

print(f"Wrote {len(out):,} scored rows to {CATALOG}.{GOLD}.overage_anomaly_scores")

# COMMAND ----------

dbutils.notebook.exit(f"OK: overage_anomaly_detector trained, run_id={run_id}")
