-- Bronze: Bloomberg Data License reference and pricing feed
-- Narrate as: "Auto Loader ingesting Bloomberg DL+ feed"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.bloomberg_reference
COMMENT 'Bloomberg DL+ reference data and pricing feed'
CLUSTER BY (PRICING_DATE, INDUSTRY_SECTOR)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'bloomberg_dl_plus' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.bloomberg_reference;
