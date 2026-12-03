-- Gold layer: aggregates for dashboard / Genie / app. Everything is computed
-- from silver facts + contract/engagement terms. All windows are relative to
-- the scan clock (silver_scan_metadata.as_of_ts).

-- Canonical daily grain (mv_service metric view sits over this).
CREATE OR REFRESH MATERIALIZED VIEW gold_incident_daily AS
SELECT
  created_date                          AS date,
  client_name, practice, domain, category, region, priority,
  COUNT(*)                              AS incident_count,
  SUM(handoff_count)                    AS handoff_sum,
  SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END) AS resolved_count,
  SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END)          AS fcr_count,
  SUM(mttr_hours)                       AS mttr_hours_sum,
  SUM(CASE WHEN status='open' THEN 1 ELSE 0 END)     AS open_backlog,
  SUM(CASE WHEN sla_breached THEN 1 ELSE 0 END)      AS breach_count,
  SUM(service_credit_usd)               AS credits_usd,
  SUM(CASE WHEN is_mistriaged THEN 1 ELSE 0 END)     AS mistriaged_count,
  SUM(CASE WHEN status='resolved' THEN mttr_hours ELSE 0 END) AS resolved_mttr_hours_sum,
  SUM(CASE WHEN kb_article_used THEN 1 ELSE 0 END)   AS kb_used_count,
  SUM(CASE WHEN auto_resolved THEN 1 ELSE 0 END)     AS auto_resolved_count,
  SUM(CASE WHEN reopened_flag THEN 1 ELSE 0 END)     AS reopened_count,
  SUM(CASE WHEN is_payments THEN 1 ELSE 0 END)       AS payments_count,
  MAX(CAST(is_affected AS INT)) = 1                  AS is_affected
FROM silver_incidents
GROUP BY ALL;

-- Hero divergence: handoffs/incident per week, affected vs cohort (payments only).
CREATE OR REFRESH MATERIALIZED VIEW gold_handoff_weekly AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
wk AS (
  SELECT created_week AS week, client_name, is_affected,
         SUM(handoff_count) AS handoff_sum, COUNT(*) AS incident_count
  FROM silver_incidents
  WHERE is_payments
  GROUP BY created_week, client_name, is_affected
),
cohort AS (
  SELECT week, PERCENTILE(handoff_sum/incident_count, 0.5) AS cohort_median_handoffs
  FROM wk WHERE is_affected = FALSE GROUP BY week
)
SELECT w.week, w.client_name, w.is_affected,
  ROUND(w.handoff_sum / w.incident_count, 3) AS handoffs_per_incident,
  w.incident_count,
  ROUND(c.cohort_median_handoffs, 3)         AS cohort_median_handoffs,
  w.handoff_sum,
  (w.week = DATE_TRUNC('WEEK', ao.as_of_ts)) AS is_partial_week
FROM wk w LEFT JOIN cohort c USING (week) CROSS JOIN ao;

