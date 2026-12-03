"""Lakeflow Declarative Pipeline — NCO Forecast Refresh.

Re-scores the registered NCO forecast model (`fpa_demo_v2.models.nco_forecast@prod`)
against the latest gold features and materializes predictions to
`fpa_demo_v2.gold.nco_forecast_predictions_dlt`.

Model signature (from scripts/train_nco_model.py):
  features = [unemployment_pct, gdp_growth_pct, cof_pct, roll_rate_pct, balances_usd, active_accounts]
  targets  = [nco_usd, provision_usd, net_income_usd]   ← multi-output sklearn regressor

Feature sourcing:
  unemployment_pct, fed_funds_pct → fpa_demo_v2.gold.macro_features_dlt (medallion pipeline)
  cof_pct                          → derived as fed_funds_pct + 0.5
  gdp_growth_pct, roll_rate_pct,
  balances_usd, active_accounts    → portfolio defaults (bronze doesn't carry these series)

The portfolio defaults are sensible centroids from the model's training distribution; in a
production deployment they'd flow from a wholesale-funding feed + portfolio-aging feed.

Output: one row per (as_of_date, lob) with all 3 model targets and the full feature snapshot
for lineage. Re-scored every pipeline run.
"""

from __future__ import annotations

import dlt
import mlflow
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, DoubleType

CATALOG = "fpa_demo_v2"
MODEL_NAME = "nco_forecast"
MODEL_ALIAS = "prod"
MODEL_URI = f"models:/{CATALOG}.models.{MODEL_NAME}@{MODEL_ALIAS}"

# Portfolio defaults — used when a feature is not in the bronze feed.
PORTFOLIO_DEFAULTS = {
    "gdp_growth_pct": 2.4,
    "roll_rate_pct": 1.5,
    "balances_usd": 90_000_000_000.0,
    "active_accounts": 37_500_000.0,
}


@dlt.table(
    name="nco_forecast_features_dlt",
    comment=(
        "Gold: per-(as_of_date, lob) feature row assembled for the NCO model. "
        "Macro columns are looked up by canonical name from macro_features_dlt; "
        "missing macro series fall back to training-distribution defaults so the model "
        "always sees a complete feature vector."
    ),
    table_properties={"quality": "gold"},
)
def nco_forecast_features_dlt():
    macro = dlt.read("macro_features_dlt")
    lob = dlt.read("pnl_lob_summary_dlt")

    macro_cols = set(macro.columns)
    macro_defaults = {
        "fed_funds_pct": 5.25,
        "unemployment_pct": 4.0,
    }

    def macro_col(name: str, default: float):
        if name in macro_cols:
            return F.coalesce(F.col(name).cast("double"), F.lit(default)).alias(name)
        return F.lit(default).alias(name)

    joined = lob.join(macro, on="as_of_date", how="left")
    return joined.select(
        lob["as_of_date"].alias("as_of_date"),
        lob["lob"].alias("lob"),
        F.coalesce(lob["actual_usd"], F.lit(0.0)).alias("revenue_usd"),
        F.coalesce(lob["plan_usd"], F.lit(0.0)).alias("plan_usd"),
        F.coalesce(lob["variance_pct"], F.lit(0.0)).alias("revenue_variance_pct"),
        macro_col("unemployment_pct", macro_defaults["unemployment_pct"]),
        macro_col("fed_funds_pct", macro_defaults["fed_funds_pct"]),
        F.lit(PORTFOLIO_DEFAULTS["gdp_growth_pct"]).alias("gdp_growth_pct"),
        F.lit(PORTFOLIO_DEFAULTS["roll_rate_pct"]).alias("roll_rate_pct"),
        F.lit(PORTFOLIO_DEFAULTS["balances_usd"]).alias("balances_usd"),
        F.lit(PORTFOLIO_DEFAULTS["active_accounts"]).alias("active_accounts"),
    )


@dlt.table(
    name="nco_forecast_predictions_dlt",
    comment=(
        "Gold: NCO / Provision / Net Income forecast predictions emitted by the registered "
        "MLflow model. One row per (as_of_date, lob); re-scored every pipeline run. Full "
        "feature lineage preserved for audit."
    ),
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def nco_forecast_predictions_dlt():
    features = dlt.read("nco_forecast_features_dlt")

    # cof_pct is a derived feature — Fed Funds + ~0.5 pp spread typical for the funding book.
    features = features.withColumn(
        "cof_pct", F.col("fed_funds_pct") + F.lit(0.5),
    )

    # spark_udf wraps the registered MLflow model. Multi-output sklearn regressor → array<double>.
    predict_udf = mlflow.pyfunc.spark_udf(
        spark,
        model_uri=MODEL_URI,
        result_type=ArrayType(DoubleType()),
        env_manager="local",
    )

    # Feature order MUST match the model signature (see scripts/train_nco_model.py:FEATURES).
    feature_cols = [
        "unemployment_pct",
        "gdp_growth_pct",
        "cof_pct",
        "roll_rate_pct",
        "balances_usd",
        "active_accounts",
    ]

    scored = features.withColumn(
        "predictions", predict_udf(*[F.col(c) for c in feature_cols])
    )

    return (
        scored
        .withColumn("predicted_nco_usd", F.col("predictions").getItem(0))
        .withColumn("predicted_provision_usd", F.col("predictions").getItem(1))
        .withColumn("predicted_net_income_usd", F.col("predictions").getItem(2))
        # Convert NCO dollars back to a rate using balances_usd (monthly) — the app's
        # Impact lens expresses NCO as a percentage.
        .withColumn(
            "predicted_nco_pct",
            F.when(F.col("balances_usd") > 0,
                   (F.col("predicted_nco_usd") * F.lit(12.0)) / F.col("balances_usd") * F.lit(100.0))
            .otherwise(F.lit(None).cast("double")),
        )
        .withColumn("model_uri", F.lit(MODEL_URI))
        .withColumn("scored_at", F.current_timestamp())
        .select(
            "as_of_date",
            "lob",
            "predicted_nco_pct",
            "predicted_nco_usd",
            "predicted_provision_usd",
            "predicted_net_income_usd",
            "revenue_usd",
            "plan_usd",
            "revenue_variance_pct",
            "fed_funds_pct",
            "unemployment_pct",
            "gdp_growth_pct",
            "cof_pct",
            "roll_rate_pct",
            "balances_usd",
            "active_accounts",
            "model_uri",
            "scored_at",
        )
    )
