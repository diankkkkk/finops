# Databricks notebook source
# MAGIC %md
# MAGIC # Credit Risk Early Warning Model -- Training Notebook
# MAGIC
# MAGIC **Model:** LightGBM binary classifier predicting next-quarter portfolio company deterioration
# MAGIC
# MAGIC **Features:** Engineered from `gold.portfolio_kpis_quarterly` + `gold.covenant_compliance` via DLT pipeline
# MAGIC
# MAGIC **Feature Store:** Logged with `FeatureEngineeringClient` for auto-lookup at serving time
# MAGIC
# MAGIC **Registry:** `ironshore_capital_catalog.default.credit_risk_early_warning`

# COMMAND ----------

# MAGIC %pip install lightgbm mlflow databricks-feature-engineering shap
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Setup & Configuration
import mlflow
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
import matplotlib.pyplot as plt
from sklearn.metrics import (
    roc_auc_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report,
)
CATALOG = "ironshore_capital_catalog"
FEATURE_TABLE = f"{CATALOG}.ml.credit_risk_features"
MODEL_NAME = f"{CATALOG}.default.credit_risk_early_warning"
_user = spark.sql("SELECT current_user()").first()[0]
EXPERIMENT_NAME = f"/Users/{_user}/credit_risk_early_warning"

mlflow.set_experiment(EXPERIMENT_NAME)

print(f"Feature table: {FEATURE_TABLE}")
print(f"Model registry: {MODEL_NAME}")

# COMMAND ----------

# DBTITLE 1,Load Feature Table
df = spark.table(FEATURE_TABLE).toPandas()
print(f"Total rows: {len(df)}")
print(f"Columns: {len(df.columns)}")

# Coerce numeric columns -- Spark decimals/nulls can arrive as object dtype in pandas
KEY_COLS = ["company_id", "quarter", "quarter_end_date"]
CONTEXT_COLS = ["company_name", "sector", "fund_name", "current_status"]
LABEL_COL = "next_quarter_deterioration"
non_numeric = set(KEY_COLS + CONTEXT_COLS + [LABEL_COL])

for col in df.columns:
    if col not in non_numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce")

# Drop rows with no label (last quarter per company -- no future to predict)
df_labeled = df[df["next_quarter_deterioration"].notna()].copy()
df_labeled["next_quarter_deterioration"] = df_labeled["next_quarter_deterioration"].astype(int)

pos = df_labeled["next_quarter_deterioration"].sum()
neg = len(df_labeled) - pos
print(f"Labeled rows: {len(df_labeled)} ({pos} positive, {neg} negative)")
print(f"Positive rate: {pos / len(df_labeled):.1%}")

# Show label distribution by quarter
print("\nLabel distribution by quarter:")
print(df_labeled.groupby("quarter")["next_quarter_deterioration"].agg(["sum", "count"]).to_string())

# COMMAND ----------

# DBTITLE 1,Temporal Train/Test Split + LightGBM Training

# Stratified split: ensures both train and test have positive examples.
# Temporal split would be ideal but all 4 positive labels cluster in the final
# quarters, leaving zero positives in training -- so we stratify instead.
from sklearn.model_selection import train_test_split

X_all = df_labeled.drop(columns=["next_quarter_deterioration"])
y_all = df_labeled["next_quarter_deterioration"]

train_df, test_df = train_test_split(
    df_labeled, test_size=0.2, random_state=42, stratify=y_all
)

print(f"Train: {len(train_df)} rows")
print(f"Test:  {len(test_df)} rows")
print(f"Train positives: {train_df['next_quarter_deterioration'].sum()}")
print(f"Test positives:  {test_df['next_quarter_deterioration'].sum()}")

# Columns to exclude from features
DROP_COLS = KEY_COLS + CONTEXT_COLS + [LABEL_COL]

feature_cols = [c for c in df_labeled.columns if c not in DROP_COLS]
print(f"\nFeature columns ({len(feature_cols)}): {feature_cols}")

# Fill NaN in features (first quarter per company has NULL deltas from LAG/window functions)
train_df[feature_cols] = train_df[feature_cols].fillna(0)
test_df[feature_cols] = test_df[feature_cols].fillna(0)

