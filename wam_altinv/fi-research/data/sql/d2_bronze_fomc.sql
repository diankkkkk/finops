-- ============================================================================
-- D2 · bronze_fomc — FOMC minutes (REAL, federalreserve.gov) for each flagged
-- meeting date. Text files in fi_demo.filings volume; this table holds metadata
-- + the full cleaned text (for Knowledge Assistant ingestion / tone signals).
-- Metadata staged by data/fetch_fomc.py. Idempotent CTAS.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.bronze_fomc
COMMENT 'FOMC meeting minutes (public, federalreserve.gov). One row per FOMC meeting in 2023-01..2026-06. Full cleaned text + UC volume path; powers macro/rates tone signals and the document corpus.'
AS
WITH meta AS (
  SELECT
    CAST(meeting_date AS DATE) AS meeting_date,
    uc_path,
    source_url,
    CAST(char_count AS INT)    AS char_count,
    CAST(is_synthetic AS BOOLEAN) AS is_synthetic
  FROM read_files('{{vol}}/staging/fomc_meta.csv',
                  format => 'csv', header => 'true')
),
txt AS (
  SELECT
    CAST(regexp_extract(_metadata.file_path, 'fomc_([0-9-]+)\\.txt', 1) AS DATE) AS meeting_date,
    value AS minutes_text
  FROM read_files('{{vol}}/filings/fomc/',
                  format => 'text', wholeText => 'true')
)
SELECT
  m.meeting_date,
  concat('FOMC Minutes ', CAST(m.meeting_date AS STRING)) AS title,
  'FOMC_MINUTES'             AS doc_type,
  m.uc_path,
  m.source_url,
  m.char_count,
  m.is_synthetic,
  t.minutes_text
FROM meta m
LEFT JOIN txt t ON t.meeting_date = m.meeting_date;

ALTER TABLE {{ns}}.bronze_fomc ALTER COLUMN meeting_date COMMENT 'FOMC meeting end date — matches dim_date.date_key where is_fomc_day=true.';
ALTER TABLE {{ns}}.bronze_fomc ALTER COLUMN uc_path COMMENT 'Path to the cleaned minutes text in the fi_demo.filings UC volume.';
ALTER TABLE {{ns}}.bronze_fomc ALTER COLUMN source_url COMMENT 'Public federalreserve.gov source URL.';
ALTER TABLE {{ns}}.bronze_fomc ALTER COLUMN is_synthetic COMMENT 'TRUE if a synthetic forward placeholder was used (0 in this build — all real).';
ALTER TABLE {{ns}}.bronze_fomc ALTER COLUMN minutes_text COMMENT 'Full cleaned minutes text (HTML stripped).';
