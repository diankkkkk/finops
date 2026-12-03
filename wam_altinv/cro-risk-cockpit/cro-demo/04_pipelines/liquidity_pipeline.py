"""Liquidity Lakeflow Declarative Pipeline — Bronze → Silver → Gold.

Replaces the static `seed_banking_book.py` ingestion of the `liquidity_daily`
table with a real Lakeflow pipeline that:

  1. **Auto Loader** picks up CSV / JSONL drops from source systems landing
     in `/Volumes/.../liquidity_raw/{treasury,funding,intraday}/`.
  2. **Bronze** layer captures the raw rows + source-system metadata.
  3. **Silver** layer types + validates with `@dlt.expect` declarations.
     Validation failures show up in the Lakeflow pipeline UI by metric.
  4. **Gold** layer aggregates treasury holdings into Basel L1/L2A/L2B
     HQLA, joins to funding sources, computes LCR / NSFR / net 30d outflows.

The pipeline runs **TRIGGERED** by default — one config-line change
(`pipeline_type: CONTINUOUS`) makes it streaming. That's the literal
"T+1 → real-time" demo moment for the Treasurer persona.

Demo wedges this lands:
  - Auto Loader (cloudFiles + schema evolution)
  - Lakeflow Declarative Pipelines (bronze/silver/gold pattern)
  - `@dlt.expect` data quality (the "247 line items reconciled" story)
  - Unity Catalog governance + column-level lineage on every gold table

Catalog: `serverless_stable_suresh_catalog.global_risk_cockpit`
"""
import dlt
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, DateType, TimestampType

CATALOG = "serverless_stable_suresh_catalog"
SCHEMA  = "global_risk_cockpit"
VOLUME  = f"/Volumes/{CATALOG}/{SCHEMA}/liquidity_raw"


# ── BRONZE — raw ingest via Auto Loader ───────────────────────────────────

