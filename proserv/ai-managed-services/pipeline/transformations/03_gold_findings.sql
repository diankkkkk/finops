-- Findings + remediation paths are DERIVED, not seeded. Each finding is an
-- anomaly surfaced by comparing a client/segment against its cohort and the
-- contract terms. Every number (severity, impact, confidence, windows) is
-- computed here; the only constants are labelled planning assumptions.
-- Windows: current = trailing signal_window_days to the scan clock; baseline =
-- the same-length window ending at the migration go-live date (or, with no
-- migration recorded, the window two periods earlier). See gold_detection_rules.

-- Thresholds: gold_detection_rules (00_rules.sql ← config/detection_rules.csv).

-- ─────────────────────────────────────────────────────────────────────────
-- Candidate signals computed from silver.
-- ─────────────────────────────────────────────────────────────────────────

-- 1) Payments handoff divergence per affected client vs the same-window cohort.
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_handoff_divergence AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
cur AS (
  SELECT i.* FROM silver_incidents i CROSS JOIN ao
  WHERE i.is_payments AND i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))
),
aff AS (
  SELECT client_name, client_id,
    ROUND(SUM(handoff_count)/COUNT(*), 2)                 AS hpi,
    SUM(CASE WHEN is_mistriaged THEN 1 ELSE 0 END)        AS mistriaged,
    COUNT(*)                                              AS payments_incidents,
    SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END)    AS resolved,
    SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END)             AS fcr_count,
    ROUND(100.0*SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END)
          /NULLIF(SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END),0),1) AS fcr_pct,
    SUM(service_credit_usd)                               AS credits
  FROM cur WHERE is_affected
  GROUP BY client_name, client_id
),
cohort AS (
  SELECT ROUND(SUM(handoff_count)/COUNT(*), 2) AS cohort_hpi,
         ROUND(100.0*SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END)
               /NULLIF(SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END),0),1) AS cohort_fcr_pct,
         COUNT(DISTINCT client_id) AS cohort_clients
  FROM cur
  WHERE NOT is_affected
    AND practice IN (SELECT practice FROM silver_client_signal WHERE is_affected)
)
SELECT a.*, c.cohort_hpi, c.cohort_fcr_pct, c.cohort_clients,
  ROUND(a.hpi - c.cohort_hpi, 2) AS hpi_delta
FROM aff a CROSS JOIN cohort c;

-- 2) Escalation: weekly pooled affected vs cohort payments hpi (complete weeks).
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_escalation AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
w AS (
  SELECT i.created_week AS week,
    SUM(CASE WHEN i.is_affected THEN i.handoff_count END) / SUM(CASE WHEN i.is_affected THEN 1 END) AS aff_hpi,
    SUM(CASE WHEN NOT i.is_affected THEN i.handoff_count END) / SUM(CASE WHEN NOT i.is_affected THEN 1 END) AS cohort_hpi
  FROM silver_incidents i CROSS JOIN ao
  WHERE i.is_payments AND i.created_week < DATE_TRUNC('WEEK', ao.as_of_ts)
  GROUP BY i.created_week
)
SELECT w.week, ROUND(w.aff_hpi, 2) AS aff_hpi, ROUND(w.cohort_hpi, 2) AS cohort_hpi,
  ROUND(w.aff_hpi - w.cohort_hpi, 2) AS hpi_delta,
  (w.aff_hpi - w.cohort_hpi >= r.handoff_divergence_threshold) AS is_escalating
FROM w CROSS JOIN gold_detection_rules r;

-- 3a) Shift coverage gap — DISCOVERED, not assumed. For every shift on the
-- analyst roster (windows parsed from silver_analysts.shift_window, e.g.
-- '14:00-22:00'), compare the share of the affected clients' payments SLA
-- breaches that land in it with the share of their payments/settlement
-- specialists who work it. A shift is a gap when both rules hold.
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_coverage_gap AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
r AS (SELECT * FROM gold_detection_rules),
shifts AS (
  SELECT DISTINCT shift_window,
    CAST(SUBSTR(shift_window, 1, 2) AS INT) AS start_h,
    CAST(SUBSTR(shift_window, 7, 2) AS INT) AS end_h
  FROM silver_analysts WHERE shift_window IS NOT NULL
),
cur AS (
  SELECT i.* FROM silver_incidents i CROSS JOIN ao
  WHERE i.is_payments AND i.is_affected AND i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))
),
inc AS (
  SELECT s.shift_window, COUNT(*) AS incidents,
         SUM(CASE WHEN c.sla_breached THEN 1 ELSE 0 END) AS breaches
  FROM cur c JOIN shifts s
    ON CASE WHEN s.start_h < s.end_h THEN c.created_hour >= s.start_h AND c.created_hour < s.end_h
            ELSE c.created_hour >= s.start_h OR c.created_hour < s.end_h END
  GROUP BY s.shift_window
),
spec AS (
  SELECT a.shift_window, COUNT(*) AS specialists
  FROM silver_analysts a
  WHERE array_contains((SELECT specialist_skills FROM silver_focus_segment), a.skill)
    AND a.client_id IN (SELECT client_id FROM silver_client_signal WHERE is_affected)
  GROUP BY a.shift_window
),
x AS (
  SELECT s.shift_window, COALESCE(i.incidents, 0) AS incidents, COALESCE(i.breaches, 0) AS breaches,
    COALESCE(p.specialists, 0) AS specialists,
    SUM(COALESCE(i.breaches, 0)) OVER () AS breaches_total,
    SUM(COALESCE(p.specialists, 0)) OVER () AS specialists_total
  FROM shifts s LEFT JOIN inc i USING (shift_window) LEFT JOIN spec p USING (shift_window)
)
SELECT x.shift_window, x.incidents, ROUND(x.incidents / (SELECT signal_window_days FROM gold_detection_rules), 1) AS incidents_per_day,
  x.breaches, x.breaches_total,
  ROUND(100.0 * x.breaches / NULLIF(x.breaches_total, 0)) AS breach_share_pct,
  x.specialists, x.specialists_total,
  ROUND(100.0 * x.specialists / NULLIF(x.specialists_total, 0)) AS specialist_share_pct,
  (100.0 * x.breaches / NULLIF(x.breaches_total, 0) >= r.coverage_gap_min_breach_share_pct
   AND 100.0 * x.specialists / NULLIF(x.specialists_total, 0) <= r.coverage_gap_max_specialist_share_pct) AS is_coverage_gap,
  ROUND(100.0 * x.breaches / NULLIF(x.breaches_total, 0) - 100.0 * x.specialists / NULLIF(x.specialists_total, 0), 1) AS gap_score
FROM x CROSS JOIN r;

-- 3b) Root cause decomposition for the affected payments segment (one row).
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_root_cause AS
WITH ao AS (SELECT as_of_ts, migration_go_live_date FROM silver_scan_metadata),
seg AS (
  SELECT i.*,
    -- current = trailing signal window; baseline = the same-length window ending at the
    -- migration go-live date when one is recorded, else the window two periods earlier.
    CASE WHEN i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules)) THEN 'current'
         WHEN ao.migration_go_live_date IS NOT NULL
          AND i.created_ts >  CAST(ao.migration_go_live_date AS TIMESTAMP) - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))
          AND i.created_ts <= CAST(ao.migration_go_live_date AS TIMESTAMP) THEN 'baseline'
         WHEN ao.migration_go_live_date IS NULL
          AND i.created_ts >  ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules)) * 3
          AND i.created_ts <= ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules)) * 2 THEN 'baseline' END AS win
  FROM silver_incidents i CROSS JOIN ao
  WHERE i.is_payments AND i.is_affected
),
cur AS (SELECT * FROM seg WHERE win = 'current'),
m AS (
  SELECT
    COUNT(*) AS n,
    SUM(handoff_count) / COUNT(*) AS hpi_now,
    SUM(CASE WHEN NOT is_mistriaged THEN handoff_count END) / SUM(CASE WHEN NOT is_mistriaged THEN 1 END) AS hpi_nonmis,
    AVG(CAST(is_mistriaged AS INT)) AS mistriage_rate,
    100.0 * SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END), 0) AS aff_fcr,
    100.0 * SUM(CASE WHEN fcr_flag AND NOT is_mistriaged THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN status='resolved' AND NOT is_mistriaged THEN 1 ELSE 0 END), 0) AS fcr_nonmis,
    SUM(CASE WHEN sla_breached THEN 1 ELSE 0 END) AS breaches,
    SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open_backlog,
    SUM(CASE WHEN status='open' AND is_mistriaged THEN 1 ELSE 0 END) AS open_mistriaged,
    SUM(CASE WHEN is_open_breach_risk THEN 1 ELSE 0 END) AS open_p2
  FROM cur
),
base AS (SELECT COUNT(*) AS n, SUM(handoff_count) / COUNT(*) AS hpi_base FROM seg WHERE win = 'baseline'),
cats AS (
  SELECT ARRAY_JOIN(SLICE(TRANSFORM(ARRAY_SORT(COLLECT_LIST(STRUCT(-n AS k, category AS c))), x -> x.c), 1, 2), ', ') AS top_categories
  FROM (SELECT category, COUNT(*) AS n FROM cur WHERE is_mistriaged GROUP BY category)
),
gap AS (
  -- worst discovered coverage gap (NULL row values if none passes the rules)
  SELECT MAX_BY(shift_window, gap_score) AS gap_shift_window,
         MAX_BY(breach_share_pct, gap_score) AS breaches_in_gap_pct,
         MAX_BY(incidents_per_day, gap_score) AS gap_incidents_per_day,
         MAX_BY(specialists, gap_score) AS specialists_on_gap_shift,
         MAX(specialists_total) AS specialists_total
  FROM gold_signal_coverage_gap WHERE is_coverage_gap
)
SELECT
  m.n AS payments_incidents,
  ROUND(m.hpi_now, 2) AS hpi_now, ROUND(m.hpi_nonmis, 2) AS hpi_nonmistriaged, ROUND(b.hpi_base, 2) AS hpi_baseline,
  ROUND(100.0 * m.mistriage_rate) AS mistriage_pct,
  ROUND(100.0 * (m.hpi_now - m.hpi_nonmis) / NULLIF(m.hpi_now - b.hpi_base, 0)) AS handoff_growth_from_mistriage_pct,
  c.top_categories,
  ROUND(m.aff_fcr, 1) AS aff_fcr_pct, ROUND(m.fcr_nonmis, 1) AS aff_fcr_nonmistriaged_pct,
  ROUND(100.0 * (m.n - b.n) / b.n, 1) AS volume_change_pct,
  m.breaches,
  g.gap_shift_window, g.breaches_in_gap_pct, g.gap_incidents_per_day,
  (SELECT MAX(specialists_total) FROM gold_signal_coverage_gap) AS specialists_total,
  g.specialists_on_gap_shift,
  m.open_backlog, m.open_mistriaged, m.open_p2 AS open_breach_count,
  ROUND(-100.0 * m.open_mistriaged / NULLIF(m.open_backlog, 0)) AS expected_backlog_change_pct
