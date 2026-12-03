-- Pre-drafted escalation memo for the breach.
SELECT memo_id, subject, recipients, recommended_action, severity, breached_constraint,
       lineage_ref, drafted_ts, body_md
FROM state_street_demo_catalog.fi_demo.escalation_memos
WHERE strategy_id = 'STRAT_ACTDUR'
LIMIT 1
