SELECT advisor_id, metric, value, delta, vs_target, period
FROM {{SCHEMA_FQN}}.gold_app_leadership_kpis
WHERE advisor_id = :advisor_id
