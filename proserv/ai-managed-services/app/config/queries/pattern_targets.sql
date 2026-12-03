-- "Where to apply it" for the benchmark pattern finding (gold_pattern_targets).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT * FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_pattern_targets') ORDER BY rank