FROM m CROSS JOIN base b CROSS JOIN cats c CROSS JOIN gap g;

-- 4) Analyst concentration + CSAT drift (resource risk).
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_concentration AS
WITH util AS (
  SELECT a.client_name, a.client_id, c.practice,
    ROUND(AVG(a.utilization_pct),1) AS avg_util,
    SUM(CASE WHEN a.utilization_pct > r.over_utilization_pct THEN 1 ELSE 0 END) AS over_utilized_analysts,
    ROUND(AVG(CASE WHEN a.utilization_pct > r.over_utilization_pct THEN a.utilization_pct END),1) AS over_utilized_avg_util,
    COUNT(*) AS analysts
  FROM silver_analysts a JOIN silver_client c USING (client_id) CROSS JOIN gold_detection_rules r
  GROUP BY a.client_name, a.client_id, c.practice
),
prac AS (SELECT practice, AVG(utilization_pct) AS practice_util FROM silver_analysts JOIN silver_client USING (client_id) GROUP BY practice),
weeks AS (
  -- consecutive recent weeks with ≥2 analysts over the threshold
  SELECT u.client_id, u.week,
    SUM(CASE WHEN u.utilization_pct > r.over_utilization_pct THEN 1 ELSE 0 END) >= r.over_utilized_analysts_min AS hot
  FROM silver_analyst_utilization_weekly u CROSS JOIN gold_detection_rules r
  GROUP BY u.client_id, u.week, r.over_utilized_analysts_min
),
streak AS (
  SELECT client_id,
    COUNT(CASE WHEN week > COALESCE(last_cold, DATE'1900-01-01') THEN 1 END) AS hot_weeks
  FROM (SELECT w.*, MAX(CASE WHEN NOT hot THEN week END) OVER (PARTITION BY client_id) AS last_cold FROM weeks w)
  GROUP BY client_id
),
h AS (SELECT client_id, csat_drift, fcr_pct FROM gold_client_health_snapshot WHERE snapshot = 'current'),
pf AS (SELECT practice, AVG(fcr_pct) AS practice_fcr FROM gold_client_health_snapshot WHERE snapshot='current' GROUP BY practice),
ao AS (SELECT as_of_ts FROM silver_scan_metadata),
csat AS (
  SELECT x.client_id, ROUND(AVG(x.csat_score),2) AS avg_csat
  FROM silver_interactions x CROSS JOIN ao
  WHERE x.interaction_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT csat_recent_days FROM gold_detection_rules)) GROUP BY x.client_id
),
vol AS (
  -- incident volume, last signal window vs the window before (demand check)
  SELECT d.client_name,
    ROUND(100.0 * SUM(CASE WHEN d.date > CAST(ao.as_of_ts AS DATE) - (SELECT signal_window_days FROM gold_detection_rules) THEN d.incident_count END)
        / NULLIF(SUM(CASE WHEN d.date <= CAST(ao.as_of_ts AS DATE) - (SELECT signal_window_days FROM gold_detection_rules) AND d.date > CAST(ao.as_of_ts AS DATE) - 2 * (SELECT signal_window_days FROM gold_detection_rules) THEN d.incident_count END), 0) - 100, 1) AS volume_change_pct
  FROM gold_incident_daily d CROSS JOIN ao
  WHERE d.date <= CAST(ao.as_of_ts AS DATE)
  GROUP BY d.client_name
)
SELECT u.client_name, u.client_id, u.practice, u.avg_util, u.over_utilized_analysts, u.over_utilized_avg_util,
       u.analysts, cs.avg_csat, h.csat_drift AS csat_delta,
       ROUND(u.over_utilized_avg_util - p.practice_util, 1) AS utilization_relief_pts,
       ROUND(h.fcr_pct - pf.practice_fcr, 1) AS fcr_delta_vs_practice,
       s.hot_weeks, v.volume_change_pct
FROM util u
CROSS JOIN gold_detection_rules r
JOIN prac p USING (practice)
LEFT JOIN csat cs USING (client_id)
LEFT JOIN h USING (client_id)
LEFT JOIN pf USING (practice)
LEFT JOIN streak s USING (client_id)
LEFT JOIN vol v ON v.client_name = u.client_name
WHERE u.over_utilized_analysts >= r.over_utilized_analysts_min;

-- 5) Benchmark: the lowest-handoff non-affected client in the affected
-- practice, if it beats the cohort by the benchmark ratio.
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_benchmark AS
WITH p AS (
  SELECT o.*, o.intake_design AS design, o.itsm_tool AS tool
  FROM gold_client_ops_profile o
  WHERE o.practice IN (SELECT practice FROM silver_client_signal WHERE is_affected)
),
cand AS (
  SELECT p.* FROM p JOIN silver_client_signal s USING (client_id)
  WHERE NOT s.is_affected AND p.payments_handoffs_per_incident IS NOT NULL
  ORDER BY p.payments_handoffs_per_incident LIMIT 1
),
coh AS (SELECT MAX(cohort_hpi) AS cohort_hpi, MAX(cohort_fcr_pct) AS cohort_fcr_pct FROM gold_signal_handoff_divergence)
SELECT b.client_name, b.client_id, b.practice, b.intake_design, b.itsm_tool,
  b.payments_handoffs_per_incident AS hpi, b.payments_fcr_pct AS fcr_pct,
  b.queues_used, b.kb_usage_pct, b.auto_resolve_pct, b.top_multi_hop_payments_path,
  coh.cohort_hpi, coh.cohort_fcr_pct,
  -- comparable = same practice + same ITSM tool, different intake design
  (SELECT COUNT(*) FROM p WHERE p.tool = b.itsm_tool AND p.design <> b.intake_design) AS comparable_clients,
  (b.payments_handoffs_per_incident <= r.benchmark_hpi_ratio * coh.cohort_hpi) AS is_benchmark
FROM cand b CROSS JOIN coh CROSS JOIN gold_detection_rules r;

-- 5b) Where to apply the benchmark pattern: comparable clients (same practice +
-- same ITSM tool, different intake design) ranked by the handoffs they would
-- avoid per signal window if they matched the benchmark's handoffs/incident.
-- Pure arithmetic on observed values; no expected-impact claim.
CREATE OR REFRESH MATERIALIZED VIEW gold_pattern_targets AS
SELECT b.client_name AS benchmark_client, b.intake_design AS benchmark_design,
  o.client_name, o.client_id, o.intake_design, o.itsm_tool,
  o.payments_handoffs_per_incident AS hpi, b.hpi AS benchmark_hpi,
  ROUND(o.payments_handoffs_per_incident - b.hpi, 2) AS hpi_gap,
  o.payments_fcr_pct AS fcr_pct, b.fcr_pct AS benchmark_fcr_pct,
  ROUND(b.fcr_pct - o.payments_fcr_pct, 1) AS fcr_gap_pts,
  s.payments_incidents_28d AS incidents_in_window,
  (SELECT signal_window_days FROM gold_detection_rules) AS window_days,
  CAST(ROUND(GREATEST(o.payments_handoffs_per_incident - b.hpi, 0) * s.payments_incidents_28d) AS INT) AS avoidable_handoffs,
  s.is_affected,
  ROW_NUMBER() OVER (ORDER BY GREATEST(o.payments_handoffs_per_incident - b.hpi, 0) * s.payments_incidents_28d DESC) AS rank
FROM gold_signal_benchmark b
JOIN gold_client_ops_profile o
  ON o.practice = b.practice AND o.itsm_tool = b.itsm_tool AND o.intake_design <> b.intake_design
JOIN silver_client_signal s ON s.client_id = o.client_id
WHERE b.is_benchmark AND o.payments_handoffs_per_incident IS NOT NULL;

-- 6) Specialist donors for a shared settlement pod (non-affected clients in
-- the affected practice with ≥20 pts utilization headroom).
CREATE OR REFRESH MATERIALIZED VIEW gold_signal_specialist_donors AS
SELECT a.client_name, a.client_id, COUNT(*) AS donor_specialists,
       ROUND(AVG(a.utilization_pct), 1) AS avg_util
FROM silver_analysts a
JOIN silver_client_signal s USING (client_id)
CROSS JOIN gold_detection_rules r
WHERE NOT s.is_affected
  AND s.practice IN (SELECT practice FROM silver_client_signal WHERE is_affected)
  AND array_contains((SELECT specialist_skills FROM silver_focus_segment), a.skill)
  AND a.utilization_pct <= r.donor_max_utilization_pct
GROUP BY a.client_name, a.client_id;

