"""Lakeflow Declarative Pipeline — Medallion (Bronze → Silver → Gold).

Productionizes the bronze → silver → gold conformance for the four upstream feeds
(GL P&L, card processor, channel acquisition, macro rate). Replaces hand-rolled SQL
views with managed DLT streaming tables + materialized views.

Bronze: streaming reads of the four raw extract tables.
Silver: conformed / typed / cleansed views — DQ expectations enforce business rules.
Gold:   materialized aggregates that the FP&A app reads in Live UC mode.

Emitted tables (all in `fpa_demo_v2.<schema>`):
  silver.v_pnl_lines_conformed_dlt       — typed P&L lines (DQ: actual_usd non-null, lob valid)
  silver.v_card_spend_conformed_dlt      — typed card spend by LoB
  silver.v_channel_funnel_conformed_dlt  — typed channel acquisition funnel
  silver.v_macro_rate_conformed_dlt      — typed macro rate feed (Fed Funds, 10Y, etc.)
  gold.pnl_lob_summary_dlt               — P&L aggregated by LoB × period
  gold.channel_funnel_dlt                — weekly funnel by channel (parallel to gold.channel_funnel)
  gold.macro_features_dlt                — model-ready macro feature vector per as_of_date

Bundled in databricks.yml as `medallion-pipeline`. Live UC mode only — the app reads
from these tables when the Demo/Live toggle is set to Live.
"""

from __future__ import annotations

import dlt
from pyspark.sql import functions as F

CATALOG = "fpa_demo_v2"


# ───────────────────────── SILVER ─────────────────────────


@dlt.table(
    name="v_pnl_lines_conformed_dlt",
    comment="Silver: typed + trimmed GL P&L lines. One row per (as_of_date, lob, line_item).",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("non_null_actual", "actual_usd IS NOT NULL")
@dlt.expect("lob_known", "lob IN ('Consumer Banking','Commercial Banking','Wealth','Treasury','Corporate')")
def v_pnl_lines_conformed_dlt():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.gl_pnl_extract_daily")
        .select(
            F.col("as_of_date"),
            F.trim(F.col("lob")).alias("lob"),
            F.trim(F.col("line_item")).alias("line_item"),
            F.col("actual_usd").cast("double").alias("actual_usd"),
            F.col("plan_usd").cast("double").alias("plan_usd"),
            F.col("source_system"),
        )
    )


@dlt.table(
    name="v_card_spend_conformed_dlt",
    comment="Silver: typed processor card spend by LoB × ingest_date.",
    table_properties={"quality": "silver"},
)
@dlt.expect("spend_non_negative", "spend_usd >= 0")
def v_card_spend_conformed_dlt():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.processor_card_spend_daily")
        .select(
            F.col("ingest_date"),
            F.trim(F.col("lob")).alias("lob"),
            F.col("spend_usd").cast("double").alias("spend_usd"),
            F.col("interchange_yield_pct").cast("double").alias("interchange_yield_pct"),
            F.col("source_system"),
        )
    )


@dlt.table(
    name="v_channel_funnel_conformed_dlt",
    comment="Silver: typed weekly channel acquisition funnel.",
    table_properties={"quality": "silver"},
)
@dlt.expect("cpa_plan_positive", "cpa_plan_usd > 0")
@dlt.expect_or_drop("apps_non_negative", "applications >= 0")
def v_channel_funnel_conformed_dlt():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.channel_acquisition_weekly")
        .select(
            F.col("week_start"),
            F.trim(F.col("channel")).alias("channel"),
            F.col("applications"),
            F.col("booked_accounts"),
            F.col("active_accounts"),
            F.col("new_account_spend_usd").cast("double").alias("new_account_spend_usd"),
            F.col("cpa_actual_usd").cast("double").alias("cpa_actual_usd"),
            F.col("cpa_plan_usd").cast("double").alias("cpa_plan_usd"),
            F.col("source_system"),
        )
    )


@dlt.table(
    name="v_macro_rate_conformed_dlt",
    comment="Silver: typed macro rate feed — Fed Funds, 2Y, 10Y, unemployment. "
            "Raw series names from FRED/BLS are normalized to short canonical names so the "
            "downstream pivot has stable column identifiers (no spaces, no special chars).",
    table_properties={"quality": "silver"},
)
def v_macro_rate_conformed_dlt():
    series_norm = (
        F.when(F.lower(F.col("series")).contains("fed funds"), F.lit("fed_funds_pct"))
         .when(F.lower(F.col("series")).contains("unemployment"), F.lit("unemployment_pct"))
         .when(F.lower(F.col("series")).contains("10y"), F.lit("ust_10y_pct"))
         .when(F.lower(F.col("series")).contains("10-year"), F.lit("ust_10y_pct"))
         .when(F.lower(F.col("series")).contains("2y"), F.lit("ust_2y_pct"))
         .when(F.lower(F.col("series")).contains("2-year"), F.lit("ust_2y_pct"))
         .otherwise(F.regexp_replace(F.lower(F.trim(F.col("series"))), "[^a-z0-9]+", "_"))
    )
    return (
        spark.readStream.table(f"{CATALOG}.bronze.macro_rate_daily")
        .select(
            F.col("as_of_date"),
            series_norm.alias("indicator"),
            F.col("value_pct").cast("double").alias("value_num"),
            F.col("source").alias("source_system"),
        )
    )


# ───────────────────────── GOLD ─────────────────────────


@dlt.table(
    name="pnl_lob_summary_dlt",
    comment="Gold: P&L aggregated by LoB × period — variance % vs plan computed at write time.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def pnl_lob_summary_dlt():
    silver = dlt.read("v_pnl_lines_conformed_dlt")
    return (
        silver.groupBy("as_of_date", "lob")
        .agg(
            F.sum("actual_usd").alias("actual_usd"),
            F.sum("plan_usd").alias("plan_usd"),
            F.count("*").alias("line_item_count"),
        )
        .withColumn(
            "variance_pct",
            F.when(F.col("plan_usd") != 0, (F.col("actual_usd") - F.col("plan_usd")) / F.col("plan_usd"))
            .otherwise(F.lit(None).cast("double")),
        )
    )


@dlt.table(
    name="channel_funnel_dlt",
    comment="Gold: channel funnel with derived app→book and book→active conversion rates.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def channel_funnel_dlt():
    silver = dlt.read("v_channel_funnel_conformed_dlt")
    return (
        silver.withColumn(
            "app_to_book_pct",
            F.when(F.col("applications") > 0, F.col("booked_accounts") / F.col("applications"))
            .otherwise(F.lit(None).cast("double")),
        )
        .withColumn(
            "book_to_active_pct",
            F.when(F.col("booked_accounts") > 0, F.col("active_accounts") / F.col("booked_accounts"))
            .otherwise(F.lit(None).cast("double")),
        )
        .withColumn(
            "cpa_variance_pct",
            F.when(F.col("cpa_plan_usd") > 0, (F.col("cpa_actual_usd") - F.col("cpa_plan_usd")) / F.col("cpa_plan_usd"))
            .otherwise(F.lit(None).cast("double")),
        )
    )


@dlt.table(
    name="macro_features_dlt",
    comment="Gold: model-ready macro feature vector per as_of_date (pivoted from silver feed).",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def macro_features_dlt():
    silver = dlt.read("v_macro_rate_conformed_dlt")
    return (
        silver.groupBy("as_of_date")
        .pivot("indicator")
        .agg(F.max("value_num"))
    )
