-- scripted beneficiary reconciliation alerts (2026-07-21; busts appkit md5 cache)
SELECT alert_id, household_id, trigger, severity, title, body,
       affected_persons, source_document_id, source_article, proposed_person_json
FROM {{SCHEMA_FQN}}.gold_app_beneficiary_alerts
WHERE household_id = :household_id
