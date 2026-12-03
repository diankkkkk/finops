-- Root-cause list per Delivery-Manager finding (cause / ruled_out / benchmark),
-- one row per explanation that passed its rule. Feeds the finding drawer.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT finding_id, kind, cause_key, rank, statement, metric_value, metric_label
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_finding_root_causes')
ORDER BY finding_id, rank