-- ─────────────────────────────────────────────────────────────────────────
-- Findings FACTS — one row per finding, every metric computed above.
-- `evidence` is the ONLY input the AI narration may use; fb_* are the
-- deterministic fallbacks.
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_findings_facts AS
WITH div AS (SELECT * FROM gold_signal_handoff_divergence),
agg AS (
  SELECT
    ROUND(SUM(hpi * payments_incidents) / SUM(payments_incidents), 1) AS aff_hpi,
    ROUND(MAX(cohort_hpi), 1) AS cohort_hpi,
    ROUND(100.0 * SUM(fcr_count) / SUM(resolved), 1) AS aff_fcr_pct,
    MAX(cohort_fcr_pct) AS cohort_fcr_pct,
    ROUND(100.0 * SUM(fcr_count) / SUM(resolved) - MAX(cohort_fcr_pct), 1) AS fcr_delta,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(client_name)), ', ') AS clients,
    COUNT(*) AS n_clients,
    ROUND(SUM(credits), 0) AS credits
  FROM div
),
rc AS (SELECT * FROM gold_signal_root_cause),
esc AS (
  SELECT COUNT(CASE WHEN week > COALESCE((SELECT MAX(week) FROM gold_signal_escalation WHERE NOT is_escalating), DATE'1900-01-01') THEN 1 END) AS weeks
  FROM gold_signal_escalation
),
bw AS (
  SELECT MIN_BY(b.client_name, b.breach_window_days) AS client,
         MIN(b.breach_window_days) AS days,
         MIN_BY(b.breaches_remaining_before_floor, b.breach_window_days) AS remaining,
         MIN_BY(b.sla_critical_floor_pct, b.breach_window_days) AS floor_pct,
         MIN_BY(b.p2_attainment_pct, b.breach_window_days) AS att_pct
  FROM gold_sla_breach_window b JOIN silver_client_signal s USING (client_id)
  WHERE s.is_affected AND b.breach_window_days IS NOT NULL
),
-- per-client detector: one finding per qualifying client (rank 1 keeps the display id FND-02)
conc AS (SELECT *, ROW_NUMBER() OVER (ORDER BY over_utilized_analysts DESC, csat_delta ASC, client_name) AS rn FROM gold_signal_concentration),
bench AS (SELECT * FROM gold_signal_benchmark),
r AS (SELECT * FROM gold_detection_rules),
f1 AS (
  SELECT 'FND-01' AS finding_id,
    CASE WHEN agg.aff_hpi - agg.cohort_hpi >= r.handoff_divergence_high THEN 'HIGH'
         WHEN agg.aff_hpi - agg.cohort_hpi >= r.handoff_divergence_threshold THEN 'MEDIUM'
         ELSE 'LOW' END AS severity,
    'open' AS status, 'ITSM & case ops' AS domain,
    agg.clients AS clients_affected,
    agg.credits AS credits_exposed_usd,
    agg.aff_hpi AS handoffs_per_incident,
    agg.cohort_hpi AS cohort_norm,
    agg.fcr_delta,
    bw.days AS breach_window_days,
    CAST(esc.weeks AS INT) AS escalating_weeks,
    CONCAT('FCR +', CAST(ROUND(rc.aff_fcr_nonmistriaged_pct - agg.aff_fcr_pct) AS INT), '-',
           CAST(ROUND(agg.cohort_fcr_pct - agg.aff_fcr_pct) AS INT), ' pts, backlog ',
           CAST(CAST(rc.expected_backlog_change_pct AS INT) AS STRING), '%') AS expected_impact,
    CONCAT(
      'Metric: handoffs per ', (SELECT label FROM silver_focus_segment), ' incident, trailing ', CAST((SELECT signal_window_days FROM gold_detection_rules) AS STRING), ' days. ',
      'Affected clients (', agg.clients, ') average ', CAST(agg.aff_hpi AS STRING),
      ' handoffs per ', (SELECT label FROM silver_focus_segment), ' incident vs a cohort norm of ', CAST(agg.cohort_hpi AS STRING),
      ', above the alert threshold for ', CAST(esc.weeks AS STRING), ' consecutive weeks. ',
      INITCAP((SELECT label FROM silver_focus_segment)), ' incident volume changed ', CAST(rc.volume_change_pct AS STRING), '% vs ', (SELECT CASE WHEN migration_go_live_date IS NOT NULL THEN 'the pre-migration baseline' ELSE 'the baseline window' END FROM silver_scan_metadata),
      CASE WHEN ABS(rc.volume_change_pct) <= r.volume_flat_max_change_pct THEN ' — volume is flat, so the change is routing, not demand. '
           WHEN rc.volume_change_pct < -r.volume_flat_max_change_pct THEN ' — volume fell, so the change is routing, not demand. ' ELSE '. ' END,
      CAST(rc.mistriage_pct AS STRING), '% of ', (SELECT label FROM silver_focus_segment), ' incidents were mis-triaged at the ', (SELECT intake_queue FROM silver_focus_segment), ' intake, explaining ',
      CAST(rc.handoff_growth_from_mistriage_pct AS STRING), '% of the handoff growth, concentrated on ', rc.top_categories, '. ',
      'First-contact resolution is ', CAST(agg.aff_fcr_pct AS STRING), '% vs ', CAST(agg.cohort_fcr_pct AS STRING),
      '% for the cohort (', CAST(agg.fcr_delta AS STRING), ' pts). ',
      'Service credits in play over the last ', CAST((SELECT signal_window_days FROM gold_detection_rules) AS STRING), ' days: $', FORMAT_NUMBER(agg.credits, 0), '. ',
      COALESCE(CONCAT(bw.client, ' P2 SLA attainment is ', CAST(bw.att_pct AS STRING), '% and crosses its ',
             CAST(CAST(bw.floor_pct AS INT) AS STRING), '% MSA floor in about ', CAST(bw.days AS STRING),
             ' days at the current trend (', CAST(bw.remaining AS STRING), ' more P2 breaches).'), '')
    ) AS evidence,
    CONCAT(INITCAP((SELECT label FROM silver_focus_segment)), ' handoffs spiking across ', CAST(agg.n_clients AS STRING), ' clients') AS fb_title,
    CONCAT('Repeat handoffs on ', (SELECT label FROM silver_focus_segment), ' incidents have risen to ', CAST(agg.aff_hpi AS STRING),
           ' per incident vs a cohort norm of ', CAST(agg.cohort_hpi AS STRING),
           '. ', CASE WHEN ABS(rc.volume_change_pct) <= r.volume_flat_max_change_pct THEN 'Volume is flat — mis-triage'
                     WHEN rc.volume_change_pct < -r.volume_flat_max_change_pct THEN 'Volume fell — mis-triage' ELSE 'Mis-triage' END,
           ' at intake explains ', CAST(rc.handoff_growth_from_mistriage_pct AS STRING), '% of the growth.',
           COALESCE(CONCAT(' ', bw.client, ' crosses its P2 SLA floor in about ', CAST(bw.days AS STRING), ' days.'), '')) AS fb_summary,
    CONCAT('Re-point ', (SELECT label FROM silver_focus_segment), ' triage at the ', (SELECT intake_queue FROM silver_focus_segment), ' intake queue') AS fb_action,
    agg.aff_fcr_pct, agg.cohort_fcr_pct, rc.mistriage_pct, rc.handoff_growth_from_mistriage_pct, rc.top_categories,
    bench.client_name AS benchmark_client, bench.hpi AS benchmark_hpi, bench.fcr_pct AS benchmark_fcr_pct,
    bw.client AS breach_client, bw.remaining AS breaches_remaining_before_floor,
    rc.open_breach_count, rc.volume_change_pct,
    ROUND(rc.aff_fcr_nonmistriaged_pct - agg.aff_fcr_pct, 1) AS expected_fcr_gain_low,
    ROUND(agg.cohort_fcr_pct - agg.aff_fcr_pct, 1) AS expected_fcr_gain_high,
    rc.expected_backlog_change_pct,
    CAST(NULL AS BIGINT) AS over_utilized_analysts, CAST(NULL AS BIGINT) AS analysts,
    CAST(NULL AS DOUBLE) AS avg_util, CAST(NULL AS DOUBLE) AS avg_csat, CAST(NULL AS DOUBLE) AS csat_delta,
    bench.comparable_clients,
    -- demand is ruled out unless volume ROSE beyond the flat band (a fall cannot explain growth)
    rc.volume_change_pct <= r.volume_flat_max_change_pct AS routing_not_demand,
    bench.intake_design AS benchmark_intake_design,
    -- stable identity: detector + subject (specifications/13-state-and-modes.md)
    'misroute_cluster' AS detector,
    CONCAT('misroute_cluster|segment=', (SELECT label FROM silver_focus_segment)) AS finding_key
  FROM agg CROSS JOIN rc CROSS JOIN esc CROSS JOIN r LEFT JOIN bench ON TRUE LEFT JOIN bw ON TRUE
  -- 0..N: no qualifying client → no finding (live scans can clear it; demo always has 3)
  WHERE agg.n_clients > 0
),
f2 AS (
  SELECT CASE WHEN conc.rn = 1 THEN 'FND-02' ELSE CONCAT('FND-02-', UPPER(SUBSTR(sha2(conc.client_name, 256), 1, 6))) END,
    CASE WHEN conc.csat_delta <= r.csat_drift_threshold THEN 'MEDIUM' ELSE 'LOW' END,
    'open', 'Resource & staffing', conc.client_name,
    CAST(0 AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE),
    conc.fcr_delta_vs_practice, CAST(NULL AS INT), CAST(conc.hot_weeks AS INT),
    CONCAT('CSAT +', CAST(ROUND(-conc.csat_delta, 1) AS STRING), ' est. - utilization -',
           CAST(CAST(ROUND(conc.utilization_relief_pts) AS INT) AS STRING), ' pts'),
    CONCAT(
      'Metric: analyst utilization + CSAT. Client ', conc.client_name, ' has ',
      CAST(conc.over_utilized_analysts AS STRING), ' analysts above ', CAST(CAST(r.over_utilization_pct AS INT) AS STRING),
      '% utilization (of ', CAST(conc.analysts AS STRING), ' total) for ', CAST(conc.hot_weeks AS STRING),
      ' consecutive weeks, averaging ', CAST(conc.over_utilized_avg_util AS STRING), '% vs ',
      CAST(ROUND(conc.over_utilized_avg_util - conc.utilization_relief_pts, 1) AS STRING), '% for the practice. ',
      'CSAT over the last ', CAST((SELECT csat_recent_days FROM gold_detection_rules) AS STRING), ' days is ', CAST(conc.avg_csat AS STRING), ', ', CAST(conc.csat_delta AS STRING),
      ' vs the prior baseline. Incident volume changed ', CAST(conc.volume_change_pct AS STRING), '% vs the prior ', CAST((SELECT signal_window_days FROM gold_detection_rules) AS STRING), ' days',
      CASE WHEN ABS(conc.volume_change_pct) <= r.volume_flat_max_change_pct
           THEN ' — volume is flat, so this is concentration/key-person risk, not a demand problem.'
           WHEN conc.volume_change_pct < -r.volume_flat_max_change_pct
           THEN ' — volume fell, so this is concentration/key-person risk, not a demand problem.'
           ELSE ', so rising demand is part of the load.' END),
    CONCAT(conc.client_name, ' CSAT drifting on analyst concentration'),
    CONCAT(CASE WHEN conc.volume_change_pct <= r.volume_flat_max_change_pct THEN 'Concentration risk, not demand: ' ELSE 'Analyst load concentrated: ' END,
           CAST(conc.over_utilized_analysts AS STRING),
           ' analysts are above ', CAST(CAST(r.over_utilization_pct AS INT) AS STRING), '% utilization and CSAT has drifted ',
           CAST(conc.csat_delta AS STRING), ' to ', CAST(conc.avg_csat AS STRING), '.'),
    CONCAT('Redistribute the ', CAST(conc.over_utilized_analysts AS STRING), ' overloaded analysts'' load and add shift coverage'),
    CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS STRING),
    CAST(NULL AS STRING), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE),
    CAST(NULL AS STRING), CAST(NULL AS INT), CAST(NULL AS BIGINT), conc.volume_change_pct,
    CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE),
    conc.over_utilized_analysts, conc.analysts, conc.avg_util, conc.avg_csat, conc.csat_delta,
    CAST(NULL AS BIGINT), conc.volume_change_pct <= r.volume_flat_max_change_pct, CAST(NULL AS STRING),
    'analyst_concentration', CONCAT('analyst_concentration|client=', conc.client_name)
  FROM conc CROSS JOIN r
),
f3 AS (
  SELECT 'FND-03', 'pattern', 'open', 'SLA quality & CSAT', bench.client_name,
    CAST(0 AS DOUBLE), bench.hpi, bench.cohort_hpi,
    ROUND(bench.fcr_pct - bench.cohort_fcr_pct, 1), CAST(NULL AS INT), 0,
    CONCAT('FCR +', CAST(ROUND(bench.fcr_pct - agg.aff_fcr_pct) AS INT), ' pts est. across ',
           CAST(bench.comparable_clients AS STRING), ' clients'),
    CONCAT(
      'Metric: handoffs + FCR, benchmark client. ', bench.client_name,
      ' runs the same ITSM tool (', bench.itsm_tool, ') as the cohort but a ', bench.intake_design, ' intake design, achieving ',
      CAST(bench.hpi AS STRING), ' handoffs per ', (SELECT label FROM silver_focus_segment), ' incident and ', CAST(bench.fcr_pct AS STRING),
      '% first-contact resolution vs a cohort norm of ', CAST(bench.cohort_hpi AS STRING), ' handoffs and ',
      CAST(bench.cohort_fcr_pct AS STRING), '% FCR, across ', CAST(bench.queues_used AS STRING), ' queues with ',
      CAST(bench.kb_usage_pct AS STRING), '% knowledge-article use. ',
      CAST(bench.comparable_clients AS STRING), ' other clients in the practice run the same ITSM tool with a different intake design.'),
    CONCAT(bench.client_name, CHR(39), 's ', bench.intake_design, ' intake: lowest handoffs among unaffected clients'),
    CONCAT('Same tooling, different intake design — ', CAST(bench.hpi AS STRING), ' handoffs/incident and ',
           CAST(bench.fcr_pct AS STRING), '% FCR. ', CAST(bench.comparable_clients AS STRING),
           ' clients in the practice use the same tool with a different intake design.'),
    CONCAT('Pilot ', bench.client_name, CHR(39), 's ', bench.intake_design, ' intake design across the comparable clients'),
    CAST(NULL AS DOUBLE), bench.cohort_fcr_pct, CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS STRING),
    bench.client_name, bench.hpi, bench.fcr_pct,
    CAST(NULL AS STRING), CAST(NULL AS INT), CAST(NULL AS BIGINT), CAST(NULL AS DOUBLE),
    ROUND(bench.fcr_pct - bench.cohort_fcr_pct, 1), ROUND(bench.fcr_pct - agg.aff_fcr_pct, 1), CAST(NULL AS DOUBLE),
    CAST(NULL AS BIGINT), CAST(NULL AS BIGINT), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE), CAST(NULL AS DOUBLE),
    bench.comparable_clients, CAST(NULL AS BOOLEAN), bench.intake_design,
    'intake_benchmark', 'intake_benchmark|portfolio'
  FROM bench CROSS JOIN agg
  WHERE bench.is_benchmark
)
-- created_at = the scan clock (as_of_ts), not wall clock: identical data gives
-- identical rows, so the app's change fingerprint stays stable across re-runs.
SELECT u.*, m.as_of_ts AS created_at FROM (
  SELECT * FROM f1 UNION ALL SELECT * FROM f2 UNION ALL SELECT * FROM f3
) u CROSS JOIN (SELECT as_of_ts FROM silver_scan_metadata) m;