-- P2 SLA breach window: days until the client's rolling health_window_days P2 attainment
-- crosses the MSA critical-failure floor at the breach_trend_lag_days trend.
CREATE OR REFRESH MATERIALIZED VIEW gold_sla_breach_window AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
w AS (
  SELECT i.client_id, i.client_name,
    SUM(CASE WHEN i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) THEN 1 ELSE 0 END) AS p2_now,
    SUM(CASE WHEN i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) AND i.sla_breached THEN 1 ELSE 0 END) AS br_now,
    SUM(CASE WHEN i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) - MAKE_DT_INTERVAL((SELECT breach_trend_lag_days FROM gold_detection_rules))
              AND i.created_ts <= ao.as_of_ts - MAKE_DT_INTERVAL((SELECT breach_trend_lag_days FROM gold_detection_rules)) THEN 1 ELSE 0 END) AS p2_prior,
    SUM(CASE WHEN i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) - MAKE_DT_INTERVAL((SELECT breach_trend_lag_days FROM gold_detection_rules))
              AND i.created_ts <= ao.as_of_ts - MAKE_DT_INTERVAL((SELECT breach_trend_lag_days FROM gold_detection_rules)) AND i.sla_breached THEN 1 ELSE 0 END) AS br_prior
  FROM silver_incidents i CROSS JOIN ao
  WHERE i.priority = CONCAT('P', CAST((SELECT sla_tracked_priority FROM gold_detection_rules) AS STRING))
  GROUP BY i.client_id, i.client_name
),
a AS (
  SELECT w.*, k.sla_target_pct, k.sla_critical_floor_pct,
    100.0 * (1 - br_now / p2_now)     AS att_now,
    100.0 * (1 - br_prior / p2_prior) AS att_14d_ago
  FROM w JOIN silver_contract k USING (client_id)
)
SELECT client_id, client_name,
  CONCAT('P', CAST((SELECT sla_tracked_priority FROM gold_detection_rules) AS STRING)) AS sla_priority,
  p2_now AS p2_incidents_30d, br_now AS p2_breaches_30d,
  ROUND(att_now, 1) AS p2_attainment_pct, ROUND(att_14d_ago, 1) AS p2_attainment_14d_ago_pct,
  sla_target_pct, sla_critical_floor_pct,
  ROUND((att_now - att_14d_ago) / (SELECT breach_trend_lag_days FROM gold_detection_rules), 3) AS attainment_slope_pts_per_day,
  CASE WHEN att_now > sla_critical_floor_pct AND att_now < att_14d_ago
        AND (att_now - sla_critical_floor_pct) / ((att_14d_ago - att_now) / (SELECT breach_trend_lag_days FROM gold_detection_rules)) <= (SELECT breach_window_max_days FROM gold_detection_rules)
       THEN CAST(ROUND((att_now - sla_critical_floor_pct) / ((att_14d_ago - att_now) / (SELECT breach_trend_lag_days FROM gold_detection_rules))) AS INT) END
    AS breach_window_days,
  GREATEST(CAST(FLOOR(p2_now * (1 - sla_critical_floor_pct / 100.0)) AS INT) - br_now, 0)
    AS breaches_remaining_before_floor,
  (att_now <= sla_critical_floor_pct) AS below_floor
FROM a;

-- Computed client health for the current window and the window ending one
-- quarter ago (same definition), so status changes are measurable.
CREATE OR REFRESH MATERIALIZED VIEW gold_client_health_snapshot AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
win AS (
  SELECT 'current' AS snapshot, as_of_ts AS window_end FROM ao
  UNION ALL SELECT 'prior_quarter', as_of_ts - INTERVAL 91 DAYS FROM ao
),
inc AS (
  SELECT w.snapshot, i.client_id,
    COUNT(*) AS incidents, SUM(i.handoff_count) AS handoffs,
    SUM(CASE WHEN i.status='resolved' THEN 1 ELSE 0 END) AS resolved,
    SUM(CASE WHEN i.fcr_flag THEN 1 ELSE 0 END) AS fcr,
    SUM(CASE WHEN i.sla_breached THEN 1 ELSE 0 END) AS breaches,
    SUM(CASE WHEN i.is_payments THEN i.handoff_count END) / NULLIF(SUM(CASE WHEN i.is_payments THEN 1 END),0) AS payments_hpi
  FROM silver_incidents i JOIN win w
    ON i.created_ts > w.window_end - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) AND i.created_ts <= w.window_end
  GROUP BY w.snapshot, i.client_id
),
med AS (
  SELECT n.snapshot, c.practice, PERCENTILE(n.payments_hpi, 0.5) AS med_hpi
  FROM inc n JOIN silver_client c USING (client_id) WHERE n.payments_hpi IS NOT NULL
  GROUP BY n.snapshot, c.practice
),
csat AS (
  SELECT w.snapshot, x.client_id,
    AVG(CASE WHEN x.interaction_ts >  w.window_end - MAKE_DT_INTERVAL((SELECT csat_recent_days FROM gold_detection_rules)) THEN x.csat_score END) AS csat_recent,
    AVG(CASE WHEN x.interaction_ts <= w.window_end - MAKE_DT_INTERVAL((SELECT csat_recent_days FROM gold_detection_rules)) THEN x.csat_score END) AS csat_baseline
  FROM silver_interactions x JOIN win w
    ON x.interaction_ts > w.window_end - MAKE_DT_INTERVAL((SELECT csat_lookback_days FROM gold_detection_rules)) AND x.interaction_ts <= w.window_end
  GROUP BY w.snapshot, x.client_id
),
util AS (
  SELECT w.snapshot, u.client_id,
    SUM(CASE WHEN u.utilization_pct > (SELECT over_utilization_pct FROM gold_detection_rules) THEN 1 ELSE 0 END) AS over_utilized
  FROM silver_analyst_utilization_weekly u JOIN win w
    ON u.week = CAST(DATE_TRUNC('WEEK', w.window_end - INTERVAL 7 DAYS) AS DATE)
  GROUP BY w.snapshot, u.client_id
),
m AS (
  SELECT n.snapshot, c.client_id, c.client_name, c.practice,
    100.0 * (1 - n.breaches / n.incidents) AS sla_pct,
    100.0 * n.fcr / NULLIF(n.resolved, 0)  AS fcr_pct,
    n.handoffs / n.incidents               AS hpi,
    COALESCE(n.payments_hpi >= md.med_hpi + (SELECT handoff_divergence_threshold FROM gold_detection_rules), FALSE) AS is_affected,
    cs.csat_recent - cs.csat_baseline      AS csat_drift,
    COALESCE(u.over_utilized, 0)           AS over_utilized,
    k.sla_target_pct, k.fcr_target_pct
  FROM inc n
  JOIN silver_client c USING (client_id)
  JOIN silver_contract k USING (client_id)
  LEFT JOIN med md ON md.snapshot = n.snapshot AND md.practice = c.practice
  LEFT JOIN csat cs ON cs.snapshot = n.snapshot AND cs.client_id = n.client_id
  LEFT JOIN util u  ON u.snapshot = n.snapshot AND u.client_id = n.client_id
),
r AS (
  SELECT m.*,
    (sla_pct < sla_target_pct OR fcr_pct < fcr_target_pct - (SELECT watch_fcr_gap_pts FROM gold_detection_rules)
       OR over_utilized >= (SELECT over_utilized_analysts_min FROM gold_detection_rules) OR csat_drift <= (SELECT csat_drift_threshold FROM gold_detection_rules)) AS watch_signal,
    RANK() OVER (PARTITION BY snapshot, practice ORDER BY hpi) AS hpi_rank,
    PERCENTILE(hpi, 0.5) OVER (PARTITION BY snapshot, practice) AS practice_med_hpi
  FROM m
)
SELECT r.snapshot, r.client_id, r.client_name, r.practice,
  ROUND(r.sla_pct,1) AS sla_attainment_pct, ROUND(r.fcr_pct,1) AS fcr_pct,
  ROUND(r.hpi,2) AS handoffs_per_incident, ROUND(r.csat_drift,2) AS csat_drift,
  r.over_utilized AS over_utilized_analysts, r.is_affected,
  b.breach_window_days,
  CASE
    WHEN r.is_affected OR b.breach_window_days IS NOT NULL THEN 'at_risk'
    WHEN r.watch_signal THEN 'watch'
    WHEN r.hpi_rank = 1 AND r.hpi <= (SELECT benchmark_hpi_ratio FROM gold_detection_rules) * r.practice_med_hpi THEN 'benchmark'
    ELSE 'healthy' END AS health_status
