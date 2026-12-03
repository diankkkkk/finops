SELECT household_id, name, status, scope, last_run, output_type
FROM {{SCHEMA_FQN}}.gold_app_proactive_agents
WHERE household_id = :household_id
