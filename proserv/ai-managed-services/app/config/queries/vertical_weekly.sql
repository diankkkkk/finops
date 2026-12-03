-- Per-vertical (practice) weekly trend — one row per practice per full week.
-- Powers the Delivery-VP Executive briefing trend dashboards: volume, SLA
-- breach rate, FCR, handoffs/incident, MTTR, credits and mis-triage, so the VP
-- can see how each vertical is trending. Excludes the current partial week (relative to the scan clock).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  d.practice,
  date_format(date_trunc('week', d.date), 'yyyy-MM-dd')                    AS week,
  SUM(d.incident_count)                                                    AS incidents,
  ROUND(100.0 * SUM(d.breach_count) / NULLIF(SUM(d.incident_count), 0), 1) AS breach_pct,
  ROUND(100.0 * SUM(d.fcr_count) / NULLIF(SUM(d.resolved_count), 0), 1)   AS fcr_pct,
  ROUND(SUM(d.handoff_sum) / NULLIF(SUM(d.incident_count), 0), 2)          AS handoffs_per_incident,
  ROUND(SUM(d.resolved_mttr_hours_sum) / NULLIF(SUM(d.resolved_count), 0), 1) AS mttr_hours,
  ROUND(100.0 * SUM(d.mistriaged_count) / NULLIF(SUM(d.payments_count), 0), 1) AS mistriage_pct,
  SUM(d.open_backlog)                                                      AS open_backlog,
  ROUND(SUM(d.credits_usd), 0)                                             AS credits_usd
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_incident_daily') d
WHERE date_trunc('week', d.date) < (SELECT date_trunc('week', as_of_ts) FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_scan_metadata'))
  AND d.practice IS NOT NULL
GROUP BY d.practice, date_trunc('week', d.date)
ORDER BY d.practice, week
