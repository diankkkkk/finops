SELECT cascade_id, household_id, trigger_text, triggered_at, output_type
FROM {{SCHEMA_FQN}}.gold_app_agent_cascades
WHERE household_id = :household_id
