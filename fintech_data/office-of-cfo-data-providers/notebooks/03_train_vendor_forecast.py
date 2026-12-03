# Databricks notebook source
# MAGIC %md
# MAGIC # Train Vendor Cost Forecast
# MAGIC
# MAGIC Per-vendor 6-month forecast using HistGradientBoostingRegressor with
# MAGIC engineered lag + seasonality features:
# MAGIC - `cost_lag_1` — prior month cost
# MAGIC - `cost_lag_3` — 3 months ago
# MAGIC - `cost_lag_12` — 1 year ago (captures year-over-year seasonality)
# MAGIC - `cost_ma_3` — trailing 3-month moving average (recent trend)
# MAGIC - `cost_yoy_pct` — year-over-year growth rate
# MAGIC - `month_of_year`, `quarter` — calendar seasonality
# MAGIC - `month_idx` — secular trend
# MAGIC
# MAGIC Forecast is generated iteratively: predicting month t+1 feeds the lag/MA
# MAGIC features for month t+2, t+3, … so trends and shocks propagate forward.
# MAGIC
# MAGIC - Registers as `{catalog}.{gold}.vendor_cost_forecaster`
# MAGIC - Writes 6-month forecast to `{catalog}.{gold}.vendor_cost_forecast`

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")

# COMMAND ----------

from datetime import date
import mlflow, mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.metrics import mean_absolute_error
from mlflow.models.signature import infer_signature
from dateutil.relativedelta import relativedelta

mlflow.set_registry_uri("databricks-uc")
MODEL_NAME = f"{CATALOG}.{GOLD}.vendor_cost_forecaster"

# COMMAND ----------

src = spark.table(f"`{CATALOG}`.`{GOLD}`.vendor_margin_attribution")
print(f"Source rows: {src.count():,}")

# Sum to vendor × month — the forecast grain
agg = (src.groupBy("vendor_name", "month")
       .agg({"cost_usd": "sum"}).toPandas()
       .rename(columns={"sum(cost_usd)": "cost_usd"}))
agg["month"] = pd.to_datetime(agg["month"])
agg = agg.sort_values(["vendor_name", "month"]).reset_index(drop=True)
print(f"Vendor × month rows: {len(agg)}")

# COMMAND ----------

# Feature engineering — compute lags + MA per vendor (panel data)
def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["vendor_name", "month"]).copy()
    g = df.groupby("vendor_name", group_keys=False)
    df["cost_lag_1"]  = g["cost_usd"].shift(1)
    df["cost_lag_3"]  = g["cost_usd"].shift(3)
    df["cost_lag_12"] = g["cost_usd"].shift(12)
    df["cost_ma_3"]   = g["cost_usd"].shift(1).rolling(3, min_periods=1).mean().reset_index(level=0, drop=True)
    df["cost_yoy_pct"] = (df["cost_lag_1"] - df["cost_lag_12"]) / df["cost_lag_12"].replace(0, np.nan)
    df["month_of_year"] = df["month"].dt.month
    df["quarter"] = df["month"].dt.quarter
    df["year"] = df["month"].dt.year
    epoch = pd.Timestamp("2024-01-01")
    df["month_idx"] = ((df["month"].dt.year - epoch.year) * 12 + (df["month"].dt.month - epoch.month))
    return df

featured = add_features(agg)
# Drop rows with NaN in lag features for training (first ~12 months per vendor)
train_set = featured.dropna(subset=["cost_lag_1", "cost_lag_3", "cost_lag_12", "cost_ma_3", "cost_yoy_pct"]).copy()
print(f"Train rows after lag warmup: {len(train_set)}")

FEATURES_NUM = ["month_idx", "month_of_year", "quarter", "year",
                "cost_lag_1", "cost_lag_3", "cost_lag_12", "cost_ma_3", "cost_yoy_pct"]
FEATURES_CAT = ["vendor_name"]
TARGET = "cost_usd"

X = train_set[FEATURES_NUM + FEATURES_CAT]
y = train_set[TARGET].astype(float)

# Holdout — last 3 months
max_month = featured["month"].max()
holdout_start = max_month - relativedelta(months=2)
train_mask = train_set["month"] < holdout_start
X_train, y_train = X[train_mask], y[train_mask]
X_test, y_test = X[~train_mask], y[~train_mask]

