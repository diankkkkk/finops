-- Silver layer: typed facts from raw parquet. Nothing story-specific is read
-- from the generator: handoffs, mis-triage and the affected flag are COMPUTED
-- from the activity stream and incident behaviour. Every time window is
-- measured from the scan clock (silver_scan_metadata.as_of_ts).

CREATE OR REFRESH MATERIALIZED VIEW silver_scan_metadata AS
SELECT CAST(as_of_ts AS TIMESTAMP) AS as_of_ts,
       CAST(as_of_ts AS DATE)      AS as_of_date,
       CAST(migration_go_live_date AS DATE) AS migration_go_live_date,
       current_quarter
FROM read_files('${raw_root}/scan_metadata', format => 'parquet');

-- Fiscal calendar derived from the scan clock's quarter (e.g. 'FY26 Q3'):
-- current, first-of-year, prior, and the same two quarters a year earlier.
CREATE OR REFRESH MATERIALIZED VIEW silver_fiscal_calendar AS
WITH p AS (
  SELECT current_quarter,
    CAST(SUBSTR(current_quarter, 3, 2) AS INT) AS fy,
    CAST(RIGHT(current_quarter, 1) AS INT)     AS q
  FROM silver_scan_metadata
),
f AS (SELECT *, CASE WHEN q = 1 THEN fy - 1 ELSE fy END AS pfy, CASE WHEN q = 1 THEN 4 ELSE q - 1 END AS pq FROM p)
SELECT
  current_quarter                                   AS cur_q,
  CONCAT('FY', LPAD(fy, 2, '0'), ' Q1')             AS fy_q1,
  CONCAT('FY', LPAD(pfy, 2, '0'), ' Q', pq)         AS prev_q,
  CONCAT('FY', LPAD(fy - 1, 2, '0'), ' Q', q)       AS cur_q_ly,
  CONCAT('FY', LPAD(pfy - 1, 2, '0'), ' Q', pq)     AS prev_q_ly
FROM f;

-- Per-incident routing facts derived from the queue-transition events.
CREATE OR REFRESH MATERIALIZED VIEW silver_incident_routing AS
WITH acts AS (
  -- touches dated after the scan clock are not visible yet (live mode appends
  -- an incident's full path on creation; demo data has none → no-op)
  SELECT incident_id, seq, queue
  FROM read_files('${raw_root}/incident_activity', format => 'parquet')
  WHERE CAST(entered_ts AS TIMESTAMP) <= (SELECT as_of_ts FROM silver_scan_metadata)
)
SELECT incident_id,
  COUNT(*)                                        AS touch_count,
  GREATEST(COUNT(*) - 1, 0)                       AS handoff_count,
  MAX(CASE WHEN seq = 0 THEN queue END)           AS first_queue,
  COUNT(DISTINCT queue)                           AS distinct_queue_count,
  TRANSFORM(ARRAY_SORT(COLLECT_LIST(STRUCT(seq, queue))), x -> x.queue) AS routing_path
FROM acts
GROUP BY incident_id;

-- Client master + operating-model attributes (no story role).
CREATE OR REFRESH MATERIALIZED VIEW silver_client AS
SELECT client_id, client_name, practice, CAST(tier AS INT) AS tier, region,
       intake_design, itsm_tool
FROM read_files('${raw_root}/clients', format => 'parquet');

-- Incidents with routing + client attributes, before the affected flag.
CREATE OR REFRESH MATERIALIZED VIEW silver_incidents_core AS
SELECT
  i.incident_id, i.client_id, i.client_name, i.practice, i.region, i.domain, i.category,
  i.priority,
  r.first_queue                              AS queue,
  r.routing_path, r.distinct_queue_count,
  CAST(i.created_ts AS TIMESTAMP)  AS created_ts,
  CAST(i.resolved_ts AS TIMESTAMP) AS resolved_ts,
  CAST(i.created_ts AS DATE)       AS created_date,
  DATE_TRUNC('WEEK', i.created_ts) AS created_week,
  HOUR(CAST(i.created_ts AS TIMESTAMP)) AS created_hour,
  i.mttr_hours,
  COALESCE(r.handoff_count, 0)               AS handoff_count,
  -- FCR is a resolved-incident outcome only
  (i.status = 'resolved' AND i.fcr_flag)     AS fcr_flag,
  i.reopened_flag,
  i.sla_target_hours, i.sla_breached, i.service_credit_usd, i.status,
  i.is_payments,
  -- mis-triage is DERIVED: a payments incident that first landed in the
  -- generalist tier-1 queue and bounced ≥ mistriage_min_handoffs times (rules registry).
  (i.is_payments AND r.first_queue = (SELECT intake_queue FROM silver_focus_segment) AND COALESCE(r.handoff_count,0) >= (SELECT mistriage_min_handoffs FROM gold_detection_rules)) AS is_mistriaged,
  i.resolution_note, i.kb_article_used, i.auto_resolved,
  c.tier, c.intake_design, c.itsm_tool
FROM (
  -- latest version per incident: live mode appends a 'resolved' row when an
  -- open incident closes (append-only CDC). Demo ids are unique → no-op.
  SELECT * FROM read_files('${raw_root}/incidents', format => 'parquet')
  WHERE CAST(created_ts AS TIMESTAMP) <= (SELECT as_of_ts FROM silver_scan_metadata)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY incident_id ORDER BY (status = 'resolved') DESC) = 1
) i
LEFT JOIN silver_incident_routing r USING (incident_id)
LEFT JOIN silver_client c USING (client_id);