FROM r
LEFT JOIN gold_sla_breach_window b ON b.client_id = r.client_id AND r.snapshot = 'current';

-- Per-client current snapshot (trailing 30d) joined to contract targets
-- and the owning client manager.
CREATE OR REFRESH MATERIALIZED VIEW gold_client_scorecard AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
base AS (
  SELECT i.client_name, i.client_id, i.practice, i.tier, i.region, i.is_affected,
    COUNT(*)                                           AS incidents,
    SUM(i.handoff_count)                               AS handoffs,
    SUM(CASE WHEN i.status='resolved' THEN 1 ELSE 0 END) AS resolved,
    SUM(CASE WHEN i.fcr_flag THEN 1 ELSE 0 END)        AS fcr,
    SUM(CASE WHEN i.sla_breached THEN 1 ELSE 0 END)    AS breaches,
    SUM(i.service_credit_usd)                          AS credits,
    SUM(CASE WHEN i.status='resolved' THEN i.mttr_hours END) AS mttr_sum,
    SUM(CASE WHEN i.status='open' THEN 1 ELSE 0 END)   AS open_backlog_actual
  FROM silver_incidents i CROSS JOIN ao
  WHERE i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules))
  GROUP BY i.client_name, i.client_id, i.practice, i.tier, i.region, i.is_affected
),
csat AS (
  SELECT x.client_name, AVG(x.csat_score) AS avg_csat FROM silver_interactions x CROSS JOIN ao
  WHERE x.interaction_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT health_window_days FROM gold_detection_rules)) GROUP BY x.client_name
),
util AS (
  SELECT client_name, AVG(utilization_pct) AS avg_util,
         SUM(CASE WHEN is_over_utilized THEN 1 ELSE 0 END) AS over_utilized
  FROM silver_analysts GROUP BY client_name
),
-- Each client's blended analyst rate: its own staff mix priced at the rate card.
rate AS (
  SELECT a.client_name, AVG(rc.cost_per_hour_usd) AS blended_rate
  FROM silver_analysts a JOIN silver_rate_card rc ON rc.seniority = a.seniority
  GROUP BY a.client_name
),
-- Briefing backlog trend: open backlog in the latest complete week vs
-- briefing_trend_weeks earlier (rules registry), per client.
lw AS (SELECT MAX(week) AS wk FROM gold_kpi_trend WHERE scope_type = 'client' AND is_complete),
trend AS (
  SELECT t.scope_name AS client_name,
    MAX(CASE WHEN t.week = lw.wk THEN t.open_backlog END)                                 AS backlog_trend_now,
    MAX(CASE WHEN DATEDIFF(lw.wk, t.week) = 7 * r.briefing_trend_weeks THEN t.open_backlog END) AS backlog_trend_base,
    MAX(r.briefing_trend_weeks)                                                             AS backlog_trend_weeks
  FROM gold_kpi_trend t CROSS JOIN lw CROSS JOIN gold_detection_rules r
  WHERE t.scope_type = 'client'
  GROUP BY t.scope_name
)
SELECT
  b.client_name, b.client_id, b.practice, b.tier, b.region, b.is_affected,
  ROUND(100.0 * (1 - b.breaches / b.incidents), 1)       AS sla_attainment_pct,
  b.open_backlog_actual                                  AS open_backlog,
  ROUND(100.0 * b.fcr / b.resolved, 1)                   AS fcr_pct,
  ROUND(cs.avg_csat, 2)                                  AS avg_csat,
  ROUND(u.avg_util, 1)                                   AS avg_utilization_pct,
  -- modelled cost-to-serve: credits + handoff rework = handoffs × handoff_effort_hours
  -- (labelled planning assumption) × the client's blended analyst rate (rate card × staff mix)
  ROUND(b.credits + b.handoffs * (SELECT handoff_effort_hours FROM gold_detection_rules) * rt.blended_rate, 0) AS cost_to_serve_usd,
  ROUND(b.handoffs / b.incidents, 2)                     AS handoffs_per_incident,
  ROUND(b.mttr_sum / NULLIF(b.resolved, 0), 1)           AS dwell_hours,
  ROUND(b.credits, 0)                                    AS credits_exposed_usd,
  k.sla_target_pct, k.fcr_target_pct, k.dwell_target_hours,
  k.credit_p2_usd, k.margin_target_pct, k.change_window_rule,
  k.named_resource_clause, k.arr_usd, k.renewal_in_days, k.msa_id,
  m.manager_name, m.manager_email,
  h.health_status,
  bw.breach_window_days,
  -- additive columns
  b.incidents AS incidents_30d, b.resolved AS resolved_30d, b.breaches AS breaches_30d,
  u.over_utilized AS over_utilized_analysts,
  h.csat_drift,
  hp.health_status AS prior_quarter_health_status,
  k.sla_critical_floor_pct,
  bw.p2_attainment_pct, bw.breaches_remaining_before_floor,
  ROUND((b.credits + b.handoffs * (SELECT handoff_effort_hours FROM gold_detection_rules) * rt.blended_rate) / NULLIF(b.incidents, 0), 2) AS cost_per_ticket_usd,
  tr.backlog_trend_now, tr.backlog_trend_base, tr.backlog_trend_weeks