X_train = train_df[feature_cols]
y_train = train_df[LABEL_COL]
X_test = test_df[feature_cols]
y_test = test_df[LABEL_COL]

# Calculate class weight from training set
train_pos = y_train.sum()
train_neg = len(y_train) - train_pos
spw = train_neg / max(train_pos, 1)
print(f"\nscale_pos_weight: {spw:.1f}")

# LightGBM parameters -- conservative for small dataset
params = {
    "objective": "binary",
    "metric": "auc",
    "scale_pos_weight": spw,
    "num_leaves": 8,
    "max_depth": 3,
    "learning_rate": 0.05,
    "n_estimators": 100,
    "min_child_samples": 5,
    "reg_alpha": 1.0,
    "reg_lambda": 1.0,
    "verbose": -1,
    "random_state": 42,
}

with mlflow.start_run(run_name="lgbm_credit_risk_v1") as run:
    mlflow.lightgbm.autolog(log_models=False)  # We'll log via Feature Store instead

    model = lgb.LGBMClassifier(**params)
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_test, y_test)],
        eval_metric="auc",
    )

    # -- Metrics --
    y_pred_proba = model.predict_proba(X_test)[:, 1]
    y_pred = (y_pred_proba >= 0.5).astype(int)

    auc = roc_auc_score(y_test, y_pred_proba) if y_test.sum() > 0 else 0.0
    precision = precision_score(y_test, y_pred, zero_division=0)
    recall = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)

    mlflow.log_metrics({
        "test_auc": auc,
        "test_precision": precision,
        "test_recall": recall,
        "test_f1": f1,
        "train_size": len(X_train),
        "test_size": len(X_test),
        "n_features": len(feature_cols),
        "positive_rate": pos / len(df_labeled),
    })

    print(f"\n--- Test Metrics ---")
    print(f"AUC:       {auc:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall:    {recall:.4f}")
    print(f"F1:        {f1:.4f}")
    print(f"\nConfusion Matrix:\n{confusion_matrix(y_test, y_pred)}")
    print(f"\n{classification_report(y_test, y_pred, target_names=['No Deterioration', 'Deterioration'])}")

    # -- Feature Importance --
    importance_df = pd.DataFrame({
        "feature": feature_cols,
        "importance": model.feature_importances_,
    }).sort_values("importance", ascending=False)
    print("\nTop 15 features:")
    print(importance_df.head(15).to_string(index=False))

    fig_imp, ax_imp = plt.subplots(figsize=(10, 8))
    importance_df.head(20).plot.barh(x="feature", y="importance", ax=ax_imp)
    ax_imp.set_title("Feature Importance (Top 20)")
    ax_imp.invert_yaxis()
    plt.tight_layout()
    mlflow.log_figure(fig_imp, "feature_importance.png")
    plt.show()

    # -- SHAP --
    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X_test)
    if isinstance(shap_values, list):
        shap_values = shap_values[1]  # positive class

    fig_shap, ax_shap = plt.subplots(figsize=(10, 8))
    shap.summary_plot(shap_values, X_test, show=False)
    plt.tight_layout()
    mlflow.log_figure(plt.gcf(), "shap_summary.png")
    plt.show()

    RUN_ID = run.info.run_id
    print(f"\nMLflow run ID: {RUN_ID}")

# COMMAND ----------

# DBTITLE 1,Log Model with Embedded Feature Cache

# Wrap the LightGBM model with an embedded feature cache (the full feature table
# serialized as a parquet artifact). At inference time the wrapper just looks up
# the row by (company_id, quarter) — no Spark or SQL Connector needed.

import os
import tempfile

# Save feature table as a parquet artifact
feature_cache_df = df.copy()  # df is the full feature table loaded earlier
for col in feature_cols:
    feature_cache_df[col] = pd.to_numeric(feature_cache_df[col], errors="coerce").fillna(0)

feature_cache_path = os.path.join(tempfile.mkdtemp(), "feature_cache.parquet")
feature_cache_df.to_parquet(feature_cache_path, index=False)
print(f"Feature cache: {len(feature_cache_df)} rows saved to {feature_cache_path}")

