-- cache-bust 2026-07-24 demo-polish batch (ALL May pipe bands sum 800M)
SELECT advisor_id, month, sort_order, wallet_share, pipe_highly_probable, pipe_probable, pipe_possible
FROM {{SCHEMA_FQN}}.gold_app_leadership_growth
WHERE advisor_id = :advisor_id
ORDER BY sort_order
