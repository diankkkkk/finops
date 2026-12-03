-- Credits exposed by client (scorecard window, trailing 30 days to the scan clock), highest first.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  client_name,
  tier,
  ROUND(credits_exposed_usd, 0) AS credits_exposed_usd,
  ROUND(handoffs_per_incident, 2) AS handoffs_per_incident,
  ROUND(fcr_pct, 1) AS fcr_pct,
  breach_window_days
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_client_scorecard')
ORDER BY credits_exposed_usd DESC
