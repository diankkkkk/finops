SELECT household_id, title, body, priority, agent_generated
FROM {{SCHEMA_FQN}}.gold_app_next_best_actions
WHERE household_id = :household_id
