-- Detection-rules registry. Source of truth: config/detection_rules.csv
-- (published to the volume by data_generation/publish_rules.py; documented in
-- specifications/09-detection-rules.md). No threshold is written inline in
-- any other pipeline file — every test reads gold_detection_rules.

-- Long form: one documented row per rule (what Genie / the app show).
CREATE OR REFRESH MATERIALIZED VIEW silver_detection_rules
(
  CONSTRAINT rule_has_value EXPECT (value IS NOT NULL) ON VIOLATION FAIL UPDATE
)
AS
SELECT rule_id, category, kind, CAST(value AS DOUBLE) AS value, unit, description, used_by
FROM read_files(
  '${raw_root}/config/detection_rules',
  format => 'csv', header => true, multiLine => true);

-- Wide form: one row, one column per rule, for CROSS JOIN in signal SQL.
-- Adding a rule = add a CSV row + one line here.
CREATE OR REFRESH MATERIALIZED VIEW gold_detection_rules AS
SELECT
  MAX(CASE WHEN rule_id = 'affected_min_payments_incidents'        THEN value END) AS affected_min_payments_incidents,
  MAX(CASE WHEN rule_id = 'handoff_divergence_threshold'           THEN value END) AS handoff_divergence_threshold,
  MAX(CASE WHEN rule_id = 'handoff_divergence_high'                THEN value END) AS handoff_divergence_high,
  MAX(CASE WHEN rule_id = 'mistriage_min_handoffs'                 THEN value END) AS mistriage_min_handoffs,
  MAX(CASE WHEN rule_id = 'benchmark_hpi_ratio'                    THEN value END) AS benchmark_hpi_ratio,
  MAX(CASE WHEN rule_id = 'over_utilization_pct'                   THEN value END) AS over_utilization_pct,
  CAST(MAX(CASE WHEN rule_id = 'over_utilized_analysts_min'        THEN value END) AS INT) AS over_utilized_analysts_min,
  MAX(CASE WHEN rule_id = 'csat_drift_threshold'                   THEN value END) AS csat_drift_threshold,
  MAX(CASE WHEN rule_id = 'watch_fcr_gap_pts'                      THEN value END) AS watch_fcr_gap_pts,
  MAX(CASE WHEN rule_id = 'breach_window_max_days'                 THEN value END) AS breach_window_max_days,
  MAX(CASE WHEN rule_id = 'renewal_risk_horizon_days'              THEN value END) AS renewal_risk_horizon_days,
  MAX(CASE WHEN rule_id = 'scope_creep_min_effort_growth_pct'      THEN value END) AS scope_creep_min_effort_growth_pct,
  MAX(CASE WHEN rule_id = 'scope_creep_max_revenue_change_pct'     THEN value END) AS scope_creep_max_revenue_change_pct,
  MAX(CASE WHEN rule_id = 'practice_stable_bps'                    THEN value END) AS practice_stable_bps,
  MAX(CASE WHEN rule_id = 'repricing_overdue_scope_creep_pct'      THEN value END) AS repricing_overdue_scope_creep_pct,
  MAX(CASE WHEN rule_id = 'top_heavy_senior_share_pct'             THEN value END) AS top_heavy_senior_share_pct,
  MAX(CASE WHEN rule_id = 'concentrated_decline_max_practice_share' THEN value END) AS concentrated_decline_max_practice_share,
  MAX(CASE WHEN rule_id = 'incidents_per_specialist_shift'         THEN value END) AS incidents_per_specialist_shift,
  MAX(CASE WHEN rule_id = 'donor_max_utilization_pct'              THEN value END) AS donor_max_utilization_pct,
  MAX(CASE WHEN rule_id = 'reprice_recovery_low'                   THEN value END) AS reprice_recovery_low,
  MAX(CASE WHEN rule_id = 'reprice_recovery_high'                  THEN value END) AS reprice_recovery_high,
  MAX(CASE WHEN rule_id = 'pyramid_addressable_cost_share'         THEN value END) AS pyramid_addressable_cost_share,
  CAST(MAX(CASE WHEN rule_id = 'standardization_timeline_months_low'  THEN value END) AS INT) AS standardization_timeline_months_low,
  CAST(MAX(CASE WHEN rule_id = 'standardization_timeline_months_high' THEN value END) AS INT) AS standardization_timeline_months_high,
  CAST(MAX(CASE WHEN rule_id = 'briefing_trend_weeks'              THEN value END) AS INT) AS briefing_trend_weeks,
  CAST(MAX(CASE WHEN rule_id = 'volume_flat_max_change_pct' THEN value END) AS DOUBLE) AS volume_flat_max_change_pct,
  CAST(MAX(CASE WHEN rule_id = 'breach_escalate_now_days' THEN value END) AS INT) AS breach_escalate_now_days,
  MAX(CASE WHEN rule_id = 'root_cause_min_share_pct'               THEN value END) AS root_cause_min_share_pct,
  MAX(CASE WHEN rule_id = 'coverage_gap_min_breach_share_pct'      THEN value END) AS coverage_gap_min_breach_share_pct,
  MAX(CASE WHEN rule_id = 'coverage_gap_max_specialist_share_pct'  THEN value END) AS coverage_gap_max_specialist_share_pct,
  MAX(CASE WHEN rule_id = 'rebalance_headroom_max_util_pct'        THEN value END) AS rebalance_headroom_max_util_pct,
  CAST(MAX(CASE WHEN rule_id = 'single_cover_max_seniors'          THEN value END) AS INT) AS single_cover_max_seniors,
  CAST(MAX(CASE WHEN rule_id = 'key_person_top_accounts'           THEN value END) AS INT) AS key_person_top_accounts,
  MAX(CASE WHEN rule_id = 'key_person_min_share_pct'                THEN value END) AS key_person_min_share_pct,
  CAST(MAX(CASE WHEN rule_id = 'trend_window_weeks' THEN value END) AS INT) AS trend_window_weeks,
  MAX(CASE WHEN rule_id = 'trend_flat_rel_change_pct' THEN value END) AS trend_flat_rel_change_pct,
  CAST(MAX(CASE WHEN rule_id = 'trend_deteriorating_min_metrics' THEN value END) AS INT) AS trend_deteriorating_min_metrics,
  CAST(MAX(CASE WHEN rule_id = 'signal_window_days'      THEN value END) AS INT) AS signal_window_days,
  CAST(MAX(CASE WHEN rule_id = 'health_window_days'      THEN value END) AS INT) AS health_window_days,
  CAST(MAX(CASE WHEN rule_id = 'breach_trend_lag_days'   THEN value END) AS INT) AS breach_trend_lag_days,
  CAST(MAX(CASE WHEN rule_id = 'csat_recent_days'        THEN value END) AS INT) AS csat_recent_days,
  CAST(MAX(CASE WHEN rule_id = 'csat_lookback_days'      THEN value END) AS INT) AS csat_lookback_days,
  MAX(CASE WHEN rule_id = 'benchmark_inline_band_pct'     THEN value END) AS benchmark_inline_band_pct,
  MAX(CASE WHEN rule_id = 'handoff_effort_hours'          THEN value END) AS handoff_effort_hours,
  CAST(MAX(CASE WHEN rule_id = 'sla_tracked_priority' THEN value END) AS INT) AS sla_tracked_priority
FROM silver_detection_rules;

-- Focus segment (config/focus_segment.csv → publish_segment.py). One row: the
-- segment label used in all finding text, its incident categories, the analyst
-- skills that count as its specialists, and the generalist intake queue.
CREATE OR REFRESH MATERIALIZED VIEW silver_focus_segment
(
  CONSTRAINT one_segment EXPECT (segment_key IS NOT NULL) ON VIOLATION FAIL UPDATE
)
AS
SELECT segment_key, label,
  SPLIT(categories, ';') AS categories,
  SPLIT(specialist_skills, ';') AS specialist_skills,
  intake_queue, description
FROM read_files(
  '${raw_root}/config/focus_segment',
  format => 'csv', header => true, multiLine => true);