FROM base b
LEFT JOIN rate rt USING (client_name)
LEFT JOIN trend tr USING (client_name)
LEFT JOIN csat cs USING (client_name)
LEFT JOIN util u USING (client_name)
LEFT JOIN silver_contract k ON k.client_id = b.client_id
LEFT JOIN silver_client_manager m ON m.client_id = b.client_id
LEFT JOIN gold_client_health_snapshot h  ON h.client_id = b.client_id AND h.snapshot = 'current'
LEFT JOIN gold_client_health_snapshot hp ON hp.client_id = b.client_id AND hp.snapshot = 'prior_quarter'
LEFT JOIN gold_sla_breach_window bw ON bw.client_id = b.client_id;

-- Cohort reference lines by week (complete weeks only).
CREATE OR REFRESH MATERIALIZED VIEW gold_cohort_benchmark AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata)
SELECT i.created_week AS week,
  ROUND(SUM(i.handoff_count) / COUNT(*), 3) AS cohort_handoffs_per_incident,
  ROUND(100.0 * SUM(CASE WHEN i.fcr_flag THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN i.status='resolved' THEN 1 ELSE 0 END),0), 1) AS cohort_fcr_pct,
  ROUND(SUM(CASE WHEN i.status='resolved' THEN i.mttr_hours END)
        / NULLIF(SUM(CASE WHEN i.status='resolved' THEN 1 ELSE 0 END),0), 2) AS cohort_mttr_hours
