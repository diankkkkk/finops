-- Bronze: Document processing status and ingestion tracking
-- Narrate as: "Tracking every quarterly document through the extraction pipeline"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.document_ingestion_log
COMMENT 'Document ingestion tracking - processing status per quarterly package'
CLUSTER BY (quarter, company_id)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'document_pipeline' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.document_ingestion_log;
