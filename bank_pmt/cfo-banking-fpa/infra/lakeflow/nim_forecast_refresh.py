"""Lakeflow Declarative Pipeline — NIM Forecast Refresh.

Per-model pattern mirroring `forecast_refresh_pipeline.py` (NCO). One pipeline per
specialty model owned by the team accountable for it — NIM model belongs to
Treasury / ALCO in a real bank, so this pipeline would live in their cadence
(daily) and their UC permissions.

Inputs:
  gold.macro_features_dlt        — produced by the medallion pipeline
  gold.pnl_lob_summary_dlt       — produced by the medallion pipeline
  + rate / FTP / deposit-beta literals (would come from Treasury ALM feed in prod)

Model:
  models:/fpa_demo_v2.models.nim_forecast@prod
  Multi-output: interest_income_usd, cof_usd, nim_pct

Output:
  gold.nim_forecast_predictions_dlt — one row per (as_of_date, lob) with the 3
  predicted targets + the full feature snapshot for audit lineage.
"""

from __future__ import annotations

import dlt
import mlflow
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType

CATALOG = "fpa_demo_v2"
MODEL_NAME = "nim_forecast"
MODEL_ALIAS = "prod"
MODEL_URI = f"models:/{CATALOG}.models.{MODEL_NAME}@{MODEL_ALIAS}"

# Defaults sourced from the training centroid; in production these would come
# from Treasury's ALM feed (asset yield, FTP pool, deposit beta) and the
# macro_features_dlt table for Fed Funds.
TREASURY_DEFAULTS = {
    "asset_yield_pct": 8.4,
    "ftp_pool_pct": 4.9,
    "deposit_beta_pct": 54.0,
    "fed_funds_pct": 5.25,
    "cof_pct": 5.75,
    "balances_usd": 90_000_000_000.0,
}


@dlt.table(
    name="nim_forecast_features_dlt",
    comment="Gold: per-(as_of_date, lob) feature row for the NIM model. "
            "Macro from medallion; rate / FTP / deposit-beta from Treasury defaults.",
    table_properties={"quality": "gold"},
)
def nim_forecast_features_dlt():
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
        F.lit(TREASURY_DEFAULTS["balances_usd"]).alias("balances_usd"),
        macro_col("fed_funds_pct", TREASURY_DEFAULTS["fed_funds_pct"]),
        F.lit(TREASURY_DEFAULTS["cof_pct"]).alias("cof_pct"),
        F.lit(TREASURY_DEFAULTS["asset_yield_pct"]).alias("asset_yield_pct"),
        F.lit(TREASURY_DEFAULTS["ftp_pool_pct"]).alias("ftp_pool_pct"),
        F.lit(TREASURY_DEFAULTS["deposit_beta_pct"]).alias("deposit_beta_pct"),
    )


@dlt.table(
    name="nim_forecast_predictions_dlt",
    comment="Gold: NIM model predictions (Interest Income, COF, NIM%). "
            "Re-scored every pipeline run; full feature lineage preserved for audit.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def nim_forecast_predictions_dlt():
    features = dlt.read("nim_forecast_features_dlt")

    predict_udf = mlflow.pyfunc.spark_udf(
        spark,
        model_uri=MODEL_URI,
        result_type=ArrayType(DoubleType()),
        env_manager="local",
    )

    feature_cols = [
        "balances_usd",
        "fed_funds_pct",
        "cof_pct",
        "asset_yield_pct",
        "ftp_pool_pct",
        "deposit_beta_pct",
    ]
    scored = features.withColumn("predictions", predict_udf(*[F.col(c) for c in feature_cols]))

    return (
        scored
        .withColumn("predicted_interest_income_usd", F.col("predictions").getItem(0))
        .withColumn("predicted_cof_usd", F.col("predictions").getItem(1))
        .withColumn("predicted_nim_pct", F.col("predictions").getItem(2))
        .withColumn("model_uri", F.lit(MODEL_URI))
        .withColumn("scored_at", F.current_timestamp())
        .select(
            "as_of_date", "lob",
            "predicted_interest_income_usd",
            "predicted_cof_usd",
            "predicted_nim_pct",
            "balances_usd", "fed_funds_pct", "cof_pct",
            "asset_yield_pct", "ftp_pool_pct", "deposit_beta_pct",
            "model_uri", "scored_at",
        )
    )
