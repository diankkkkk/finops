-- Gold: Document processing status and extraction pipeline monitoring
-- Built FROM bronze.document_ingestion_log + silver.deals for company metadata
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.document_ingestion_log
COMMENT 'Document ingestion monitoring - processing status, confidence, review tracking'
CLUSTER BY (quarter, company_id)
AS
SELECT
  dl.company_id,
  dl.company_name,
  d.sector,
  d.fund_name,
  dl.quarter,
  dl.doc_type,
  dl.file_name,
  dl.file_size_bytes,
  CAST(dl.ingestion_timestamp AS TIMESTAMP) AS ingestion_timestamp,
  dl.classification_result,
  dl.extraction_status,
  dl.extraction_confidence,
  dl.kpis_extracted,
  dl.human_review_required,
  dl.reviewed_by,
  CAST(dl.review_timestamp AS TIMESTAMP) AS review_timestamp,
  -- Confidence classification
  CASE
    WHEN dl.extraction_confidence >= 0.95 THEN 'High'
    WHEN dl.extraction_confidence >= 0.85 THEN 'Medium'
    ELSE 'Low - Review Required'
  END AS confidence_tier,
  -- Processing SLA tracking
  CASE
    WHEN dl.extraction_status = 'Completed' AND dl.human_review_required = FALSE THEN 'Auto-Processed'
    WHEN dl.extraction_status = 'Completed' AND dl.reviewed_by IS NOT NULL THEN 'Human-Verified'
    WHEN dl.extraction_status = 'Pending Review' THEN 'Awaiting Review'
    ELSE 'In Progress'
  END AS processing_stage
FROM ironshore_capital_catalog.bronze_pipeline.document_ingestion_log dl
LEFT JOIN ironshore_capital_catalog.silver.deals d
  ON dl.company_name = d.account_name
  AND d.stage = 'Signed/Closed';
