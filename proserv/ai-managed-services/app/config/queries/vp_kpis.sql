-- One-row VP headline KPIs (all computed in gold_vp_kpis).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT * FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_vp_kpis')
