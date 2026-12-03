SELECT advisor_id, month, sort_order, commit, best_case, downside
FROM {{SCHEMA_FQN}}.gold_app_leadership_forecast
WHERE advisor_id = :advisor_id
ORDER BY sort_order