class CreditRiskModelWrapper(mlflow.pyfunc.PythonModel):
    """Wraps LightGBM model with embedded feature lookup from parquet cache."""

    def __init__(self, lgbm_model, feature_columns):
        self.lgbm_model = lgbm_model
        self.feature_columns = feature_columns

    def load_context(self, context):
        import pandas as pd
        self._feature_cache = pd.read_parquet(context.artifacts["feature_cache"])

    def predict(self, context, model_input, params=None):
        import pandas as pd

        keys = model_input[["company_id", "quarter"]].copy()
        merged = keys.merge(self._feature_cache, on=["company_id", "quarter"], how="left")

        for col in self.feature_columns:
            if col in merged.columns:
                merged[col] = pd.to_numeric(merged[col], errors="coerce").fillna(0)
            else:
                merged[col] = 0.0

        X = merged[self.feature_columns]
        proba = self.lgbm_model.predict_proba(X)[:, 1]

        def _band(s):
            if s >= 0.4:
                return "Red"
            elif s >= 0.15:
                return "Yellow"
            return "Green"

        return pd.DataFrame({
            "company_id": keys["company_id"].values,
            "quarter": keys["quarter"].values,
            "risk_probability": proba,
            "risk_band": [_band(p) for p in proba],
        })

wrapped_model = CreditRiskModelWrapper(model, feature_cols)

from mlflow.models.signature import ModelSignature
from mlflow.types.schema import Schema, ColSpec

input_schema = Schema([
    ColSpec("string", "company_id"),
    ColSpec("string", "quarter"),
])
output_schema = Schema([
    ColSpec("string", "company_id"),
    ColSpec("string", "quarter"),
    ColSpec("double", "risk_probability"),
    ColSpec("string", "risk_band"),
])
signature = ModelSignature(inputs=input_schema, outputs=output_schema)

input_example = pd.DataFrame({
    "company_id": ["PC-001"],
    "quarter": ["Q1 2026"],
})

with mlflow.start_run(run_id=RUN_ID):
    mlflow.pyfunc.log_model(
        artifact_path="model",
        python_model=wrapped_model,
        signature=signature,
        input_example=input_example,
        artifacts={"feature_cache": feature_cache_path},
        pip_requirements=[
            "lightgbm",
            "pandas",
            "numpy",
            "pyarrow",
        ],
        registered_model_name=MODEL_NAME,
    )

print(f"Model logged and registered as: {MODEL_NAME}")

# COMMAND ----------

# DBTITLE 1,Set Champion Alias
import mlflow

client = mlflow.MlflowClient()
# Get the latest version
latest_versions = client.search_model_versions(f"name='{MODEL_NAME}'")
latest_version = max(v.version for v in latest_versions)

client.set_registered_model_alias(MODEL_NAME, "champion", latest_version)
print(f"Set 'champion' alias on version {latest_version}")

# COMMAND ----------

# DBTITLE 1,Validation -- Score All Companies for Q1 2026
# Score the full dataset to verify scenario companies rank correctly

df_latest = df[df["quarter"] == "Q1 2026"].copy()
df_latest[feature_cols] = df_latest[feature_cols].fillna(0)
X_latest = df_latest[feature_cols]
df_latest["risk_score"] = model.predict_proba(X_latest)[:, 1]

results = (
    df_latest[["company_id", "company_name", "quarter", "current_status", "risk_score"]]
    .sort_values("risk_score", ascending=False)
    .reset_index(drop=True)
)

print("=== Q1 2026 Risk Scores (All Companies) ===\n")
print(results.to_string(index=False))

# Verify scenario companies
print("\n=== Scenario Company Verification ===")
scenarios = {
    "PC-002": ("Trident Industrial Services", "HIGH - 2 breaches"),
    "PC-003": ("Crestline Fiber Networks", "HIGH - 2 breaches"),
    "PC-001": ("Titan Aerospace Systems", "MODERATE - Watch"),
    "PC-004": ("Solaris Energy Components", "LOW - Green/Exit"),
}
for cid, (name, expected) in scenarios.items():
    row = results[results["company_id"] == cid]
    if not row.empty:
        score = row.iloc[0]["risk_score"]
        print(f"  {cid} {name:30s} Score: {score:.3f}  (Expected: {expected})")
    else:
        print(f"  {cid} {name:30s} NOT FOUND in Q1 2026 data")
