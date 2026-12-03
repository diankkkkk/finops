# Databricks notebook source
# MAGIC %md
# MAGIC # Ironshore Capital Partners — Lakeflow Declarative Pipeline
# MAGIC
# MAGIC **Medallion Architecture: Bronze → Silver → Gold**
# MAGIC
# MAGIC Ingests structured source feeds (SEI, Bloomberg, Addepar, GoldenSource, Salesforce, Aladdin / Charles River)
# MAGIC and unstructured quarterly document packages (PDFs) through three layers of quality control
# MAGIC into consumption-ready gold tables powering the Portfolio Monitor Hub app.
# MAGIC
# MAGIC **Cross-source enrichment at every layer:** GoldenSource securities master is the canonical
# MAGIC join hub — SEI, Bloomberg, and Aladdin / Charles River all enrich against it. Salesforce deal metadata
# MAGIC propagates to every gold table. AI-extracted data is confidence-scored and risk-flagged.
# MAGIC
# MAGIC **Catalog:** `ironshore_capital_catalog`
# MAGIC **Schemas:** `bronze`, `silver`, `gold`, `ml`, `document_intelligence`

# COMMAND ----------

from pyspark import pipelines as dp
from pyspark.sql import functions as F
from pyspark.sql.functions import col, expr, lit, when, coalesce, current_timestamp
from pyspark.sql.window import Window

CATALOG = "ironshore_capital_catalog"

# Landing zone paths (UC Volumes)
LANDING = f"/Volumes/{CATALOG}/bronze/landing"
DOC_VOLUME = f"/Volumes/{CATALOG}/document_intelligence/quarterly_packages"

# COMMAND ----------
# MAGIC %md
# MAGIC ## Bronze Layer — Raw Ingestion (As-Is from Source Systems)

# COMMAND ----------
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# BRONZE: Structured Source Ingestion via Auto Loader
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.bronze.sei_fund_accounting",
    comment="SEI/SWP custody and fund accounting — positions, NAV, market values",
    cluster_by=["AS_OF_DATE"],
)
def bronze_sei_fund_accounting():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/sei_fund_accounting/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.bloomberg_reference",
    comment="Bloomberg DL+ reference data and pricing — 10K securities",
    cluster_by=["PRICING_DATE"],
)
def bronze_bloomberg_reference():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/bloomberg_reference/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.addepar_portfolios",
    comment="Addepar wealth/portfolio aggregation — accounts, strategies, returns",
    cluster_by=["as_of_date"],
)
def bronze_addepar_portfolios():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/addepar_portfolios/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.goldensource_securities",
    comment="GoldenSource enterprise data management — securities master with SCD history",
    cluster_by=["EFFECTIVE_DATE"],
)
def bronze_goldensource_securities():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/goldensource_securities/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.salesforce_deals",
    comment="Salesforce CRM — deal pipeline, stages, investment thesis",
    cluster_by=["LastModifiedDate"],
)
def bronze_salesforce_deals():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/salesforce_deals/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.charles_river_positions",
    comment="Aladdin / Charles River OMS — IBOR positions per fund account",
    cluster_by=["POSITION_DATE"],
)
def bronze_charles_river_positions():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/charles_river_positions/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.charles_river_orders",
    comment="Aladdin / Charles River OMS — trade orders, executions, allocations",
    cluster_by=["ORDER_CREATED_TS"],
)
def bronze_charles_river_orders():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/charles_river_orders/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.charles_river_compliance",
    comment="Aladdin / Charles River OMS — pre/post-trade compliance checks",
    cluster_by=["CHECK_TIMESTAMP"],
)
def bronze_charles_river_compliance():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/charles_river_compliance/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.seismic_content",
    comment="Seismic sales enablement — IC memos, tearsheets, pitch decks, investor materials",
    cluster_by=["category"],
)
def bronze_seismic_content():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("rescuedDataColumn", "_rescued_data")
        .load(f"{LANDING}/seismic_content/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# BRONZE: Document Intelligence — AI Extraction from Quarterly Packages
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.bronze.quarterly_documents",
    comment="Document catalog — metadata for all quarterly package PDFs in UC Volumes",
    cluster_by=["quarter"],
)
def bronze_quarterly_documents():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .load(f"{LANDING}/quarterly_documents/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.extracted_financials",
    comment="AI-extracted financial KPIs from quarterly statements — ai_parse_document + ai_extract output",
    cluster_by=["quarter"],
)
def bronze_extracted_financials():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .load(f"{LANDING}/extracted_financials/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.extracted_covenants",
    comment="AI-extracted covenant tests from compliance certificates — ai_parse_document + ai_extract output",
    cluster_by=["quarter"],
)
def bronze_extracted_covenants():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .load(f"{LANDING}/extracted_covenants/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.extracted_commentary",
    comment="AI-extracted management commentary themes and sentiment — NLP pipeline output",
    cluster_by=["quarter"],
)
def bronze_extracted_commentary():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .load(f"{LANDING}/extracted_commentary/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


@dp.table(
    name=f"{CATALOG}.bronze.document_ingestion_log",
    comment="Processing status per document per quarter — classification, extraction, human review",
    cluster_by=["quarter"],
)
def bronze_document_ingestion_log():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "parquet")
        .option("cloudFiles.inferColumnTypes", "true")
        .load(f"{LANDING}/document_ingestion_log/")
        .withColumn("_ingested_at", current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# BRONZE: Live Document Parsing (demo proof point — runs on a few PDFs)
# Shows ai_parse_document + ai_extract in the pipeline DAG
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.bronze.parsed_documents_raw",
    comment="Raw AI-parsed document content from quarterly package PDFs via ai_parse_document",
)
def bronze_parsed_documents_raw():
    return (
        spark.read.format("binaryFile")
        .option("pathGlobFilter", "*.pdf")
        .option("recursiveFileLookup", "true")
        .load(DOC_VOLUME)
        .limit(10)
        .withColumn("parsed", expr("ai_parse_document(content)"))
        .withColumn("_parsed_at", current_timestamp())
        .select("path", "parsed", "_parsed_at")
    )

@dp.table(
    name=f"{CATALOG}.bronze.parsed_documents_classified",
    comment="Document type classification via ai_classify",
)
def bronze_parsed_documents_classified():
    return (
        spark.read.table(f"{CATALOG}.bronze.parsed_documents_raw")
        .withColumn("doc_text", expr("to_json(parsed)"))
        .withColumn("doc_type", expr("ai_classify(doc_text, array('financial statement', 'compliance certificate', 'management letter', 'credit agreement'))"))
        .select("path", "doc_text", "doc_type", "_parsed_at")
    )

@dp.table(
    name=f"{CATALOG}.bronze.parsed_documents_extracted",
    comment="Structured KPI extraction from parsed documents via ai_extract",
)
def bronze_parsed_documents_extracted():
    return (
        spark.read.table(f"{CATALOG}.bronze.parsed_documents_classified")
        .withColumn("extracted_fields", expr("ai_extract(doc_text, array('total debt', 'ebitda', 'revenue'))"))
        .withColumn("total_debt", col("extracted_fields.`total debt`"))
        .withColumn("ebitda", col("extracted_fields.ebitda"))
        .withColumn("revenue", col("extracted_fields.revenue"))
        .withColumn("_extracted_at", current_timestamp())
        .select("path", "doc_type", "total_debt", "ebitda", "revenue", "_parsed_at", "_extracted_at")
    )


# COMMAND ----------
# MAGIC %md
# MAGIC ## Silver Layer — Cleansed, Validated, Cross-Source Enriched

# COMMAND ----------
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: GoldenSource Securities Master — SCD Type 2 (THE CANONICAL JOIN HUB)
# Every silver table that touches a security joins back to this master via CUSIP.
# GoldenSource is the "golden copy" — the authoritative source of security reference.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

dp.create_streaming_table(
    name=f"{CATALOG}.silver.securities_master",
    comment="GoldenSource securities master — SCD Type 2 history tracking. The canonical security reference used to join positions, pricing, orders, and compliance across all source systems.",
)

