-- ============================================================================
-- D8 · strategy_metrics_daily + gold_strategy_drift (Screen 2 breach).
-- The flagged STRAT_ACTDUR goes AMBER the final week (BA spread widening lifts
-- TE) then RED on DEMO_AS_OF when BA's IG->HY downgrade breaches the IG-only
-- mandate at 11:47 AM. The other 4 strategies stay GREEN. Drift root-cause
-- attributes the breach to BA across its 3 lots (exposure from strategy_holdings).
-- ============================================================================

-- Daily per-strategy metrics --------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.strategy_metrics_daily
COMMENT 'Per-strategy daily AUM, duration vs benchmark, tracking error, ESG drift, RAG. STRAT_ACTDUR: AMBER final week -> RED on DEMO_AS_OF (IG-only breach); others GREEN.'
AS
SELECT
  s.strategy_id, d.date_key, s.benchmark_id,
  ROUND(s.aum_musd * (1 + 0.01*sin(datediff(d.date_key, DATE'{{start_date}}')/40.0)), 1) AS aum_musd,
  ROUND(b.duration_target_yrs
        + CASE s.strategy_id WHEN 'STRAT_ACTDUR' THEN 0.18 WHEN 'STRAT_INDEX' THEN 0.04
               WHEN 'STRAT_TGTDATE' THEN -0.10 WHEN 'STRAT_ESG' THEN 0.06 ELSE -0.20 END, 3) AS duration_yrs,
  ROUND(CASE s.strategy_id WHEN 'STRAT_ACTDUR' THEN 0.18 WHEN 'STRAT_INDEX' THEN 0.04
             WHEN 'STRAT_TGTDATE' THEN -0.10 WHEN 'STRAT_ESG' THEN 0.06 ELSE -0.20 END, 3) AS duration_vs_bench_yrs,
  ROUND(CASE s.strategy_id WHEN 'STRAT_ACTDUR' THEN 35 WHEN 'STRAT_INDEX' THEN 18
             WHEN 'STRAT_TGTDATE' THEN 30 WHEN 'STRAT_ESG' THEN 32 ELSE 120 END
        + CASE WHEN s.strategy_id='STRAT_ACTDUR' AND d.date_key >= date_sub(DATE'{{demo_as_of}}',30)
               THEN datediff(d.date_key, date_sub(DATE'{{demo_as_of}}',30))/30.0 * 40 ELSE 0 END
        + 2*sin(datediff(d.date_key, DATE'{{start_date}}')/25.0), 1) AS tracking_error_bps,
  ROUND(CASE WHEN s.strategy_id='STRAT_ESG' THEN 0.1 ELSE 0.6 END
        * sin(datediff(d.date_key, DATE'{{start_date}}')/30.0), 3) AS esg_drift,
  CASE
    WHEN s.strategy_id='STRAT_ACTDUR' AND d.date_key = DATE'{{demo_as_of}}' THEN 'RED'
    WHEN s.strategy_id='STRAT_ACTDUR' AND d.date_key >= date_sub(DATE'{{demo_as_of}}',7) THEN 'AMBER'
    ELSE 'GREEN' END AS rag_status
FROM {{ns}}.dim_strategy s
CROSS JOIN {{ns}}.dim_date d
JOIN {{ns}}.dim_benchmark b ON b.benchmark_id = s.benchmark_id;

ALTER TABLE {{ns}}.strategy_metrics_daily ALTER COLUMN rag_status COMMENT 'Red/Amber/Green health. STRAT_ACTDUR RED on DEMO_AS_OF (IG-only breach), AMBER the prior week; others GREEN.';

-- Drift / breach detail ------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_strategy_drift
COMMENT 'Drift/breach detail with root-cause attribution. Primary: STRAT_ACTDUR IG-only breach on DEMO_AS_OF driven by BA fallen-angel across 3 lots. Secondary: duration drift (within band, watch).'
AS
WITH ba AS (
  SELECT count(*) n, ROUND(sum(weight_pct),3) w, ROUND(sum(market_value_musd),3) mv
  FROM {{ns}}.strategy_holdings WHERE strategy_id='STRAT_ACTDUR' AND is_ig=false
)
SELECT 'DRIFT_ACTDUR_IGONLY' AS drift_id, 'STRAT_ACTDUR' AS strategy_id, 'IG_ONLY' AS constraint_type,
  true AS breach_flag, ba.w AS magnitude, 'pct_hy' AS magnitude_unit, 0.0 AS threshold,
  TIMESTAMP'{{demo_as_of}} 11:47:00' AS breach_ts,
  'BA' AS driver_ticker, ba.n AS driver_positions, ba.w AS driver_weight_pct, ba.mv AS driver_mv_musd,
  'HIGH' AS severity,
  concat('Boeing (BA) downgraded BBB-→BB+ (fallen angel) on DEMO_AS_OF, taking ', CAST(ba.w AS STRING),
         '% of the strategy (', CAST(ba.n AS STRING), ' lots, $', CAST(ba.mv AS STRING),
         'M) sub-investment-grade. Breaches the IG-only mandate. Recommended: trim/reallocate BA.') AS rationale
FROM ba
UNION ALL
SELECT 'DRIFT_ACTDUR_DURATION', 'STRAT_ACTDUR', 'DURATION_BAND',
  false, 0.18, 'years', 0.30, NULL,
  NULL, 0, 0.0, 0.0, 'LOW',
  'Effective duration +0.18y vs benchmark — within the +/-0.30y band (watch, secondary card).'
FROM (SELECT 1);

ALTER TABLE {{ns}}.gold_strategy_drift ALTER COLUMN breach_ts COMMENT 'Timestamp the breach tripped (DEMO_AS_OF 11:47 AM for the IG-only breach).';
ALTER TABLE {{ns}}.gold_strategy_drift ALTER COLUMN driver_ticker COMMENT 'Issuer driving the drift/breach (BA for the primary).';
ALTER TABLE {{ns}}.gold_strategy_drift ALTER COLUMN driver_positions COMMENT 'Number of positions/lots contributing (BA: 3).';
