-- linked insights (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, insight, source, updated, has_evidence, sort_order
FROM {{SCHEMA_FQN}}.gold_app_linked_insights
WHERE household_id = :household_id
ORDER BY sort_order
