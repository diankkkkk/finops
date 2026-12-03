-- Payments incidents by queue, split by mis-triage.
-- `Tier 1 - General` towers — the mis-triage path.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  queue,
  CASE WHEN is_mistriaged THEN 'Mis-triaged' ELSE 'Correctly routed' END AS triage,
  COUNT(*) AS incident_count
FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_incidents')
WHERE is_payments
GROUP BY 1, 2
ORDER BY incident_count DESC
