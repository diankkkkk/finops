-- Per-client operating profile (queues, KB / auto-resolve rates, top multi-hop payments path).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT o.*, s.health_status, s.dwell_hours, s.sla_attainment_pct, s.incidents_30d
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_client_ops_profile') o
LEFT JOIN IDENTIFIER(:catalog || '.' || :schema || '.gold_client_scorecard') s ON s.client_id = o.client_id
ORDER BY o.practice, o.client_name
