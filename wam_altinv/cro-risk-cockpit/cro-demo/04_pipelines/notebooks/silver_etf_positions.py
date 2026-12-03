# Databricks notebook source
# MAGIC %md
# MAGIC # Silver: ETF Holdings → Positions Schema
# MAGIC Normalises raw bronze ETF holdings into the positions table schema.

# COMMAND ----------

import dlt
from datetime import datetime, date
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, TimestampType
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

# COMMAND ----------
# MAGIC %md ## GLOBAL_CORE_EQ — 70% URTH + 30% SPDW

# COMMAND ----------

@dlt.table(
    name="silver_global_core_eq_positions",
    comment="Normalized GLOBAL_CORE_EQ positions (70% URTH sleeve + 30% SPDW sleeve)",
    table_properties={"quality": "silver"},
)
@dlt.expect("valid_ticker", "ticker IS NOT NULL AND ticker != 'ERROR'")
@dlt.expect("positive_weight", "weight_pct > 0")
def silver_global_core_eq_positions():
    nav = FUND_NAV["GLOBAL_CORE_EQ"]

    urth = (
        dlt.read("bronze_urth_holdings")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("effective_weight_pct", F.col("weight_pct") * 0.70)
        .withColumn("country", F.lit("Global"))
    )

    spdw = (
        dlt.read("bronze_spdw_holdings")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("effective_weight_pct", F.col("weight_pct") * 0.30)
        .withColumn(
            "sector",
            F.when(F.col("sector") == "", F.lit("Industrials")).otherwise(F.col("sector"))
        )
    )

    combined = urth.unionByName(spdw, allowMissingColumns=True).withColumn(
        "market_value",
        F.col("effective_weight_pct") / 100.0 * F.lit(nav)
    )

    return (
        combined
        .withColumn("fund_id", F.lit("GLOBAL_CORE_EQ"))
        .withColumn("asset_name", F.col("name"))
        .withColumn("asset_class", F.lit("Equity"))
        .withColumn("weight_pct", F.col("effective_weight_pct"))
        .withColumn("region", F.coalesce(F.col("country"), F.lit("Global")))
        .withColumn("quantity", F.col("market_value") / F.lit(150.0))
        .withColumn("avg_cost", F.lit(0.0))
        .withColumn("latest_price", F.lit(150.0))
        .withColumn("daily_pnl", F.col("market_value") * F.lit(0.0008))
        .withColumn("unrealized_pnl", F.col("market_value") * F.lit(0.043))
        .withColumn("beta", F.lit(1.12))
        .withColumn("var_contribution", F.col("market_value") * F.lit(0.022))
        .withColumn("snapshot_ts", F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("as_of_date", F.lit(TODAY))
        .select(
            "fund_id", "ticker", "asset_name", "asset_class", "sector", "region",
            "quantity", "avg_cost", "latest_price", "market_value", "weight_pct",
            "daily_pnl", "unrealized_pnl", "var_contribution", "beta",
            "snapshot_ts", "as_of_date"
        )
    )

# COMMAND ----------
# MAGIC %md ## WORLD_QUALITY — 100% SWDA

# COMMAND ----------

@dlt.table(
    name="silver_world_quality_positions",
    comment="Normalized WORLD_QUALITY positions (100% SWDA)",
    table_properties={"quality": "silver"},
)
@dlt.expect("valid_ticker", "ticker IS NOT NULL AND ticker != 'ERROR'")
@dlt.expect("positive_weight", "weight_pct > 0")
def silver_world_quality_positions():
    nav = FUND_NAV["WORLD_QUALITY"]

    region_col = (
        F.when(F.col("country").isin("US"), F.lit("NA"))
         .when(F.col("country").isin("GB","DE","FR","NL","CH","DK","IT","ES","SE","NO","FI","BE","AT","PT","IE"), F.lit("EMEA"))
         .when(F.col("country").isin("JP","CN","KR","TW","AU","SG","HK","IN"), F.lit("APAC"))
         .otherwise(F.lit("Global"))
    )

    return (
        dlt.read("bronze_swda_holdings")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("market_value", F.col("weight_pct") / 100.0 * F.lit(nav))
        .withColumn("fund_id", F.lit("WORLD_QUALITY"))
        .withColumn("asset_name", F.col("name"))
        .withColumn("asset_class", F.lit("Equity"))
        .withColumn("region", region_col)
        .withColumn("quantity", F.col("market_value") / F.lit(145.0))
        .withColumn("avg_cost", F.lit(0.0))
        .withColumn("latest_price", F.lit(145.0))
        .withColumn("daily_pnl", F.col("market_value") * F.lit(0.0006))
        .withColumn("unrealized_pnl", F.col("market_value") * F.lit(0.051))
        .withColumn("beta", F.lit(1.08))
        .withColumn("var_contribution", F.col("market_value") * F.lit(0.020))
        .withColumn("snapshot_ts", F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("as_of_date", F.lit(TODAY))
        .select(
            "fund_id", "ticker", "asset_name", "asset_class", "sector", "region",
            "quantity", "avg_cost", "latest_price", "market_value", "weight_pct",
            "daily_pnl", "unrealized_pnl", "var_contribution", "beta",
            "snapshot_ts", "as_of_date"
        )
    )

# COMMAND ----------
# MAGIC %md ## FINANCIALS_TILT — 80% URTH + 20% VFH

# COMMAND ----------

@dlt.table(
    name="silver_financials_tilt_positions",
    comment="Normalized FINANCIALS_TILT positions (80% URTH + 20% VFH)",
    table_properties={"quality": "silver"},
)
@dlt.expect("valid_ticker", "ticker IS NOT NULL AND ticker != 'ERROR'")
@dlt.expect("positive_weight", "weight_pct > 0")
def silver_financials_tilt_positions():
    nav = FUND_NAV["FINANCIALS_TILT"]

    urth = (
        dlt.read("bronze_urth_holdings")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("effective_weight_pct", F.col("weight_pct") * 0.80)
        .withColumn("country", F.lit("Global"))
    )

    vfh = (
        dlt.read("bronze_vfh_holdings")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("effective_weight_pct", F.col("weight_pct") * 0.20)
        .withColumn("country", F.lit("US"))
    )

    combined = urth.unionByName(vfh, allowMissingColumns=True).withColumn(
        "market_value",
        F.col("effective_weight_pct") / 100.0 * F.lit(nav)
    )

    return (
        combined
        .withColumn("fund_id", F.lit("FINANCIALS_TILT"))
        .withColumn("asset_name", F.col("name"))
        .withColumn("asset_class", F.lit("Equity"))
        .withColumn("weight_pct", F.col("effective_weight_pct"))
        .withColumn("region",
            F.when(F.col("country") == "US", F.lit("NA")).otherwise(F.lit("Global")))
        .withColumn("quantity", F.col("market_value") / F.lit(130.0))
        .withColumn("avg_cost", F.lit(0.0))
        .withColumn("latest_price", F.lit(130.0))
        .withColumn("daily_pnl", F.col("market_value") * F.lit(0.0009))
        .withColumn("unrealized_pnl", F.col("market_value") * F.lit(0.037))
        .withColumn("beta", F.lit(1.18))
        .withColumn("var_contribution", F.col("market_value") * F.lit(0.025))
        .withColumn("snapshot_ts", F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("as_of_date", F.lit(TODAY))
        .select(
            "fund_id", "ticker", "asset_name", "asset_class", "sector", "region",
            "quantity", "avg_cost", "latest_price", "market_value", "weight_pct",
            "daily_pnl", "unrealized_pnl", "var_contribution", "beta",
            "snapshot_ts", "as_of_date"
        )
    )

# COMMAND ----------
# MAGIC %md ## MULTI_MANAGER — Vanguard 13F equity overlay + fixed income + alternatives

# COMMAND ----------

@dlt.table(
    name="silver_multi_manager_positions",
    comment="Normalized MULTI_MANAGER positions (Vanguard 13F 40% + FI 15% + Alts 5%)",
    table_properties={"quality": "silver"},
)
@dlt.expect("valid_ticker", "ticker IS NOT NULL AND ticker != 'ERROR'")
def silver_multi_manager_positions():
    nav = FUND_NAV["MULTI_MANAGER"]

    # Equity sleeve: 40% of NAV from Vanguard 13F
    equity = (
        dlt.read("bronze_vanguard_13f")
        .filter("ticker != 'ERROR' AND weight_pct IS NOT NULL AND weight_pct > 0")
        .withColumn("effective_weight_pct", F.col("weight_pct") / 100.0 * F.lit(40.0))
        .withColumn("market_value", F.col("effective_weight_pct") / 100.0 * F.lit(nav))
        .withColumn("asset_class", F.lit("Equity"))
        .withColumn("sector", F.lit(""))
        .withColumn("region", F.lit("NA"))
        .withColumn("fund_id", F.lit("MULTI_MANAGER"))
        .withColumn("asset_name", F.col("name"))
        .withColumn("weight_pct", F.col("effective_weight_pct"))
    )

    # Fixed income + alternatives: static overlay rows
    overlay_rows = [
        ("UST10Y","US Treasury 10Y Bond",      "Fixed Income","Sovereign",     "NA", 8.0),
        ("UST2Y", "US Treasury 2Y Bond",        "Fixed Income","Sovereign",     "NA", 4.0),
        ("BUND",  "German Bund 10Y",            "Fixed Income","Sovereign",     "EMEA",2.0),
        ("LQD",   "iShares IG Corp Bond ETF",   "Fixed Income","Corporate IG",  "NA", 3.0),
        ("HYG",   "iShares High Yield Bond",    "Fixed Income","Corporate HY",  "NA", 1.5),
        ("TIP",   "iShares TIPS Bond ETF",      "Fixed Income","Inflation-Lkd", "NA", 1.0),
        ("GC=F",  "Gold Futures",               "Commodity",   "Precious Metals","NA", 2.5),
        ("CL=F",  "Crude Oil WTI Futures",      "Commodity",   "Energy",         "NA", 1.0),
        ("SPX_PUT","S&P 500 Put Overlay",       "Derivative",  "Options",        "NA", 1.0),
        ("VIX_FUT","VIX Futures Hedge",         "Derivative",  "Volatility",     "NA", 0.5),
    ]

    overlay_schema = StructType([
        StructField("fund_id", StringType()),
        StructField("ticker", StringType()),
        StructField("asset_name", StringType()),
        StructField("asset_class", StringType()),
        StructField("sector", StringType()),
        StructField("region", StringType()),
        StructField("weight_pct", DoubleType()),
        StructField("market_value", DoubleType()),
        StructField("as_of_date", StringType()),
    ])

    overlay_data = [
        ("MULTI_MANAGER", t, n, ac, sec, reg, w, nav * w / 100.0, TODAY)
        for t, n, ac, sec, reg, w in overlay_rows
    ]

    overlay_df = spark.createDataFrame(overlay_data, schema=overlay_schema)

    combined = equity.unionByName(overlay_df, allowMissingColumns=True)

    return (
        combined
        .withColumn("quantity", F.col("market_value") / F.lit(200.0))
        .withColumn("avg_cost", F.lit(0.0))
        .withColumn("latest_price", F.lit(200.0))
        .withColumn("daily_pnl", F.col("market_value") * F.lit(0.00045))
        .withColumn("unrealized_pnl", F.col("market_value") * F.lit(0.028))
        .withColumn("beta",
            F.when(F.col("asset_class") == "Equity", F.lit(1.05))
             .when(F.col("asset_class") == "Fixed Income", F.lit(0.10))
             .when(F.col("asset_class") == "Commodity", F.lit(0.35))
             .otherwise(F.lit(0.05)))
        .withColumn("var_contribution",
            F.when(F.col("asset_class") == "Equity", F.col("market_value") * F.lit(0.018))
             .when(F.col("asset_class") == "Fixed Income", F.col("market_value") * F.lit(0.005))
             .otherwise(F.col("market_value") * F.lit(0.025)))
        .withColumn("snapshot_ts", F.lit(NOW_TS).cast(TimestampType()))
        .withColumn("as_of_date", F.lit(TODAY))
        .select(
            "fund_id", "ticker", "asset_name", "asset_class", "sector", "region",
            "quantity", "avg_cost", "latest_price", "market_value", "weight_pct",
            "daily_pnl", "unrealized_pnl", "var_contribution", "beta",
            "snapshot_ts", "as_of_date"
        )
    )

# COMMAND ----------
# MAGIC %md ## Union view: all ETF positions

# COMMAND ----------

@dlt.table(
    name="silver_etf_positions_all",
    comment="Union of all 4 ETF fund positions — feeds Gold layer",
    table_properties={"quality": "silver"},
)
def silver_etf_positions_all():
    return (
        dlt.read("silver_global_core_eq_positions")
        .unionByName(dlt.read("silver_world_quality_positions"))
        .unionByName(dlt.read("silver_financials_tilt_positions"))
        .unionByName(dlt.read("silver_multi_manager_positions"))
    )