FROM silver_incidents i CROSS JOIN ao
WHERE i.is_affected = FALSE AND i.created_week < DATE_TRUNC('WEEK', ao.as_of_ts)
GROUP BY i.created_week;

-- Weekly KPI trend at portfolio / practice / client scope. Backlog is a true
-- point-in-time snapshot at each week end (created <= week_end < resolved).
CREATE OR REFRESH MATERIALIZED VIEW gold_kpi_trend AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
weeks AS (
  SELECT DISTINCT i.created_week AS week,
         LEAST(i.created_week + INTERVAL 7 DAYS, ao.as_of_ts) AS week_end,
         i.created_week < DATE_TRUNC('WEEK', ao.as_of_ts) AS is_complete
  FROM silver_incidents i CROSS JOIN ao
),
flow AS (
  SELECT created_week AS week, client_name, practice,
    COUNT(*) AS incidents, SUM(handoff_count) AS handoffs,
    SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END) AS resolved,
    SUM(CASE WHEN fcr_flag THEN 1 ELSE 0 END) AS fcr,
    SUM(CASE WHEN sla_breached THEN 1 ELSE 0 END) AS breaches,
    SUM(service_credit_usd) AS credits,
    SUM(CASE WHEN status='resolved' THEN mttr_hours END) AS mttr_sum,
    SUM(CASE WHEN is_payments THEN 1 ELSE 0 END) AS payments_incidents,
    SUM(CASE WHEN is_payments THEN handoff_count ELSE 0 END) AS payments_handoffs,
    SUM(CASE WHEN is_mistriaged THEN 1 ELSE 0 END) AS mistriaged
  FROM silver_incidents GROUP BY created_week, client_name, practice
),
backlog AS (
  SELECT w.week, i.client_name, i.practice, COUNT(*) AS open_backlog
  FROM weeks w JOIN silver_incidents i
    ON i.created_ts <= w.week_end AND (i.resolved_ts IS NULL OR i.resolved_ts > w.week_end)
  GROUP BY w.week, i.client_name, i.practice
),
cw AS (
  SELECT f.*, COALESCE(b.open_backlog, 0) AS open_backlog
  FROM flow f LEFT JOIN backlog b USING (week, client_name, practice)
),
scoped AS (
  SELECT 'client' AS scope_type, client_name AS scope_name, week, incidents, handoffs, resolved, fcr, breaches, credits, mttr_sum, payments_incidents, payments_handoffs, mistriaged, open_backlog FROM cw
  UNION ALL
  SELECT 'practice', practice, week, SUM(incidents), SUM(handoffs), SUM(resolved), SUM(fcr), SUM(breaches), SUM(credits), SUM(mttr_sum), SUM(payments_incidents), SUM(payments_handoffs), SUM(mistriaged), SUM(open_backlog) FROM cw GROUP BY practice, week
  UNION ALL
  SELECT 'portfolio', 'All clients', week, SUM(incidents), SUM(handoffs), SUM(resolved), SUM(fcr), SUM(breaches), SUM(credits), SUM(mttr_sum), SUM(payments_incidents), SUM(payments_handoffs), SUM(mistriaged), SUM(open_backlog) FROM cw GROUP BY week
)
SELECT s.scope_type, s.scope_name, s.week, w.is_complete,
  s.incidents, s.resolved, s.open_backlog, s.breaches, s.credits AS credits_usd, s.mistriaged,
  ROUND(s.handoffs / s.incidents, 2) AS handoffs_per_incident,
  ROUND(s.payments_handoffs / NULLIF(s.payments_incidents, 0), 2) AS payments_handoffs_per_incident,
  ROUND(100.0 * s.fcr / NULLIF(s.resolved, 0), 1) AS fcr_pct,
  ROUND(100.0 * (1 - s.breaches / s.incidents), 1) AS sla_attainment_pct,
  ROUND(s.mttr_sum / NULLIF(s.resolved, 0), 1) AS mttr_hours
FROM scoped s JOIN weeks w USING (week);