dp.create_auto_cdc_flow(
    target=f"{CATALOG}.silver.securities_master",
    source=f"{CATALOG}.bronze.goldensource_securities",
    keys=["GS_SECURITY_ID"],
    sequence_by=col("LAST_UPDATED_DATE"),
    stored_as_scd_type=2,
    except_column_list=["_ingested_at", "_source_file", "_rescued_data"],
)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Fund Accounting — SEI enriched with GoldenSource securities master
# Cross-source join: SEI positions + GoldenSource master for issuer/sector/golden copy
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.silver.fund_accounting",
    comment="SEI fund accounting enriched with GoldenSource securities master via CUSIP",
    cluster_by=["AS_OF_DATE", "ACCOUNT_ID"],
)
def silver_fund_accounting():
    sei = (
        spark.read.table(f"{CATALOG}.bronze.sei_fund_accounting")
        .filter("_rescued_data IS NULL")
        .dropDuplicates(["ACCOUNT_ID", "SECURITY_ID", "AS_OF_DATE"])
    )
    gs = (
        spark.read.table(f"{CATALOG}.silver.securities_master")
        .filter(col("IS_CURRENT") == True)
    )

    return (
        sei.join(gs, sei["CUSIP"] == gs["CUSIP"], "left")
        .select(
            sei["ACCOUNT_ID"], sei["ACCOUNT_NAME"], sei["AS_OF_DATE"],
            sei["SECURITY_ID"], sei["CUSIP"], sei["ISIN"], sei["TICKER"],
            sei["SECURITY_DESC"], sei["ASSET_CLASS"], sei["SECURITY_TYPE"],
            sei["CURRENCY"], sei["SHARES_UNITS"], sei["PRICE"], sei["PRICE_DATE"],
            sei["MARKET_VALUE_LOCAL"], sei["MARKET_VALUE_BASE"],
            sei["COST_BASIS"], sei["UNREALIZED_GL"], sei["ACCRUED_INCOME"],
            sei["NAV_DATE"], sei["TOTAL_NAV"], sei["NAV_PER_SHARE"],
            sei["SHARES_OUTSTANDING"],
            # GoldenSource enrichment
            gs["GS_SECURITY_ID"],
            gs["SECURITY_NAME"].alias("gs_security_name"),
            gs["INDUSTRY_SECTOR"].alias("gs_industry_sector"),
            gs["ISSUER_NAME"].alias("gs_issuer_name"),
            gs["GOLDEN_COPY_FLAG"],
            # Reconciliation flag: does this SEI position exist in GoldenSource?
            when(gs["GS_SECURITY_ID"].isNotNull(), "MATCHED")
            .otherwise("UNMATCHED").alias("master_match_status"),
            sei["_ingested_at"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Reference Pricing — Bloomberg enriched with GoldenSource + quality flags
# Cross-source join: Bloomberg pricing + GoldenSource master attributes
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.silver.reference_pricing",
    comment="Bloomberg pricing enriched with GoldenSource master data via CUSIP join",
    cluster_by=["PRICING_DATE"],
)
def silver_reference_pricing():
    bb = (
        spark.read.table(f"{CATALOG}.bronze.bloomberg_reference")
        .filter("_rescued_data IS NULL")
        .dropDuplicates(["ID_BB_UNIQUE", "PRICING_DATE"])
    )
    gs = (
        spark.read.table(f"{CATALOG}.silver.securities_master")
        .filter(col("IS_CURRENT") == True)
    )

    return (
        bb.join(gs, bb["ID_CUSIP"] == gs["CUSIP"], "left")
        .select(
            bb["ID_BB_UNIQUE"], bb["FIGI"], bb["COMPOSITE_FIGI"],
            bb["ID_ISIN"], bb["ID_CUSIP"], bb["ID_SEDOL1"],
            bb["TICKER"], bb["NAME"], bb["SECURITY_TYP"], bb["MARKET_SECTOR_DES"],
            bb["CRNCY"], bb["EXCH_CODE"], bb["COUNTRY_ISO"],
            bb["INDUSTRY_SECTOR"], bb["INDUSTRY_GROUP"], bb["INDUSTRY_SUBGROUP"],
            bb["RTG_SP"], bb["RTG_MOODY"], bb["RTG_FITCH"],
            bb["PX_LAST"], bb["PX_BID"], bb["PX_ASK"], bb["PX_VOLUME"],
            bb["PX_CLOSE_1D"], bb["CPN"], bb["MATURITY"], bb["YLD_YTM_MID"],
            bb["PRICING_DATE"],
            # GoldenSource enrichment
            gs["GS_SECURITY_ID"],
            gs["SECURITY_NAME"].alias("gs_security_name"),
            gs["ASSET_CLASS"].alias("gs_asset_class"),
            gs["INSTRUMENT_TYPE"].alias("gs_instrument_type"),
            gs["ISSUER_NAME"].alias("gs_issuer_name"),
            gs["GOLDEN_COPY_FLAG"],
            # Price quality flags
            when(
                (bb["PX_LAST"].isNotNull()) & (bb["PX_CLOSE_1D"].isNotNull())
                & (F.abs((bb["PX_LAST"] - bb["PX_CLOSE_1D"]) / bb["PX_CLOSE_1D"]) > 0.20),
                "OUTLIER",
            ).when(
                (bb["PRICING_DATE"].isNotNull())
                & (F.datediff(F.current_date(), bb["PRICING_DATE"]) > 3),
                "STALE",
            ).when(
                bb["PX_LAST"].isNull(), "NO_PRICE"
            ).otherwise("VALID").alias("price_quality_flag"),
            bb["_ingested_at"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Positions — Charles River enriched with GoldenSource + Bloomberg pricing
# 3-WAY CROSS-SOURCE JOIN: CR positions + GoldenSource master + Bloomberg pricing
# Price variance detection: CR price vs Bloomberg price
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.silver.positions",
    comment="Aladdin / Charles River positions enriched with GoldenSource master data and Bloomberg pricing via CUSIP",
    cluster_by=["POSITION_DATE", "ACCOUNT_CODE"],
)
def silver_positions():
    pos = (
        spark.read.table(f"{CATALOG}.bronze.charles_river_positions")
        .filter("_rescued_data IS NULL")
    )
    gs = (
        spark.read.table(f"{CATALOG}.silver.securities_master")
        .filter(col("IS_CURRENT") == True)
    )
    bb = (
        spark.read.table(f"{CATALOG}.bronze.bloomberg_reference")
        .filter("_rescued_data IS NULL")
        .dropDuplicates(["ID_CUSIP", "PRICING_DATE"])
    )

    return (
        pos
        .join(gs, pos["CUSIP"] == gs["CUSIP"], "left")
        .join(bb, pos["CUSIP"] == bb["ID_CUSIP"], "left")
        .select(
            pos["ACCOUNT_CODE"], pos["ACCOUNT_NAME"], pos["SECURITY_ID"],
            pos["CUSIP"], pos["ISIN"], pos["SEDOL"], pos["TICKER"],
            pos["SECURITY_DESC"], pos["ASSET_CLASS"], pos["INSTRUMENT_TYPE"],
            pos["POSITION_DATE"],
            pos["QUANTITY"].cast("decimal(18,4)").alias("quantity"),
            pos["MARKET_VALUE"].cast("decimal(18,2)").alias("market_value"),
            pos["COST_BASIS"].cast("decimal(18,2)").alias("cost_basis"),
            pos["UNREALIZED_PNL"].cast("decimal(18,2)").alias("unrealized_pnl"),
            pos["REALIZED_PNL_YTD"].cast("decimal(18,2)").alias("realized_pnl_ytd"),
            pos["ACCRUED_INTEREST"].cast("decimal(18,2)").alias("accrued_interest"),
            pos["PRICE"].cast("decimal(18,6)").alias("price"),
            pos["PRICE_SOURCE"], pos["CURRENCY"],
            pos["MARKET_VALUE_BASE"].cast("decimal(18,2)").alias("market_value_base"),
            pos["PCT_OF_NAV"].cast("decimal(8,4)").alias("pct_of_nav"),
            pos["SECTOR_CLASSIFICATION"], pos["CREDIT_RATING"],
            pos["MATURITY_DATE"],
            pos["DURATION"].cast("decimal(8,4)").alias("duration"),
            pos["YIELD"].cast("decimal(8,4)").alias("yield_val"),
            pos["COMPLIANCE_STATUS"], pos["POSITION_SOURCE"],
            # GoldenSource enrichment
            gs["GS_SECURITY_ID"],
            gs["SECURITY_NAME"].alias("gs_security_name"),
            gs["ISSUER_NAME"].alias("gs_issuer_name"),
            gs["INDUSTRY_SECTOR"].alias("gs_industry_sector"),
            gs["INDUSTRY_GROUP"].alias("gs_industry_group"),
            gs["CREDIT_RATING_SP"].alias("gs_credit_rating"),
            gs["GOLDEN_COPY_FLAG"],
            # Bloomberg pricing enrichment
            bb["PX_LAST"].alias("bb_last_price"),
            bb["PX_BID"].alias("bb_bid"),
            bb["PX_ASK"].alias("bb_ask"),
            bb["PRICING_DATE"].alias("bb_pricing_date"),
            # Price variance detection: CR price vs Bloomberg price
            when(
                bb["PX_LAST"].isNotNull() & pos["PRICE"].isNotNull() & (pos["PRICE"] > 0),
                (F.abs(pos["PRICE"] - bb["PX_LAST"]) / pos["PRICE"]).cast("decimal(8,4)"),
            ).alias("price_variance_pct"),
            when(
                bb["PX_LAST"].isNotNull() & pos["PRICE"].isNotNull() & (pos["PRICE"] > 0)
                & (F.abs(pos["PRICE"] - bb["PX_LAST"]) / pos["PRICE"] > 0.05),
                "PRICE_MISMATCH",
            ).when(
                gs["GS_SECURITY_ID"].isNull(), "NO_MASTER_MATCH"
            ).otherwise("CLEAN").alias("enrichment_status"),
            pos["_ingested_at"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Orders — Charles River enriched with GoldenSource + compliance aggregation
# 3-WAY CROSS-SOURCE JOIN: CR orders + GoldenSource master + compliance checks
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.silver.orders",
    comment="Aladdin / Charles River orders enriched with GoldenSource master and compliance check results",
    cluster_by=["SETTLEMENT_DATE", "ORDER_STATUS"],
)
def silver_orders():
    ord_df = (
        spark.read.table(f"{CATALOG}.bronze.charles_river_orders")
        .filter("_rescued_data IS NULL")
    )
    gs = (
        spark.read.table(f"{CATALOG}.silver.securities_master")
        .filter(col("IS_CURRENT") == True)
    )
    # Aggregate compliance checks per order
    comp_agg = (
        spark.read.table(f"{CATALOG}.bronze.charles_river_compliance")
        .filter("_rescued_data IS NULL")
        .filter(col("ORDER_ID").isNotNull())
        .groupBy("ORDER_ID")
        .agg(
            F.count("*").alias("compliance_checks_count"),
            F.sum(when(col("RESULT") == "Fail", 1).otherwise(0)).alias("compliance_failures"),
            when(
                F.sum(when((col("RESULT") == "Fail") & (col("SEVERITY") == "Critical"), 1).otherwise(0)) > 0,
                "Critical Fail",
            ).when(
                F.sum(when(col("RESULT") == "Fail", 1).otherwise(0)) > 0, "Fail"
            ).when(
                F.sum(when(col("RESULT") == "Warning", 1).otherwise(0)) > 0, "Warning"
            ).when(
                F.sum(when(col("RESULT") == "Override", 1).otherwise(0)) > 0, "Override"
            ).otherwise("Pass").alias("compliance_worst_result"),
        )
    )

    return (
        ord_df
        .join(gs, ord_df["CUSIP"] == gs["CUSIP"], "left")
        .join(comp_agg, ord_df["ORDER_ID"] == comp_agg["ORDER_ID"], "left")
        .select(
            ord_df["ORDER_ID"], ord_df["PARENT_ORDER_ID"],
            ord_df["ACCOUNT_CODE"], ord_df["ACCOUNT_NAME"],
            ord_df["SECURITY_ID"], ord_df["CUSIP"], ord_df["ISIN"],
            ord_df["TICKER"], ord_df["SECURITY_DESC"], ord_df["ASSET_CLASS"],
            ord_df["SIDE"], ord_df["ORDER_TYPE"],
            ord_df["ORDER_QTY"].cast("decimal(18,4)").alias("order_qty"),
            ord_df["FILLED_QTY"].cast("decimal(18,4)").alias("filled_qty"),
            ord_df["REMAINING_QTY"].cast("decimal(18,4)").alias("remaining_qty"),
            ord_df["LIMIT_PRICE"].cast("decimal(18,6)").alias("limit_price"),
            ord_df["AVG_EXEC_PRICE"].cast("decimal(18,6)").alias("avg_exec_price"),
            ord_df["GROSS_AMOUNT"].cast("decimal(18,2)").alias("gross_amount"),
            ord_df["NET_AMOUNT"].cast("decimal(18,2)").alias("net_amount"),
            ord_df["COMMISSION"].cast("decimal(18,2)").alias("commission"),
            ord_df["FEES"].cast("decimal(18,2)").alias("fees"),
            ord_df["CURRENCY"], ord_df["ORDER_STATUS"],
            ord_df["ORDER_CREATED_TS"], ord_df["ORDER_SENT_TS"],
            ord_df["FIRST_FILL_TS"], ord_df["LAST_FILL_TS"],
            ord_df["SETTLEMENT_DATE"],
            ord_df["BROKER_CODE"], ord_df["BROKER_NAME"],
            ord_df["TRADER"], ord_df["PORTFOLIO_MANAGER"],
            ord_df["ALLOCATION_STATUS"], ord_df["FIX_EXEC_ID"], ord_df["VENUE"],
            ord_df["COMPLIANCE_CHECK"], ord_df["COMPLIANCE_RULE_ID"],
            # GoldenSource enrichment
            gs["GS_SECURITY_ID"],
            gs["SECURITY_NAME"].alias("gs_security_name"),
            gs["INDUSTRY_SECTOR"].alias("gs_industry_sector"),
            gs["GOLDEN_COPY_FLAG"],
            # Execution quality metrics
            when(
                ord_df["FILLED_QTY"] == ord_df["ORDER_QTY"], lit(1.0)
            ).when(
                ord_df["FILLED_QTY"] > 0,
                (ord_df["FILLED_QTY"] / ord_df["ORDER_QTY"]).cast("decimal(6,4)"),
            ).otherwise(lit(0.0)).alias("fill_rate"),
            when(
                ord_df["LIMIT_PRICE"].isNotNull() & ord_df["AVG_EXEC_PRICE"].isNotNull(),
                ((ord_df["AVG_EXEC_PRICE"] - ord_df["LIMIT_PRICE"]) / ord_df["LIMIT_PRICE"]).cast("decimal(8,6)"),
            ).alias("price_improvement"),
            # Compliance summary
            comp_agg["compliance_worst_result"],
            comp_agg["compliance_checks_count"],
            comp_agg["compliance_failures"],
            ord_df["_ingested_at"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Compliance Checks — Charles River enriched with GoldenSource
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.silver.compliance_checks",
    comment="Aladdin / Charles River compliance checks enriched with GoldenSource security details",
    cluster_by=["CHECK_TIMESTAMP", "RESULT"],
)
def silver_compliance_checks():
    chk = (
        spark.read.table(f"{CATALOG}.bronze.charles_river_compliance")
        .filter("_rescued_data IS NULL")
    )
    gs = (
        spark.read.table(f"{CATALOG}.silver.securities_master")
        .filter(col("IS_CURRENT") == True)
    )

    return (
        chk.join(gs, chk["SECURITY_ID"] == gs["CUSIP"], "left")
        .select(
            chk["CHECK_ID"], chk["CHECK_TYPE"], chk["CHECK_TIMESTAMP"],
            chk["ACCOUNT_CODE"], chk["ACCOUNT_NAME"], chk["ORDER_ID"],
            chk["SECURITY_ID"], chk["TICKER"],
            chk["RULE_ID"], chk["RULE_NAME"], chk["RULE_CATEGORY"],
            chk["REGULATION"], chk["LIMIT_TYPE"],
            chk["LIMIT_VALUE"], chk["ACTUAL_VALUE"],
            chk["RESULT"], chk["SEVERITY"],
            chk["OVERRIDE_BY"], chk["OVERRIDE_REASON"],
            chk["RESOLUTION_STATUS"], chk["RESOLUTION_NOTES"],
            # GoldenSource enrichment
            gs["GS_SECURITY_ID"],
            gs["SECURITY_NAME"].alias("gs_security_name"),
            gs["INDUSTRY_SECTOR"].alias("gs_industry_sector"),
            # Action classification
            when(
                (chk["RESULT"] == "Fail") & chk["SEVERITY"].isin("Critical", "High"), "ESCALATE"
            ).when(
                chk["RESULT"] == "Fail", "REVIEW"
            ).when(
                chk["RESULT"] == "Warning", "MONITOR"
            ).when(
                chk["RESULT"] == "Override", "AUDIT"
            ).otherwise("OK").alias("action_required"),
            chk["_ingested_at"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Portfolio Companies — SCD Type 2 (KEY DEMO PROOF POINT)
# Tracks historical changes to company attributes: sector reclassification,
# credit rating changes, status changes. Uses GoldenSource as the master feed.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Step 1: Clean the GoldenSource feed for portfolio company securities only
@dp.table(
    name=f"{CATALOG}.silver.portfolio_companies_cdc_clean",
    comment="Cleaned GoldenSource portfolio company records — filtered to PE holdings, validated",
    cluster_by=["EFFECTIVE_DATE"],
)
@dp.expect("valid_company_id", "company_id IS NOT NULL")
@dp.expect("valid_name", "company_name IS NOT NULL")
def silver_portfolio_companies_cdc_clean():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.goldensource_securities")
        .filter("_rescued_data IS NULL")
        .filter("INSTRUMENT_TYPE = 'Private Equity'")
        # GoldenSource uses GS-PC-0001 format; normalize to PC-001 to match extracted data
        .withColumn(
            "company_id",
            F.concat(lit("PC-"), F.lpad(
                F.regexp_extract(col("GS_SECURITY_ID"), r"(\d+)$", 1), 3, "0"
            )),
        )
        .select(
            "company_id",
            col("SECURITY_NAME").alias("company_name"),
            col("INDUSTRY_SECTOR").alias("sector"),
            col("INDUSTRY_GROUP").alias("sub_sector"),
            col("CREDIT_RATING_SP").alias("credit_rating"),
            col("SECURITY_STATUS").alias("status"),
            col("COUNTRY_OF_ISSUANCE").alias("country"),
            col("CURRENCY"),
            "EFFECTIVE_DATE",
            "IS_CURRENT",
            "_ingested_at",
        )
    )


# Step 2: SCD Type 2 via AUTO CDC
dp.create_streaming_table(
    name=f"{CATALOG}.silver.portfolio_companies",
    comment="SCD Type 2 portfolio company master — full history of attribute changes",
)

dp.create_auto_cdc_flow(
    target=f"{CATALOG}.silver.portfolio_companies",
    source=f"{CATALOG}.silver.portfolio_companies_cdc_clean",
    keys=["company_id"],
    sequence_by=col("EFFECTIVE_DATE"),
    stored_as_scd_type=2,
    track_history_column_list=["sector", "credit_rating", "status"],
    except_column_list=["_ingested_at", "EFFECTIVE_DATE", "IS_CURRENT"],
)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Portfolios (Normalized from Addepar)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.silver.portfolios",
    comment="Normalized Addepar portfolio data — accounts, strategies, asset allocation",
    cluster_by=["as_of_date"],
)
@dp.expect("valid_entity", "entity_id IS NOT NULL")
@dp.expect("valid_value", "total_value IS NOT NULL")
def silver_portfolios():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.addepar_portfolios")
        .filter("_rescued_data IS NULL")
        .dropDuplicates(["entity_id", "as_of_date"])
        .select(
            "entity_id", "entity_type", "display_name", "account_name",
            "account_type", "ownership_type", "currency", "inception_date",
            "advisor_id", "advisor_name", "benchmark", "total_value",
            "cost_basis", "time_weighted_return", "net_contributions", "strategy",
            "asset_class_equity_pct", "asset_class_fixed_income_pct",
            "asset_class_cash_pct", "asset_class_alternatives_pct",
            "as_of_date", "firm_id", "_ingested_at",
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Deals (Salesforce — PII tagged, lifecycle tracked)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.silver.deals",
    comment="Cleansed Salesforce deals — PII tagged, deal lifecycle tracked",
    cluster_by=["close_date"],
    table_properties={"contains_pii": "true"},
)
@dp.expect("valid_deal_id", "deal_id IS NOT NULL")
@dp.expect("valid_stage", "stage IS NOT NULL")
def silver_deals():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.salesforce_deals")
        .filter("_rescued_data IS NULL")
        .dropDuplicates(["Id", "LastModifiedDate"])
        .withColumn("has_pii", lit(True))
        .withColumn(
            "deal_lifecycle_stage",
            when(col("StageName") == "Signed/Closed", "Closed")
            .when(col("StageName").isin("IC Approved", "LOI/Term Sheet", "Due Diligence"), "Active")
            .when(col("StageName").isin("Passed", "Dead"), "Inactive")
            .otherwise("Early Stage"),
        )
        .select(
            col("Id").alias("deal_id"),
            col("Name").alias("deal_name"),
            col("AccountId").alias("account_id"),
            col("Account_Name").alias("account_name"),
            col("StageName").alias("stage"),
            col("Amount").cast("decimal(18,2)").alias("deal_amount"),
            col("CloseDate").alias("close_date"),
            col("Probability").cast("decimal(5,1)").alias("probability"),
            col("OwnerId").alias("owner_id"),
            col("Owner_Name").alias("deal_lead"),
            col("Type").alias("deal_type"),
            col("LeadSource").alias("lead_source"),
            col("ForecastCategoryName").alias("forecast_category"),
            col("Fund__c").alias("fund_name"),
            col("Sector__c").alias("sector"),
            col("Entry_EV__c").cast("decimal(18,2)").alias("entry_ev"),
            col("Entry_EBITDA_Multiple__c").cast("decimal(6,2)").alias("entry_ebitda_multiple"),
            col("Equity_Check__c").cast("decimal(18,2)").alias("equity_check"),
            col("Investment_Thesis__c").alias("investment_thesis"),
            col("IC_Approval_Date__c").alias("ic_approval_date"),
            col("Deal_Source__c").alias("deal_source"),
            col("CreatedDate").alias("created_date"),
            col("LastModifiedDate").alias("last_modified_date"),
            "deal_lifecycle_stage", "has_pii", "_ingested_at",
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Portfolio KPIs (Extracted, Validated, Confidence-Scored, Risk-Flagged)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.silver.portfolio_kpis",
    comment="Validated extracted financial KPIs — confidence scored, risk flagged",
    cluster_by=["quarter", "company_id"],
)
@dp.expect("valid_company", "company_id IS NOT NULL")
@dp.expect("valid_quarter", "quarter IS NOT NULL")
@dp.expect("positive_revenue", "revenue_ltm > 0")
@dp.expect_or_drop("acceptable_confidence", "extraction_confidence >= 0.70")
@dp.expect("high_confidence", "extraction_confidence >= 0.85")
def silver_portfolio_kpis():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.extracted_financials")
        .dropDuplicates(["company_id", "quarter"])
        .withColumn(
            "confidence_tier",
            when(col("extraction_confidence") >= 0.95, "High")
            .when(col("extraction_confidence") >= 0.85, "Medium")
            .otherwise("Low — Human Review Required"),
        )
        .withColumn(
            "human_review_required",
            col("extraction_confidence") < 0.85,
        )
        # Risk flags derived from extracted data
        .withColumn("high_leverage_flag", col("total_debt_ebitda") > 4.5)
        .withColumn("low_coverage_flag", col("interest_coverage") < 2.5)
        .withColumn("low_dscr_flag", col("dscr") < 1.25)
        .withColumn("concentration_risk_flag", col("top_customer_concentration_pct") > 0.30)
        .withColumn("margin_decline_flag", col("ebitda_margin_change_qoq_bps") < -200)
        .select(
            "company_id", "company_name", "quarter", "quarter_end_date",
            "revenue_ltm", "revenue_qtr", "revenue_growth_yoy", "revenue_growth_qoq",
            "ebitda_ltm", "ebitda_qtr", "ebitda_margin", "ebitda_margin_change_qoq_bps",
            "net_debt", "total_debt", "cash", "revolver_drawn", "revolver_capacity",
            "total_debt_ebitda", "net_debt_ebitda", "interest_expense_ltm",
            "interest_coverage", "total_debt_service", "operating_cash_flow",
            "dscr", "free_cash_flow", "capex", "capex_as_pct_revenue",
            "headcount", "top_customer_concentration_pct",
            "top_3_customer_concentration_pct", "ebitda_vs_underwriting_pct",
            "status", "extraction_source", "extraction_confidence",
            "confidence_tier", "human_review_required",
            "high_leverage_flag", "low_coverage_flag", "low_dscr_flag",
            "concentration_risk_flag", "margin_decline_flag",
            "source_document", "source_page", "extracted_at", "_ingested_at",
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Covenant Definitions (Structured from Credit Agreements)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.silver.covenant_definitions",
    comment="Validated covenant test results — structured from compliance certificates",
    cluster_by=["quarter", "company_id"],
)
@dp.expect("valid_company", "company_id IS NOT NULL")
@dp.expect("valid_covenant", "covenant_name IS NOT NULL")
@dp.expect("valid_threshold", "threshold IS NOT NULL")
@dp.expect_or_drop("acceptable_confidence", "extraction_confidence >= 0.70")
def silver_covenant_definitions():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.extracted_covenants")
        .dropDuplicates(["company_id", "quarter", "covenant_name"])
        .withColumn(
            "severity",
            when((col("compliance_status") == "Breach") & (col("cure_right_available") == False), "CRITICAL")
            .when((col("compliance_status") == "Breach") & (col("cure_right_available") == True), "WARNING")
            .when(col("headroom_pct") < 0.10, "WATCH")
            .otherwise("OK"),
        )
        .withColumn(
            "headroom_category",
            when(col("headroom_pct") < 0, "Breach")
            .when(col("headroom_pct") < 0.10, "Tight")
            .when(col("headroom_pct") < 0.25, "Adequate")
            .otherwise("Comfortable"),
        )
        .select(
            "company_id", "company_name", "quarter", "quarter_end_date",
            "covenant_name", "covenant_type", "covenant_direction",
            "threshold", "tested_value", "headroom", "headroom_pct",
            "compliance_status", "severity", "headroom_category",
            "step_down_schedule", "source_document", "source_page",
            "extraction_confidence", "cure_right_available",
            "cure_right_reference", "notes", "extracted_at", "_ingested_at",
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SILVER: Management Commentary (NLP Themes Extracted and Scored)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.table(
    name=f"{CATALOG}.silver.mgmt_commentary",
    comment="Validated management commentary themes — sentiment scored, categorized",
    cluster_by=["quarter", "company_id"],
)
@dp.expect("valid_company", "company_id IS NOT NULL")
@dp.expect("valid_theme", "theme IS NOT NULL")
@dp.expect("valid_sentiment", "sentiment IN ('Positive', 'Neutral', 'Negative', 'Concerning')")
def silver_mgmt_commentary():
    return (
        spark.readStream.table(f"{CATALOG}.bronze.extracted_commentary")
        .dropDuplicates(["company_id", "quarter", "theme"])
        .withColumn(
            "sentiment_score",
            when(col("sentiment") == "Positive", 1.0)
            .when(col("sentiment") == "Neutral", 0.5)
            .when(col("sentiment") == "Negative", -0.5)
            .when(col("sentiment") == "Concerning", -1.0)
            .otherwise(0.0),
        )
        .withColumn(
            "theme_category",
            when(col("theme").contains("revenue") | col("theme").contains("growth"), "Revenue & Growth")
            .when(col("theme").contains("margin") | col("theme").contains("cost"), "Margins & Costs")
            .when(col("theme").contains("debt") | col("theme").contains("leverage") | col("theme").contains("covenant"), "Capital Structure")
            .when(col("theme").contains("customer") | col("theme").contains("contract"), "Commercial")
            .when(col("theme").contains("capex") | col("theme").contains("investment"), "Capital Deployment")
            .otherwise("Operations"),
        )
        .select(
            "company_id", "company_name", "quarter", "quarter_end_date",
            "theme", "sentiment", "confidence_score", "sentiment_score",
            "theme_category", "source_text_excerpt", "source_document",
            "source_page", "extracted_at", "_ingested_at",
        )
    )


# COMMAND ----------
# MAGIC %md
# MAGIC ## Gold Layer — Consumption-Ready Tables (Powers the Portfolio Monitor Hub)
# MAGIC
# MAGIC Every gold table enriches with Salesforce deal metadata (sector, fund_name, deal_team_lead)
# MAGIC so the app never needs to do joins at query time.

# COMMAND ----------

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Helper: Salesforce deal reference (used by all gold tables)
# Closed deals = portfolio companies — provides sector, fund_name, deal_team_lead
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _deal_ref():
    """Deduplicated closed-deal reference for gold-layer enrichment."""
    return (
        spark.read.table(f"{CATALOG}.silver.deals")
        .filter("stage = 'Signed/Closed'")
        .dropDuplicates(["account_name"])
        .select(
            col("account_name").alias("_ref_company_name"),
            "sector", "fund_name", "deal_lead",
            "entry_ev", "equity_check", "investment_thesis",
            "close_date", "deal_source",
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Portfolio KPIs Quarterly
# All companies x all KPIs enriched with deal metadata + risk flags
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.portfolio_kpis_quarterly",
    comment="All portfolio companies x all KPIs per quarter — enriched with deal metadata and risk flags",
    cluster_by=["quarter", "company_id"],
)
def gold_portfolio_kpis_quarterly():
    kpis = spark.read.table(f"{CATALOG}.silver.portfolio_kpis")
    deals = _deal_ref()

    return (
        kpis.join(deals, kpis["company_name"] == deals["_ref_company_name"], "left")
        .select(
            kpis["company_id"], kpis["company_name"], kpis["quarter"],
            kpis["quarter_end_date"],
            deals["sector"], deals["fund_name"],
            deals["deal_lead"].alias("deal_team_lead"),
            kpis["revenue_ltm"], kpis["revenue_qtr"],
            kpis["revenue_growth_yoy"], kpis["revenue_growth_qoq"],
            kpis["ebitda_ltm"], kpis["ebitda_qtr"],
            kpis["ebitda_margin"], kpis["ebitda_margin_change_qoq_bps"],
            kpis["net_debt"], kpis["total_debt"], kpis["cash"],
            kpis["revolver_drawn"], kpis["revolver_capacity"],
            kpis["total_debt_ebitda"].alias("leverage"),
            kpis["net_debt_ebitda"].alias("net_leverage"),
            kpis["interest_expense_ltm"],
            kpis["interest_coverage"], kpis["total_debt_service"],
            kpis["operating_cash_flow"], kpis["dscr"],
            kpis["free_cash_flow"], kpis["capex"], kpis["capex_as_pct_revenue"],
            kpis["headcount"],
            kpis["top_customer_concentration_pct"],
            kpis["top_3_customer_concentration_pct"],
            kpis["ebitda_vs_underwriting_pct"],
            kpis["status"], kpis["extraction_source"],
            kpis["extraction_confidence"], kpis["confidence_tier"],
            kpis["source_document"],
            # Risk flags from silver
            kpis["high_leverage_flag"], kpis["low_coverage_flag"],
            kpis["low_dscr_flag"], kpis["concentration_risk_flag"],
            kpis["margin_decline_flag"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Covenant Compliance
# Covenant name, threshold, tested value, headroom, status — enriched with deal metadata
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.covenant_compliance",
    comment="Covenant test results with headroom, cure rights, extraction confidence — enriched with deal metadata",
    cluster_by=["quarter", "company_id"],
)
def gold_covenant_compliance():
    covs = spark.read.table(f"{CATALOG}.silver.covenant_definitions")
    deals = _deal_ref()

    return (
        covs.join(deals, covs["company_name"] == deals["_ref_company_name"], "left")
        .select(
            covs["company_id"], covs["company_name"],
            deals["sector"], deals["fund_name"],
            covs["quarter"], covs["quarter_end_date"],
            covs["covenant_name"], covs["covenant_type"], covs["covenant_direction"],
            covs["threshold"], covs["tested_value"],
            covs["headroom"], covs["headroom_pct"],
            covs["compliance_status"], covs["severity"], covs["headroom_category"],
            covs["cure_right_available"], covs["cure_right_reference"],
            covs["source_document"], covs["extraction_confidence"], covs["notes"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Portfolio Health Scorecard
# Aggregated health status per company — joins KPIs + covenants + commentary + positions + deals
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.portfolio_health_scorecard",
    comment="Portfolio health scorecard — composite risk score, covenant status, sentiment per company per quarter",
    cluster_by=["quarter", "company_id"],
)
def gold_portfolio_health_scorecard():
    kpis = spark.read.table(f"{CATALOG}.silver.portfolio_kpis")
    covenants = spark.read.table(f"{CATALOG}.silver.covenant_definitions")
    commentary = spark.read.table(f"{CATALOG}.silver.mgmt_commentary")
    deals = _deal_ref()

    # Previous quarter leverage for QoQ change
    w_prev = Window.partitionBy("company_id").orderBy("quarter")
    kpis_with_prev = (
        kpis
        .withColumn("prev_leverage", F.lag("total_debt_ebitda", 1).over(w_prev))
        .withColumn("leverage_change_qoq",
                     (col("total_debt_ebitda") - col("prev_leverage")).cast("decimal(8,2)"))
    )

    # Aggregate covenant status per company/quarter
    cov_agg = (
        covenants
        .groupBy("company_id", "quarter")
        .agg(
            F.count("*").alias("covenants_tested"),
            F.sum(when(col("compliance_status") == "Pass", 1).otherwise(0)).alias("covenants_passed"),
            F.sum(when(col("compliance_status") == "Breach", 1).otherwise(0)).alias("breach_count"),
            F.sum(when(col("compliance_status") == "Waiver", 1).otherwise(0)).alias("waiver_count"),
            F.min("headroom").alias("min_covenant_headroom"),
        )
        .withColumn(
            "covenant_status",
            when(col("breach_count") > 0, "Breach")
            .when(col("waiver_count") > 0, "Waiver")
            .otherwise("Pass"),
        )
    )

    # Aggregate commentary sentiment per company/quarter
    sent_agg = (
        commentary
        .groupBy("company_id", "quarter")
        .agg(
            F.avg("sentiment_score").alias("avg_sentiment_score"),
        )
        .withColumn(
            "mgmt_sentiment",
            when(col("avg_sentiment_score") >= 0.5, "Positive")
            .when(col("avg_sentiment_score") >= -0.25, "Neutral")
            .otherwise("Negative"),
        )
    )

    # Build scorecard by joining KPIs + covenant summary + sentiment + deal metadata
    scorecard = (
        kpis_with_prev
        .join(cov_agg, ["company_id", "quarter"], "left")
        .join(sent_agg, ["company_id", "quarter"], "left")
        .join(deals, kpis_with_prev["company_name"] == deals["_ref_company_name"], "left")
        .withColumn(
            "composite_risk_score",
            (
                # Leverage component (0-25): >4.5x = 25, <3.5x = 0
                when(col("total_debt_ebitda") > 4.5, 25)
                .when(col("total_debt_ebitda") > 3.5, 10)
                .otherwise(0)
                # Coverage component (0-25): <2.5x IC = 25, <3.0x = 10
                + when(col("interest_coverage") < 2.5, 25)
                  .when(col("interest_coverage") < 3.0, 10)
                  .otherwise(0)
                # DSCR component (0-20): <1.25x = 20, <1.5x = 8
                + when(coalesce(col("dscr"), lit(0)) < 1.25, 20)
                  .when(coalesce(col("dscr"), lit(0)) < 1.5, 8)
                  .otherwise(0)
                # Covenant status (0-20): breach = 20
                + when(coalesce(col("covenant_status"), lit("Pass")) == "Breach", 20)
                  .otherwise(0)
                # Sentiment (0-10): negative = 10
                + when(coalesce(col("mgmt_sentiment"), lit("Neutral")) == "Negative", 10)
                  .otherwise(0)
            ).cast("int"),
        )
        .select(
            "company_id", kpis_with_prev["company_name"],
            kpis_with_prev["quarter"],
            coalesce(deals["sector"], lit("Unclassified")).alias("sector"),
            coalesce(deals["fund_name"], lit("Unassigned")).alias("fund_name"),
            kpis_with_prev["status"],
            "composite_risk_score",
            coalesce(col("covenant_status"), lit("N/A")).alias("covenant_status"),
            coalesce(col("covenants_tested"), lit(0)).alias("covenants_tested"),
            coalesce(col("covenants_passed"), lit(0)).alias("covenants_passed"),
            kpis_with_prev["revenue_ltm"],
            kpis_with_prev["revenue_growth_yoy"],
            kpis_with_prev["ebitda_ltm"], kpis_with_prev["ebitda_margin"],
            kpis_with_prev["ebitda_margin_change_qoq_bps"],
            kpis_with_prev["total_debt_ebitda"],
            coalesce(col("leverage_change_qoq"), lit(0)).alias("leverage_change_qoq"),
            kpis_with_prev["interest_coverage"], kpis_with_prev["dscr"],
            kpis_with_prev["free_cash_flow"],
            kpis_with_prev["top_customer_concentration_pct"],
            kpis_with_prev["ebitda_vs_underwriting_pct"],
            coalesce(col("min_covenant_headroom"), lit(0)).alias("min_covenant_headroom"),
            coalesce(col("mgmt_sentiment"), lit("N/A")).alias("mgmt_sentiment"),
            kpis_with_prev["extraction_confidence"].alias("extraction_confidence_avg"),
            deals["deal_lead"].alias("deal_team_lead"),
            deals["entry_ev"], deals["equity_check"].alias("equity_invested"),
            deals["investment_thesis"].alias("description"),
            kpis_with_prev["confidence_tier"],
        )
    )

    return scorecard


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Fund Performance
# NAV, MOIC, PE/public split — real calculations from SEI fund accounting
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.fund_performance",
    comment="Fund performance — NAV, PE/public split, real MOIC from SEI fund accounting",
    cluster_by=["AS_OF_DATE"],
)
def gold_fund_performance():
    sei = spark.read.table(f"{CATALOG}.silver.fund_accounting")

    # Fund-level NAV
    fund_nav = (
        sei
        .groupBy("ACCOUNT_ID", "ACCOUNT_NAME", "AS_OF_DATE")
        .agg(
            F.max("TOTAL_NAV").alias("total_nav"),
            F.max("NAV_PER_SHARE").alias("nav_per_share"),
            F.max("SHARES_OUTSTANDING").alias("shares_outstanding"),
            F.count("*").alias("num_positions"),
            F.sum("MARKET_VALUE_LOCAL").alias("total_market_value"),
            F.sum("COST_BASIS").alias("total_cost_basis"),
            F.sum("UNREALIZED_GL").alias("total_unrealized_gl"),
        )
    )

    # PE holdings specifically (Alternative asset class)
    pe = (
        sei.filter("ASSET_CLASS = 'Alternative'")
        .groupBy("ACCOUNT_ID")
        .agg(
            F.count("*").alias("num_pe_holdings"),
            F.sum("MARKET_VALUE_LOCAL").alias("pe_market_value"),
            F.sum("COST_BASIS").alias("pe_cost_basis"),
            F.sum("UNREALIZED_GL").alias("pe_unrealized_gl"),
        )
    )

    # Public market positions
    pub = (
        sei.filter("ASSET_CLASS != 'Alternative'")
        .groupBy("ACCOUNT_ID")
        .agg(
            F.count("*").alias("num_public_holdings"),
            F.sum("MARKET_VALUE_LOCAL").alias("public_market_value"),
            F.sum(when(col("ASSET_CLASS") == "Equity", col("MARKET_VALUE_LOCAL")).otherwise(0)).alias("equity_value"),
            F.sum(when(col("ASSET_CLASS") == "Fixed Income", col("MARKET_VALUE_LOCAL")).otherwise(0)).alias("fixed_income_value"),
        )
    )

    return (
        fund_nav
        .join(pe, "ACCOUNT_ID", "left")
        .join(pub, "ACCOUNT_ID", "left")
        .select(
            "ACCOUNT_ID",
            col("ACCOUNT_NAME").alias("fund_name"),
            "AS_OF_DATE",
            "total_nav", "nav_per_share", "shares_outstanding",
            "num_positions", "total_market_value",
            "total_cost_basis", "total_unrealized_gl",
            # PE allocation
            "num_pe_holdings", "pe_market_value", "pe_cost_basis", "pe_unrealized_gl",
            (col("pe_market_value") / col("total_nav")).cast("decimal(6,4)").alias("pe_allocation_pct"),
            # Public allocation
            "num_public_holdings", "public_market_value", "equity_value", "fixed_income_value",
            (col("public_market_value") / col("total_nav")).cast("decimal(6,4)").alias("public_allocation_pct"),
            # MOIC from PE holdings (market value / cost basis)
            (col("pe_market_value") / col("pe_cost_basis")).cast("decimal(6,2)").alias("pe_moic"),
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Position Intelligence — Cross-Source Data Quality & Reconciliation
# Joins Charles River positions + Bloomberg pricing + GoldenSource master
# + compliance checks + Addepar portfolios into a single governed view.
# KEY DEMO TABLE: proves Bloomberg, CR, GoldenSource, Addepar integration.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.position_intelligence",
    comment="Cross-source position intelligence — CR positions + Bloomberg pricing + GoldenSource master + compliance + Addepar",
    cluster_by=["POSITION_DATE", "ACCOUNT_CODE"],
)
def gold_position_intelligence():
    pos = spark.read.table(f"{CATALOG}.silver.positions")
    chk = spark.read.table(f"{CATALOG}.silver.compliance_checks")
    adp = spark.read.table(f"{CATALOG}.silver.portfolios")
    pq = spark.read.table(f"{CATALOG}.silver.reference_pricing")

    # Compliance summary per security
    comp_agg = (
        chk.groupBy("SECURITY_ID")
        .agg(
            F.count("*").alias("compliance_total_checks"),
            F.sum(when(col("RESULT") == "Pass", 1).otherwise(0)).alias("compliance_passed"),
            F.sum(when(col("RESULT") == "Fail", 1).otherwise(0)).alias("compliance_failed"),
            F.sum(when(col("RESULT") == "Warning", 1).otherwise(0)).alias("compliance_warnings"),
            F.sum(when(col("RESULT") == "Override", 1).otherwise(0)).alias("compliance_overrides"),
            F.max(when(col("action_required") == "ESCALATE", 1).otherwise(0)).alias("compliance_has_escalation"),
            F.max("CHECK_TIMESTAMP").alias("latest_check_timestamp"),
        )
    )

    # Addepar latest snapshot per account
    w_adp = Window.partitionBy("entity_id").orderBy(col("as_of_date").desc())
    adp_latest = (
        adp.withColumn("_rn", F.row_number().over(w_adp))
        .filter(col("_rn") == 1).drop("_rn")
    )

    # Bloomberg price quality per CUSIP
    pq_dedup = (
        pq.select(
            col("ID_CUSIP").alias("_pq_cusip"),
            col("price_quality_flag"),
            col("RTG_SP").alias("bbg_rating_sp"),
            col("RTG_MOODY").alias("bbg_rating_moody"),
            col("MARKET_SECTOR_DES").alias("bbg_market_sector"),
        )
        .dropDuplicates(["_pq_cusip"])
    )

    enriched = (
        pos
        .join(comp_agg, pos["SECURITY_ID"] == comp_agg["SECURITY_ID"], "left")
        .join(adp_latest, pos["ACCOUNT_CODE"] == adp_latest["entity_id"], "left")
        .join(pq_dedup, pos["CUSIP"] == pq_dedup["_pq_cusip"], "left")
    )

    return (
        enriched.select(
            pos["ACCOUNT_CODE"], pos["ACCOUNT_NAME"],
            pos["SECURITY_ID"], pos["CUSIP"], pos["TICKER"],
            pos["SECURITY_DESC"], pos["ASSET_CLASS"], pos["INSTRUMENT_TYPE"],
            pos["POSITION_DATE"],
            pos["quantity"], pos["market_value"], pos["cost_basis"],
            pos["unrealized_pnl"],
            pos["price"].alias("cr_price"),
            pos["PRICE_SOURCE"].alias("cr_price_source"),
            pos["CURRENCY"], pos["pct_of_nav"],
            pos["SECTOR_CLASSIFICATION"],
            pos["CREDIT_RATING"].alias("cr_credit_rating"),
            # GoldenSource
            pos["GS_SECURITY_ID"], pos["gs_security_name"],
            pos["gs_issuer_name"], pos["gs_industry_sector"],
            pos["gs_credit_rating"], pos["GOLDEN_COPY_FLAG"],
            # Bloomberg
            pos["bb_last_price"], pos["bb_bid"], pos["bb_ask"],
            pos["bb_pricing_date"], pos["price_variance_pct"],
            pq_dedup["price_quality_flag"].alias("bbg_price_quality"),
            pq_dedup["bbg_rating_sp"], pq_dedup["bbg_rating_moody"],
            pq_dedup["bbg_market_sector"],
            # Compliance
            coalesce(comp_agg["compliance_total_checks"], lit(0)).alias("compliance_total_checks"),
            coalesce(comp_agg["compliance_passed"], lit(0)).alias("compliance_passed"),
            coalesce(comp_agg["compliance_failed"], lit(0)).alias("compliance_failed"),
            coalesce(comp_agg["compliance_warnings"], lit(0)).alias("compliance_warnings"),
            coalesce(comp_agg["compliance_overrides"], lit(0)).alias("compliance_overrides"),
            coalesce(comp_agg["compliance_has_escalation"], lit(0)).alias("compliance_has_escalation"),
            comp_agg["latest_check_timestamp"],
            # Addepar
            adp_latest["display_name"].alias("addepar_portfolio_name"),
            adp_latest["strategy"].alias("addepar_strategy"),
            adp_latest["total_value"].alias("addepar_aum"),
            adp_latest["time_weighted_return"].alias("addepar_twr"),
            # Enrichment status
            pos["enrichment_status"],
            # Source coverage
            when(
                pos["GS_SECURITY_ID"].isNotNull() & pos["bb_last_price"].isNotNull() & comp_agg["compliance_total_checks"].isNotNull(),
                "FULL",
            ).when(
                pos["GS_SECURITY_ID"].isNotNull()
                & (pos["bb_last_price"].isNotNull() | comp_agg["compliance_total_checks"].isNotNull()),
                "PARTIAL",
            ).when(
                pos["GS_SECURITY_ID"].isNotNull(), "MASTER_ONLY"
            ).otherwise("CR_ONLY").alias("source_coverage"),
            # Source flags
            when(pos["GS_SECURITY_ID"].isNotNull(), 1).otherwise(0).alias("has_goldensource"),
            when(pos["bb_last_price"].isNotNull(), 1).otherwise(0).alias("has_bloomberg"),
            when(comp_agg["compliance_total_checks"].isNotNull(), 1).otherwise(0).alias("has_compliance"),
            when(adp_latest["entity_id"].isNotNull(), 1).otherwise(0).alias("has_addepar"),
            # Data quality score (0-100)
            (
                when(pos["GS_SECURITY_ID"].isNotNull(), 25).otherwise(0)
                + when(pos["bb_last_price"].isNotNull(), 25).otherwise(0)
                + when(pos["GOLDEN_COPY_FLAG"] == "Y", 15).otherwise(0)
                + when(pq_dedup["price_quality_flag"] == "VALID", 10).otherwise(0)
                + when(
                    comp_agg["compliance_total_checks"].isNotNull() & (comp_agg["compliance_failed"] == 0), 15
                ).when(comp_agg["compliance_total_checks"].isNotNull(), 5).otherwise(0)
                + when(adp_latest["entity_id"].isNotNull(), 10).otherwise(0)
            ).cast("int").alias("data_quality_score"),
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Portfolio Companies (Master Entity)
# Salesforce deal metadata + SCD2 attributes + latest quarter KPIs
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.portfolio_companies",
    comment="Master portfolio company entity — deal metadata + SCD2 attributes + latest extracted KPIs",
    cluster_by=["company_id"],
)
def gold_portfolio_companies():
    deals = _deal_ref()
    scd2 = (
        spark.read.table(f"{CATALOG}.silver.portfolio_companies")
        .filter(col("__END_AT").isNull())
    )
    # Latest quarter KPIs per company
    kpis = spark.read.table(f"{CATALOG}.silver.portfolio_kpis")
    w_latest = Window.partitionBy("company_id").orderBy(col("quarter_end_date").desc())
    latest_kpis = (
        kpis
        .withColumn("_rn", F.row_number().over(w_latest))
        .filter(col("_rn") == 1)
        .drop("_rn")
    )

    return (
        deals
        .join(scd2, deals["_ref_company_name"] == scd2["company_name"], "left")
        .join(latest_kpis, deals["_ref_company_name"] == latest_kpis["company_name"], "left")
        .select(
            scd2["company_id"],
            deals["_ref_company_name"].alias("company_name"),
            deals["sector"], deals["fund_name"],
            deals["deal_lead"].alias("deal_team_lead"),
            deals["entry_ev"],
            deals["equity_check"].alias("equity_invested"),
            deals["entry_ev"].alias("entry_enterprise_value"),
            deals["close_date"].alias("entry_date"),
            deals["deal_source"], deals["investment_thesis"].alias("description"),
            # SCD2 attributes
            scd2["credit_rating"], scd2["sub_sector"], scd2["country"],
            col("__START_AT").alias("scd2_valid_from"),
            # Latest quarter KPIs
            latest_kpis["quarter"].alias("latest_quarter"),
            latest_kpis["revenue_ltm"].alias("latest_revenue_ltm"),
            latest_kpis["ebitda_ltm"].alias("latest_ebitda_ltm"),
            latest_kpis["ebitda_margin"].alias("latest_ebitda_margin"),
            latest_kpis["total_debt_ebitda"].alias("latest_leverage"),
            latest_kpis["interest_coverage"].alias("latest_interest_coverage"),
            latest_kpis["dscr"].alias("latest_dscr"),
            latest_kpis["free_cash_flow"].alias("latest_fcf"),
            latest_kpis["ebitda_vs_underwriting_pct"],
            latest_kpis["status"],
            # Holding period
            (F.datediff(F.current_date(), deals["close_date"]) / 365.25).cast("decimal(4,1)").alias("years_held"),
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Management Commentary Themes — enriched with deal metadata
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.mgmt_commentary_themes",
    comment="Management commentary themes with sentiment — enriched with deal metadata",
    cluster_by=["quarter", "company_id"],
)
def gold_mgmt_commentary_themes():
    comm = spark.read.table(f"{CATALOG}.silver.mgmt_commentary")
    deals = _deal_ref()

    return (
        comm.join(deals, comm["company_name"] == deals["_ref_company_name"], "left")
        .select(
            comm["company_id"], comm["company_name"],
            deals["sector"], deals["fund_name"],
            deals["deal_lead"].alias("deal_team_lead"),
            comm["quarter"], comm["quarter_end_date"],
            comm["theme"], comm["sentiment"], comm["confidence_score"],
            comm["source_text_excerpt"], comm["source_document"], comm["source_page"],
            comm["theme_category"], comm["sentiment_score"],
        )
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOLD: Document Ingestion Log — enriched with deal metadata + processing stage
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.gold.document_ingestion_log",
    comment="Document processing status — enriched with deal metadata, confidence tier, processing stage",
    cluster_by=["quarter", "company_id"],
)
def gold_document_ingestion_log():
    dl = spark.read.table(f"{CATALOG}.bronze.document_ingestion_log")
    deals = _deal_ref()

    return (
        dl.join(deals, dl["company_name"] == deals["_ref_company_name"], "left")
        .select(
            dl["company_id"], dl["company_name"],
            deals["sector"], deals["fund_name"],
            dl["quarter"], dl["doc_type"], dl["file_name"], dl["file_size_bytes"],
            dl["ingestion_timestamp"].cast("timestamp").alias("ingestion_timestamp"),
            dl["classification_result"], dl["extraction_status"],
            dl["extraction_confidence"], dl["kpis_extracted"],
            dl["human_review_required"],
            dl["reviewed_by"],
            dl["review_timestamp"].cast("timestamp").alias("review_timestamp"),
            # Confidence tier
            when(dl["extraction_confidence"] >= 0.95, "High")
            .when(dl["extraction_confidence"] >= 0.85, "Medium")
            .otherwise("Low — Review Required").alias("confidence_tier"),
            # Processing stage tracking
            when(
                (dl["extraction_status"] == "Completed") & (dl["human_review_required"] == False),
                "Auto-Processed",
            ).when(
                (dl["extraction_status"] == "Completed") & dl["reviewed_by"].isNotNull(),
                "Human-Verified",
            ).when(
                dl["extraction_status"] == "Pending Review", "Awaiting Review"
            ).otherwise("In Progress").alias("processing_stage"),
        )
    )


# COMMAND ----------
# MAGIC %md
# MAGIC ## ML Layer — Credit Risk Feature Engineering
# MAGIC
# MAGIC Features derived from gold tables, used by the LightGBM credit risk model.
# MAGIC Registered as a Unity Catalog Feature Table for zero training/serving skew.
# MAGIC
# MAGIC Includes: QoQ deltas, rolling 4Q averages, deviation-from-rolling signals,
# MAGIC consecutive deterioration trends, covenant proximity, FCF delta, and
# MAGIC the labeled target variable `next_quarter_deterioration`.

# COMMAND ----------
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ML: Credit Risk Features (Feature Store)
# Consumes from gold.portfolio_kpis_quarterly + gold.covenant_compliance
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dp.materialized_view(
    name=f"{CATALOG}.ml.credit_risk_features",
    comment="Credit risk features — QoQ deltas, rolling 4Q averages, consecutive trends, covenant proximity, labeled target",
    cluster_by=["quarter", "company_id"],
)
def ml_credit_risk_features():
    kpis = spark.read.table(f"{CATALOG}.gold.portfolio_kpis_quarterly")
    covs = spark.read.table(f"{CATALOG}.gold.covenant_compliance")

    w = Window.partitionBy("company_id").orderBy("quarter")
    w4 = Window.partitionBy("company_id").orderBy("quarter").rowsBetween(-3, 0)

    kpi_features = (
        kpis
        # QoQ deltas
        .withColumn("leverage_delta_qoq", col("leverage") - F.lag("leverage", 1).over(w))
        .withColumn("margin_delta_qoq", col("ebitda_margin") - F.lag("ebitda_margin", 1).over(w))
        .withColumn("interest_coverage_delta_qoq", col("interest_coverage") - F.lag("interest_coverage", 1).over(w))
        .withColumn("dscr_delta_qoq", col("dscr") - F.lag("dscr", 1).over(w))
        .withColumn("fcf_delta_qoq", col("free_cash_flow") - F.lag("free_cash_flow", 1).over(w))
        # Rolling 4Q averages
        .withColumn("margin_rolling_4q_avg", F.avg("ebitda_margin").over(w4))
        .withColumn("leverage_rolling_4q_avg", F.avg("leverage").over(w4))
        .withColumn("interest_coverage_rolling_4q_avg", F.avg("interest_coverage").over(w4))
        .withColumn("dscr_rolling_4q_avg", F.avg("dscr").over(w4))
        # Deviation from rolling average (signal: current vs trend)
        .withColumn("leverage_vs_rolling_avg", col("leverage") - F.avg("leverage").over(w4))
        .withColumn("margin_vs_rolling_avg", col("ebitda_margin") - F.avg("ebitda_margin").over(w4))
        # Consecutive deterioration trends (explicit multi-quarter check)
        .withColumn("_lev_inc", when(col("leverage_delta_qoq") > 0, 1).otherwise(0))
        .withColumn("_lev_inc_prev1", F.lag("_lev_inc", 1).over(w))
        .withColumn("_lev_inc_prev2", F.lag("_lev_inc", 2).over(w))
        .withColumn("_lev_inc_prev3", F.lag("_lev_inc", 3).over(w))
        .withColumn("consecutive_leverage_increases",
                    col("_lev_inc") + coalesce(col("_lev_inc_prev1"), lit(0))
                    + coalesce(col("_lev_inc_prev2"), lit(0))
                    + coalesce(col("_lev_inc_prev3"), lit(0)))
        .withColumn("_mar_dec", when(col("margin_delta_qoq") < 0, 1).otherwise(0))
        .withColumn("_mar_dec_prev1", F.lag("_mar_dec", 1).over(w))
        .withColumn("_mar_dec_prev2", F.lag("_mar_dec", 2).over(w))
        .withColumn("_mar_dec_prev3", F.lag("_mar_dec", 3).over(w))
        .withColumn("consecutive_margin_declines",
                    col("_mar_dec") + coalesce(col("_mar_dec_prev1"), lit(0))
                    + coalesce(col("_mar_dec_prev2"), lit(0))
                    + coalesce(col("_mar_dec_prev3"), lit(0)))
        .withColumn("_dscr_dec", when(col("dscr_delta_qoq") < 0, 1).otherwise(0))
        .withColumn("_dscr_dec_prev1", F.lag("_dscr_dec", 1).over(w))
        .withColumn("_dscr_dec_prev2", F.lag("_dscr_dec", 2).over(w))
        .withColumn("consecutive_dscr_declines",
                    col("_dscr_dec") + coalesce(col("_dscr_dec_prev1"), lit(0))
                    + coalesce(col("_dscr_dec_prev2"), lit(0)))
        # Revenue growth volatility
        .withColumn("revenue_growth_volatility_4q",
                    F.stddev("revenue_growth_qoq").over(w4))
        # Quarter sequence
        .withColumn("quarter_seq", F.row_number().over(w))
        # Label: next-quarter deterioration
        .withColumn("next_quarter_status", F.lead("status", 1).over(w))
        .withColumn("next_quarter_deterioration",
                    when(col("next_quarter_status").isNull(), lit(None).cast("int"))
                    .when((col("status") == "On Track") & col("next_quarter_status").isin("Watch", "Action Required"), 1)
                    .when((col("status") == "Watch") & (col("next_quarter_status") == "Action Required"), 1)
                    .otherwise(0))
    )

    # Covenant proximity features
    cov_features = (
        covs
        .groupBy("company_id", "quarter")
        .agg(
            F.min("headroom").alias("min_covenant_headroom"),
            F.min("headroom_pct").alias("min_covenant_headroom_pct"),
            F.sum(when(col("headroom_pct") < 0.15, 1).otherwise(0)).alias("covenants_near_breach"),
            F.sum(when(col("compliance_status") == "Breach", 1).otherwise(0)).alias("covenant_breach_count"),
            F.max(when(col("cure_right_available") == True, 1).otherwise(0)).alias("has_cure_right"),
        )
    )

    return (
        kpi_features
        .join(cov_features, ["company_id", "quarter"], "left")
        .select(
            # Keys
            "company_id", "quarter", kpi_features["quarter_end_date"],
            # Context
            kpi_features["company_name"], kpi_features["sector"], kpi_features["fund_name"],
            # Raw KPIs
            "revenue_ltm", "revenue_growth_yoy", "revenue_growth_qoq",
            "ebitda_ltm", "ebitda_margin", "leverage", "net_leverage",
            "interest_coverage", "dscr", "free_cash_flow",
            "capex_as_pct_revenue",
            "top_customer_concentration_pct", "top_3_customer_concentration_pct",
            "ebitda_vs_underwriting_pct",
            # QoQ deltas
            "leverage_delta_qoq", "margin_delta_qoq",
            "interest_coverage_delta_qoq", "dscr_delta_qoq", "fcf_delta_qoq",
            # Rolling averages
            "margin_rolling_4q_avg", "leverage_rolling_4q_avg",
            "interest_coverage_rolling_4q_avg", "dscr_rolling_4q_avg",
            # Deviation from rolling average
            "leverage_vs_rolling_avg", "margin_vs_rolling_avg",
            # Trend indicators
            "consecutive_leverage_increases", "consecutive_margin_declines",
            "consecutive_dscr_declines",
            # Revenue volatility
            "revenue_growth_volatility_4q",
            # Covenant proximity
            coalesce(col("min_covenant_headroom"), lit(0)).alias("min_covenant_headroom"),
            coalesce(col("min_covenant_headroom_pct"), lit(0)).alias("min_covenant_headroom_pct"),
            coalesce(col("covenants_near_breach"), lit(0)).alias("covenants_near_breach"),
            coalesce(col("covenant_breach_count"), lit(0)).alias("covenant_breach_count"),
            coalesce(col("has_cure_right"), lit(0)).alias("has_cure_right"),
            # Risk flags from silver
            kpi_features["high_leverage_flag"], kpi_features["low_coverage_flag"],
            kpi_features["low_dscr_flag"], kpi_features["concentration_risk_flag"],
            kpi_features["margin_decline_flag"],
            # Sequence
            "quarter_seq",
            # Current status + label
            kpi_features["status"].alias("current_status"),
            "next_quarter_deterioration",
        )
        .na.fill(0, ["min_covenant_headroom", "min_covenant_headroom_pct",
                      "covenants_near_breach", "covenant_breach_count", "has_cure_right"])
    )