-- ─────────────────────────────────────────────────────────────────────────
-- Findings — AI narration step. ai_query reads ONLY the computed evidence
-- block; every numeric column passes through unchanged from facts.
-- Frozen narration (specifications/13-state-and-modes.md): when the finding's
-- evidence hash is already in narrative_cache the frozen text is reused and NO
-- model call is made — same data, same words, every run. Only a changed
-- evidence block (a cache miss) is re-narrated.
-- Number guard: title and action must contain no digits; the summary may only
-- quote numbers that appear in the evidence. Otherwise the deterministic
-- fallback (fb_*) is used and the rejected numbers are recorded.
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_findings AS
WITH keyed AS (
  SELECT f.*, sha2(f.evidence, 256) AS evidence_hash FROM gold_findings_facts f
),
cache AS (SELECT * FROM ${cache_table} WHERE kind = 'finding'),
hit AS (
  SELECT k.*, c.headline AS title_txt, c.body AS summary_txt, c.action AS action_txt,
    'cache' AS text_source, CAST(array() AS ARRAY<STRING>) AS rejected_numbers
  FROM keyed k JOIN cache c ON c.subject = k.finding_id AND c.evidence_hash = k.evidence_hash
),
miss AS (
  SELECT k.* FROM keyed k LEFT ANTI JOIN cache c
    ON c.subject = k.finding_id AND c.evidence_hash = k.evidence_hash
),
narrated AS (
  SELECT f.*,
    ai_query(
      'databricks-claude-sonnet-4-5',
      CONCAT(
        'You are a managed-services delivery analyst writing a morning briefing headline. ',
        'Using ONLY the evidence below, write ONE short headline (MAX 10 words) naming the problem ',
        'or opportunity for a delivery manager. No numbers, no trailing period, no preamble, ',
        'no surrounding quotes — just the headline. Evidence: ', f.evidence
      ),
      failOnError => false,
      modelParameters => named_struct('temperature', CAST(0.2 AS DOUBLE), 'max_tokens', 40)
    ) AS title_resp,
    ai_query(
      'databricks-claude-sonnet-4-5',
      CONCAT(
        'You are a managed-services delivery analyst writing a morning briefing. ',
        'Using ONLY the evidence below, write at most TWO short sentences (MAX 45 words total) ',
        'explaining what is happening and why, citing the EXACT figures from the evidence ',
        '(do not invent or re-round numbers). Be concrete and executive; no preamble, ',
        'no bullet points, no surrounding quotes. Evidence: ', f.evidence
      ),
      failOnError => false,
      modelParameters => named_struct('temperature', CAST(0.2 AS DOUBLE), 'max_tokens', 130)
    ) AS summary_resp,
    ai_query(
      'databricks-claude-sonnet-4-5',
      CONCAT(
        'You are a managed-services delivery analyst recommending the single most important ',
        'action for THIS WEEK. Using ONLY the evidence below, write ONE imperative instruction ',
        '(MAX 14 words) starting with a verb (e.g. "Re-point", "Redistribute", "Pilot"). ',
        'Name the concrete operational change — not a goal or a metric. No numbers, ',
        'no trailing period, no preamble, no surrounding quotes. Evidence: ', f.evidence
      ),
      failOnError => false,
      modelParameters => named_struct('temperature', CAST(0.2 AS DOUBLE), 'max_tokens', 45)
    ) AS action_resp
  FROM miss f
),
cleaned AS (
  SELECT n.*,
    NULLIF(TRIM(BOTH '"' FROM TRIM(title_resp.result)), '')   AS ai_title,
    NULLIF(TRIM(BOTH '"' FROM TRIM(summary_resp.result)), '') AS ai_summary,
    NULLIF(TRIM(BOTH '"' FROM TRIM(action_resp.result)), '')  AS ai_action,
    regexp_extract_all(REPLACE(n.evidence, ',', ''), '[0-9]+(\\.[0-9]+)?', 0) AS ev_nums
  FROM narrated n
),
guard AS (
  SELECT c.*,
    regexp_extract_all(COALESCE(ai_title, ''),  '[0-9]+(\\.[0-9]+)?', 0) AS bad_t,
    array_except(regexp_extract_all(REPLACE(COALESCE(ai_summary, ''), ',', ''), '[0-9]+(\\.[0-9]+)?', 0), ev_nums) AS bad_s,
    regexp_extract_all(COALESCE(ai_action, ''), '[0-9]+(\\.[0-9]+)?', 0) AS bad_a
  FROM cleaned c
),
fresh AS (
  SELECT g.* EXCEPT (title_resp, summary_resp, action_resp, ai_title, ai_summary, ai_action, ev_nums, bad_t, bad_s, bad_a),
    CASE WHEN ai_title   IS NOT NULL AND size(bad_t) = 0 THEN ai_title   ELSE fb_title   END AS title_txt,
    CASE WHEN ai_summary IS NOT NULL AND size(bad_s) = 0 THEN ai_summary ELSE fb_summary END AS summary_txt,
    CASE WHEN ai_action  IS NOT NULL AND size(bad_a) = 0 THEN ai_action  ELSE fb_action  END AS action_txt,
    CASE WHEN ai_title IS NULL AND ai_summary IS NULL AND ai_action IS NULL THEN 'fallback'
         WHEN ai_title IS NULL OR ai_summary IS NULL OR ai_action IS NULL
           OR size(bad_t) + size(bad_s) + size(bad_a) > 0 THEN 'partial_fallback'
         ELSE 'ai' END AS text_source,
    array_distinct(concat(bad_t, bad_s, bad_a)) AS rejected_numbers
  FROM guard g
),
u AS (SELECT * FROM hit UNION ALL SELECT * FROM fresh)
SELECT
  finding_id,
  title_txt AS title,
  severity, status, domain, clients_affected,
  summary_txt AS summary,
  action_txt AS recommended_action,
  credits_exposed_usd, handoffs_per_incident, cohort_norm, fcr_delta,
  breach_window_days, escalating_weeks, expected_impact, created_at,
  -- additive computed facts
  evidence, aff_fcr_pct, cohort_fcr_pct, mistriage_pct, handoff_growth_from_mistriage_pct, top_categories,
  benchmark_client, benchmark_hpi, benchmark_fcr_pct, breach_client, breaches_remaining_before_floor,
  open_breach_count, volume_change_pct, expected_fcr_gain_low, expected_fcr_gain_high,
  expected_backlog_change_pct, over_utilized_analysts, analysts, avg_util, avg_csat, csat_delta,
  comparable_clients, routing_not_demand, benchmark_intake_design,
  detector, finding_key,
  -- provenance (cache | ai | partial_fallback | fallback)
  text_source, rejected_numbers
