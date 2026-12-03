-- beneficiaries (first-class entities: person_key/parent_key + metadata 2026-07-21d; busts appkit md5 cache)
SELECT household_id, person_key, person, role, parent_id, parent_key, relationship_type,
       relationship, date_of_birth, age, status, entitlement, entitlement_pct,
       linked_trust_id, source_document_id, source_article, notes
FROM {{SCHEMA_FQN}}.gold_app_beneficiaries
WHERE household_id = :household_id
