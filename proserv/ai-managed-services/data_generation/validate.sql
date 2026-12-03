-- Story + reconciliation checks. Run after every regeneration:
--   every row must have pass = true. Ranges are "story trigger" bands, not
--   exact story values: they confirm each alert/identification rule fires.
-- The demo qualifier below runs as-is in the SQL editor; for any other
-- catalog.schema run:  python data_generation/run_validate.py --warehouse-id <id>
--   --catalog <c> --schema <s>   (it substitutes the qualifier).
WITH
s AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_client_scorecard),
f AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_findings_facts),
v AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_kpis),
vf AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_findings_facts),
rc AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_signal_root_cause),
p AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_remediation_paths),
pr AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_practice_rollup),
i AS (SELECT * FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_incidents),
ao AS (SELECT as_of_ts FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_scan_metadata),
mv AS (
  SELECT MEASURE(fcr_rate) AS fcr, MEASURE(handoffs_per_incident) AS hpi, MEASURE(credits_usd) AS credits
  FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.mv_service
),
checks AS (
  -- ── Story triggers (Delivery Manager)
  SELECT 'affected_clients' AS check_name, CAST(COUNT(*) AS DOUBLE) AS value, 2.0 AS lo, 4.0 AS hi FROM s WHERE is_affected
  UNION ALL SELECT 'fnd01_severity_high', CAST((SELECT severity='HIGH' FROM f WHERE finding_id='FND-01') AS INT), 1, 1
  UNION ALL SELECT 'fnd01_hpi_gap', (SELECT handoffs_per_incident - cohort_norm FROM f WHERE finding_id='FND-01'), 1.0, 2.5
  UNION ALL SELECT 'fnd01_fcr_delta', (SELECT fcr_delta FROM f WHERE finding_id='FND-01'), -15, -4
  UNION ALL SELECT 'fnd01_breach_window_days', (SELECT breach_window_days FROM f WHERE finding_id='FND-01'), 5, 21
  UNION ALL SELECT 'fnd01_escalating_weeks', (SELECT escalating_weeks FROM f WHERE finding_id='FND-01'), 3, 6
  UNION ALL SELECT 'fnd01_credits_usd', (SELECT credits_exposed_usd FROM f WHERE finding_id='FND-01'), 400000, 900000
  UNION ALL SELECT 'payments_volume_change_pct', (SELECT volume_change_pct FROM rc), -15, 15
  UNION ALL SELECT 'mistriage_share_of_growth_pct', (SELECT handoff_growth_from_mistriage_pct FROM rc), 55, 90
  UNION ALL SELECT 'coverage_gap_found', CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_signal_coverage_gap WHERE is_coverage_gap) AS DOUBLE), 1, 1
  UNION ALL SELECT 'fnd01_causes', CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_finding_root_causes WHERE finding_id='FND-01' AND kind='cause') AS DOUBLE), 2, 3
  UNION ALL SELECT 'fnd01_demand_ruled_out', CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_finding_root_causes WHERE finding_id='FND-01' AND cause_key='demand' AND kind='ruled_out') AS DOUBLE), 1, 1
  UNION ALL SELECT 'every_finding_has_a_cause', CAST((SELECT COUNT(DISTINCT finding_id) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_finding_root_causes WHERE kind='cause') AS DOUBLE), 3, 3
  UNION ALL SELECT 'fnd02_present', CAST((SELECT COUNT(*) FROM f WHERE finding_id='FND-02') AS DOUBLE), 1, 1
  UNION ALL SELECT 'fnd02_csat_delta', (SELECT csat_delta FROM f WHERE finding_id='FND-02'), -1.2, -0.3
  UNION ALL SELECT 'fnd03_benchmark_present', CAST((SELECT COUNT(*) FROM f WHERE finding_id='FND-03') AS DOUBLE), 1, 1
  UNION ALL SELECT 'fnd01_paths', CAST((SELECT COUNT(*) FROM p WHERE finding_id='FND-01') AS DOUBLE), 3, 3
  UNION ALL SELECT 'fnd01_top_path_is_triage',
    CAST((SELECT MAX_BY(play_id, evidence_pct) = 'PLAY-TRIAGE' FROM p WHERE finding_id='FND-01') AS INT), 1, 1
  UNION ALL SELECT 'fnd02_paths', CAST((SELECT COUNT(*) FROM p WHERE finding_id='FND-02') AS DOUBLE), 1, 3
  UNION ALL SELECT 'paths_unfilled_placeholders',
    CAST((SELECT COUNT(*) FROM p WHERE CONCAT_WS('|', title, expected_impact, addresses_root_cause, evidence_label) RLIKE '\\{[a-z_]+\\}') AS DOUBLE), 0, 0
  UNION ALL SELECT 'paths_unique_ids', CAST((SELECT COUNT(*) - COUNT(DISTINCT path_id) FROM p) AS DOUBLE), 0, 0
  UNION ALL SELECT 'paths_have_evidence', CAST((SELECT COUNT(*) FROM p WHERE evidence_pct IS NULL) AS DOUBLE), 0, 0
  UNION ALL SELECT 'paths_have_contract_text', CAST((SELECT COUNT(*) FROM p WHERE msa_constraint IS NULL OR impact_method IS NULL) AS DOUBLE), 0, 0
  -- ── Playbook coverage: every cause is either covered by a path or reported as a gap
  UNION ALL SELECT 'coverage_rows_match_causes',
    CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_playbook_coverage) - (SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_finding_root_causes WHERE kind IN ('cause','benchmark')) AS DOUBLE), 0, 0
  UNION ALL SELECT 'coverage_applied_match_paths',
    CAST((SELECT SUM(plays_applied) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_playbook_coverage)
       - (SELECT COUNT(*) FROM p) AS DOUBLE), 0, 0
  UNION ALL SELECT 'every_finding_has_action_or_gap',
    CAST((SELECT COUNT(DISTINCT finding_id) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_finding_root_causes WHERE kind='cause')
       - (SELECT COUNT(DISTINCT finding_id) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_playbook_coverage WHERE plays_applied > 0 OR status <> 'covered') AS DOUBLE), 0, 0
  -- ── Story triggers (VP)
  UNION ALL SELECT 'vp_margin_delta_bps', CAST((SELECT margin_delta_bps_vs_q1 FROM v) AS DOUBLE), -300, -100
  UNION ALL SELECT 'vp_arr_at_renewal_risk_musd', (SELECT arr_at_renewal_risk_usd/1e6 FROM v), 10, 20
  UNION ALL SELECT 'vp_accounts_at_renewal_risk', CAST((SELECT accounts_at_renewal_risk FROM v) AS DOUBLE), 4, 7
  UNION ALL SELECT 'vp_arr_at_risk_change_musd', (SELECT arr_at_risk_change_usd/1e6 FROM v), 0.5, 8
  UNION ALL SELECT 'vp_nrr_delta_pts', (SELECT nrr_delta_pts FROM v), -8, -1
  UNION ALL SELECT 'vp_senior_util_pct', (SELECT senior_utilization_pct FROM v), 88, 97
  UNION ALL SELECT 'vp_senior_share_top3_pct', (SELECT senior_share_on_top3_accounts_pct FROM v), 33, 45
  UNION ALL SELECT 'vp_scope_creep_leak_musd', (SELECT metric_usd/1e6 FROM vf WHERE finding_id='VPF-01'), 1, 4
  UNION ALL SELECT 'vp_practices_declining',
    CAST((SELECT COUNT(*) FROM pr WHERE margin_delta_bps_vs_q1 < 0) AS DOUBLE), 1, 3
  -- ── Insight flags (story conclusions must be TRUE in the data)
  UNION ALL SELECT 'flag_decline_is_concentrated', CAST((SELECT CAST(decline_is_concentrated AS INT) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_portfolio_insight_flags) AS DOUBLE), 1, 1
  UNION ALL SELECT 'flag_has_reference_practice', CAST((SELECT CAST(has_reference_practice AS INT) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_portfolio_insight_flags) AS DOUBLE), 1, 1
  UNION ALL SELECT 'flag_standardization_largest_lever', CAST((SELECT CAST(standardization_is_largest_lever AS INT) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_portfolio_insight_flags) AS DOUBLE), 1, 1
  UNION ALL SELECT 'flag_top_heavy_practices', CAST((SELECT COUNT_IF(is_top_heavy) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_practice_insight_flags) AS DOUBLE), 1, 3
  UNION ALL SELECT 'flag_repricing_overdue_practices', CAST((SELECT COUNT_IF(is_repricing_overdue) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_practice_insight_flags) AS DOUBLE), 1, 2
  UNION ALL SELECT 'flag_quarters_from_clock', CAST((SELECT CAST(current_quarter = (SELECT current_quarter FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_scan_metadata) AS INT) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_kpis) AS DOUBLE), 1, 1
  -- ── Generated page copy (gold_insights): every surface present, guard holds
  UNION ALL SELECT 'insights_rows', CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_insights) AS DOUBLE),
    CAST((SELECT 2 + COUNT(*) + 3 FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_practice_insight_flags) AS DOUBLE),
    CAST((SELECT 2 + COUNT(*) + 3 FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_practice_insight_flags) AS DOUBLE)
  UNION ALL SELECT 'insights_full_fallback', CAST((SELECT COUNT_IF(text_source = 'fallback') FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_insights) AS DOUBLE), 0, 2
  UNION ALL SELECT 'insights_missing_copy', CAST((SELECT COUNT_IF(COALESCE(headline, body) IS NULL) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_insights) AS DOUBLE), 0, 0
  UNION ALL SELECT 'insights_judgment_present', CAST((SELECT COUNT_IF(ai_judgment IS NOT NULL) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_insights WHERE surface = 'practices') AS DOUBLE), 1, 1
  -- ── Rules registry loaded (config/detection_rules.csv)
  UNION ALL SELECT 'rules_loaded',
    CAST((SELECT COUNT(value) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_detection_rules) AS DOUBLE), 24, 200
  -- ── Reconciliation (must be exact / structural)
  UNION ALL SELECT 'recon_fcr_only_resolved',
    CAST((SELECT COUNT(*) FROM i WHERE fcr_flag AND status <> 'resolved') AS DOUBLE), 0, 0
  UNION ALL SELECT 'recon_no_future_incidents',
    CAST((SELECT COUNT(*) FROM i, ao WHERE i.created_ts > ao.as_of_ts) AS DOUBLE), 0, 0
  UNION ALL SELECT 'recon_mv_vs_silver_fcr',
    ABS((SELECT fcr FROM mv) - (SELECT 100.0*SUM(CAST(fcr_flag AS INT))/SUM(CASE WHEN status='resolved' THEN 1 END) FROM i)), 0, 0.01
  UNION ALL SELECT 'recon_mv_vs_silver_credits',
    ABS((SELECT credits FROM mv) - (SELECT SUM(service_credit_usd) FROM i)), 0, 1
  UNION ALL SELECT 'recon_scorecard_clients',
    CAST((SELECT COUNT(*) FROM s) - (SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_client) AS DOUBLE), 0, 0
  UNION ALL SELECT 'recon_affected_flag_consistent',
    CAST((SELECT COUNT(*) FROM s JOIN solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_client_signal g USING (client_id)
          WHERE s.is_affected <> g.is_affected) AS DOUBLE), 0, 0
  UNION ALL SELECT 'recon_at_risk_includes_affected',
    CAST((SELECT COUNT(*) FROM s WHERE is_affected AND health_status <> 'at_risk') AS DOUBLE), 0, 0
  -- ── VP findings: evidence is a real 0–100 share, label present, no fixed confidence
  UNION ALL SELECT 'vp_evidence_in_range',
    CAST((SELECT COUNT_IF(evidence_pct IS NULL OR evidence_pct < 0 OR evidence_pct > 100 OR evidence_label IS NULL)
          FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_findings_facts) AS DOUBLE), 0, 0
  UNION ALL SELECT 'vp_confidence_equals_evidence',
    CAST((SELECT COUNT_IF(ABS(confidence - evidence_pct / 100.0) > 0.006)
          FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_findings_facts) AS DOUBLE), 0, 0
  UNION ALL SELECT 'health_status_in_contract',
    CAST((SELECT COUNT_IF(health_status IS NULL OR health_status NOT IN ('healthy','watch','at_risk','benchmark')) FROM s) AS DOUBLE), 0, 0
  -- ── Focus segment config: exactly one row, no literal segment text left in finding copy
  UNION ALL SELECT 'focus_segment_one_row',
    CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.silver_focus_segment) AS DOUBLE), 1, 1
  UNION ALL SELECT 'vp_key_person_top_n_from_rules',
    CAST((SELECT COUNT_IF(k.key_person_top_accounts <> r.key_person_top_accounts)
          FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_vp_kpis k
          CROSS JOIN solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_detection_rules r) AS DOUBLE), 0, 0
  -- ── Pattern finding: where to apply it (comparable clients exist, ranked, non-negative)
  UNION ALL SELECT 'pattern_targets_present',
    CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_pattern_targets) AS DOUBLE), 1, 50
  UNION ALL SELECT 'pattern_targets_match_comparable',
    CAST((SELECT COUNT(*) FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_pattern_targets)
       - (SELECT comparable_clients FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_signal_benchmark WHERE is_benchmark) AS DOUBLE), 0, 0
  UNION ALL SELECT 'sla_priority_from_rules',
    CAST((SELECT COUNT_IF(w.sla_priority <> CONCAT('P', CAST(r.sla_tracked_priority AS STRING)))
          FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_sla_breach_window w
          CROSS JOIN solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_detection_rules r) AS DOUBLE), 0, 0
)
SELECT check_name, ROUND(value, 2) AS value, lo, hi,
       COALESCE(value BETWEEN lo AND hi, FALSE) AS pass
FROM checks;
