-- Evidence behind each remediation path: the real metric share the targeted
-- root cause explains, its label, and the playbook timeframe. The Remediation
-- tab ranks paths by evidence_pct (no invented confidence score).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT path_id, finding_id, evidence_pct, evidence_label, timeframe
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_remediation_paths')
ORDER BY finding_id, evidence_pct DESC
