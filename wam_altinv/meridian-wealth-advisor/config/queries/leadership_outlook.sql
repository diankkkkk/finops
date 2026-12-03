SELECT advisor_id, indicator, status, sort_order
FROM {{SCHEMA_FQN}}.gold_app_leadership_outlook
WHERE advisor_id = :advisor_id
ORDER BY sort_order
