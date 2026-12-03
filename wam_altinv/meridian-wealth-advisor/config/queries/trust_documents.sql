-- trust documents (all 17 families, full aligned doc sets + file_path 2026-07-23r5; comment busts appkit md5 result cache)
SELECT document_id, household_id, trust_id, doc_name, doc_type, status, uploaded_at, page_count, file_path
FROM {{SCHEMA_FQN}}.gold_app_trust_documents
WHERE household_id = :household_id
ORDER BY uploaded_at DESC
