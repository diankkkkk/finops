-- ============================================================================
-- D4 · bronze_documents — unified document registry powering the citation
-- viewer + Knowledge Assistant. Rows = real EDGAR filings (edgar_meta.csv) +
-- synthetic forward BA docs (synth_meta.csv) + FOMC minutes (bronze_fomc).
-- Each row: resolvable uc_path, sha256 hash, filed_date, page_count, ingest ts.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.bronze_documents
COMMENT 'Document registry: EDGAR filings (real), synthetic forward BA docs, and FOMC minutes. uc_path resolves to a file in the fi_demo.filings volume; file_hash = sha256; page_count for citation anchoring.'
AS
WITH edgar AS (
  SELECT ticker, doc_type, CAST(filed_date AS DATE) filed_date, title, uc_path, source_url,
         CAST(char_count AS INT) char_count, CAST(page_count AS INT) page_count,
         sha256 AS file_hash, CAST(is_synthetic AS BOOLEAN) is_synthetic
  FROM read_files('{{vol}}/staging/edgar_meta.csv', format=>'csv', header=>'true')
),
synth AS (
  SELECT ticker, doc_type, CAST(filed_date AS DATE) filed_date, title, uc_path, source_url,
         CAST(char_count AS INT) char_count, CAST(page_count AS INT) page_count,
         sha256 AS file_hash, CAST(is_synthetic AS BOOLEAN) is_synthetic
  FROM read_files('{{vol}}/staging/synth_meta.csv', format=>'csv', header=>'true')
),
fomc AS (
  SELECT 'FOMC' AS ticker, 'FOMC_MINUTES' AS doc_type, meeting_date AS filed_date,
         title, uc_path, source_url, char_count,
         CAST(char_count/3500 AS INT) + 1 AS page_count,
         sha2(minutes_text, 256) AS file_hash, is_synthetic
  FROM {{ns}}.bronze_fomc
),
u AS (SELECT * FROM edgar UNION ALL SELECT * FROM synth UNION ALL SELECT * FROM fomc)
SELECT
  md5(uc_path)              AS doc_id,
  ticker, doc_type, filed_date, title, uc_path, source_url,
  char_count, page_count, file_hash, is_synthetic,
  current_timestamp()       AS ingest_ts
FROM u;

ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN doc_id COMMENT 'Document id = md5(uc_path). PK.';
ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN ticker COMMENT 'Issuer ticker (or FOMC). FK to dim_issuer for non-FOMC rows.';
ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN uc_path COMMENT 'Path to the document text in the fi_demo.filings volume (resolvable).';
ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN file_hash COMMENT 'SHA-256 of the document text.';
ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN page_count COMMENT 'Approx page count for citation anchoring ([PAGE n] in synthetic docs).';
ALTER TABLE {{ns}}.bronze_documents ALTER COLUMN is_synthetic COMMENT 'TRUE for synthetic forward docs / placeholders.';
