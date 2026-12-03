-- =====================================================================================
-- Meridian FP&A — Semantic layer: reusable KPI views + UC functions.
-- Run against the loaded core schema. Replace {{CATALOG}}/{{SCHEMA}} before executing
-- (load_semantic_layer.py does this substitution), or set the session catalog/schema.
-- All money is DECIMAL(20,2); expense ratio is in basis points (annualized).
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- -------------------------------------------------------------------------------------
-- v_opex_monthly — OpEx by period (master ledger rollup) + period_date for time series.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_opex_monthly AS
SELECT
  period,
  to_date(concat(period, '-01')) AS period_date,
  SUM(amount_usd)                AS opex_usd
FROM fact_gl
GROUP BY period;

-- -------------------------------------------------------------------------------------
-- v_opex_by_category_monthly — OpEx by period × cost category (for variance + waterfall).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_opex_by_category_monthly AS
SELECT
  period,
  to_date(concat(period, '-01')) AS period_date,
  cost_category,
  SUM(amount_usd)                AS opex_usd
FROM fact_gl
GROUP BY period, cost_category;

-- -------------------------------------------------------------------------------------
-- v_aum_monthly — total AUM by period.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_aum_monthly AS
SELECT
  period,
  to_date(concat(period, '-01')) AS period_date,
  SUM(aum_usd)                   AS aum_usd
FROM fact_aum
GROUP BY period;

-- -------------------------------------------------------------------------------------
-- v_expense_ratio_monthly — the headline KPI (annualized bps) with plan comparison.
-- expense ratio (bps) = monthly_opex * 12 / AUM * 10000
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_expense_ratio_monthly AS
WITH plan_opex AS (
  SELECT period, SUM(budget_amount_usd) AS plan_opex_usd
  FROM fact_plan_budget GROUP BY period
)
SELECT
  o.period,
  o.period_date,
  o.opex_usd,
  a.aum_usd,
  p.plan_opex_usd,
  pa.plan_aum_usd,
  round(o.opex_usd * 12 / a.aum_usd * 10000, 2)               AS expense_ratio_bps,
  round(p.plan_opex_usd * 12 / pa.plan_aum_usd * 10000, 2)    AS plan_expense_ratio_bps
FROM v_opex_monthly o
JOIN v_aum_monthly  a  USING (period)
JOIN plan_opex      p  USING (period)
JOIN fact_plan_aum  pa USING (period);

-- -------------------------------------------------------------------------------------
-- v_expense_ratio_quarterly — annualized bps by fiscal quarter (what the board sees).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_expense_ratio_quarterly AS
WITH q AS (
  SELECT
    concat(year(period_date), '-Q', quarter(period_date)) AS fiscal_quarter,
    SUM(opex_usd)  AS q_opex_usd,
    AVG(aum_usd)   AS q_avg_aum_usd,
    SUM(plan_opex_usd) AS q_plan_opex_usd,
    AVG(plan_aum_usd)  AS q_plan_avg_aum_usd
  FROM v_expense_ratio_monthly
  GROUP BY concat(year(period_date), '-Q', quarter(period_date))
)
SELECT
  fiscal_quarter,
  q_opex_usd,
  q_avg_aum_usd,
  round(q_opex_usd * 4 / q_avg_aum_usd * 10000, 2)             AS expense_ratio_bps,
  round(q_plan_opex_usd * 4 / q_plan_avg_aum_usd * 10000, 2)   AS plan_expense_ratio_bps
FROM q;

-- -------------------------------------------------------------------------------------
-- v_variance_by_category — budget vs actual by period × category (favorable/unfavorable).
-- For a COST, actual > budget is UNFAVORABLE.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_variance_by_category AS
SELECT
  a.period,
  a.period_date,
  a.cost_category,
  a.opex_usd                              AS actual_usd,
  b.budget_amount_usd                     AS budget_usd,
  round(a.opex_usd - b.budget_amount_usd, 2)                       AS variance_usd,
  round((a.opex_usd - b.budget_amount_usd)
        / nullif(b.budget_amount_usd, 0) * 100, 2)                 AS variance_pct,
  CASE WHEN a.opex_usd > b.budget_amount_usd THEN 'Unfavorable'
       WHEN a.opex_usd < b.budget_amount_usd THEN 'Favorable'
       ELSE 'On plan' END                                          AS variance_flag
FROM v_opex_by_category_monthly a
JOIN fact_plan_budget b USING (period, cost_category);