-- COMPUTED affected flag: a client whose payments handoff rate over the
-- trailing signal_window_days sits ≥ handoff_divergence_threshold above its practice's median client.
CREATE OR REFRESH MATERIALIZED VIEW silver_client_signal AS
WITH ao AS (SELECT as_of_ts FROM silver_scan_metadata),
pc AS (
  SELECT i.client_id, i.practice,
    COUNT(*) AS payments_incidents_28d,
    SUM(i.handoff_count) / COUNT(*) AS payments_hpi_28d
  FROM silver_incidents_core i CROSS JOIN ao
  WHERE i.is_payments AND i.created_ts > ao.as_of_ts - MAKE_DT_INTERVAL((SELECT signal_window_days FROM gold_detection_rules))
  GROUP BY i.client_id, i.practice
),
med AS (SELECT practice, PERCENTILE(payments_hpi_28d, 0.5) AS practice_median_hpi FROM pc GROUP BY practice)
SELECT c.client_id, c.client_name, c.practice,
  ROUND(pc.payments_hpi_28d, 3) AS payments_hpi_28d,
  pc.payments_incidents_28d,
  ROUND(m.practice_median_hpi, 3) AS practice_median_hpi,
  COALESCE(pc.payments_incidents_28d >= (SELECT affected_min_payments_incidents FROM gold_detection_rules)
           AND pc.payments_hpi_28d >= m.practice_median_hpi + (SELECT handoff_divergence_threshold FROM gold_detection_rules), FALSE) AS is_affected
FROM silver_client c
LEFT JOIN pc USING (client_id)
LEFT JOIN med m ON m.practice = c.practice;

CREATE OR REFRESH MATERIALIZED VIEW silver_incidents
(
  CONSTRAINT valid_handoffs EXPECT (handoff_count >= 0),
  CONSTRAINT valid_priority EXPECT (priority IN ('P1','P2','P3','P4')),
  CONSTRAINT fcr_only_resolved EXPECT (NOT fcr_flag OR status = 'resolved')
)
CLUSTER BY (created_date)
AS
SELECT i.*, s.is_affected,
  (i.status = 'open' AND i.priority = CONCAT('P', CAST((SELECT sla_tracked_priority FROM gold_detection_rules) AS STRING)) AND i.is_payments) AS is_open_breach_risk
FROM silver_incidents_core i
LEFT JOIN silver_client_signal s USING (client_id);

CREATE OR REFRESH MATERIALIZED VIEW silver_interactions
CLUSTER BY (interaction_date)
AS
SELECT interaction_id, incident_id, client_id, client_name, channel,
  CAST(csat_score AS INT) AS csat_score,
  CAST(interaction_ts AS TIMESTAMP) AS interaction_ts,
  CAST(interaction_ts AS DATE) AS interaction_date
FROM read_files('${raw_root}/interactions', format => 'parquet')
WHERE CAST(interaction_ts AS TIMESTAMP) <= (SELECT as_of_ts FROM silver_scan_metadata);

-- Weekly utilization history per analyst.
CREATE OR REFRESH MATERIALIZED VIEW silver_analyst_utilization_weekly AS
SELECT analyst_id, client_id, CAST(week AS DATE) AS week,
       CAST(utilization_pct AS DOUBLE) AS utilization_pct
FROM read_files('${raw_root}/analyst_utilization_weekly', format => 'parquet');

-- Analyst roster; utilization = latest week of the history.
CREATE OR REFRESH MATERIALIZED VIEW silver_analysts AS
WITH latest AS (
  SELECT analyst_id, MAX_BY(utilization_pct, week) AS utilization_pct
  FROM silver_analyst_utilization_weekly GROUP BY analyst_id
)
SELECT a.analyst_id, a.client_id, a.client_name, a.name, a.seniority, a.skill, a.shift_window,
  l.utilization_pct, (l.utilization_pct > (SELECT over_utilization_pct FROM gold_detection_rules)) AS is_over_utilized
FROM read_files('${raw_root}/analysts', format => 'parquet') a
LEFT JOIN latest l USING (analyst_id);

-- Portfolio senior architects, their account allocation and utilization.
CREATE OR REFRESH MATERIALIZED VIEW silver_architect_assignments AS
SELECT a.architect_id, r.name, r.home_practice, a.client_id, c.client_name,
       CAST(a.allocation_pct AS DOUBLE) AS allocation_pct, a.is_primary
