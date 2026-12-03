-- Fixed-fee engagements leaking margin (effort up, revenue flat), with renewal timing.
-- Feeds the VP Board & QBR narrative's evidence table.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT client_name, practice, effort_growth_pct, revenue_change_pct, annual_leak_usd,
       renewal_in_days, renews_within_horizon, renewal_risk_horizon_days
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_scope_creep_engagements')
WHERE annual_leak_usd > 0
ORDER BY annual_leak_usd DESC
