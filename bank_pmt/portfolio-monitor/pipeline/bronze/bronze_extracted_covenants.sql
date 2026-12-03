-- Bronze: Mosaic AI extracted covenant data from compliance certificates
-- Narrate as: "Document Intelligence extracting covenant tests from compliance certs"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.extracted_covenants
COMMENT 'Mosaic AI extracted covenant compliance data from PDF compliance certificates'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'mosaic_ai_extraction' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.extracted_covenants;