-- Client operating-model profile (Benchmarking tiles): intake, tool, queues,
-- KB use, auto-resolution, dominant multi-hop segment path. Trailing signal_window_days.
CREATE OR REFRESH MATERIALIZED VIEW gold_client_ops_profile AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
i AS (SELECT s.* FROM silver_incidents s CROSS JOIN ao WHERE s.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))),
q AS (
  SELECT client_id, COUNT(DISTINCT qn) AS queues_used
  FROM (SELECT client_id, EXPLODE(routing_path) AS qn FROM i)
  GROUP BY client_id
),
p AS (
  SELECT client_id, path, n,
         ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY n DESC) AS rn
  FROM (SELECT client_id, ARRAY_JOIN(routing_path, ' → ') AS path, COUNT(*) AS n
        FROM i WHERE is_payments AND handoff_count >= 2 GROUP BY client_id, ARRAY_JOIN(routing_path, ' → '))
),
agg AS (
  SELECT client_id,
    ROUND(AVG(distinct_queue_count), 2) AS avg_queues_per_incident,
    ROUND(100.0 * AVG(CAST(kb_article_used AS INT)), 1) AS kb_usage_pct,
    ROUND(100.0 * SUM(CASE WHEN auto_resolved THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN priority IN ('P3','P4') AND status='resolved' THEN 1 ELSE 0 END), 0), 1) AS auto_resolve_pct,
    ROUND(SUM(CASE WHEN is_payments THEN handoff_count END) / NULLIF(SUM(CASE WHEN is_payments THEN 1 END), 0), 2) AS payments_handoffs_per_incident,
    ROUND(100.0 * SUM(CASE WHEN is_payments AND fcr_flag THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN is_payments AND status='resolved' THEN 1 ELSE 0 END), 0), 1) AS payments_fcr_pct
  FROM i GROUP BY client_id
)
SELECT c.client_id, c.client_name, c.practice, c.intake_design, c.itsm_tool,
  q.queues_used, a.avg_queues_per_incident, a.kb_usage_pct, a.auto_resolve_pct,
  a.payments_handoffs_per_incident, a.payments_fcr_pct,
  p.path AS top_multi_hop_payments_path
FROM silver_client c
JOIN agg a USING (client_id)
LEFT JOIN q USING (client_id)
LEFT JOIN p ON p.client_id = c.client_id AND p.rn = 1;

-- Practice P&L by quarter.
CREATE OR REFRESH MATERIALIZED VIEW gold_practice_quarterly AS
SELECT practice, quarter,
  SUM(revenue_usd) AS revenue_usd, SUM(delivered_cost_usd) AS delivered_cost_usd,
  SUM(effort_hours) AS effort_hours,
  ROUND(100.0 * (1 - SUM(delivered_cost_usd) / SUM(revenue_usd)), 2) AS margin_pct
FROM silver_engagement_quarterly GROUP BY practice, quarter;

