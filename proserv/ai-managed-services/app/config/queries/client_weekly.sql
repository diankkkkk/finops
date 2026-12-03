-- Per-client weekly trend — one row per client per full week.
-- Powers the Client Profile page's trend charts (FCR, handoffs/incident,
-- open backlog, credits) so a manager can see how the account is trending
-- against its contract targets. Excludes the current partial week (relative to the scan clock) so the
-- last point isn't a half-week artifact.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  d.client_name,
  date_format(date_trunc('week', d.date), 'yyyy-MM-dd') AS week,
  SUM(d.incident_count)                                            AS incidents,
  ROUND(100.0 * SUM(d.fcr_count) / NULLIF(SUM(d.resolved_count), 0), 1) AS fcr_pct,
  ROUND(SUM(d.handoff_sum) / NULLIF(SUM(d.incident_count), 0), 2)  AS handoffs_per_incident,
  ROUND(SUM(d.resolved_mttr_hours_sum) / NULLIF(SUM(d.resolved_count), 0), 1) AS mttr_hours,
  ROUND(100.0 - 100.0 * SUM(d.breach_count) / NULLIF(SUM(d.incident_count), 0), 1) AS sla_attainment_pct,
  SUM(d.open_backlog)                                             AS open_backlog,
  ROUND(SUM(d.credits_usd), 0)                                    AS credits_usd
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_incident_daily') d
WHERE date_trunc('week', d.date) < (SELECT date_trunc('week', as_of_ts) FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_scan_metadata'))
GROUP BY d.client_name, date_trunc('week', d.date)
ORDER BY d.client_name, week
