"""Lakeflow Declarative Pipeline — Spend Forecast Refresh.

Per-model pattern mirroring NCO refresh. Owned by Card Analytics in a real bank.
Cadence typically daily (matches card-spend reporting cycle).

Inputs:
  gold.macro_features_dlt — for gdp_growth_pct
  + active_accounts / balances literals (would come from Portfolio system in prod)
  + interchange_bps / fee_yield_bps from Pricing feed (literals here)

Model:
  models:/fpa_demo_v2.models.spend_forecast@prod
  Multi-output: purchase_volume_usd, interchange_usd, other_fee_income_usd

Output:
  gold.spend_forecast_predictions_dlt — one row per (as_of_date, lob).
"""

from __future__ import annotations

import dlt
import mlflow
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType

CATALOG = "fpa_demo_v2"
MODEL_NAME = "spend_forecast"
MODEL_ALIAS = "prod"
MODEL_URI = f"models:/{CATALOG}.models.{MODEL_NAME}@{MODEL_ALIAS}"

CARD_DEFAULTS = {
    "active_accounts": 37_500_000.0,
    "gdp_growth_pct": 2.4,
    "dpi_growth_pct": 2.4,
    "interchange_bps": 178.0,
    "fee_yield_bps": 26.0,
    "balances_usd": 90_000_000_000.0,
}


@dlt.table(
    name="spend_forecast_features_dlt",
    comment="Gold: per-(as_of_date, lob) feature row for the Spend model. "
            "GDP from macro; active accounts / balances / interchange-bps from card defaults.",
    table_properties={"quality": "gold"},
)
def spend_forecast_features_dlt():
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
        F.lit(CARD_DEFAULTS["active_accounts"]).alias("active_accounts"),
        macro_col("gdp_growth_pct", CARD_DEFAULTS["gdp_growth_pct"]),
        F.lit(CARD_DEFAULTS["dpi_growth_pct"]).alias("dpi_growth_pct"),
        F.lit(CARD_DEFAULTS["interchange_bps"]).alias("interchange_bps"),
        F.lit(CARD_DEFAULTS["fee_yield_bps"]).alias("fee_yield_bps"),
        F.lit(CARD_DEFAULTS["balances_usd"]).alias("balances_usd"),
    )


@dlt.table(
    name="spend_forecast_predictions_dlt",
    comment="Gold: Spend model predictions (Purchase volume, Interchange, Other fee income). "
            "Re-scored every pipeline run; full feature lineage preserved for audit.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def spend_forecast_predictions_dlt():
    features = dlt.read("spend_forecast_features_dlt")

    predict_udf = mlflow.pyfunc.spark_udf(
        spark,
        model_uri=MODEL_URI,
        result_type=ArrayType(DoubleType()),
        env_manager="local",
    )

    feature_cols = [
        "active_accounts",
        "gdp_growth_pct",
        "dpi_growth_pct",
        "interchange_bps",
        "fee_yield_bps",
        "balances_usd",
    ]
    scored = features.withColumn("predictions", predict_udf(*[F.col(c) for c in feature_cols]))

    return (
        scored
        .withColumn("predicted_purchase_volume_usd", F.col("predictions").getItem(0))
        .withColumn("predicted_interchange_usd", F.col("predictions").getItem(1))
        .withColumn("predicted_other_fee_income_usd", F.col("predictions").getItem(2))
        .withColumn("model_uri", F.lit(MODEL_URI))
        .withColumn("scored_at", F.current_timestamp())
        .select(
            "as_of_date", "lob",
            "predicted_purchase_volume_usd",
            "predicted_interchange_usd",
            "predicted_other_fee_income_usd",
            "active_accounts", "gdp_growth_pct", "dpi_growth_pct",
            "interchange_bps", "fee_yield_bps", "balances_usd",
            "model_uri", "scored_at",
        )
    )
