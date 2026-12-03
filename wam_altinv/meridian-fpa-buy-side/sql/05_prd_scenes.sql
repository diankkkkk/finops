-- =====================================================================================
-- Meridian FP&A — PRD 3 scene views: full revenue, Live P&L tracker, assumptions, scenarios.
-- Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- Full revenue by fund/strategy/period (mgmt + perf + net interest).
CREATE OR REPLACE VIEW v_revenue_by_fund AS
SELECT r.period, r.period_date, r.fund_id, f.fund_name, f.strategy, f.asset_class,
       r.mgmt_fee_usd, r.perf_fee_usd, r.net_interest_usd, r.revenue_usd
FROM fact_revenue r JOIN dim_fund f USING (fund_id);

-- Firm revenue mix by month (for stacked revenue trend).
CREATE OR REPLACE VIEW v_revenue_monthly AS
SELECT period, to_date(concat(period,'-01')) AS period_date,
       SUM(mgmt_fee_usd) AS mgmt_fee_usd, SUM(perf_fee_usd) AS perf_fee_usd,
       SUM(net_interest_usd) AS net_interest_usd, SUM(revenue_usd) AS revenue_usd
FROM fact_revenue GROUP BY period;

-- -------------------------------------------------------------------------------------
-- Scene 2 — Live P&L Tracker: Plan vs Reforecast vs Actual by line item (quarter to date).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_pnl_quarter AS
WITH q AS (
  SELECT line_item, line_type,
         SUM(plan_usd) AS plan_usd, SUM(reforecast_usd) AS reforecast_usd, SUM(actual_usd) AS actual_usd
  FROM fact_pnl WHERE period IN ('2026-04','2026-05','2026-06')
  GROUP BY line_item, line_type
)
SELECT line_item, line_type, plan_usd, reforecast_usd, actual_usd,
       round(actual_usd - plan_usd, 2) AS var_vs_plan_usd,
       round((actual_usd - plan_usd) / nullif(abs(plan_usd),0) * 100, 1) AS var_vs_plan_pct
FROM q;

-- Monthly P&L totals (revenue, expense, operating margin) for the tracker trend.
CREATE OR REPLACE VIEW v_pnl_monthly AS
SELECT period, to_date(concat(period,'-01')) AS period_date,
       SUM(CASE WHEN line_type='Revenue' THEN actual_usd ELSE 0 END) AS revenue_actual,
       SUM(CASE WHEN line_type='Expense' THEN actual_usd ELSE 0 END) AS expense_actual,
       SUM(CASE WHEN line_type='Revenue' THEN plan_usd ELSE 0 END) AS revenue_plan,
       SUM(CASE WHEN line_type='Expense' THEN plan_usd ELSE 0 END) AS expense_plan,
       SUM(CASE WHEN line_type='Revenue' THEN reforecast_usd ELSE 0 END) AS revenue_refc,
       SUM(CASE WHEN line_type='Expense' THEN reforecast_usd ELSE 0 END) AS expense_refc
FROM fact_pnl GROUP BY period;

-- -------------------------------------------------------------------------------------
-- Scene 3 — Strategy unit economics with FULL revenue (mgmt + perf + net interest).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_unit_economics_full AS
WITH cost AS (
  SELECT a.period, f.strategy, SUM(a.allocated_amount_usd) AS cost_to_serve_usd
  FROM fact_allocation a JOIN dim_fund f USING (fund_id)
  GROUP BY a.period, f.strategy
),
rev AS (
  SELECT period, strategy,
         SUM(mgmt_fee_usd) AS mgmt_fee_usd, SUM(perf_fee_usd) AS perf_fee_usd,
         SUM(net_interest_usd) AS net_interest_usd, SUM(revenue_usd) AS revenue_usd
  FROM v_revenue_by_fund GROUP BY period, strategy
),
aum AS (
  SELECT au.period, f.strategy, SUM(au.aum_usd) AS aum_usd
  FROM fact_aum au JOIN dim_fund f USING (fund_id) GROUP BY au.period, f.strategy
)
SELECT r.period, to_date(concat(r.period,'-01')) AS period_date, r.strategy,
       a.aum_usd, r.mgmt_fee_usd, r.perf_fee_usd, r.net_interest_usd, r.revenue_usd,
       c.cost_to_serve_usd,
       round(r.revenue_usd - c.cost_to_serve_usd, 2) AS contribution_margin_usd,
       round((r.revenue_usd - c.cost_to_serve_usd)/nullif(r.revenue_usd,0)*100, 1) AS margin_pct,
       round((r.revenue_usd - c.cost_to_serve_usd)/nullif(a.aum_usd,0)*12*10000, 2) AS margin_bps_of_aum,
       round(c.cost_to_serve_usd/nullif(a.aum_usd,0)*12*10000, 2) AS cost_to_serve_bps
FROM rev r JOIN cost c USING (period, strategy) JOIN aum a USING (period, strategy);

-- Cost allocation lineage for a strategy (drill-down: which cost category, which basis).
CREATE OR REPLACE VIEW v_strategy_cost_lineage AS
SELECT a.period, f.strategy, a.cost_category, a.basis,
       SUM(a.allocated_amount_usd) AS allocated_usd
FROM fact_allocation a JOIN dim_fund f USING (fund_id)
GROUP BY a.period, f.strategy, a.cost_category, a.basis;

-- -------------------------------------------------------------------------------------
-- Scene 1 — assumptions passthrough (governed) and Scene 4 — scenarios passthrough.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_assumptions AS
SELECT assumption_id, category, name, value, unit, owner, business_line, status,
       comment, last_updated, version FROM fact_assumption;

CREATE OR REPLACE VIEW v_scenarios AS
SELECT scenario, note, aum_delta_pct, perf_fee_mult_pct, cost_delta_pct,
       expense_ratio_bps, revenue_usd, opex_usd, avg_aum_usd FROM fact_scenario;