FROM u;

-- ─────────────────────────────────────────────────────────────────────────
-- Root-cause list per finding — one row per explanation that passes its rule.
--   kind = 'cause'      a driver of the finding
--          'ruled_out'  an alternative explanation the data rules out
--          'benchmark'  a same-tool peer that doesn't have the problem
-- Common shape for every row (so remediation is generic):
--   cause_key / cause_ref  what kind of cause (+ which shift etc. when several)
--   client_names           clients in scope (contract constraints are read for these)
--   evidence_pct           the share of the problem this cause explains
--                          (mistriage: share of handoff growth; coverage_gap and
--                          single_cover: share of SLA breaches on the shift;
--                          analyst_concentration: share of same-level analysts over
--                          the utilization rule — no ticket-to-analyst data exists)
--   params                 computed facts the playbook templates may use
-- Statements are deterministic text over computed figures (no AI). The UI
-- renders whatever rows exist.
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_finding_root_causes AS
WITH r AS (SELECT * FROM gold_detection_rules),
rc AS (SELECT * FROM gold_signal_root_cause),
f AS (SELECT * FROM gold_findings_facts),
f1 AS (SELECT * FROM gold_findings_facts WHERE finding_id = 'FND-01'),
bench AS (SELECT * FROM gold_signal_benchmark),
conc AS (SELECT * FROM gold_signal_concentration),
aff AS (SELECT SORT_ARRAY(COLLECT_LIST(client_name)) AS names FROM silver_client_signal WHERE is_affected),
dn AS (
  SELECT ARRAY_JOIN(ARRAY_SORT(COLLECT_LIST(CONCAT(CAST(donor_specialists AS STRING), ' from ', client_name))), ', ') AS txt,
         SUM(donor_specialists) AS n
  FROM gold_signal_specialist_donors
),
-- FND-02 roster facts: over-utilized analysts, same-skill peers with headroom, single-covered shifts
f2 AS (SELECT f.finding_id, c.* FROM f JOIN conc c ON c.client_name = f.clients_affected WHERE f.detector = 'analyst_concentration'),
roster AS (SELECT a.*, (a.utilization_pct > r.over_utilization_pct) AS over FROM silver_analysts a CROSS JOIN r
           WHERE a.client_name IN (SELECT client_name FROM f2)),
ov AS (
  SELECT client_name,
    COUNT(*) AS n_over,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_SET(skill)), '/') AS skill,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_SET(seniority)), '/') AS levels,
    COLLECT_SET(skill) AS skills, COLLECT_SET(seniority) AS lvls
  FROM roster WHERE over GROUP BY client_name
),
head AS (
  SELECT o.client_name,
    SUM(CASE WHEN NOT x.over AND ARRAY_CONTAINS(o.skills, x.skill) AND x.utilization_pct <= r.rebalance_headroom_max_util_pct THEN 1 ELSE 0 END) AS n_headroom,
    SUM(CASE WHEN ARRAY_CONTAINS(o.lvls, x.seniority) THEN 1 ELSE 0 END) AS n_same_level,
    SUM(CASE WHEN ARRAY_CONTAINS(o.lvls, x.seniority) AND x.over THEN 1 ELSE 0 END) AS n_same_level_over
  FROM ov o JOIN roster x USING (client_name) CROSS JOIN r GROUP BY o.client_name
),
cover AS (
  SELECT client_name, shift_window, COUNT(*) AS seniors, ROUND(MAX(utilization_pct), 1) AS senior_util,
         BOOL_AND(over) AS all_over
  FROM roster WHERE seniority = 'senior' GROUP BY client_name, shift_window
),
-- Evidence for single_cover: the share of the client's incidents (current signal
-- window) created during that shift — the load that rests on the thin cover.
cover_br AS (
  SELECT v.client_name, v.shift_window,
    ROUND(100.0 * SUM(CASE WHEN
            CASE WHEN CAST(SUBSTR(v.shift_window, 1, 2) AS INT) < CAST(SUBSTR(v.shift_window, 7, 2) AS INT)
                 THEN i.created_hour >= CAST(SUBSTR(v.shift_window, 1, 2) AS INT) AND i.created_hour < CAST(SUBSTR(v.shift_window, 7, 2) AS INT)
                 ELSE i.created_hour >= CAST(SUBSTR(v.shift_window, 1, 2) AS INT) OR i.created_hour < CAST(SUBSTR(v.shift_window, 7, 2) AS INT) END
          THEN 1 ELSE 0 END)
      / NULLIF(COUNT(*), 0), 1) AS load_share_pct
  FROM cover v
  JOIN silver_incidents i ON i.client_name = v.client_name
  CROSS JOIN (SELECT as_of_ts FROM silver_scan_metadata) ao
  WHERE i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))
  GROUP BY v.client_name, v.shift_window
)
-- FND-01 · cause: mis-triage at intake
SELECT 'FND-01' AS finding_id, 'cause' AS kind, 'mistriage' AS cause_key, CAST(NULL AS STRING) AS cause_ref, 1 AS rank,
  CONCAT('Mis-triage at intake: ', CAST(CAST(rc.mistriage_pct AS INT) AS STRING),
         '% of ', (SELECT label FROM silver_focus_segment), ' incidents were mis-triaged at the ', (SELECT intake_queue FROM silver_focus_segment), ' intake (mostly ',
         REPLACE(rc.top_categories, '_', ' '), '), explaining ',
         CAST(CAST(rc.handoff_growth_from_mistriage_pct AS INT) AS STRING), '% of the handoff growth.') AS statement,
  rc.handoff_growth_from_mistriage_pct AS metric_value, 'of handoff growth' AS metric_label,
  aff.names AS client_names,
  CAST(rc.handoff_growth_from_mistriage_pct AS DOUBLE) AS evidence_pct,
  MAP('segment', (SELECT segment_key FROM silver_focus_segment),
      'growth_pct', CAST(CAST(rc.handoff_growth_from_mistriage_pct AS INT) AS STRING),
      'top_categories', REPLACE(rc.top_categories, '_', ' '),
      'fcr_gain_low', CAST(CAST(ROUND(f1.expected_fcr_gain_low) AS INT) AS STRING),
      'fcr_gain_high', CAST(CAST(ROUND(f1.expected_fcr_gain_high) AS INT) AS STRING)) AS params
FROM rc CROSS JOIN r CROSS JOIN aff CROSS JOIN f1
WHERE rc.handoff_growth_from_mistriage_pct >= r.root_cause_min_share_pct
UNION ALL
-- FND-01 · cause: specialist coverage gap on a shift (discovered)
SELECT 'FND-01', 'cause', 'coverage_gap', rc.gap_shift_window, 2,
  CONCAT('Specialist coverage gap: ', CAST(rc.specialists_on_gap_shift AS STRING), ' of ',
         CAST(rc.specialists_total AS STRING), ' ', (SELECT label FROM silver_focus_segment), ' specialists work the ', rc.gap_shift_window,
         ' UTC shift, where ', CAST(CAST(rc.breaches_in_gap_pct AS INT) AS STRING), '% of SLA breaches occur.'),
  rc.breaches_in_gap_pct, 'of SLA breaches',
  aff.names, CAST(rc.breaches_in_gap_pct AS DOUBLE),
  MAP('segment', (SELECT segment_key FROM silver_focus_segment), 'shift', rc.gap_shift_window,
      'pod_size', CAST(CAST(CEIL(rc.gap_incidents_per_day / r.incidents_per_specialist_shift) AS INT) AS STRING),
      'breach_pct', CAST(CAST(rc.breaches_in_gap_pct AS INT) AS STRING),
      'specialists_on_shift', CAST(rc.specialists_on_gap_shift AS STRING),
      'specialists_total', CAST(rc.specialists_total AS STRING),
      'donors_txt', COALESCE(dn.txt, 'none'), 'donors_n', CAST(COALESCE(dn.n, 0) AS STRING))
FROM rc CROSS JOIN r CROSS JOIN aff CROSS JOIN dn WHERE rc.gap_shift_window IS NOT NULL
UNION ALL
-- FND-01 · demand: ruled out unless volume rose beyond the flat band
SELECT 'FND-01',
  CASE WHEN f.routing_not_demand THEN 'ruled_out' ELSE 'cause' END, 'demand', NULL, 3,
  CASE WHEN f.routing_not_demand
    THEN CONCAT('Demand: ', (SELECT label FROM silver_focus_segment), ' volume changed ', CAST(f.volume_change_pct AS STRING),
                '% vs ', (SELECT CASE WHEN migration_go_live_date IS NOT NULL THEN 'the pre-migration baseline' ELSE 'the baseline window' END FROM silver_scan_metadata),
                CASE WHEN f.volume_change_pct < -r.volume_flat_max_change_pct THEN ' (a decrease)'
                     ELSE CONCAT(' (within ±', CAST(CAST(r.volume_flat_max_change_pct AS INT) AS STRING), '%)') END,
                ', so the growth is routing, not more incidents.')
    ELSE CONCAT('Demand: ', (SELECT label FROM silver_focus_segment), ' volume changed ', CAST(f.volume_change_pct AS STRING),
                '% vs ', (SELECT CASE WHEN migration_go_live_date IS NOT NULL THEN 'the pre-migration baseline' ELSE 'the baseline window' END FROM silver_scan_metadata), ', so more incidents are part of the growth.') END,
  f.volume_change_pct, 'volume change',
  aff.names, CAST(NULL AS DOUBLE), MAP('volume_change_pct', CAST(f.volume_change_pct AS STRING))
