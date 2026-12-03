-- Playbook coverage per root cause: covered / blocked / no_play, with the
-- reason a cause has no recommended action. Feeds the Remediation tab gaps list.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT finding_id, cause_key, statement, evidence_pct, status, gap_reason
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_playbook_coverage')
ORDER BY finding_id, rank
