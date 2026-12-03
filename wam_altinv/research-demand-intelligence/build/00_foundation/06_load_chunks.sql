-- Load staged SEC filing chunks (NDJSON in the volume) into filing_chunks.
INSERT OVERWRITE ${catalog}.${schema}.filing_chunks
SELECT
  chunk_id,
  ticker,
  company_name,
  doc_type,
  doc_title,
  cast(paragraph_idx AS int) AS paragraph_idx,
  content,
  source_url
FROM read_files(
  '/Volumes/${catalog}/${schema}/filings/_staging/filing_chunks.json',
  format => 'json',
  multiLine => false
);