-- VP exec rollup per practice. Margin is revenue-weighted; ARR at renewal
-- risk = ARR of at_risk/watch accounts renewing within 180 days.
CREATE OR REFRESH MATERIALIZED VIEW gold_practice_rollup AS
WITH eng AS (
  SELECT practice,
    SUM(revenue_usd)                            AS revenue_usd,
    SUM(delivered_cost_usd)                     AS delivered_cost_usd,
    ROUND(100.0 * (1 - SUM(delivered_cost_usd)/SUM(revenue_usd)), 1) AS blended_margin_pct,
    COUNT(*)                                    AS engagements,
    SUM(CASE WHEN is_fixed_fee THEN 1 ELSE 0 END) AS fixed_fee_engagements,
    ROUND(AVG(CASE WHEN is_fixed_fee THEN effort_growth_pct END) * 100, 1) AS avg_scope_creep_pct
  FROM silver_engagement GROUP BY practice
),
q AS (
  SELECT practice,
    MAX(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN margin_pct END) AS q1_margin_pct,
    MAX(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN margin_pct END) AS q3_margin_pct
  FROM gold_practice_quarterly GROUP BY practice
),
tgt AS (
  SELECT practice, ROUND(AVG(margin_target_pct),1) AS margin_target_pct,
    SUM(arr_usd) AS practice_arr_usd, COUNT(*) AS accounts
  FROM silver_contract GROUP BY practice
),
risk AS (
  SELECT k.practice, SUM(k.arr_usd) AS arr_at_risk_usd, COUNT(*) AS accounts_at_risk
  FROM silver_contract k
  JOIN gold_client_health_snapshot h ON h.client_id = k.client_id AND h.snapshot = 'current'
  WHERE h.health_status IN ('at_risk','watch') AND k.renewal_in_days <= (SELECT renewal_risk_horizon_days FROM gold_detection_rules)
  GROUP BY k.practice
),
pyr AS (
  SELECT c.practice,
    SUM(CASE WHEN a.seniority='junior' THEN 1 ELSE 0 END) AS junior,
    SUM(CASE WHEN a.seniority='mid' THEN 1 ELSE 0 END)    AS mid,
    SUM(CASE WHEN a.seniority='senior' THEN 1 ELSE 0 END) AS senior,
    COUNT(DISTINCT a.client_id) AS teams
  FROM silver_analysts a JOIN silver_client c ON c.client_id = a.client_id
  GROUP BY c.practice
)
SELECT e.practice,
  e.revenue_usd, e.delivered_cost_usd, e.blended_margin_pct,
  t.margin_target_pct,
  ROUND(e.blended_margin_pct - t.margin_target_pct, 1) AS margin_delta_pct,
  e.engagements, e.fixed_fee_engagements, e.avg_scope_creep_pct,
  t.accounts,
  COALESCE(r.accounts_at_risk, 0)       AS accounts_at_risk,
  COALESCE(r.arr_at_risk_usd, 0)        AS arr_at_risk_usd,
  t.practice_arr_usd,
  p.junior, p.mid, p.senior,
  -- pyramid per account team, senior:mid:junior
  CONCAT(CAST(ROUND(p.senior/p.teams) AS INT),':',CAST(ROUND(p.mid/p.teams) AS INT),':',CAST(ROUND(p.junior/p.teams) AS INT)) AS pyramid_ratio,
  q.q1_margin_pct, q.q3_margin_pct,
  CAST(ROUND((q.q3_margin_pct - q.q1_margin_pct) * 100) AS INT) AS margin_delta_bps_vs_q1,
  fc.fy_q1 AS baseline_quarter, fc.cur_q AS current_quarter
FROM eng e
CROSS JOIN silver_fiscal_calendar fc
LEFT JOIN tgt t USING (practice)
LEFT JOIN risk r USING (practice)
LEFT JOIN pyr p USING (practice)
LEFT JOIN q USING (practice);

