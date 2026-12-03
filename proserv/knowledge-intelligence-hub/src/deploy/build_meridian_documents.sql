-- Meridian document corpus for Genie.
--
-- Turns the 255 synthetic Meridian PDFs in the `meridian` volume (100 raw intake
-- docs under inbox/ + 155 published KB docs) into a Genie-queryable table: one
-- row per document with the manifest metadata, the FULL parsed body text, and a
-- short AI summary. kb_chunks (Vector Search source) only carries ~page 1 of each
-- doc, so Genie reads this table instead.
--
-- Run on a SQL warehouse (statement by statement). Re-run after the volume
-- changes; step 1 is the expensive one (ai_parse_document) and can be skipped if
-- only the manifest changed.
--   catalog/schema: proserv.knowledge_intelligence_hub
--   volume:         /Volumes/proserv/knowledge_intelligence_hub/meridian

-- 1. Parse every PDF once (raw variant output kept so step 2 can be re-run cheaply).
CREATE OR REPLACE TABLE proserv.knowledge_intelligence_hub.meridian_documents_parsed AS
SELECT
  regexp_extract(path, '/meridian/(.*)$', 1) AS file_path,
  ai_parse_document(content) AS parsed
FROM read_files(
  '/Volumes/proserv/knowledge_intelligence_hub/meridian/',
  format => 'binaryFile',
  pathGlobFilter => '*.pdf',
  recursiveFileLookup => true
);

-- 2. Join parsed text to the manifest, type the columns, add a summary.
CREATE OR REPLACE TABLE proserv.knowledge_intelligence_hub.meridian_documents
COMMENT 'Meridian Partners document corpus: one row per PDF in the meridian volume (inbox = raw intake awaiting sanitization, knowledge_base = published firm knowledge). Includes manifest metadata, full extracted body text and an AI summary.'
AS
WITH manifest AS (
  SELECT * FROM read_files(
    '/Volumes/proserv/knowledge_intelligence_hub/meridian/_manifest/manifest.csv',
    format => 'csv', header => true
  )
),
txt AS (
  SELECT
    file_path,
    trim(regexp_replace(regexp_replace(
      concat_ws('\n\n', transform(cast(parsed:document:elements AS ARRAY<VARIANT>), e -> cast(e:content AS STRING))),
      '<[^>]+>', ' '), '[ \t]+', ' ')) AS body_text
  FROM proserv.knowledge_intelligence_hub.meridian_documents_parsed
)
SELECT
  m.doc_id,
  m.title,
  CASE WHEN m.file_path LIKE 'inbox/%' THEN 'inbox' ELSE 'knowledge_base' END AS collection,
  m.content_type,
  m.format,
  m.practice,
  m.industry,
  m.region,
  m.sensitivity_tier,
  m.status,
  m.source_system,
  NULLIF(m.client_name, '') AS client_name,
  m.engagement_code,
  m.framework,
  m.topic,
  m.owner,
  m.sme,
  try_cast(m.date_created AS DATE) AS date_created,
  try_cast(m.last_updated AS DATE) AS last_updated,
  try_cast(m.revenue_impact_usd AS BIGINT) AS revenue_impact_usd,
  try_cast(m.reuse_count AS INT) AS reuse_count,
  NULLIF(m.is_duplicate_of, '') AS is_duplicate_of,
  try_cast(m.has_client_name AS BOOLEAN) AS has_client_name,
  try_cast(m.has_financials AS BOOLEAN) AS has_financials,
  try_cast(m.has_pii AS BOOLEAN) AS has_pii,
  try_cast(m.has_phi AS BOOLEAN) AS has_phi,
  m.file_path,
  concat('/Volumes/proserv/knowledge_intelligence_hub/meridian/', m.file_path) AS volume_path,
  ai_summarize(t.body_text, 60) AS summary,
  t.body_text
FROM manifest m
LEFT JOIN txt t ON t.file_path = m.file_path;

-- 3. Let the app service principal (Genie calls run as it) read the table.
GRANT SELECT ON TABLE proserv.knowledge_intelligence_hub.meridian_documents
  TO `9bb78f61-b6ca-450c-98d2-c63f2e68a780`;
