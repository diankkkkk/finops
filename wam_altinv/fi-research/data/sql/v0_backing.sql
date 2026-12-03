-- ============================================================================
-- V0 (Master Plan 3.0) · backing data for the new charts.
--  A) STRAT_DUR duration-drift HISTORY (~85 days) so Sentinel (V3) can chart the
--     drift trajectory into the breach, not just the as_of point. Supersedes the
--     single as_of row inserted by p1_duration_breach.sql — RUN THIS AFTER p1.
--  B) gold_backtest_equity_curve — weekly cumulative-return index for the AltSig
--     backtest (recommended / NLP-only / baseline) with the BA event drawdowns,
--     for the S3 (V1) equity-curve chart. Consistent ranking with exp_001 / ablation.
-- (The agent-output cache is an app-layer catalog in server/agentCatalog.ts, not a
--  Delta table — no gold_agent_cache needed.)
-- ============================================================================

-- A) STRAT_DUR metrics history -----------------------------------------------
DELETE FROM {{ns}}.strategy_metrics_daily WHERE strategy_id = 'STRAT_DUR';
INSERT INTO {{ns}}.strategy_metrics_daily
SELECT
  'STRAT_DUR' AS strategy_id,
  s.date_key,
  'BENCH_AGG' AS benchmark_id,
  3100.0 AS aum_musd,
  CAST(ROUND(5.80 + (-0.05 - 0.36 * (s.idx / (s.n - 1.0))), 2) AS DECIMAL(5,2)) AS duration_yrs,
  CAST(ROUND(-0.05 - 0.36 * (s.idx / (s.n - 1.0)), 2) AS DECIMAL(3,2)) AS duration_vs_bench_yrs,
  ROUND(30.0 + 18.0 * (s.idx / (s.n - 1.0)), 1) AS tracking_error_bps,
  0.0 AS esg_drift,
  CASE WHEN s.date_key = DATE'{{demo_as_of}}' THEN 'RED'
       WHEN ABS(-0.05 - 0.36 * (s.idx / (s.n - 1.0))) > 0.30 THEN 'AMBER'
       ELSE 'GREEN' END AS rag_status
FROM (
  SELECT date_key,
         row_number() OVER (ORDER BY date_key) - 1 AS idx,
         count(*) OVER () AS n
  FROM (SELECT explode(sequence(date_sub(DATE'{{demo_as_of}}', 84), DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key)
) s;

-- B) gold_backtest_equity_curve ----------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_backtest_equity_curve
COMMENT 'Weekly cumulative-return index (start=100) for the AltSig backtest: recommended (+alt-data) > NLP-only champion > baseline. Drawdowns at the Boeing events (door-plug ~wk53, fallen-angel ~wk140); the recommended config draws down least (caught it). Drives the Screen-3 equity-curve chart.'
AS
WITH wk AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 7 DAY)) AS week_start
),
idx AS (
  SELECT week_start, row_number() OVER (ORDER BY week_start) - 1.0 AS i FROM wk
),
ev AS (
  SELECT week_start, i,
    exp(-pow((i - 53) / 4.0, 2)) AS g_doorplug,
    exp(-pow((i - 140) / 5.0, 2)) AS g_fallen
  FROM idx
)
SELECT
  week_start,
  ROUND(100 + 0.22 * i - 3.0 * g_doorplug - 5.0 * g_fallen, 2)  AS recommended,
  ROUND(100 + 0.19 * i - 4.0 * g_doorplug - 7.0 * g_fallen, 2)  AS nlp_only,
  ROUND(100 + 0.12 * i - 8.0 * g_doorplug - 14.0 * g_fallen, 2) AS baseline
FROM ev;

ALTER TABLE {{ns}}.gold_backtest_equity_curve ALTER COLUMN recommended COMMENT 'Cumulative-return index (start 100) of the recommended +alt-data config.';
