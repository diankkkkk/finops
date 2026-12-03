-- Source documents for an issuer (governance metadata for the info popover).
-- @param ticker STRING
SELECT doc_id, doc_type, filed_date, title, page_count, is_synthetic, file_hash, uc_path, ingest_ts
FROM state_street_demo_catalog.fi_demo.bronze_documents
WHERE ticker = :ticker
ORDER BY filed_date DESC
