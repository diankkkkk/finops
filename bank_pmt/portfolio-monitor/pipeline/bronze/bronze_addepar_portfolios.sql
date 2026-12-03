-- Bronze: Addepar REST API portfolio aggregation data
-- Narrate as: "REST API pull from Addepar"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.addepar_portfolios
COMMENT 'Addepar portfolio aggregation data via REST API'
CLUSTER BY (as_of_date, strategy)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'addepar_api' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.addepar_portfolios;
