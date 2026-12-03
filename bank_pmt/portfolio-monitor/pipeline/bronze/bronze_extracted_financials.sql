-- Bronze: Mosaic AI extracted financials from quarterly PDF packages
-- Narrate as: "Document Intelligence pipeline extracting KPIs from quarterly packages"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.extracted_financials
COMMENT 'Mosaic AI extracted financial KPIs from quarterly PDF packages'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'mosaic_ai_extraction' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.extracted_financials;
