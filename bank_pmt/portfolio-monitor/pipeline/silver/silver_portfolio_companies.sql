-- Silver: Portfolio Companies - SCD Type 2 via AUTO CDC
-- KEY demo proof point: showing SCD Type 2 MERGE on portfolio company master data
-- Source: Salesforce deals (closed deals = portfolio companies)
-- Narrate as: "Every time a portfolio company's status, sector, or deal team changes,
--              we preserve the full history with SCD Type 2 -- no data is ever lost"

-- Step 1: Create the target streaming table for SCD Type 2
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.portfolio_companies
COMMENT 'Portfolio company master - SCD Type 2 history from Salesforce closed deals. Tracks changes to status, sector, deal team, and investment thesis over time.'
CLUSTER BY (Sector__c, Fund__c);

-- Step 2: Create the AUTO CDC flow for SCD Type 2
CREATE FLOW portfolio_companies_scd2_flow AS
AUTO CDC INTO ironshore_capital_catalog.silver.portfolio_companies
FROM STREAM ironshore_capital_catalog.bronze_pipeline.salesforce_deals
KEYS (Id)
SEQUENCE BY LastModifiedDate
COLUMNS * EXCEPT (_ingested_at, _source_system)
STORED AS SCD TYPE 2;
