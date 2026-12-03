-- Bronze: SEI Wealth Platform fund accounting positions
-- Narrate as: "Auto Loader detecting new SEI files in ADLS landing zone"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.sei_fund_accounting
COMMENT 'SEI Wealth Platform fund accounting positions - ingested via Auto Loader'
CLUSTER BY (AS_OF_DATE, ACCOUNT_ID)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'sei_wealth_platform' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.sei_fund_accounting;
