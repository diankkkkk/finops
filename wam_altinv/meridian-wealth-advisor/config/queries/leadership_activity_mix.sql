SELECT advisor_id, mix_label, mix_pct, sort_order
FROM {{SCHEMA_FQN}}.gold_app_leadership_activity_mix
WHERE advisor_id = :advisor_id
ORDER BY sort_order
