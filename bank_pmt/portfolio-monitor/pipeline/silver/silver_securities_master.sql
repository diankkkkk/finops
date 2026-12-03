-- Silver: GoldenSource securities master - SCD Type 2 via AUTO CDC
-- KEY demo proof point: showing SCD Type 2 MERGE in the pipeline

-- Step 1: Create the target streaming table for SCD Type 2
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.securities_master
COMMENT 'GoldenSource securities master - SCD Type 2 history tracking. The canonical security reference used to join positions, pricing, orders, and compliance across all source systems.'
CLUSTER BY (ASSET_CLASS, INDUSTRY_SECTOR);

-- Step 2: Create the AUTO CDC flow for SCD Type 2
CREATE FLOW securities_scd2_flow AS
AUTO CDC INTO ironshore_capital_catalog.silver.securities_master
FROM STREAM ironshore_capital_catalog.bronze_pipeline.goldensource_securities
KEYS (GS_SECURITY_ID)
SEQUENCE BY LAST_UPDATED_DATE
COLUMNS * EXCEPT (_ingested_at, _source_system)
STORED AS SCD TYPE 2;
