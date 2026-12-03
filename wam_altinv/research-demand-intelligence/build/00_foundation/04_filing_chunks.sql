-- ACME AI Demo Suite — Phase 0: chunk table for Vector Search (delta-sync)
-- Requires PK + Change Data Feed for a Databricks Vector Search delta-sync index.

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.filing_chunks (
  chunk_id      STRING NOT NULL COMMENT 'Stable chunk id (PK)',
  ticker        STRING COMMENT 'HON | EMR | PH',
  company_name  STRING COMMENT 'Company name',
  doc_type      STRING COMMENT '10-K | 10-Q | transcript | credit_agreement',
  doc_title     STRING COMMENT 'Source document title (citation)',
  paragraph_idx INT    COMMENT 'Chunk ordinal within the document (citation)',
  content       STRING COMMENT 'Chunk text (embedding source)',
  source_url    STRING COMMENT 'SEC EDGAR source URL',
  CONSTRAINT filing_chunks_pk PRIMARY KEY (chunk_id)
) USING DELTA
TBLPROPERTIES (delta.enableChangeDataFeed = true)
COMMENT 'Chunked filing/transcript text for the document-intelligence Vector Search index.';
