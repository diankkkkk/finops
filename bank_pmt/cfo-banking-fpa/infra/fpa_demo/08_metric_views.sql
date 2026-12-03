-- Metric views and consolidated P&L summary view for v2.
-- These provide a single source of truth for the Net Revenue / Net Income KPI tiles,
-- so the UI never re-computes subtotals client-side and any consumer (Genie, dashboards,
-- the FastAPI backend) reads the same number.

CREATE SCHEMA IF NOT EXISTS fpa_demo_v2.metrics COMMENT 'Metric views (single source of truth for FP&A KPIs)';

-- =================================================================================
-- v_pnl_summary: line items collapsed into a single row per (lob, period) with
-- subtotals (Net Revenue, OpEx, Risk, Net Income) computed from the line items.
-- Excludes section_header + subtotal kind rows so we don't double-count.
-- =================================================================================
CREATE OR REPLACE VIEW fpa_demo_v2.gold.v_pnl_summary AS
WITH leaves AS (
  SELECT *
  FROM fpa_demo_v2.gold.pnl_actuals_vs_plan
  WHERE line_item NOT IN ('Revenue','Contra-Revenue','Operating Expenses','Risk Provision','= Net Revenue','Net income')
)
SELECT
  lob,
  period_label,
  -- Net Revenue = Interest + Interchange + Fee income + Rewards (negative) + COF (negative)
  ROUND(SUM(CASE WHEN line_item IN ('Interest income','Interchange fees','Fee income','Rewards & loyalty (contra)','Interest expense (COF)') THEN actual_usd ELSE 0 END), 0) AS net_revenue_actual_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Interest income','Interchange fees','Fee income','Rewards & loyalty (contra)','Interest expense (COF)') THEN plan_usd ELSE 0 END), 0) AS net_revenue_plan_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Interest income','Interchange fees','Fee income','Rewards & loyalty (contra)','Interest expense (COF)') THEN forecast_usd ELSE 0 END), 0) AS net_revenue_forecast_usd,
  -- Operating Expenses = Marketing + Operations (stored negative)
  ROUND(SUM(CASE WHEN line_item IN ('Marketing & acquisition','Operations / servicing') THEN actual_usd ELSE 0 END), 0) AS opex_actual_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Marketing & acquisition','Operations / servicing') THEN plan_usd ELSE 0 END), 0) AS opex_plan_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Marketing & acquisition','Operations / servicing') THEN forecast_usd ELSE 0 END), 0) AS opex_forecast_usd,
  -- Risk Provision = Fraud + NCO + Loan loss provision (stored negative)
  ROUND(SUM(CASE WHEN line_item IN ('Fraud expense','Net charge-offs (NCO)','Loan loss provision') THEN actual_usd ELSE 0 END), 0) AS risk_actual_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Fraud expense','Net charge-offs (NCO)','Loan loss provision') THEN plan_usd ELSE 0 END), 0) AS risk_plan_usd,
  ROUND(SUM(CASE WHEN line_item IN ('Fraud expense','Net charge-offs (NCO)','Loan loss provision') THEN forecast_usd ELSE 0 END), 0) AS risk_forecast_usd,
  -- Net Income = NR + OpEx + Risk (all line items contributing; negatives already negative)
  ROUND(SUM(actual_usd), 0) AS net_income_actual_usd,
  ROUND(SUM(plan_usd), 0) AS net_income_plan_usd,
  ROUND(SUM(forecast_usd), 0) AS net_income_forecast_usd,
  ROUND(CASE WHEN SUM(plan_usd) <> 0 THEN (SUM(actual_usd) - SUM(plan_usd)) / ABS(SUM(plan_usd)) * 100 ELSE 0 END, 2) AS net_income_variance_pct
FROM leaves
GROUP BY lob, period_label;

-- =================================================================================
-- Metric View backings: simple single-value views the UI / Genie / dashboards consume.
-- (When Databricks Metric Views GA, these can become formal CREATE METRIC VIEW.)
-- =================================================================================

-- Net Income (Credit Card, current period)
CREATE OR REPLACE VIEW fpa_demo_v2.metrics.net_income_usd AS
SELECT
  net_income_actual_usd AS value_usd,
  net_income_plan_usd AS plan_usd,
  net_income_forecast_usd AS forecast_usd,
  net_income_variance_pct AS variance_pct,
  period_label,
  lob,
  current_timestamp() AS computed_at
FROM fpa_demo_v2.gold.v_pnl_summary
WHERE lob = 'Credit Card';

-- Net Revenue (Credit Card, current period)
CREATE OR REPLACE VIEW fpa_demo_v2.metrics.net_revenue_usd AS
SELECT
  net_revenue_actual_usd AS value_usd,
  net_revenue_plan_usd AS plan_usd,
  net_revenue_forecast_usd AS forecast_usd,
  ROUND(CASE WHEN net_revenue_plan_usd <> 0 THEN (net_revenue_actual_usd - net_revenue_plan_usd) / ABS(net_revenue_plan_usd) * 100 ELSE 0 END, 2) AS variance_pct,
  period_label,
  lob,
  current_timestamp() AS computed_at
FROM fpa_demo_v2.gold.v_pnl_summary
WHERE lob = 'Credit Card';

-- Operating Expenses (Credit Card, current period)
CREATE OR REPLACE VIEW fpa_demo_v2.metrics.opex_usd AS
SELECT
  opex_actual_usd AS value_usd,
  opex_plan_usd AS plan_usd,
  opex_forecast_usd AS forecast_usd,
  ROUND(CASE WHEN opex_plan_usd <> 0 THEN (opex_actual_usd - opex_plan_usd) / ABS(opex_plan_usd) * 100 ELSE 0 END, 2) AS variance_pct,
  period_label,
  lob,
  current_timestamp() AS computed_at
FROM fpa_demo_v2.gold.v_pnl_summary
WHERE lob = 'Credit Card';