@dlt.table(
    name="bronze_treasury_holdings",
    comment="Raw treasury HQLA holdings drops from the treasury mainframe. "
            "One row per (as_of_date × instrument_id). Auto Loader ingested.",
    table_properties={"quality": "bronze", "pipelines.reset.allowed": "true"},
)
def bronze_treasury_holdings():
    return (
        spark.readStream
            .format("cloudFiles")
            .option("cloudFiles.format", "csv")
            .option("cloudFiles.schemaLocation", f"{VOLUME}/_state/treasury_schema")
            .option("cloudFiles.inferColumnTypes", "true")
            .option("header", "true")
            .option("rescuedDataColumn", "_rescued_data")
            .load(f"{VOLUME}/treasury")
            .withColumn("_ingest_ts", F.current_timestamp())
            .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dlt.table(
    name="bronze_funding_sources",
    comment="Raw funding-sources snapshots from the ALM platform. CSV drop, daily.",
    table_properties={"quality": "bronze"},
)
def bronze_funding_sources():
    return (
        spark.readStream
            .format("cloudFiles")
            .option("cloudFiles.format", "csv")
            .option("cloudFiles.schemaLocation", f"{VOLUME}/_state/funding_schema")
            .option("cloudFiles.inferColumnTypes", "true")
            .option("header", "true")
            .option("rescuedDataColumn", "_rescued_data")
            .load(f"{VOLUME}/funding")
            .withColumn("_ingest_ts", F.current_timestamp())
            .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dlt.table(
    name="bronze_intraday_obs",
    comment="Raw intraday payments observations (Fedwire / CHIPS / ACH / SWIFT). "
            "JSON lines, one row per (obs_date × hour × payment_system).",
    table_properties={"quality": "bronze"},
)
def bronze_intraday_obs():
    return (
        spark.readStream
            .format("cloudFiles")
            .option("cloudFiles.format", "json")
            .option("cloudFiles.schemaLocation", f"{VOLUME}/_state/intraday_schema")
            .option("cloudFiles.inferColumnTypes", "true")
            .option("rescuedDataColumn", "_rescued_data")
            .load(f"{VOLUME}/intraday")
            .withColumn("_ingest_ts", F.current_timestamp())
            .withColumn("_source_file", F.col("_metadata.file_path"))
    )


# ── SILVER — typed + expectation-validated ────────────────────────────────

@dlt.table(
    name="silver_treasury_holdings",
    comment="Cleaned + typed treasury HQLA holdings with data-quality expectations. "
            "Rows failing critical expectations are dropped (logged in pipeline metrics).",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("non_null_instrument", "instrument_id IS NOT NULL")
@dlt.expect_or_drop("non_null_market_value", "market_value_usd IS NOT NULL")
@dlt.expect("hqla_level_valid", "hqla_level IN ('L1', 'L2A', 'L2B')")
@dlt.expect("positive_holdings", "market_value_usd > 0")
@dlt.expect("recent_extract", "_ingest_ts >= current_timestamp() - INTERVAL 30 DAYS")
def silver_treasury_holdings():
    return (
        dlt.read_stream("bronze_treasury_holdings")
            .select(
                F.to_date("as_of_date").alias("as_of_date"),
                F.col("instrument_id"),
                F.col("instrument_name"),
                F.col("hqla_level"),
                F.col("market_value_usd").cast(DoubleType()).alias("market_value_usd"),
                F.col("source_system"),
                F.to_timestamp("extract_ts").alias("extract_ts"),
                F.col("_ingest_ts"),
                F.col("_source_file"),
            )
    )


@dlt.table(
    name="silver_funding_sources",
    comment="Cleaned + typed funding sources with category + maturity bucket validation.",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("non_null_source_id", "source_id IS NOT NULL")
@dlt.expect_or_drop("non_null_notional",  "notional_usd IS NOT NULL")
@dlt.expect(
    "category_valid",
    "category IN ('Retail Deposits', 'Operational Deposits', 'Wholesale Unsecured', "
    "'Secured/Repo', 'Term/FHLB')",
)
@dlt.expect("stable_share_valid", "stable_share BETWEEN 0 AND 1")
def silver_funding_sources():
    return (
        dlt.read_stream("bronze_funding_sources")
            .select(
                F.to_date("as_of_date").alias("as_of_date"),
                F.col("source_id"),
                F.col("source_name"),
                F.col("category"),
                F.col("notional_usd").cast(DoubleType()).alias("notional_usd"),
                F.col("maturity_bucket"),
                F.col("cost_bps").cast(DoubleType()).alias("cost_bps"),
                F.col("stable_share").cast(DoubleType()).alias("stable_share"),
                F.col("source_system"),
                F.to_timestamp("extract_ts").alias("extract_ts"),
                F.col("_ingest_ts"),
            )
    )


@dlt.table(
    name="silver_intraday_obs",
    comment="Cleaned hourly intraday observations across payment systems.",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("non_null_obs_date", "obs_date IS NOT NULL")
@dlt.expect("hour_in_range", "hour_of_day BETWEEN 0 AND 23")
@dlt.expect("payment_system_valid", "payment_system IN ('Fedwire', 'CHIPS', 'ACH', 'SWIFT')")
def silver_intraday_obs():
    return (
        dlt.read_stream("bronze_intraday_obs")
            .select(
                F.to_date("obs_date").alias("obs_date"),
                F.col("hour_of_day").cast(IntegerType()).alias("hour_of_day"),
                F.col("payment_system"),
                F.col("inbound_usd").cast(DoubleType()).alias("inbound_usd"),
                F.col("outbound_usd").cast(DoubleType()).alias("outbound_usd"),
                F.col("peak_gap_usd").cast(DoubleType()).alias("peak_gap_usd"),
                F.col("count").cast(IntegerType()).alias("count_payments"),
                F.col("source_system"),
                F.to_timestamp("extract_ts").alias("extract_ts"),
                F.col("_ingest_ts"),
            )
    )


# ── GOLD — aggregated business metrics ────────────────────────────────────

@dlt.table(
    name="gold_liquidity_daily",
    comment="Bank-level daily liquidity metrics — LCR, NSFR, HQLA composition, "
            "net 30-day outflows. Sourced from the Lakeflow pipeline (not the "
            "static seed). Drives /liquidity page + chat NL queries.",
    table_properties={"quality": "gold"},
)
@dlt.expect("lcr_above_basel_min", "lcr_pct >= 100")
@dlt.expect("nsfr_above_basel_min", "nsfr_pct >= 100")
@dlt.expect_or_fail("non_zero_hqla", "total_hqla_usd > 0")
def gold_liquidity_daily():
    # HQLA composition from treasury (one row per as_of_date)
    treasury = (
        dlt.read("silver_treasury_holdings")
            .groupBy("as_of_date")
            .agg(
                F.sum(F.when(F.col("hqla_level") == "L1",  F.col("market_value_usd")).otherwise(0)).alias("hqla_l1_usd"),
                F.sum(F.when(F.col("hqla_level") == "L2A", F.col("market_value_usd")).otherwise(0)).alias("hqla_l2a_usd"),
                F.sum(F.when(F.col("hqla_level") == "L2B", F.col("market_value_usd")).otherwise(0)).alias("hqla_l2b_usd"),
            )
            .withColumn(
                "total_hqla_usd",
                F.col("hqla_l1_usd") + 0.85 * F.col("hqla_l2a_usd") + 0.50 * F.col("hqla_l2b_usd"),
            )
    )
    # Funding side: 30-day stressed outflow estimate per Basel LCR run-off
    # rates, blended to reflect actual maturity distribution of the book
    # (most wholesale unsecured matures beyond the 30-day window).
    # Retail 5% (stable mix), Operational 25%, Wholesale Unsecured 30%
    # (blended for tenor), Secured/Repo 15%, Term/FHLB 0% (mature > 30d).
    outflow_rate = (
        F.when(F.col("category") == "Retail Deposits",      F.lit(0.05))
         .when(F.col("category") == "Operational Deposits", F.lit(0.25))
         .when(F.col("category") == "Wholesale Unsecured",  F.lit(0.30))
         .when(F.col("category") == "Secured/Repo",         F.lit(0.15))
         .otherwise(F.lit(0.00))
    )
    funding = (
        dlt.read("silver_funding_sources")
            .withColumn("outflow_rate", outflow_rate)
            .groupBy("as_of_date")
            .agg(
                F.sum(F.col("notional_usd") * F.col("outflow_rate")).alias("est_30d_outflows_usd"),
                F.sum(F.col("notional_usd") * F.col("stable_share")).alias("est_stable_funding_usd"),
                F.sum("notional_usd").alias("total_funding_usd"),
            )
    )
    return (
        treasury.alias("t")
            .join(funding.alias("f"), "as_of_date", "inner")
            .withColumn("lcr_pct",  100 * F.col("total_hqla_usd") / F.col("est_30d_outflows_usd"))
            # NSFR proxy: ASF / (60% of total funding as RSF approximation).
            # The 60% reflects a typical Treasury-heavy bank's required stable
            # funding ratio relative to total funding — actual RSF would derive
            # from the asset side (HQLA = low RSF, loans = high RSF).
            .withColumn("nsfr_pct", 100 * F.col("est_stable_funding_usd")
                                        / (0.60 * F.col("total_funding_usd")))
            .withColumn("entity", F.lit("BANK_TREASURY"))
            .withColumn("_pipeline_ts", F.current_timestamp())
            .select(
                "as_of_date", "entity",
                "hqla_l1_usd", "hqla_l2a_usd", "hqla_l2b_usd", "total_hqla_usd",
                "est_30d_outflows_usd", "lcr_pct",
                "est_stable_funding_usd", "total_funding_usd", "nsfr_pct",
                "_pipeline_ts",
            )
    )


@dlt.table(
    name="gold_intraday_peaks_daily",
    comment="Daily intraday peak gap rollup across payment systems. "
            "Drives the intraday liquidity panel on the /liquidity page.",
    table_properties={"quality": "gold"},
)
def gold_intraday_peaks_daily():
    return (
        dlt.read("silver_intraday_obs")
            .groupBy("obs_date")
            .agg(
                F.max("peak_gap_usd").alias("daily_peak_gap_usd"),
                F.sum("inbound_usd").alias("total_inbound_usd"),
                F.sum("outbound_usd").alias("total_outbound_usd"),
                F.sum("count_payments").alias("total_payments"),
                F.collect_set("payment_system").alias("active_systems"),
            )
            .withColumn("_pipeline_ts", F.current_timestamp())
    )