-- -------------------------------------------------------------------------------------
-- v_unit_economics — cost-to-serve, revenue, contribution margin BY FUND × period.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_unit_economics AS
WITH cost AS (
  SELECT period, fund_id, SUM(allocated_amount_usd) AS cost_to_serve_usd
  FROM fact_allocation GROUP BY period, fund_id
),
rev AS (
  SELECT au.period, au.fund_id,
         au.aum_usd,
         au.aum_usd * f.fee_bps / 10000 / 12 AS revenue_usd     -- monthly mgmt-fee revenue
  FROM fact_aum au JOIN dim_fund f USING (fund_id)
)
SELECT
  r.period,
  to_date(concat(r.period, '-01')) AS period_date,
  r.fund_id,
  f.fund_name,
  f.strategy,
  f.asset_class,
  r.aum_usd,
  r.revenue_usd,
  c.cost_to_serve_usd,
  round(r.revenue_usd - c.cost_to_serve_usd, 2)                       AS contribution_margin_usd,
  round((r.revenue_usd - c.cost_to_serve_usd) / nullif(r.revenue_usd,0) * 100, 2) AS margin_pct,
  round(c.cost_to_serve_usd / nullif(r.aum_usd,0) * 12 * 10000, 2)    AS cost_to_serve_bps
FROM rev r
JOIN cost c USING (period, fund_id)
JOIN dim_fund f USING (fund_id);

-- -------------------------------------------------------------------------------------
-- v_tco_by_vendor — Technology/Cloud + Market Data + Research TCO by vendor × period.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_tco_by_vendor AS
SELECT
  g.period,
  to_date(concat(g.period, '-01')) AS period_date,
  v.vendor_name,
  v.vendor_category,
  g.cost_category,
  SUM(g.amount_usd) AS spend_usd
FROM fact_gl g
JOIN dim_vendor v USING (vendor_id)
WHERE g.cost_category IN ('Technology & Cloud', 'Market Data', 'Research')
GROUP BY g.period, v.vendor_name, v.vendor_category, g.cost_category;

-- -------------------------------------------------------------------------------------
-- fn_expense_ratio_bps — UC function: annualized expense ratio (bps) for a quarter label.
-- Reusable, glass-box KPI definition.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_expense_ratio_bps(fq STRING)
RETURNS DOUBLE
COMMENT 'Annualized expense ratio in bps for a fiscal quarter, e.g. 2026-Q2'
RETURN (
  -- MAX() aggregates the single matching quarter row so the correlated scalar subquery
  -- (referencing the fq parameter) is valid in Databricks SQL.
  SELECT MAX(expense_ratio_bps)
  FROM v_expense_ratio_quarterly
  WHERE fiscal_quarter = fq
);

-- -------------------------------------------------------------------------------------
-- fn_qoq_waterfall — TVF: decompose the QoQ expense-ratio move into additive bps drivers.
-- ΔR = AUM-denominator effect + Σ per-category cost effects; sums EXACTLY to the actual move.
-- Method: hold each effect against the CURRENT-quarter AUM so components are additive.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_qoq_waterfall(prior_q STRING, curr_q STRING)
RETURNS TABLE (driver STRING, bps DOUBLE, kind STRING)
COMMENT 'QoQ expense-ratio waterfall (bps), additive, ties out to the actual move.'
RETURN
  WITH q AS (
    SELECT concat(year(period_date), '-Q', quarter(period_date)) AS fq,
           SUM(opex_usd) AS opex, AVG(aum_usd) AS aum
    FROM v_expense_ratio_monthly GROUP BY 1
  ),
  cat AS (
    SELECT concat(year(period_date), '-Q', quarter(period_date)) AS fq,
           cost_category, SUM(opex_usd) AS opex
    FROM v_opex_by_category_monthly GROUP BY 1, 2
  ),
  -- Single-row base: filter each quarter in WHERE (params allowed there), then CROSS JOIN.
  base AS (
    SELECT p1.opex AS opex1, p1.aum AS aum1, p2.opex AS opex2, p2.aum AS aum2
    FROM (SELECT opex, aum FROM q WHERE fq = prior_q) p1
    CROSS JOIN (SELECT opex, aum FROM q WHERE fq = curr_q) p2
  )
  SELECT 'Start ' || prior_q AS driver,
         round(b.opex1 * 4 / b.aum1 * 10000, 2) AS bps, 'start' AS kind
  FROM base b
  UNION ALL
  SELECT 'AUM (denominator)' AS driver,
         round(b.opex1 * 4 * (1/b.aum2 - 1/b.aum1) * 10000, 2), 'aum'
  FROM base b
  UNION ALL
  SELECT c2.cost_category AS driver,
         round((c2.opex - coalesce(c1.opex,0)) * 4 / b.aum2 * 10000, 2), 'cost'
  FROM (SELECT * FROM cat WHERE fq = curr_q) c2
  LEFT JOIN (SELECT * FROM cat WHERE fq = prior_q) c1 USING (cost_category)
  CROSS JOIN base b
  UNION ALL
  SELECT 'End ' || curr_q AS driver,
         round(b.opex2 * 4 / b.aum2 * 10000, 2), 'end'
  FROM base b;