FROM f CROSS JOIN r CROSS JOIN aff WHERE f.finding_id = 'FND-01' AND f.volume_change_pct IS NOT NULL
UNION ALL
-- FND-01 · benchmark: a same-tool peer without the problem
SELECT 'FND-01', 'benchmark', 'benchmark_peer', NULL, 4,
  CONCAT(b.client_name, ' runs the same ITSM tool (', b.itsm_tool, ') with ', b.intake_design,
         ' intake at ', CAST(b.hpi AS STRING), ' handoffs per incident and ', CAST(b.fcr_pct AS STRING),
         '% FCR — a same-tool peer without the problem.'),
  b.hpi, 'handoffs per incident',
  aff.names, ROUND(100.0 * (b.cohort_hpi - b.hpi) / b.cohort_hpi, 1),
  MAP('benchmark', b.client_name, 'intake_design', b.intake_design,
      'hpi', CAST(b.hpi AS STRING), 'cohort_hpi', CAST(b.cohort_hpi AS STRING),
      'fcr_gain', CAST(CAST(ROUND(b.fcr_pct - f1.aff_fcr_pct) AS INT) AS STRING),
      'comparable_clients', CAST(b.comparable_clients AS STRING))
FROM bench b CROSS JOIN aff CROSS JOIN f1 WHERE b.is_benchmark
UNION ALL
-- FND-02 · cause: analyst concentration
SELECT c.finding_id, 'cause', 'analyst_concentration', NULL, 1,
  CONCAT('Analyst concentration: ', CAST(c.over_utilized_analysts AS STRING), ' of ', CAST(c.analysts AS STRING),
         ' analysts at ', c.client_name, ' have been above ', CAST(CAST(r.over_utilization_pct AS INT) AS STRING),
         '% utilization for ', CAST(c.hot_weeks AS STRING), ' consecutive weeks (avg ',
         CAST(c.over_utilized_avg_util AS STRING), '% vs ',
         CAST(ROUND(c.over_utilized_avg_util - c.utilization_relief_pts, 1) AS STRING), '% for the practice).'),
  c.over_utilized_avg_util, 'utilization',
  ARRAY(c.client_name), ROUND(100.0 * h.n_same_level_over / NULLIF(h.n_same_level, 0), 1),
  MAP('client', c.client_name, 'n_over', CAST(o.n_over AS STRING), 'n_analysts', CAST(c.analysts AS STRING),
      'skill', o.skill, 'levels', o.levels,
      'threshold', CAST(CAST(r.over_utilization_pct AS INT) AS STRING),
      'headroom_max', CAST(CAST(r.rebalance_headroom_max_util_pct AS INT) AS STRING),
      'n_headroom', CAST(h.n_headroom AS STRING), 'relief_pts', CAST(c.utilization_relief_pts AS STRING))
FROM f2 c JOIN ov o USING (client_name) JOIN head h USING (client_name) CROSS JOIN r
UNION ALL
-- FND-02 · cause: a shift whose senior cover is one (or few) over-utilized analyst(s)
SELECT c.finding_id, 'cause', 'single_cover', v.shift_window, 2,
  CONCAT('Single senior cover: the ', v.shift_window, ' UTC shift at ', v.client_name, ' has ',
         CAST(v.seniors AS STRING), ' senior analyst', CASE WHEN v.seniors = 1 THEN '' ELSE 's' END,
         ', at ', CAST(v.senior_util AS STRING), '% utilization', CASE WHEN cb.load_share_pct IS NULL THEN '.'
           ELSE CONCAT('; ', CAST(cb.load_share_pct AS STRING), '% of the client\'s incidents arrive on this shift.') END),
  v.senior_util, 'utilization',
  ARRAY(v.client_name), cb.load_share_pct,
  MAP('client', v.client_name, 'shift', v.shift_window, 'seniors', CAST(v.seniors AS STRING),
      'seniors_plus_one', CAST(v.seniors + 1 AS STRING), 'senior_util', CAST(v.senior_util AS STRING))
FROM f2 c JOIN cover v USING (client_name)
LEFT JOIN cover_br cb ON cb.client_name = v.client_name AND cb.shift_window = v.shift_window
CROSS JOIN r
WHERE v.seniors <= r.single_cover_max_seniors AND v.all_over
UNION ALL
-- FND-02 · demand
SELECT f.finding_id,
  CASE WHEN f.routing_not_demand THEN 'ruled_out' ELSE 'cause' END, 'demand', NULL, 3,
  CASE WHEN f.routing_not_demand
    THEN CONCAT('Demand: incident volume changed ', CAST(f.volume_change_pct AS STRING),
                '% vs the prior ', CAST((SELECT signal_window_days FROM gold_detection_rules) AS STRING), ' days',
                CASE WHEN f.volume_change_pct < -r.volume_flat_max_change_pct THEN ' (a decrease)'
                     ELSE CONCAT(' (within ±', CAST(CAST(r.volume_flat_max_change_pct AS INT) AS STRING), '%)') END,
                ', so the load problem is concentration, not more work.')
    ELSE CONCAT('Demand: incident volume changed ', CAST(f.volume_change_pct AS STRING),
                '% vs the prior ', CAST((SELECT signal_window_days FROM gold_detection_rules) AS STRING), ' days, so rising demand adds to the load.') END,
  f.volume_change_pct, 'volume change',
  SPLIT(f.clients_affected, ', '), CAST(NULL AS DOUBLE), MAP('volume_change_pct', CAST(f.volume_change_pct AS STRING))
FROM f CROSS JOIN r WHERE f.detector = 'analyst_concentration' AND f.volume_change_pct IS NOT NULL
UNION ALL
-- FND-03 · cause of the outperformance: intake design
SELECT 'FND-03', 'cause', 'intake_design', NULL, 1,
  CONCAT('Intake design: ', b.client_name, ' uses a ', b.intake_design, ' intake across ',
         CAST(b.queues_used AS STRING), ' queues with ', CAST(b.kb_usage_pct AS STRING),
         '% knowledge-article use, reaching ', CAST(b.hpi AS STRING), ' handoffs per incident vs a cohort norm of ',
         CAST(b.cohort_hpi AS STRING), '.'),
  b.hpi, 'handoffs per incident',
  ARRAY(b.client_name), ROUND(100.0 * (b.cohort_hpi - b.hpi) / b.cohort_hpi, 1),
  MAP('benchmark', b.client_name, 'intake_design', b.intake_design)
FROM bench b WHERE b.is_benchmark
UNION ALL
-- FND-03 · tooling ruled out
SELECT 'FND-03', 'ruled_out', 'tooling', NULL, 2,
  CONCAT('Tooling: ', CAST(b.comparable_clients AS STRING), ' comparable clients run the same ITSM tool (',
         b.itsm_tool, ') with a different intake, so the tool alone does not explain the gap.'),
  CAST(b.comparable_clients AS DOUBLE), 'comparable clients',
  ARRAY(b.client_name), CAST(NULL AS DOUBLE), MAP('comparable_clients', CAST(b.comparable_clients AS STRING))
FROM bench b WHERE b.is_benchmark AND b.comparable_clients > 0;

-- ─────────────────────────────────────────────────────────────────────────
-- Remediation paths — GENERIC: every cause (or benchmark) in
-- gold_finding_root_causes × the playbook plays for its cause_key
-- (config/remediation_playbook.csv). No finding is named here.
--   kept when:      the play's requires_param is present and non-zero
--   text:           templates filled from the cause's params ({key} → value)
--   evidence:       the cause's evidence_pct; label from the play template
--   timeframe:      the play's effort weeks (no calendar quarter is assumed)
--   msa_constraint: computed from the play's contract_check for the clients in scope
--                   (change_window → MSA windows; named_resource → clauses; none → no check)
-- Legacy columns kept for the Lakebase mirror: `recommendation` = timeframe,
-- `confidence` = evidence_pct / 100 (NOT a probability of success).
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_remediation_paths AS
WITH c AS (
  SELECT * FROM gold_finding_root_causes WHERE kind IN ('cause', 'benchmark')
),
m AS (
  SELECT c.*, p.play_id, p.lever, p.effort_level, p.effort_weeks, p.contract_check, p.impact_method,
    AGGREGATE(MAP_ENTRIES(c.params), p.title_template,          (acc, e) -> REPLACE(acc, CONCAT('{', e.key, '}'), COALESCE(e.value, ''))) AS title,
    AGGREGATE(MAP_ENTRIES(c.params), p.rationale_template,      (acc, e) -> REPLACE(acc, CONCAT('{', e.key, '}'), COALESCE(e.value, ''))) AS rationale,
    AGGREGATE(MAP_ENTRIES(c.params), p.impact_template,         (acc, e) -> REPLACE(acc, CONCAT('{', e.key, '}'), COALESCE(e.value, ''))) AS impact,
    AGGREGATE(MAP_ENTRIES(c.params), p.evidence_label_template, (acc, e) -> REPLACE(acc, CONCAT('{', e.key, '}'), COALESCE(e.value, ''))) AS ev_label
  FROM c JOIN silver_remediation_playbook p ON p.cause_key = c.cause_key
  WHERE p.requires_param IS NULL
     OR (c.params[p.requires_param] IS NOT NULL AND c.params[p.requires_param] NOT IN ('', '0'))
),
scope AS (
  SELECT m.finding_id, m.cause_key, COALESCE(m.cause_ref, '') AS ref, EXPLODE(m.client_names) AS client_name
  FROM (SELECT DISTINCT finding_id, cause_key, cause_ref, client_names FROM m) m
),
k AS (
  SELECT s.finding_id, s.cause_key, s.ref,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CONCAT(s.client_name, ': ', k.change_window_rule))), '. ') AS cw_txt,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN k.named_resource_clause THEN s.client_name END)), ', ') AS nr_names,
    SUM(CASE WHEN k.named_resource_clause THEN 1 ELSE 0 END) AS nr_n
  FROM scope s JOIN silver_contract k USING (client_name)
  GROUP BY s.finding_id, s.cause_key, s.ref
)
SELECT
  CONCAT('PATH-', SUBSTR(m.finding_id, 5), '-', SUBSTR(m.play_id, 6),
         CASE WHEN m.cause_ref IS NULL THEN '' ELSE CONCAT('-', REGEXP_REPLACE(m.cause_ref, '[^0-9]', '')) END) AS path_id,
  m.finding_id,
  m.title,
  CONCAT('Next ', CAST(m.effort_weeks AS STRING), ' weeks') AS recommendation,
  ROUND(COALESCE(m.evidence_pct, 0) / 100.0, 2) AS confidence,
  m.impact AS expected_impact,
  CONCAT(m.effort_level, ' - ', CAST(m.effort_weeks AS STRING), ' wks') AS effort,
  m.rationale AS addresses_root_cause,
  CASE m.contract_check
    WHEN 'change_window' THEN k.cw_txt
    WHEN 'named_resource' THEN CASE WHEN k.nr_n > 0
      THEN CONCAT(k.nr_names, ': named-resource clause — moving or adding named resources needs an amendment.')
      ELSE 'No named-resource clauses on the accounts in scope.' END
    ELSE 'No change-window or named-resource check applies: no named resources change accounts.'
  END AS msa_constraint,
  m.evidence_pct,
  m.ev_label AS evidence_label,
  CONCAT('Next ', CAST(m.effort_weeks AS STRING), ' weeks') AS timeframe,
  m.play_id, m.cause_key, m.lever, m.contract_check, m.impact_method
