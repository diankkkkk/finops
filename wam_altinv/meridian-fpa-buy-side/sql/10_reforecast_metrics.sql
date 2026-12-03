-- =====================================================================================
-- Meridian FP&A — multi-metric continuous reforecast (the Reforecast tab).
-- Builds ONE tidy (metric, ds, y) history across the seven things a buy-side CFO actually
-- reforecasts, runs a single grouped AI_FORECAST() over them, and persists the forward
-- line + 95% CI to fact_reforecast_metrics so the app reads instantly (no live model calls
-- on stage). Re-run to "retrain" on new actuals. Requires Pro / Serverless SQL.
-- Replace {{CATALOG}}/{{SCHEMA}}.
--
-- Metrics (metric key -> unit, in the app):
--   aum            AUM ($B)                       — beginning + net flows + market return
--   net_flows      Organic net flows ($M/mo)      — subscriptions − redemptions
--   mgmt_fees      Management fee revenue ($M/mo) — avg AUM × effective fee rate
--   perf_fees      Performance fees ($M/mo)       — lumpy; returns vs hurdle / HWM
--   comp           Compensation ($M/mo)           — variable pool flexes off revenue
--   op_margin      Operating margin (%)           — (revenue − opex) / revenue
--   expense_ratio  Expense ratio (bps)            — annualized opex ÷ AUM
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- -------------------------------------------------------------------------------------
-- v_reforecast_series — the unified observed history, one row per (metric, month).
-- Values are scaled to human units ($B, $M, %, bps) so the chart + forecast read directly.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_reforecast_series AS
WITH aum AS (SELECT period, period_date, aum_usd FROM v_aum_monthly),
     fl  AS (SELECT period, net_flow FROM v_flows_monthly),
     rev AS (SELECT period, mgmt_fee_usd, perf_fee_usd, revenue_usd FROM v_revenue_monthly),
     pnl AS (SELECT period, revenue_actual, expense_actual FROM v_pnl_monthly),
     comp AS (SELECT period, SUM(comp_usd) AS comp_usd FROM fact_headcount GROUP BY period),
     er  AS (SELECT period, expense_ratio_bps FROM v_expense_ratio_monthly)
SELECT 'aum'           AS metric, a.period_date AS ds, CAST(a.aum_usd/1e9 AS DOUBLE) AS y FROM aum a
UNION ALL
SELECT 'net_flows',    a.period_date, CAST(f.net_flow/1e6 AS DOUBLE) FROM aum a JOIN fl f USING (period)
UNION ALL
SELECT 'mgmt_fees',    a.period_date, CAST(r.mgmt_fee_usd/1e6 AS DOUBLE) FROM aum a JOIN rev r USING (period)
UNION ALL
SELECT 'perf_fees',    a.period_date, CAST(r.perf_fee_usd/1e6 AS DOUBLE) FROM aum a JOIN rev r USING (period)
UNION ALL
SELECT 'comp',         a.period_date, CAST(c.comp_usd/1e6 AS DOUBLE) FROM aum a JOIN comp c USING (period)
UNION ALL
SELECT 'op_margin',    a.period_date,
       CAST((p.revenue_actual - p.expense_actual) / NULLIF(p.revenue_actual,0) * 100 AS DOUBLE)
       FROM aum a JOIN pnl p USING (period)
UNION ALL
SELECT 'expense_ratio', a.period_date, CAST(e.expense_ratio_bps AS DOUBLE) FROM aum a JOIN er e USING (period);

-- -------------------------------------------------------------------------------------
-- fact_reforecast_metrics — 6-month forward forecast per metric with 95% CIs.
-- One grouped AI_FORECAST call across all seven series. Persisted for instant reads.
-- perf_fees is quarter-end lumpy (mostly 0); the floor keeps forecasts non-negative where
-- that's meaningful (AUM/fees/flows can't go materially negative here).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_reforecast_metrics AS
SELECT
  metric,
  ds                                AS period_date,
  date_format(ds, 'yyyy-MM')        AS period,
  -- op_margin is a % (can be modestly negative in theory); everything else is a level that
  -- shouldn't print negative in the forward window, so floor those at 0.
  CASE WHEN metric = 'op_margin' THEN CAST(y_forecast AS DOUBLE)
       ELSE GREATEST(CAST(y_forecast AS DOUBLE), 0) END AS forecast,
  CASE WHEN metric = 'op_margin' THEN CAST(y_lower AS DOUBLE)
       ELSE GREATEST(CAST(y_lower AS DOUBLE), 0) END    AS forecast_lo,
  CASE WHEN metric = 'op_margin' THEN CAST(y_upper AS DOUBLE)
       ELSE GREATEST(CAST(y_upper AS DOUBLE), 0) END    AS forecast_hi
FROM AI_FORECAST(
  observed   => TABLE(SELECT metric, ds, y FROM v_reforecast_series),
  horizon    => '2027-01-01',   -- forecast through Dec 2026 (Jul–Dec inclusive)
  time_col   => 'ds',
  value_col  => 'y',
  group_col  => 'metric',
  frequency  => 'MS',
  prediction_interval_width => 0.95
);
