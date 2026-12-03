-- cache-bust: 2026-07-22 r3 agent5 Completed
SELECT cascade_id, step_order, agent_name, summary, detail, status, evidence_ref
FROM {{SCHEMA_FQN}}.gold_app_cascade_steps
WHERE cascade_id = :cascade_id
ORDER BY step_order
