-- Citation snippets for an issuer (page-level, link back to the source doc).
-- @param ticker STRING
SELECT citation_id, doc_id, doc_type, filed_date, page_no, page_count, uc_path, snippet
FROM state_street_demo_catalog.fi_demo.alert_citations
WHERE ticker = :ticker
ORDER BY filed_date DESC, page_no
