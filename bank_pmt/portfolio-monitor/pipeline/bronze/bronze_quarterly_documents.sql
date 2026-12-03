-- Bronze: Quarterly document metadata catalog
-- Narrate as: "Every quarterly package that lands in Unity Catalog Volumes is cataloged here"
-- This table tracks the SOURCE documents; document_ingestion_log tracks extraction pipeline status
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.quarterly_documents
COMMENT 'Quarterly document catalog - metadata for PDFs and Excel files received from portfolio companies'
CLUSTER BY (quarter, company_id)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'quarterly_packages' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.quarterly_documents;
