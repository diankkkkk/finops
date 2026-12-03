-- VP portfolio findings (scope creep, senior concentration, pyramid portability).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT * FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_vp_findings_facts') ORDER BY finding_id
