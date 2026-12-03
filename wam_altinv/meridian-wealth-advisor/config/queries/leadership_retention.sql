-- leadership_retention (added 2026-07-21; comment busts appkit md5 result cache)
SELECT advisor_id, month, retention_rate, sort_order
FROM {{SCHEMA_FQN}}.gold_app_leadership_retention
WHERE advisor_id = :advisor_id
ORDER BY sort_order
