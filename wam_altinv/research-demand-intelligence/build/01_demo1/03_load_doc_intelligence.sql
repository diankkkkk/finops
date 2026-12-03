-- Load staged document-intelligence findings into gold.doc_intelligence.
INSERT OVERWRITE ${catalog}.${schema}.doc_intelligence
SELECT
  company_id, kpi_name, finding, value, doc_title,
  cast(paragraph_idx AS int) AS paragraph_idx, source_excerpt
FROM read_files(
  '/Volumes/${catalog}/${schema}/filings/_staging/doc_intelligence.json',
  format => 'json', multiLine => false
);
