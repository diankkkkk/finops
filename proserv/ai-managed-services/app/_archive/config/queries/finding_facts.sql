-- Computed evidence behind each Delivery-Manager finding + the FND-01 root cause.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT f.finding_id, f.aff_fcr_pct, f.cohort_fcr_pct, f.mistriage_pct, f.handoff_growth_from_mistriage_pct,
  f.top_categories, f.benchmark_client, f.benchmark_hpi, f.benchmark_fcr_pct, f.breach_client,
  f.breaches_remaining_before_floor, f.open_breach_count, f.volume_change_pct,
  f.expected_fcr_gain_low, f.expected_fcr_gain_high, f.expected_backlog_change_pct,
  f.over_utilized_analysts, f.analysts, f.avg_util, f.avg_csat, f.csat_delta, f.comparable_clients,
  r.hpi_now, r.hpi_baseline, r.gap_shift_window, r.breaches_in_gap_pct, r.specialists_on_gap_shift, r.specialists_total,
  b.intake_design AS benchmark_intake_design, b.itsm_tool AS benchmark_itsm_tool
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_findings_facts') f
CROSS JOIN IDENTIFIER(:catalog || '.' || :schema || '.gold_signal_root_cause') r
LEFT JOIN IDENTIFIER(:catalog || '.' || :schema || '.gold_signal_benchmark') b ON TRUE
ORDER BY f.finding_id
