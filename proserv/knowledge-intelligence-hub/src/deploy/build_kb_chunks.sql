-- Source table for the assistant's Vector Search index (kb_index).
--
-- One row per Meridian document from the prepared index file
-- data_generation/meridian/_index/kb_rows.jsonl (uploaded with the rest of the
-- corpus to the `meridian` volume). Change Data Feed is on so the Delta Sync
-- index can sync from it. Idempotent (CREATE OR REPLACE).
--
-- Run on a SQL warehouse after the corpus is uploaded, then create or sync
-- kb_index (see "Deploy from scratch" in README.md).
--   catalog/schema: proserv.knowledge_intelligence_hub

CREATE OR REPLACE TABLE proserv.knowledge_intelligence_hub.kb_chunks
TBLPROPERTIES (delta.enableChangeDataFeed = true) AS
SELECT CAST(id AS STRING) AS id, doc_id, title, content, source_system, practice,
       industry, region, client_name, content_type, file_path
FROM read_files(
  '/Volumes/proserv/knowledge_intelligence_hub/meridian/_index/kb_rows.jsonl',
  format => 'json');
