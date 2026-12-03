"""Lakeflow Declarative Pipeline — Acquisition Forecast Refresh.

Per-model pattern mirroring NCO refresh. Owned by Marketing / Portfolio in a
real bank. Cadence typically nightly.

Inputs:
  gold.macro_features_dlt — for unemployment_pct
  + marketing spend / CPA / conversion / attrition literals (would come from
    Marketing's campaign-management feed + Portfolio attrition model in prod)

Model:
  models:/fpa_demo_v2.models.acquisition_forecast@prod
  Multi-output: active_accounts, balances_usd

Output:
  gold.acquisition_forecast_predictions_dlt — one row per (as_of_date, lob).
"""

from __future__ import annotations

import dlt
import mlflow
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType

CATALOG = "fpa_demo_v2"
MODEL_NAME = "acquisition_forecast"
MODEL_ALIAS = "prod"
MODEL_URI = f"models:/{CATALOG}.models.{MODEL_NAME}@{MODEL_ALIAS}"

MARKETING_DEFAULTS = {
    "marketing_spend_usd": 178_000_000.0,
    "blended_cpa_usd": 220.0,
    "conversion_rate_pct": 6.8,
    "attrition_rate_pct": 0.45,
    "unemployment_pct": 4.1,
}


@dlt.table(
    name="acquisition_forecast_features_dlt",
    comment="Gold: per-(as_of_date, lob) feature row for the Acquisition model. "
            "Unemployment from macro; marketing/conversion/attrition from Marketing defaults.",
    table_properties={"quality": "gold"},
)
def acquisition_forecast_features_dlt():
    macro = dlt.read("macro_features_dlt")
    lob = dlt.read("pnl_lob_summary_dlt")
    macro_cols = set(macro.columns)

    def macro_col(name: str, default: float):
        if name in macro_cols:
            return F.coalesce(F.col(name).cast("double"), F.lit(default)).alias(name)
        return F.lit(default).alias(name)

    joined = lob.join(macro, on="as_of_date", how="left")
    return joined.select(
        lob["as_of_date"].alias("as_of_date"),
        lob["lob"].alias("lob"),
        F.lit(MARKETING_DEFAULTS["marketing_spend_usd"]).alias("marketing_spend_usd"),
        F.lit(MARKETING_DEFAULTS["blended_cpa_usd"]).alias("blended_cpa_usd"),
        F.lit(MARKETING_DEFAULTS["conversion_rate_pct"]).alias("conversion_rate_pct"),
        F.lit(MARKETING_DEFAULTS["attrition_rate_pct"]).alias("attrition_rate_pct"),
        macro_col("unemployment_pct", MARKETING_DEFAULTS["unemployment_pct"]),
    )


@dlt.table(
    name="acquisition_forecast_predictions_dlt",
    comment="Gold: Acquisition model predictions (Active accounts, Balances). "
            "Re-scored every pipeline run; full feature lineage preserved for audit.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def acquisition_forecast_predictions_dlt():
    features = dlt.read("acquisition_forecast_features_dlt")

    predict_udf = mlflow.pyfunc.spark_udf(
        spark,
        model_uri=MODEL_URI,
        result_type=ArrayType(DoubleType()),
        env_manager="local",
    )

    feature_cols = [
        "marketing_spend_usd",
        "blended_cpa_usd",
        "conversion_rate_pct",
        "attrition_rate_pct",
        "unemployment_pct",
    ]
    scored = features.withColumn("predictions", predict_udf(*[F.col(c) for c in feature_cols]))

    return (
        scored
        .withColumn("predicted_active_accounts", F.col("predictions").getItem(0))
        .withColumn("predicted_balances_usd", F.col("predictions").getItem(1))
        .withColumn("model_uri", F.lit(MODEL_URI))
        .withColumn("scored_at", F.current_timestamp())
        .select(
            "as_of_date", "lob",
            "predicted_active_accounts",
            "predicted_balances_usd",
            "marketing_spend_usd", "blended_cpa_usd",
            "conversion_rate_pct", "attrition_rate_pct", "unemployment_pct",
            "model_uri", "scored_at",
        )
    )