-- VP headline KPIs (one row).
CREATE OR REFRESH MATERIALIZED VIEW gold_vp_kpis AS
WITH pq AS (
  SELECT
    100.0 * (1 - SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN delivered_cost_usd END) / SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN revenue_usd END)) AS m_q3,
    100.0 * (1 - SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN delivered_cost_usd END) / SUM(CASE WHEN quarter=(SELECT fy_q1 FROM silver_fiscal_calendar) THEN revenue_usd END)) AS m_q1
  FROM silver_engagement_quarterly
),
risk AS (
  SELECT
    SUM(CASE WHEN h.snapshot='current' THEN k.arr_usd END)       AS arr_now,
    SUM(CASE WHEN h.snapshot='current' THEN 1 END)               AS n_now,
    SUM(CASE WHEN h.snapshot='prior_quarter' THEN k.arr_usd END) AS arr_prior
  FROM silver_contract k JOIN gold_client_health_snapshot h USING (client_id)
  WHERE h.health_status IN ('at_risk','watch') AND k.renewal_in_days <= (SELECT renewal_risk_horizon_days FROM gold_detection_rules)
),
nrr AS (
  SELECT
    100.0 * SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN arr_usd END) / SUM(CASE WHEN quarter=(SELECT cur_q_ly FROM silver_fiscal_calendar) THEN arr_usd END) AS nrr_now,
    100.0 * SUM(CASE WHEN quarter=(SELECT prev_q FROM silver_fiscal_calendar) THEN arr_usd END) / SUM(CASE WHEN quarter=(SELECT prev_q_ly FROM silver_fiscal_calendar) THEN arr_usd END) AS nrr_prior
  FROM silver_arr_quarterly
),
nrr_p AS (
  SELECT practice,
    100.0 * SUM(CASE WHEN quarter=(SELECT cur_q FROM silver_fiscal_calendar) THEN arr_usd END) / SUM(CASE WHEN quarter=(SELECT cur_q_ly FROM silver_fiscal_calendar) THEN arr_usd END)
  - 100.0 * SUM(CASE WHEN quarter=(SELECT prev_q FROM silver_fiscal_calendar) THEN arr_usd END) / SUM(CASE WHEN quarter=(SELECT prev_q_ly FROM silver_fiscal_calendar) THEN arr_usd END) AS d
  FROM silver_arr_quarterly GROUP BY practice
),
steep AS (SELECT MIN_BY(practice, d) AS practice FROM nrr_p),
mw AS (SELECT MAX(week) AS w FROM silver_architect_utilization_weekly),
au AS (
  SELECT
    AVG(CASE WHEN u.week = mw.w THEN u.utilization_pct END) AS util_now,
    AVG(CASE WHEN u.week = DATE_SUB(mw.w, 91) THEN u.utilization_pct END) AS util_prior
  FROM silver_architect_utilization_weekly u CROSS JOIN mw
),
conc AS (
  SELECT client_id, COUNT(*) AS n,
         ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) AS rn
  FROM silver_architect_assignments WHERE is_primary GROUP BY client_id
),
top3 AS (SELECT SUM(n) AS n FROM conc WHERE rn <= (SELECT key_person_top_accounts FROM gold_detection_rules)),
tot AS (SELECT COUNT(DISTINCT architect_id) AS n FROM silver_architect_assignments),
cnt AS (SELECT COUNT(*) AS clients, COUNT(DISTINCT practice) AS practices FROM silver_contract)
SELECT
  ROUND(pq.m_q3, 1) AS blended_margin_pct,
  ROUND(pq.m_q1, 1) AS blended_margin_q1_pct,
  CAST(ROUND((pq.m_q3 - pq.m_q1) * 100) AS INT) AS margin_delta_bps_vs_q1,
  risk.arr_now AS arr_at_renewal_risk_usd,
  risk.n_now   AS accounts_at_renewal_risk,
  risk.arr_prior AS arr_at_renewal_risk_prior_usd,              -- NULL when no prior snapshot (not $0)
  risk.arr_now - risk.arr_prior AS arr_at_risk_change_usd,
  ROUND(nrr.nrr_now, 1)   AS nrr_pct,
  ROUND(nrr.nrr_prior, 1) AS nrr_prior_pct,
  ROUND(nrr.nrr_now - nrr.nrr_prior, 1) AS nrr_delta_pts,
  steep.practice AS nrr_steepest_decline_practice,
  ROUND(au.util_now, 1) AS senior_utilization_pct,
  ROUND(au.util_now - au.util_prior, 1) AS senior_utilization_delta_pts,
  ROUND(100.0 * top3.n / tot.n) AS senior_share_on_top3_accounts_pct,  -- top N = rule key_person_top_accounts (name kept for compatibility)
  (SELECT key_person_top_accounts FROM gold_detection_rules) AS key_person_top_accounts,
  cnt.clients, cnt.practices,
  fc.fy_q1 AS baseline_quarter, fc.cur_q AS current_quarter
FROM silver_fiscal_calendar fc CROSS JOIN pq CROSS JOIN risk CROSS JOIN nrr CROSS JOIN steep CROSS JOIN au
CROSS JOIN top3 CROSS JOIN tot CROSS JOIN cnt;

-- Per-open-incident SLA exposure: hours remaining to breach + credit at risk
-- from the client's contract credit schedule (P1-P4).
CREATE OR REFRESH MATERIALIZED VIEW gold_sla_exposure AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
open_inc AS (
  SELECT i.incident_id, i.client_id, i.client_name, i.practice, i.priority,
         i.created_ts, i.sla_target_hours, i.is_payments, i.handoff_count,
         (unix_timestamp(ao.as_of_ts) - unix_timestamp(i.created_ts))/3600.0 AS age_hours
  FROM silver_incidents i CROSS JOIN ao
  WHERE i.status = 'open'
)
SELECT o.incident_id, o.client_id, o.client_name, o.practice, o.priority,
  o.is_payments, o.handoff_count,
  ROUND(o.age_hours, 1)                                   AS age_hours,
  o.sla_target_hours,
  ROUND(o.sla_target_hours - o.age_hours, 1)              AS hours_to_breach,
  (o.age_hours > o.sla_target_hours)                      AS already_breached,
  CASE o.priority
    WHEN 'P1' THEN k.credit_p1_usd
    WHEN 'P2' THEN k.credit_p2_usd
    WHEN 'P3' THEN k.credit_p3_usd
    ELSE k.credit_p4_usd END                              AS credit_at_risk_usd
FROM open_inc o
LEFT JOIN silver_contract k ON k.client_id = o.client_id;
