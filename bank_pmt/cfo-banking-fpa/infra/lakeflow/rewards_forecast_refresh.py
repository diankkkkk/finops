"""Lakeflow Declarative Pipeline — Rewards Forecast Refresh.

Per-model pattern mirroring NCO refresh. Owned by Loyalty / Rewards in a real
bank. Cadence typically weekly (loyalty programs change slower than balance-sheet
metrics).

Inputs:
  + purchase volume (from card system, literal here — would come from
    spend_forecast_predictions_dlt in a real chained-model setup)
  + points accrual rate + partner true-up rate (from Loyalty program config)

Model:
  models:/fpa_demo_v2.models.rewards_forecast@prod
  Single-output: rewards_expense_usd

Output:
  gold.rewards_forecast_predictions_dlt — one row per (as_of_date, lob).
"""

from __future__ import annotations

import dlt
import mlflow
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType

CATALOG = "fpa_demo_v2"
MODEL_NAME = "rewards_forecast"
MODEL_ALIAS = "prod"
MODEL_URI = f"models:/{CATALOG}.models.{MODEL_NAME}@{MODEL_ALIAS}"

LOYALTY_DEFAULTS = {
    "purchase_volume_usd": 4_125_000_000.0,
    "points_accrual_cpp": 1.12,
    "partner_trueup_rate": 1.05,
}


@dlt.table(
    name="rewards_forecast_features_dlt",
    comment="Gold: per-(as_of_date, lob) feature row for the Rewards model. "
            "Purchase volume + accrual rate + partner true-up from Loyalty program defaults.",
    table_properties={"quality": "gold"},
)
def rewards_forecast_features_dlt():
    lob = dlt.read("pnl_lob_summary_dlt")
    return lob.select(
        lob["as_of_date"].alias("as_of_date"),
        lob["lob"].alias("lob"),
        F.lit(LOYALTY_DEFAULTS["purchase_volume_usd"]).alias("purchase_volume_usd"),
        F.lit(LOYALTY_DEFAULTS["points_accrual_cpp"]).alias("points_accrual_cpp"),
        F.lit(LOYALTY_DEFAULTS["partner_trueup_rate"]).alias("partner_trueup_rate"),
    )


@dlt.table(
    name="rewards_forecast_predictions_dlt",
    comment="Gold: Rewards model predictions (Rewards expense). "
            "Re-scored every pipeline run; full feature lineage preserved for audit.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def rewards_forecast_predictions_dlt():
    features = dlt.read("rewards_forecast_features_dlt")

    predict_udf = mlflow.pyfunc.spark_udf(
        spark,
        model_uri=MODEL_URI,
        result_type=ArrayType(DoubleType()),
        env_manager="local",
    )

    feature_cols = ["purchase_volume_usd", "points_accrual_cpp", "partner_trueup_rate"]
    scored = features.withColumn("predictions", predict_udf(*[F.col(c) for c in feature_cols]))

    return (
        scored
        .withColumn("predicted_rewards_expense_usd", F.col("predictions").getItem(0))
        .withColumn("model_uri", F.lit(MODEL_URI))
        .withColumn("scored_at", F.current_timestamp())
        .select(
            "as_of_date", "lob",
            "predicted_rewards_expense_usd",
            "purchase_volume_usd", "points_accrual_cpp", "partner_trueup_rate",
            "model_uri", "scored_at",
        )
    )
