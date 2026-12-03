-- Weekly handoffs per incident — affected clients vs cohort.
-- The hero divergence: cohort flat ~1.6, affected climb to 3.1 and peak ~3 weeks ago.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  date_format(week, 'yyyy-MM-dd') AS week,
  CASE WHEN is_affected THEN 'Affected' ELSE 'Cohort' END AS cohort_label,
  ROUND(AVG(handoffs_per_incident), 2) AS handoffs_per_incident
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_handoff_weekly')
GROUP BY 1, 2
ORDER BY 1, 2
