-- recommendations (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
SELECT rec_id, household_id, title, body, rec_type, impact
FROM {{SCHEMA_FQN}}.gold_app_recommendations
WHERE household_id = :household_id
