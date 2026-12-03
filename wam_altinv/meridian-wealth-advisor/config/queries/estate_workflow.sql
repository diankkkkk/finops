-- estate workflow (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, milestone, status, due_date, sort_order
FROM {{SCHEMA_FQN}}.gold_app_estate_workflow
WHERE household_id = :household_id
ORDER BY sort_order