FROM read_files('${raw_root}/architect_assignments', format => 'parquet') a
JOIN read_files('${raw_root}/architects', format => 'parquet') r USING (architect_id)
LEFT JOIN silver_client c USING (client_id);

CREATE OR REFRESH MATERIALIZED VIEW silver_architect_utilization_weekly AS
SELECT architect_id, CAST(week AS DATE) AS week, CAST(utilization_pct AS DOUBLE) AS utilization_pct
FROM read_files('${raw_root}/architect_utilization_weekly', format => 'parquet');

-- Contract terms per client — SLA / FCR / dwell targets, the full credit
-- schedule, the MSA critical-failure floor, change window, ARR + renewal.
CREATE OR REFRESH MATERIALIZED VIEW silver_contract AS
SELECT client_id, client_name, practice, CAST(tier AS INT) AS tier, msa_id,
  CAST(sla_target_pct AS DOUBLE)         AS sla_target_pct,
  CAST(sla_critical_floor_pct AS DOUBLE) AS sla_critical_floor_pct,
  CAST(fcr_target_pct AS DOUBLE)         AS fcr_target_pct,
  CAST(dwell_target_hours AS DOUBLE)     AS dwell_target_hours,
  CAST(credit_p1_usd AS DOUBLE)          AS credit_p1_usd,
  CAST(credit_p2_usd AS DOUBLE)          AS credit_p2_usd,
  CAST(credit_p3_usd AS DOUBLE)          AS credit_p3_usd,
  CAST(credit_p4_usd AS DOUBLE)          AS credit_p4_usd,
  CAST(margin_target_pct AS DOUBLE)      AS margin_target_pct,
  change_window_rule, named_resource_clause,
  CAST(arr_usd AS DOUBLE)                AS arr_usd,
  CAST(renewal_in_days AS INT)           AS renewal_in_days,
  effective_from
FROM read_files('${raw_root}/contracts', format => 'parquet');

-- Engagement economics (annualized current quarter) + quarterly P&L history.
CREATE OR REFRESH MATERIALIZED VIEW silver_engagement AS
SELECT engagement_id, client_id, client_name, practice, engagement_name,
  CAST(revenue_usd AS DOUBLE)        AS revenue_usd,
  CAST(delivered_cost_usd AS DOUBLE) AS delivered_cost_usd,
  CAST(margin_pct AS DOUBLE)         AS margin_pct,
  is_fixed_fee,
  CAST(effort_growth_pct AS DOUBLE)  AS effort_growth_pct,
  region
FROM read_files('${raw_root}/engagements', format => 'parquet');

CREATE OR REFRESH MATERIALIZED VIEW silver_engagement_quarterly AS
SELECT engagement_id, client_id, client_name, practice, quarter,
  CAST(revenue_usd AS DOUBLE) AS revenue_usd,
  CAST(delivered_cost_usd AS DOUBLE) AS delivered_cost_usd,
  CAST(effort_hours AS DOUBLE) AS effort_hours,
  is_fixed_fee
FROM read_files('${raw_root}/engagement_quarterly', format => 'parquet');

CREATE OR REFRESH MATERIALIZED VIEW silver_arr_quarterly AS
SELECT client_id, client_name, practice, quarter, CAST(arr_usd AS DOUBLE) AS arr_usd
FROM read_files('${raw_root}/arr_quarterly', format => 'parquet');

CREATE OR REFRESH MATERIALIZED VIEW silver_rate_card AS
SELECT seniority, CAST(cost_per_hour_usd AS DOUBLE) AS cost_per_hour_usd
FROM read_files('${raw_root}/rate_card', format => 'parquet');

-- Remediation playbook catalog. Source of truth: config/remediation_playbook.csv
-- (published by data_generation/publish_playbook.py; documented in
-- specifications/11-remediation-playbook.md). Plays attach to a root-cause key.
CREATE OR REFRESH MATERIALIZED VIEW silver_remediation_playbook
(
  CONSTRAINT play_has_cause EXPECT (cause_key IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT play_has_contract_check EXPECT (contract_check IN ('change_window', 'named_resource', 'none')) ON VIOLATION FAIL UPDATE
)
AS
SELECT play_id, cause_key, lever, effort_level, CAST(effort_weeks AS INT) AS effort_weeks,
       NULLIF(requires_param, '') AS requires_param,
       title_template, rationale_template, impact_template, evidence_label_template, description,
       contract_check, impact_method
FROM read_files(
  '${raw_root}/config/remediation_playbook',
  format => 'csv', header => true, multiLine => true);

-- Client managers + per-client assignment.
CREATE OR REFRESH MATERIALIZED VIEW silver_client_manager AS
SELECT a.client_id, a.client_name, m.manager_id, m.manager_name,
       m.manager_email, m.practice
FROM read_files('${raw_root}/client_manager_assignments', format => 'parquet') a
LEFT JOIN read_files('${raw_root}/client_managers', format => 'parquet') m
  USING (manager_id);
