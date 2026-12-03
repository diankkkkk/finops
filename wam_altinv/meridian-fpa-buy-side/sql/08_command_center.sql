-- =====================================================================================
-- Meridian FP&A — Command Center: the SQL behind the Live P&L line-item drill-downs
-- ("why"), the agentic improvement plan, and the forecast narrative.
--
-- These queries run INLINE from app/backend/queries.py (so the glass-box SQL shown in the
-- UI is the same text that executes) — this file is the source-of-record and lets you
-- re-run / inspect them directly. Replace {{CATALOG}}/{{SCHEMA}} before running.
-- Q2 = 2026-04..06, Q1 = 2026-01..03.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- ---- P&L line-item breakdowns ("why") -----------------------------------------------
-- Management fees by strategy (Q1 vs Q2) — the decline concentrates in outflow strategies.
SELECT s.strategy, s.asset_class,
       ROUND(SUM(CASE WHEN r.period IN ('2026-01','2026-02','2026-03') THEN r.mgmt_fee_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN ('2026-04','2026-05','2026-06') THEN r.mgmt_fee_usd END), 0) AS q2_usd
FROM fact_revenue r JOIN dim_fund f USING (fund_id)
JOIN dim_strategy s ON f.strategy_id = s.strategy_id
GROUP BY s.strategy, s.asset_class ORDER BY q2_usd DESC;

-- Performance fees by strategy (Q1 vs Q2) — market-driven compression.
SELECT s.strategy,
       ROUND(SUM(CASE WHEN r.period IN ('2026-01','2026-02','2026-03') THEN r.perf_fee_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN ('2026-04','2026-05','2026-06') THEN r.perf_fee_usd END), 0) AS q2_usd
FROM fact_revenue r JOIN dim_fund f USING (fund_id)
JOIN dim_strategy s ON f.strategy_id = s.strategy_id
GROUP BY s.strategy ORDER BY q2_usd DESC;

-- Net interest income by strategy (Q1 vs Q2).
SELECT s.strategy,
       ROUND(SUM(CASE WHEN r.period IN ('2026-01','2026-02','2026-03') THEN r.net_interest_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN ('2026-04','2026-05','2026-06') THEN r.net_interest_usd END), 0) AS q2_usd
FROM fact_revenue r JOIN dim_fund f USING (fund_id)
JOIN dim_strategy s ON f.strategy_id = s.strategy_id
GROUP BY s.strategy ORDER BY q2_usd DESC;

-- Compensation by team (Q1 vs Q2) — the research-cohort hiring is the driver.
SELECT h.team,
       ROUND(SUM(CASE WHEN h.period IN ('2026-01','2026-02','2026-03') THEN h.comp_usd END), 0) AS q1_comp,
       ROUND(SUM(CASE WHEN h.period IN ('2026-04','2026-05','2026-06') THEN h.comp_usd END), 0) AS q2_comp,
       MAX(CASE WHEN h.period = '2026-06' THEN h.headcount END) AS headcount_jun
FROM fact_headcount h GROUP BY h.team ORDER BY q2_comp DESC;

-- Expense line by vendor (Q1 vs Q2) — parameterized by GL cost_category.
-- Technology uses category 'Technology & Cloud'; Market data uses 'Market Data'.
-- Vendors are shown as neutral cost detail (the "why" attributes spend to the workload).
SELECT v.vendor_name,
       ROUND(SUM(CASE WHEN g.period IN ('2026-01','2026-02','2026-03') THEN g.amount_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN g.period IN ('2026-04','2026-05','2026-06') THEN g.amount_usd END), 0) AS q2_usd
FROM fact_gl g JOIN dim_vendor v USING (vendor_id)
WHERE g.cost_category = 'Technology & Cloud'   -- or 'Market Data'
GROUP BY v.vendor_name ORDER BY q2_usd DESC;

-- Expense line by cost center (Q1 vs Q2) — for Research / Distribution / Operations.
SELECT cc.cost_center, cc.function,
       ROUND(SUM(CASE WHEN g.period IN ('2026-01','2026-02','2026-03') THEN g.amount_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN g.period IN ('2026-04','2026-05','2026-06') THEN g.amount_usd END), 0) AS q2_usd
FROM fact_gl g JOIN dim_cost_center cc USING (cost_center_id)
WHERE g.cost_category = 'Research'             -- or 'Distribution' / 'Operations'
GROUP BY cc.cost_center, cc.function ORDER BY q2_usd DESC;

-- ---- Agentic improvement plan -------------------------------------------------------
-- Grounded ai_query over the live Q2 P&L vs plan → strict JSON of ranked cost-cut and
-- revenue-growth actions, each with an estimated $/bps impact and a rationale.
WITH pnl AS (
  SELECT concat_ws('; ', collect_list(concat(
    line_item, ' (', line_type, '): actual $', cast(round(actual_usd/1e6, 1) as string),
    'M vs plan $', cast(round(plan_usd/1e6, 1) as string), 'M, ',
    cast(var_vs_plan_pct as string), '% var'))) AS ctx
  FROM v_pnl_quarter
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $180B AUM asset manager. Based ONLY on this Q2 2026 ',
    'P&L vs plan, propose an improvement plan. Return STRICT JSON only (no prose, no markdown code fence) ',
    'with exactly two keys: "reduce_cost" and "grow_revenue". Each is an array of 3 objects with keys ',
    '"action" (specific string), "impact" (string like "-2.3 bps" or "+$8M"), and "rationale" ',
    '(one sentence grounded in the data). Be concrete and tie each to an actual line. Data: ',
    (SELECT ctx FROM pnl)
  )
) AS plan;

-- ---- Forecast narrative -------------------------------------------------------------
-- Grounded ai_query over the expense-ratio forecast → 2-3 sentences: implication + action.
WITH f AS (
  SELECT concat_ws('; ', collect_list(concat(
    period, ': forecast ', cast(round(forecast_ratio_bps, 1) as string), ' bps (',
    cast(round(forecast_ratio_lo_bps, 1) as string), '-', cast(round(forecast_ratio_hi_bps, 1) as string),
    '), plan ', coalesce(cast(round(plan_ratio_bps, 1) as string), 'n/a')))) AS ctx
  FROM v_reforecast_expense_ratio
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital. In 2-3 sentences of confident CFO prose, explain what this ',
    'expense-ratio forecast implies vs the plan and give ONE concrete recommended action. Use ONLY these ',
    'numbers, no invention. Forecast (annualized bps): ',
    (SELECT ctx FROM f)
  )
) AS narrative;
