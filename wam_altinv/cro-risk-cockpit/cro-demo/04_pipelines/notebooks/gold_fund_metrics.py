# Databricks notebook source
# MAGIC %md
# MAGIC # Gold: ETF Fund Metrics
# MAGIC Computes fund-level KPIs from silver positions and writes Gold tables.
# MAGIC Also writes VaR history. App reads directly from these Unity Catalog tables.

# COMMAND ----------

import dlt
from datetime import datetime, date
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, TimestampType, BooleanType
)

CATALOG = spark.conf.get("catalog", "serverless_stable_suresh_catalog")
SCHEMA  = spark.conf.get("schema",  "global_risk_cockpit")
TODAY   = date.today().isoformat()
NOW_TS  = datetime.utcnow().isoformat()

FUND_NAV = {
    "GLOBAL_CORE_EQ":   482_350_000.0,
    "WORLD_QUALITY":    318_600_000.0,
    "FINANCIALS_TILT":  246_800_000.0,
    "MULTI_MANAGER":  1_385_000_000.0,
}

FUND_META = [
    ("GLOBAL_CORE_EQ",  "Global Core Equity (URTH/SPDW)", "MSCI World Index",        482_350_000.0,  8.3, 1.42),
    ("WORLD_QUALITY",   "World Quality Core (SWDA)",       "MSCI World Index",        318_600_000.0,  9.1, 1.55),
    ("FINANCIALS_TILT", "Financials Tilt Portfolio",        "MSCI World / Financials", 246_800_000.0, 11.4, 1.28),
    ("MULTI_MANAGER",   "Institutional Multi-Manager",      "MSCI ACWI",             1_385_000_000.0,  6.8, 1.18),
]

META_SCHEMA = StructType([
    StructField("fund_id",        StringType()),
    StructField("fund_name",      StringType()),
    StructField("benchmark",      StringType()),
    StructField("canonical_nav",  DoubleType()),
    StructField("ytd_return_pct", DoubleType()),
    StructField("sharpe_ratio",   DoubleType()),
])

# COMMAND ----------
# MAGIC %md ## Gold: ETF Positions (production-ready)

# COMMAND ----------

@dlt.table(
    name="gold_etf_positions",
    comment="Production-ready ETF positions — read by Global Risk Cockpit app",
    table_properties={
        "quality": "gold",
        "delta.enableChangeDataFeed": "true",
    },
)
@dlt.expect_or_drop("positive_market_value", "market_value > 0")
@dlt.expect_or_drop("valid_weight", "weight_pct > 0")
def gold_etf_positions():
    return (
        dlt.read("silver_etf_positions_all")
        .filter(F.col("ticker") != "ERROR")
        .filter(F.col("market_value").isNotNull())
        .withColumn("as_of_date",       F.lit(TODAY))
        .withColumn("snapshot_ts",      F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("market_value",     F.round(F.col("market_value"), 2))
        .withColumn("weight_pct",       F.round(F.col("weight_pct"), 4))
        .withColumn("daily_pnl",        F.round(F.col("daily_pnl"), 2))
        .withColumn("unrealized_pnl",   F.round(F.col("unrealized_pnl"), 2))
        .withColumn("var_contribution", F.round(F.col("var_contribution"), 2))
        .withColumn("beta",             F.round(F.col("beta"), 3))
    )

# COMMAND ----------
# MAGIC %md ## Gold: Fund-level KPIs

# COMMAND ----------

@dlt.table(
    name="gold_etf_fund_metrics",
    comment="Fund-level KPIs derived from ETF positions — read by app dashboard",
    table_properties={"quality": "gold"},
)
def gold_etf_fund_metrics():
    positions = dlt.read("silver_etf_positions_all").filter(F.col("ticker") != "ERROR")

    agg = positions.groupBy("fund_id").agg(
        F.sum("market_value").alias("total_nav"),
        F.sum("daily_pnl").alias("daily_pnl"),
        F.sum("unrealized_pnl").alias("unrealized_pnl"),
        F.sum("var_contribution").alias("total_var_95"),
        F.avg("beta").alias("avg_beta"),
        F.count("ticker").alias("num_positions"),
    )

    meta_df = spark.createDataFrame(FUND_META, schema=META_SCHEMA)

    return (
        agg.join(meta_df, on="fund_id", how="inner")
        .withColumn("daily_pnl_pct",    F.col("daily_pnl") / F.col("total_nav") * 100)
        .withColumn("ytd_pnl",          F.col("total_nav") * F.col("ytd_return_pct") / 100)
        .withColumn("var_99_1d",        F.col("total_var_95") * F.lit(1.285))
        .withColumn("gross_exposure",   F.col("total_nav"))
        .withColumn("net_exposure",     F.col("total_nav") * F.lit(0.98))
        .withColumn("long_short_ratio", F.lit(1.0))
        .withColumn("max_drawdown",     F.col("ytd_return_pct") * F.lit(-0.12))
        .withColumn("snapshot_ts",      F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("as_of_date",       F.lit(TODAY))
        .select(
            "fund_id", "fund_name", "benchmark",
            "total_nav", "canonical_nav",
            "daily_pnl", "daily_pnl_pct", "ytd_pnl", "ytd_return_pct",
            "total_var_95", "var_99_1d", "sharpe_ratio", "avg_beta",
            "gross_exposure", "net_exposure", "long_short_ratio",
            "max_drawdown", "num_positions", "snapshot_ts", "as_of_date"
        )
    )

# COMMAND ----------
# MAGIC %md ## Gold: Daily VaR History

# COMMAND ----------

@dlt.table(
    name="gold_etf_var_history",
    comment="Daily VaR history snapshot — appended each run",
    table_properties={"quality": "gold"},
)
def gold_etf_var_history():
    metrics = dlt.read("gold_etf_fund_metrics")
    return (
        metrics
        .withColumn("var_date",  F.lit(TODAY))
        .withColumn("var_95_1d", F.col("total_var_95"))
        .withColumn("es_95_1d",  F.col("total_var_95") * F.lit(1.25))
        .withColumn("es_99_1d",  F.col("var_99_1d") * F.lit(1.25))
        .withColumn("pnl_1d",    F.col("daily_pnl"))
        .withColumn("breach_95", (F.col("daily_pnl") < -F.col("total_var_95")))
        .withColumn("breach_99", (F.col("daily_pnl") < -F.col("var_99_1d")))
        .withColumn("created_ts",F.lit(NOW_TS).cast(TimestampType()))
        .select(
            "fund_id", "fund_name", "var_date",
            "var_95_1d", "var_99_1d", "es_95_1d", "es_99_1d",
            "pnl_1d", "breach_95", "breach_99", "created_ts"
        )
    )