preprocess = ColumnTransformer([
    ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), FEATURES_CAT),
], remainder="passthrough")
pipe = Pipeline([
    ("preprocess", preprocess),
    ("model", HistGradientBoostingRegressor(
        max_iter=600,
        learning_rate=0.04,
        max_depth=5,
        min_samples_leaf=10,
        l2_regularization=0.1,
        random_state=42,
    )),
])

with mlflow.start_run(run_name="vendor_cost_forecaster_v2_lag_features") as run:
    pipe.fit(X_train, y_train)
    preds_test = pipe.predict(X_test)
    mae = mean_absolute_error(y_test, preds_test)
    mape = float(np.mean(np.abs((preds_test - y_test.values) / np.maximum(y_test.values, 1.0))))

    mlflow.log_metric("mae_usd", float(mae))
    mlflow.log_metric("mape", mape)
    mlflow.log_param("features", ",".join(FEATURES_NUM + FEATURES_CAT))
    mlflow.log_param("n_train", len(X_train))
    mlflow.log_param("n_holdout", len(X_test))

    signature = infer_signature(X_train.head(10), pipe.predict(X_train.head(10)))
    mlflow.sklearn.log_model(
        sk_model=pipe, artifact_path="model",
        registered_model_name=MODEL_NAME, signature=signature,
        input_example=X_train.head(3),
    )
    run_id = run.info.run_id

print(f"Trained. Run ID: {run_id}. MAE ${mae:,.0f}, MAPE {mape:.2%}")

# COMMAND ----------

# Iterative forecast — predict t+1, append, recompute lag features, predict t+2…
HORIZON = 6
vendors = sorted(agg["vendor_name"].unique())

# Working frame: full history per vendor, will grow with predicted rows
work = featured.copy()
forecast_rows = []

for h in range(1, HORIZON + 1):
    pred_month = max_month + relativedelta(months=h)
    horizon_inputs = []
    for v in vendors:
        # Append a placeholder row for this vendor × pred_month with NaN cost
        ph = pd.DataFrame([{"vendor_name": v, "month": pred_month, "cost_usd": np.nan}])
        work_v = pd.concat([work[work["vendor_name"] == v], ph], ignore_index=True)
        work_v = add_features(work_v)
        # The placeholder is now the last row — its features are computed from history
        row = work_v.iloc[[-1]].copy()
        horizon_inputs.append(row)
    horizon_df = pd.concat(horizon_inputs, ignore_index=True)
    # Drop any rows whose lag features couldn't be computed
    valid = horizon_df.dropna(subset=["cost_lag_1", "cost_lag_3", "cost_lag_12", "cost_ma_3", "cost_yoy_pct"])
    if len(valid):
        valid_X = valid[FEATURES_NUM + FEATURES_CAT]
        valid["cost_usd"] = pipe.predict(valid_X)
        # Add the predictions back into the working frame so the next horizon's lag features see them
        work = pd.concat([work, valid[["vendor_name", "month", "cost_usd"]]], ignore_index=True)
        for _, r in valid.iterrows():
            forecast_rows.append({
                "vendor_name": r["vendor_name"],
                "month": r["month"].date(),
                "forecast_cost_usd": float(r["cost_usd"]),
                "forecast_lower_usd": float(r["cost_usd"]) * (1 - 0.06 - 0.02 * h),  # widens by horizon
                "forecast_upper_usd": float(r["cost_usd"]) * (1 + 0.08 + 0.03 * h),
                "forecast_horizon_months_out": h,
                "model_run_id": run_id,
                "model_name": MODEL_NAME,
            })

fc_df = pd.DataFrame(forecast_rows)
print(f"Generated {len(fc_df)} forecast rows ({HORIZON} months × {len(vendors)} vendors)")

out_cols = ["vendor_name", "month", "forecast_cost_usd",
            "forecast_lower_usd", "forecast_upper_usd",
            "forecast_horizon_months_out", "model_run_id", "model_name"]
(spark.createDataFrame(fc_df[out_cols])
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"`{CATALOG}`.`{GOLD}`.vendor_cost_forecast"))

print(f"Wrote {len(fc_df)} forecast rows to {CATALOG}.{GOLD}.vendor_cost_forecast")

# COMMAND ----------

dbutils.notebook.exit(f"OK: vendor_cost_forecaster_v2 trained, run_id={run_id}, MAE=${mae:,.0f}, MAPE={mape:.2%}")
