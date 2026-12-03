-- extracted clauses (seeded clauses for all 6 households 2026-07-21b; comment busts appkit md5 result cache)
SELECT clause_id, document_id, article, clause_type, clause_text, plain_english, page, lines, risk_level
FROM {{SCHEMA_FQN}}.gold_app_extracted_clauses
WHERE document_id = :document_id
ORDER BY page
