# Databricks notebook source
# MAGIC %md
# MAGIC # Train Client Renewal Propensity Model
# MAGIC
# MAGIC Binary classifier predicting which clients are likely to churn at renewal.
# MAGIC Labels derive from `contracts_clm.renewal_status` (any "Lost" or "At-Risk" → positive class).
# MAGIC
# MAGIC - Registers as `{catalog}.{gold}.client_renewal_propensity`
# MAGIC - Writes scores to `{catalog}.{gold}.client_propensity_scores`

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")
BRONZE = dbutils.widgets.get("bronze_schema")

# COMMAND ----------

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.metrics import roc_auc_score, classification_report
from sklearn.model_selection import train_test_split
from mlflow.models.signature import infer_signature
from pyspark.sql import functions as F

mlflow.set_registry_uri("databricks-uc")
MODEL_NAME = f"{CATALOG}.{GOLD}.client_renewal_propensity"

# COMMAND ----------

# Build feature table
profitability = spark.table(f"`{CATALOG}`.`{GOLD}`.client_profitability")
contracts = spark.table(f"`{CATALOG}`.`{BRONZE}`.contracts_clm")
clients = spark.table(f"`{CATALOG}`.`{BRONZE}`.client_master")

# Aggregate contract-level signals to client level: counts of each renewal_status
client_renewal = (contracts.groupBy("client_id")
    .agg(
        F.sum(F.when(F.col("renewal_status").isin("Lost", "Up_For_Renewal"), 1).otherwise(0))
            .alias("n_at_risk_contracts"),
        F.count("contract_id").alias("n_contracts"),
        F.avg("discount_pct").alias("avg_discount"),
        F.avg("annual_contract_value_usd").alias("avg_acv"),
    )
    .withColumn("at_risk_ratio", F.col("n_at_risk_contracts") / F.col("n_contracts"))
)

# Label = client_master.account_status in ("At-Risk", "Churned") OR at_risk_ratio >= 0.5
labels = (clients.join(client_renewal, on="client_id", how="left")
    .withColumn("label_will_churn",
                F.when((F.col("account_status").isin("At-Risk", "Churned"))
                       | (F.coalesce(F.col("at_risk_ratio"), F.lit(0.0)) >= 0.5),
                       F.lit(1)).otherwise(F.lit(0)))
    .select("client_id", "label_will_churn", "n_contracts", "avg_discount", "avg_acv"))

# Feature: usage_vs_entitlement summary (avg utilization, share-of-overage)
uve = spark.table(f"`{CATALOG}`.`{GOLD}`.usage_vs_entitlement")
usage_features = (uve.groupBy("client_id")
    .agg(
        F.avg("utilization_pct").alias("avg_utilization"),
        F.avg(F.when(F.col("usage_status") == "Overage", 1.0).otherwise(0.0)).alias("share_overage"),
        F.avg(F.when(F.col("usage_status") == "Under-utilized", 1.0).otherwise(0.0)).alias("share_under"),
    ))

full = (profitability
    .join(usage_features, on="client_id", how="left")
    .join(labels, on="client_id", how="inner")
    .toPandas())

print(f"Training set: {len(full):,} clients; positive class share: {full['label_will_churn'].mean():.2%}")

# COMMAND ----------

NUM_FEATURES = [
    "revenue_ttm_usd", "net_margin_pct", "content_cost_ttm_usd", "infra_cost_ttm_usd",
    "avg_utilization", "share_overage", "share_under",
    "n_contracts", "avg_discount", "avg_acv",
]
CAT_FEATURES = ["segment", "tier", "region"]
FEATURES = NUM_FEATURES + CAT_FEATURES

X = full[FEATURES].copy()
for c in NUM_FEATURES:
    X[c] = pd.to_numeric(X[c], errors="coerce").fillna(0.0)
for c in CAT_FEATURES:
    X[c] = X[c].fillna("Unknown")

y = full["label_will_churn"].astype(int)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

preprocess = ColumnTransformer([
    ("num", StandardScaler(), NUM_FEATURES),
    ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_FEATURES),
])
pipe = Pipeline([
    ("preprocess", preprocess),
    ("model", GradientBoostingClassifier(
        n_estimators=200, max_depth=3, learning_rate=0.06, random_state=42,
    )),
])

with mlflow.start_run(run_name="client_renewal_propensity") as run:
    pipe.fit(X_train, y_train)
    proba_test = pipe.predict_proba(X_test)[:, 1]
    auc = roc_auc_score(y_test, proba_test)
    mlflow.log_metric("auc", float(auc))
    mlflow.log_metric("n_train", int(len(X_train)))
    mlflow.log_metric("positive_share", float(y_train.mean()))

    signature = infer_signature(X_train.head(20), pipe.predict_proba(X_train.head(20))[:, 1])
    mlflow.sklearn.log_model(
        sk_model=pipe,
        artifact_path="model",
        registered_model_name=MODEL_NAME,
        signature=signature,
        input_example=X_train.head(3),
    )
    run_id = run.info.run_id

print(f"Trained. Run ID: {run_id}. Holdout AUC: {auc:.3f}")

# COMMAND ----------

# Score every client and write to gold
full["churn_probability"] = pipe.predict_proba(X)[:, 1]
full["risk_band"] = pd.cut(
    full["churn_probability"],
    bins=[-0.001, 0.2, 0.5, 0.8, 1.0],
    labels=["Low", "Moderate", "High", "Critical"],
)
full["recommended_action"] = full.apply(
    lambda r: (
        "Schedule executive renewal review"
        if r["churn_probability"] >= 0.8 else
        "Send proactive value-realization brief"
        if r["churn_probability"] >= 0.5 else
        "Upsell candidate — overage pattern" if r["share_overage"] > 0.25 else
        "Maintain — quarterly check-in"
    ),
    axis=1,
)
full["model_run_id"] = run_id
full["model_name"] = MODEL_NAME

out_cols = [
    "client_id", "client_name", "segment", "tier", "region",
    "revenue_ttm_usd", "net_margin_pct",
    "avg_utilization", "share_overage",
    "churn_probability", "risk_band", "recommended_action",
    "model_run_id", "model_name",
]
out_df = full[out_cols].copy()
out_df["risk_band"] = out_df["risk_band"].astype(str)

(spark.createDataFrame(out_df)
    .write.mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(f"`{CATALOG}`.`{GOLD}`.client_propensity_scores"))

print(f"Wrote {len(out_df):,} client scores to {CATALOG}.{GOLD}.client_propensity_scores")

# COMMAND ----------

dbutils.notebook.exit(f"OK: client_renewal_propensity trained, run_id={run_id}, AUC={auc:.3f}")
