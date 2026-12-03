-- =====================================================================================
-- Meridian FP&A — Monthly P&L detail (the source behind the Live P&L monthly statement).
-- fact_pnl is already monthly (period = YYYY-MM); this pivots H1 2026 actuals into month
-- columns + YTD + plan YTD + variance. Runs inline from app/backend/queries.py
-- (pnl_monthly_detail); this file is the source-of-record. Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

SELECT line_item, line_type,
       ROUND(SUM(CASE WHEN period='2026-01' THEN actual_usd END)/1e6, 1) AS `2026-01`,
       ROUND(SUM(CASE WHEN period='2026-02' THEN actual_usd END)/1e6, 1) AS `2026-02`,
       ROUND(SUM(CASE WHEN period='2026-03' THEN actual_usd END)/1e6, 1) AS `2026-03`,
       ROUND(SUM(CASE WHEN period='2026-04' THEN actual_usd END)/1e6, 1) AS `2026-04`,
       ROUND(SUM(CASE WHEN period='2026-05' THEN actual_usd END)/1e6, 1) AS `2026-05`,
       ROUND(SUM(CASE WHEN period='2026-06' THEN actual_usd END)/1e6, 1) AS `2026-06`,
       ROUND(SUM(actual_usd)/1e6, 1)                              AS ytd,
       ROUND(SUM(plan_usd)/1e6, 1)                                AS plan_ytd,
       ROUND((SUM(actual_usd) - SUM(plan_usd))/1e6, 1)            AS var_usd,
       ROUND(SUM(actual_usd)/NULLIF(SUM(plan_usd), 0)*100 - 100, 1) AS var_pct
FROM fact_pnl
WHERE period BETWEEN '2026-01' AND '2026-06'
GROUP BY line_item, line_type;

-- The frontend then rolls these into: Total revenue, Total operating expense, Operating
-- income (= revenue − expense), and Operating margin % — per month and YTD.
