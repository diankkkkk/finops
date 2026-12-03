-- Rules registry (config/detection_rules.csv → gold_detection_rules), one wide row.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT * FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_detection_rules')
