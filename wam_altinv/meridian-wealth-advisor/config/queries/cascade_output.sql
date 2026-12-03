-- cache-bust 2026-07-24 demo-polish batch (Whitfield risk_metrics 82/55)
SELECT cascade_id, plain_summary, to_json(talking_points) AS talking_points,
       risk_metrics, trust_officer_note, draft_text
FROM {{SCHEMA_FQN}}.gold_app_cascade_output
WHERE cascade_id = :cascade_id