FROM m LEFT JOIN k ON k.finding_id = m.finding_id AND k.cause_key = m.cause_key AND k.ref = COALESCE(m.cause_ref, '');

-- ─────────────────────────────────────────────────────────────────────────
-- Playbook coverage — one row per cause/benchmark: did any play cover it?
--   covered  ≥1 play applied (a remediation path exists)
--   blocked  plays exist but the data doesn't support them (requires_param missing/zero)
--   no_play  no play in the catalog for this cause_key
-- A cause never silently produces nothing: gaps are shown on the Remediation tab.
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_playbook_coverage AS
WITH c AS (SELECT * FROM gold_finding_root_causes WHERE kind IN ('cause', 'benchmark')),
j AS (
  SELECT c.finding_id, c.kind, c.cause_key, c.cause_ref, c.rank, c.statement, c.evidence_pct,
    p.play_id, p.description,
    (p.play_id IS NOT NULL AND (p.requires_param IS NULL
       OR (c.params[p.requires_param] IS NOT NULL AND c.params[p.requires_param] NOT IN ('', '0')))) AS applied
  FROM c LEFT JOIN silver_remediation_playbook p ON p.cause_key = c.cause_key
)
SELECT finding_id, kind, cause_key, cause_ref, rank, statement, evidence_pct,
  COUNT(play_id) AS plays_defined,
  SUM(CASE WHEN applied THEN 1 ELSE 0 END) AS plays_applied,
  CASE WHEN COUNT(play_id) = 0 THEN 'no_play'
       WHEN SUM(CASE WHEN applied THEN 1 ELSE 0 END) = 0 THEN 'blocked'
       ELSE 'covered' END AS status,
  CASE WHEN COUNT(play_id) = 0 THEN 'No playbook action exists yet for this cause.'
       WHEN SUM(CASE WHEN applied THEN 1 ELSE 0 END) = 0
         THEN CONCAT('A playbook action exists but the data does not support it: ',
                     ARRAY_JOIN(ARRAY_SORT(COLLECT_LIST(CASE WHEN NOT applied THEN description END)), ' '))
  END AS gap_reason
FROM j
GROUP BY finding_id, kind, cause_key, cause_ref, rank, statement, evidence_pct;

-- ─────────────────────────────────────────────────────────────────────────
-- VP (portfolio-grain) finding facts.
-- ─────────────────────────────────────────────────────────────────────────
-- Fixed-fee engagements that pass the scope-creep rules (VPF-01 evidence).
CREATE OR REFRESH MATERIALIZED VIEW gold_scope_creep_engagements AS
WITH r AS (SELECT * FROM gold_detection_rules),
eq AS (
  SELECT engagement_id, client_id, client_name, practice, is_fixed_fee,
    SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN delivered_cost_usd END) AS cost_q1,
    SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN delivered_cost_usd END) AS cost_q3,
    SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN effort_hours END) AS eff_q1,
    SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN effort_hours END) AS eff_q3,
    SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN revenue_usd END) AS rev_q1,
    SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN revenue_usd END) AS rev_q3
  FROM silver_engagement_quarterly GROUP BY ALL
)
SELECT e.*, k.renewal_in_days, r.renewal_risk_horizon_days,
  ROUND(100.0 * (e.eff_q3 / e.eff_q1 - 1), 1) AS effort_growth_pct,
  ROUND(100.0 * (e.rev_q3 / e.rev_q1 - 1), 1) AS revenue_change_pct,
  (e.cost_q3 - e.cost_q1) * 4 AS annual_leak_usd,
  k.renewal_in_days <= r.renewal_risk_horizon_days AS renews_within_horizon
FROM eq e JOIN silver_contract k USING (client_id)
CROSS JOIN r
WHERE e.is_fixed_fee AND 100.0 * (e.eff_q3 / e.eff_q1 - 1) >= r.scope_creep_min_effort_growth_pct
  AND 100.0 * ABS(e.rev_q3 / e.rev_q1 - 1) < r.scope_creep_max_revenue_change_pct;

CREATE OR REFRESH MATERIALIZED VIEW gold_vp_findings_facts AS
WITH r AS (SELECT * FROM gold_detection_rules),
eq AS (
  SELECT engagement_id, client_id, client_name, practice, is_fixed_fee,
    SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN delivered_cost_usd END) AS cost_q1,
    SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN delivered_cost_usd END) AS cost_q3
  FROM silver_engagement_quarterly GROUP BY ALL
),
creep AS (SELECT * FROM gold_scope_creep_engagements),
tot AS (SELECT SUM(revenue_usd) AS annual_rev FROM silver_engagement),
c1 AS (
  SELECT COUNT(*) AS n,
    ROUND(100.0 * (SUM(eff_q3) / SUM(eff_q1) - 1)) AS effort_growth_pct,
    SUM(cost_q3 - cost_q1) * 4 AS annual_leak,
    SUM(CASE WHEN renewal_in_days <= renewal_risk_horizon_days THEN 1 ELSE 0 END) AS renew_2q,
    MAX(ABS(revenue_change_pct)) AS max_abs_revenue_change_pct,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_SET(practice)), ', ') AS practices,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_SET(client_name)), ', ') AS clients
  FROM creep
),
decline AS (
  SELECT SUM(GREATEST(cost_q3 - cost_q1, 0)) AS cost_up FROM eq
  WHERE practice IN (SELECT practice FROM gold_practice_rollup WHERE margin_delta_bps_vs_q1 < 0)
),
arch AS (
  SELECT client_id, COUNT(*) AS n, ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) AS rn
  FROM silver_architect_assignments WHERE is_primary GROUP BY client_id
),
c2 AS (
  SELECT
    ROUND(100.0 * SUM(a.n) / (SELECT COUNT(DISTINCT architect_id) FROM silver_architect_assignments)) AS share_pct,
    SUM(k.arr_usd) AS arr,
    SUM(CASE WHEN k.named_resource_clause THEN 1 ELSE 0 END) AS named,
    ARRAY_JOIN(ARRAY_SORT(COLLECT_LIST(k.client_name)), ', ') AS clients  -- sorted: deterministic evidence → stable cache key
  FROM arch a JOIN silver_contract k USING (client_id) CROSS JOIN r WHERE a.rn <= r.key_person_top_accounts
),
mix AS (
  SELECT c.practice, SUM(rc.cost_per_hour_usd) / COUNT(*) AS blended_rate
  FROM silver_analysts a JOIN silver_client c USING (client_id)
  JOIN silver_rate_card rc ON rc.seniority = a.seniority
  GROUP BY c.practice
),
ref AS (SELECT p.practice, p.pyramid_ratio, p.blended_margin_pct, m.blended_rate
        FROM gold_practice_rollup p JOIN mix m USING (practice)
        ORDER BY p.blended_margin_pct DESC LIMIT 1),
-- targets = practices whose margin is declining by the practice_stable_bps rule (not a fixed count)
tgt AS (SELECT p.practice, p.delivered_cost_usd, p.revenue_usd, p.blended_margin_pct, m.blended_rate
        FROM gold_practice_rollup p JOIN mix m USING (practice)
        JOIN gold_practice_insight_flags fl USING (practice)
        WHERE fl.is_declining AND NOT fl.is_reference),
c3 AS (
  SELECT ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(t.practice)), ', ') AS target_practices,
    COUNT(*) AS n_targets,
    SUM(t.delivered_cost_usd * (1 - ref.blended_rate / t.blended_rate)) * MAX(r.pyramid_addressable_cost_share) AS savings,
    -- $ margin gap between each target and the reference practice
    SUM(t.revenue_usd * (ref.blended_margin_pct - t.blended_margin_pct) / 100.0) AS margin_gap_usd
  FROM tgt t CROSS JOIN ref CROSS JOIN r
)
SELECT 'VPF-01' AS finding_id, 'MARGIN EROSION' AS severity,
  c1.practices AS scope, c1.clients AS accounts, CAST(c1.n AS INT) AS accounts_count,
  ROUND(c1.annual_leak, -5) AS metric_usd, ROUND(c1.max_abs_revenue_change_pct, 1) AS metric_pct,  -- VPF-01: largest |revenue change| among leaking engagements
  c1.effort_growth_pct AS effort_growth_pct, CAST(c1.renew_2q AS INT) AS renewals_within_2q,
  CAST(ROUND(c1.annual_leak * r.reprice_recovery_low / tot.annual_rev * 10000) AS INT) AS impact_bps_low,
  CAST(ROUND(c1.annual_leak * r.reprice_recovery_high / tot.annual_rev * 10000) AS INT) AS impact_bps_high,
  ROUND(LEAST(1.0, c1.annual_leak / 4 / NULLIF(decline.cost_up, 0)), 2) AS confidence,
  CAST(NULL AS INT) AS named_resource_clauses, CAST(NULL AS STRING) AS pyramid_ratio,
  -- evidence: share of the quarterly cost increase in declining practices that is scope-creep effort
  ROUND(LEAST(100.0, 100.0 * c1.annual_leak / 4 / NULLIF(decline.cost_up, 0)), 1) AS evidence_pct,
  'of the cost increase in declining practices is unbilled scope-creep effort' AS evidence_label
