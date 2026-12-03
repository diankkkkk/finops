-- =====================================================================================
-- Meridian FP&A — Continuous reforecast with ai_forecast().
-- Requires Pro / Serverless SQL. Forecasts OpEx by cost category 6 months forward with
-- 95% prediction intervals, then derives a forward expense ratio vs. plan.
-- Replace {{CATALOG}}/{{SCHEMA}} before running.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- -------------------------------------------------------------------------------------
-- Materialize the monthly OpEx-by-category series as the observed input for ai_forecast.
-- ai_forecast wants a clean (time, value[, group]) shape with a regular frequency.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_opex_cat_series AS
SELECT
  cost_category,
  to_date(concat(period, '-01')) AS ds,
  CAST(SUM(amount_usd) AS DOUBLE) AS y
FROM fact_gl
GROUP BY cost_category, to_date(concat(period, '-01'));

-- -------------------------------------------------------------------------------------
-- fact_reforecast — 6-month forward forecast of OpEx by category, with 95% CIs.
-- Persisted so the app + agent read a stable table; re-run to "retrain" on new actuals.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_reforecast AS
SELECT
  cost_category,
  ds                                   AS period_date,
  date_format(ds, 'yyyy-MM')           AS period,
  CAST(y_forecast AS DECIMAL(20,2))    AS forecast_opex_usd,
  CAST(y_lower    AS DECIMAL(20,2))    AS forecast_lower_usd,
  CAST(y_upper    AS DECIMAL(20,2))    AS forecast_upper_usd
FROM AI_FORECAST(
  observed   => TABLE(SELECT cost_category, ds, y FROM v_opex_cat_series),
  horizon    => '2026-12-01',
  time_col   => 'ds',
  value_col  => 'y',
  group_col  => 'cost_category',
  frequency  => 'MS',
  prediction_interval_width => 0.95,
  parameters => '{"global_floor": 0}'   -- OpEx can't go negative
);

-- -------------------------------------------------------------------------------------
-- v_reforecast_expense_ratio — combine forecast OpEx with a forward AUM assumption to
-- produce a forward expense ratio band vs. plan. Forward AUM = last-actual carried flat
-- (conservative; the app lets the user flex the AUM assumption).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_reforecast_expense_ratio AS
WITH fc AS (
  SELECT period, period_date,
         SUM(forecast_opex_usd) AS opex_fc,
         SUM(forecast_lower_usd) AS opex_lo,
         SUM(forecast_upper_usd) AS opex_hi
  FROM fact_reforecast GROUP BY period, period_date
),
last_aum AS (
  SELECT aum_usd FROM v_aum_monthly ORDER BY period DESC LIMIT 1
),
plan AS (
  SELECT period, SUM(budget_amount_usd) AS plan_opex FROM fact_plan_budget GROUP BY period
)
SELECT
  fc.period,
  fc.period_date,
  fc.opex_fc,
  round(fc.opex_fc * 12 / (SELECT aum_usd FROM last_aum) * 10000, 2) AS forecast_ratio_bps,
  round(fc.opex_lo * 12 / (SELECT aum_usd FROM last_aum) * 10000, 2) AS forecast_ratio_lo_bps,
  round(fc.opex_hi * 12 / (SELECT aum_usd FROM last_aum) * 10000, 2) AS forecast_ratio_hi_bps,
  round(p.plan_opex * 12 / (SELECT aum_usd FROM last_aum) * 10000, 2) AS plan_ratio_bps
FROM fc LEFT JOIN plan p USING (period);

-- -------------------------------------------------------------------------------------
-- Budget-seeding: pre-populate next period's budget from the reforecast (~75% weight on
-- forecast, 25% on trailing actuals) — the "AI seeds 70-80% of the budget" story.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_budget_seed AS
WITH trailing AS (   -- last 3 actual months, per category, monthly avg
  SELECT cost_category, AVG(opex_usd) AS trailing_avg
  FROM v_opex_by_category_monthly
  WHERE period_date >= add_months((SELECT MAX(period_date) FROM v_opex_by_category_monthly), -2)
  GROUP BY cost_category
)
SELECT
  r.cost_category,
  r.period,
  r.forecast_opex_usd,
  t.trailing_avg,
  CAST(round(0.75 * r.forecast_opex_usd + 0.25 * t.trailing_avg, 2) AS DECIMAL(20,2)) AS seeded_budget_usd,
  0.75 AS forecast_weight
FROM fact_reforecast r
LEFT JOIN trailing t USING (cost_category);
