# Databricks notebook source
# MAGIC %md
# MAGIC # Credit Risk Batch Scoring
# MAGIC
# MAGIC Scores all portfolio companies for a given quarter using the champion credit risk model.
# MAGIC Writes results to `ml.credit_risk_predictions`.
# MAGIC
# MAGIC **Parameter:** `quarter` (e.g., Q1 2026)
# MAGIC
# MAGIC **Runs as:** Lakeflow Job after quarterly data load, or ad-hoc.

# COMMAND ----------

# MAGIC %pip install lightgbm
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Parameters
dbutils.widgets.text("quarter", "Q1 2026", "Scoring Quarter")
quarter = dbutils.widgets.get("quarter")
print(f"Scoring quarter: {quarter}")

# COMMAND ----------

# DBTITLE 1,Setup
import mlflow
import pandas as pd

CATALOG = "ironshore_capital_catalog"
MODEL_NAME = f"{CATALOG}.default.credit_risk_early_warning"
FEATURE_TABLE = f"{CATALOG}.ml.credit_risk_features"
PREDICTIONS_TABLE = f"{CATALOG}.ml.credit_risk_predictions"
MODEL_URI = f"models:/{MODEL_NAME}@champion"

# COMMAND ----------

# DBTITLE 1,Load Champion Model (raw LightGBM from MLflow artifacts)

# Load the pyfunc wrapper to extract the underlying LightGBM model and feature columns.
# We score directly with the raw model to avoid databricks-sql-connector namespace
# conflicts on ML runtimes — features are already loaded via Spark below.
pyfunc_model = mlflow.pyfunc.load_model(MODEL_URI)
unwrapped = pyfunc_model.unwrap_python_model()
lgbm_model = unwrapped.lgbm_model
feature_columns = unwrapped.feature_columns
print(f"Loaded model: {MODEL_URI}")
print(f"Feature columns ({len(feature_columns)}): {feature_columns}")

# COMMAND ----------

# DBTITLE 1,Load Features and Score All Companies

# Get all companies for the target quarter
features_df = spark.table(FEATURE_TABLE).filter(f"quarter = '{quarter}'").toPandas()
print(f"Companies to score: {len(features_df)}")

if len(features_df) == 0:
    dbutils.notebook.exit(f"No data found for quarter {quarter}. Exiting.")

# Coerce feature columns to numeric and fill NaN
for col in feature_columns:
    if col in features_df.columns:
        features_df[col] = pd.to_numeric(features_df[col], errors="coerce").fillna(0)
    else:
        features_df[col] = 0.0

# Score directly with the raw LightGBM model
X = features_df[feature_columns]
risk_scores = lgbm_model.predict_proba(X)[:, 1]

# Merge predictions with context columns
results = features_df[["company_id", "company_name", "quarter", "quarter_end_date",
                        "sector", "fund_name", "current_status"]].copy()
results["risk_score"] = risk_scores

# Get model version from registry
client = mlflow.MlflowClient()
champion_version = client.get_model_version_by_alias(MODEL_NAME, "champion").version
results["model_version"] = int(champion_version)
results["model_uri"] = MODEL_URI
results["scored_at"] = pd.Timestamp.now()

# COMMAND ----------

# DBTITLE 1,Apply Risk Bands

def risk_band(score):
    if score >= 0.4:
        return "Red"
    elif score >= 0.15:
        return "Yellow"
    else:
        return "Green"

results["risk_band"] = results["risk_score"].apply(risk_band)

# Rank by risk score descending
results = results.sort_values("risk_score", ascending=False).reset_index(drop=True)
results["risk_rank"] = range(1, len(results) + 1)

print(f"\n=== Risk Scores for {quarter} ===\n")
display_cols = ["risk_rank", "company_id", "company_name", "current_status",
                "risk_score", "risk_band"]
print(results[display_cols].to_string(index=False))

# COMMAND ----------

# DBTITLE 1,Write to Predictions Table

# Convert to Spark DataFrame and write
results_spark = spark.createDataFrame(results)

# Create table if it doesn't exist, then merge (upsert) for idempotency
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {PREDICTIONS_TABLE} (
        company_id STRING,
        company_name STRING,
        quarter STRING,
        quarter_end_date DATE,
        sector STRING,
        fund_name STRING,
        current_status STRING,
        risk_score DOUBLE,
        risk_band STRING,
        risk_rank INT,
        model_version INT,
        model_uri STRING,
        scored_at TIMESTAMP
    )
    COMMENT 'Credit risk model predictions per company per quarter'
""")

# Register temp view for MERGE
results_spark.createOrReplaceTempView("new_predictions")

spark.sql(f"""
    MERGE INTO {PREDICTIONS_TABLE} AS target
    USING new_predictions AS source
    ON target.company_id = source.company_id AND target.quarter = source.quarter
    WHEN MATCHED THEN UPDATE SET *
    WHEN NOT MATCHED THEN INSERT *
""")

row_count = spark.table(PREDICTIONS_TABLE).filter(f"quarter = '{quarter}'").count()
print(f"\nWrote {row_count} predictions to {PREDICTIONS_TABLE} for {quarter}")

# COMMAND ----------

# DBTITLE 1,Summary

# Show scenario company verification
print(f"=== Scenario Companies for {quarter} ===\n")
scenarios = {
    "PC-002": "Trident Industrial - Expected HIGH risk (2 breaches)",
    "PC-003": "Crestline Fiber Networks - Expected HIGH risk (2 breaches)",
    "PC-001": "Titan Aerospace - Expected MODERATE risk (Watch)",
    "PC-004": "Solaris Energy Components - Expected LOW risk (Green)",
}
for cid, desc in scenarios.items():
    row = results[results["company_id"] == cid]
    if not row.empty:
        r = row.iloc[0]
        print(f"  {cid}: score={r['risk_score']:.3f} band={r['risk_band']:6s} | {desc}")

total = spark.table(PREDICTIONS_TABLE).count()
quarters_scored = spark.table(PREDICTIONS_TABLE).select("quarter").distinct().count()
print(f"\nPredictions table total: {total} rows across {quarters_scored} quarter(s)")