FROM c1 CROSS JOIN r CROSS JOIN tot CROSS JOIN decline
WHERE c1.n > 0
UNION ALL
SELECT 'VPF-02', 'DELIVERY-RISK CONCENTRATION', 'Senior architect pool', c2.clients, CAST(r.key_person_top_accounts AS INT),
  c2.arr, c2.share_pct, CAST(NULL AS DOUBLE), CAST(NULL AS INT), CAST(NULL AS INT), CAST(NULL AS INT),
  ROUND(c2.share_pct / 100.0, 2), CAST(c2.named AS INT), CAST(NULL AS STRING),
  -- evidence: share of primary architects concentrated on the top accounts
  CAST(c2.share_pct AS DOUBLE),
  CONCAT('of primary architects sit on the top ', CAST(CAST(r.key_person_top_accounts AS INT) AS STRING), ' accounts')
FROM c2 CROSS JOIN r
WHERE c2.share_pct >= r.key_person_min_share_pct
UNION ALL
SELECT 'VPF-03', 'GROWTH OPPORTUNITY', CONCAT(ref.practice, ' → ', c3.target_practices), ref.practice, CAST(NULL AS INT),
  ROUND(c3.savings, -5), ref.blended_margin_pct, CAST(NULL AS DOUBLE), CAST(NULL AS INT),
  CAST(NULL AS INT), CAST(ROUND(c3.savings / tot.annual_rev * 10000) AS INT),
  ROUND(LEAST(1.0, c3.savings / NULLIF(c3.margin_gap_usd, 0)), 2), CAST(NULL AS INT), ref.pyramid_ratio,
  -- evidence: share of the targets' margin gap to the reference practice the pyramid change reaches
  ROUND(LEAST(100.0, 100.0 * c3.savings / NULLIF(c3.margin_gap_usd, 0)), 1),
  CONCAT('of the margin gap to ', ref.practice, ' is reachable through the staffing pyramid')
FROM ref CROSS JOIN c3 CROSS JOIN tot
WHERE c3.n_targets > 0;

-- Per-account / per-practice evidence behind each VP finding (agent + Genie
-- read this to "open the investigation" without re-deriving anything).
CREATE OR REFRESH MATERIALIZED VIEW gold_vp_finding_evidence AS
SELECT 'VPF-01' AS finding_id, client_name AS subject, practice,
  effort_growth_pct, revenue_change_pct, ROUND(annual_leak_usd) AS annual_leak_usd,
  renewal_in_days, renews_within_horizon,
  CAST(NULL AS INT) AS primary_architects, CAST(NULL AS DOUBLE) AS arr_usd, CAST(NULL AS BOOLEAN) AS named_resource_clause,
  CAST(NULL AS DOUBLE) AS margin_pct, CAST(NULL AS STRING) AS pyramid_ratio,
  CAST(NULL AS DOUBLE) AS senior_share_pct, CAST(NULL AS DOUBLE) AS fixed_fee_share_pct
FROM gold_scope_creep_engagements
UNION ALL
SELECT 'VPF-02', k.client_name, c.practice, NULL, NULL, NULL, k.renewal_in_days,
  k.renewal_in_days <= (SELECT renewal_risk_horizon_days FROM gold_detection_rules),
  CAST(a.n AS INT), k.arr_usd, k.named_resource_clause, NULL, NULL, NULL, NULL
FROM (SELECT client_id, COUNT(*) AS n, ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) AS rn
      FROM silver_architect_assignments WHERE is_primary GROUP BY client_id) a
JOIN silver_contract k USING (client_id) JOIN silver_client c USING (client_id)
WHERE a.rn <= (SELECT key_person_top_accounts FROM gold_detection_rules)
UNION ALL
SELECT 'VPF-03', practice, practice, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
  margin_pct, pyramid_ratio, senior_share_pct, fixed_fee_share_pct
FROM gold_practice_insight_flags
WHERE is_reference OR is_declining;

-- ─────────────────────────────────────────────────────────────────────────
-- Insight flags: every qualitative conclusion the app states about practices
-- and the portfolio is a boolean here, decided by gold_detection_rules.
-- ai_query narration (gold_insights) may only assert flags that are TRUE.
-- ─────────────────────────────────────────────────────────────────────────
CREATE OR REFRESH MATERIALIZED VIEW gold_practice_insight_flags AS
WITH r AS (SELECT * FROM gold_detection_rules),
v AS (SELECT blended_margin_pct AS portfolio_margin_pct FROM gold_vp_kpis),
p AS (
  SELECT pr.*,
    100.0 * pr.senior / NULLIF(pr.junior + pr.mid + pr.senior, 0)         AS senior_share_pct,
    100.0 * pr.fixed_fee_engagements / NULLIF(pr.engagements, 0)          AS fixed_fee_share_pct,
    100.0 * pr.revenue_usd / SUM(pr.revenue_usd) OVER ()                  AS revenue_share_pct,
    100.0 * pr.arr_at_risk_usd / NULLIF(SUM(pr.arr_at_risk_usd) OVER (), 0) AS arr_at_risk_share_pct,
    RANK() OVER (ORDER BY pr.q3_margin_pct DESC)           AS margin_rank,
    RANK() OVER (ORDER BY pr.margin_delta_bps_vs_q1 ASC)   AS decline_rank,
    RANK() OVER (ORDER BY pr.revenue_usd DESC)             AS revenue_rank,
    RANK() OVER (ORDER BY pr.arr_at_risk_usd DESC)         AS arr_risk_rank
  FROM gold_practice_rollup pr
)
SELECT p.practice, p.baseline_quarter, p.current_quarter,
  ROUND(p.q3_margin_pct, 1) AS margin_pct, ROUND(p.q1_margin_pct, 1) AS baseline_margin_pct,
  p.margin_delta_bps_vs_q1, v.portfolio_margin_pct,
  ROUND(p.revenue_share_pct, 1) AS revenue_share_pct,
  p.arr_at_risk_usd, ROUND(p.arr_at_risk_share_pct, 1) AS arr_at_risk_share_pct,
  ROUND(p.senior_share_pct, 1) AS senior_share_pct, ROUND(p.fixed_fee_share_pct, 1) AS fixed_fee_share_pct,
  p.avg_scope_creep_pct, p.pyramid_ratio,
  -- flags
  (p.margin_rank = 1)                                                   AS is_top_margin,
  (p.q3_margin_pct > v.portfolio_margin_pct)                            AS is_above_portfolio,
  (p.margin_rank = 1 AND p.q3_margin_pct > v.portfolio_margin_pct)      AS is_reference,
  (ABS(p.margin_delta_bps_vs_q1) < r.practice_stable_bps)               AS is_stable,
  (p.margin_delta_bps_vs_q1 <= -r.practice_stable_bps)                  AS is_declining,
  (p.margin_delta_bps_vs_q1 >= r.practice_stable_bps)                   AS is_improving,
  (p.decline_rank = 1 AND p.margin_delta_bps_vs_q1 <= -r.practice_stable_bps) AS is_steepest_decline,
  (p.revenue_rank = 1)                                                  AS is_largest_practice,
  (p.avg_scope_creep_pct >= r.repricing_overdue_scope_creep_pct)        AS is_repricing_overdue,
  (p.senior_share_pct >= r.top_heavy_senior_share_pct)                  AS is_top_heavy,
  (p.arr_risk_rank = 1 AND p.arr_at_risk_usd > 0)                       AS is_largest_arr_risk
FROM p CROSS JOIN r CROSS JOIN v;

CREATE OR REFRESH MATERIALIZED VIEW gold_portfolio_insight_flags AS
WITH r AS (SELECT * FROM gold_detection_rules),
f AS (SELECT * FROM gold_practice_insight_flags),
d AS (
  SELECT COUNT(*) AS practices,
    SUM(CASE WHEN is_declining THEN 1 ELSE 0 END) AS declining_practices,
    ARRAY_JOIN(SORT_ARRAY(COLLECT_LIST(CASE WHEN is_declining THEN practice END)), ', ') AS declining_names,
    ROUND(SUM(CASE WHEN is_declining THEN revenue_share_pct ELSE 0 END), 1) AS declining_revenue_share_pct,
    ROUND(SUM(CASE WHEN is_declining THEN arr_at_risk_share_pct ELSE 0 END), 1) AS declining_arr_risk_share_pct,
    MAX(CASE WHEN is_reference THEN practice END) AS reference_practice,
    MAX(CASE WHEN is_reference THEN fixed_fee_share_pct END) AS reference_fixed_fee_share_pct,
    MAX(CASE WHEN is_steepest_decline THEN practice END) AS steepest_decline_practice
  FROM f
),
lever AS (
  SELECT MAX_BY(finding_id, impact_bps_high) AS largest_lever_finding_id,
         MAX(impact_bps_high) AS largest_lever_bps
  FROM gold_vp_findings_facts WHERE impact_bps_high IS NOT NULL
),
k AS (SELECT * FROM gold_vp_kpis)
SELECT k.current_quarter, k.baseline_quarter,
  k.blended_margin_pct, k.margin_delta_bps_vs_q1,
  d.*, lever.*,
  (k.margin_delta_bps_vs_q1 <= -r.practice_stable_bps)                                AS is_margin_declining,
  (d.declining_practices > 0
     AND d.declining_practices <= r.concentrated_decline_max_practice_share * d.practices) AS decline_is_concentrated,
  (d.reference_practice IS NOT NULL)                                                  AS has_reference_practice,
  (lever.largest_lever_finding_id = 'VPF-03')                                         AS standardization_is_largest_lever
FROM k CROSS JOIN d CROSS JOIN lever CROSS JOIN r;
