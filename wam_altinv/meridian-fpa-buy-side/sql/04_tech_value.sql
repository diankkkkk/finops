-- =====================================================================================
-- Meridian FP&A — Technology Value Lens (the marquee differentiator) + agent write-back.
-- Run/Grow/Transform, AI-vs-KTLO, revenue-generating vs keep-the-lights-on, vendor
-- consolidation, and the agent-action audit table. Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- Monthly tech spend by Run/Grow/Transform (for the 100% stacked-bar trend).
CREATE OR REPLACE VIEW v_tech_rgt_monthly AS
SELECT period, to_date(concat(period,'-01')) AS period_date, spend_class,
       SUM(forecast_usd) AS spend_usd
FROM fact_tech_initiative
GROUP BY period, spend_class;

-- Run/Grow/Transform mix for the current quarter vs the 70/20/10 benchmark.
CREATE OR REPLACE VIEW v_tech_rgt_mix AS
WITH q AS (
  SELECT spend_class, SUM(forecast_usd) AS spend_usd
  FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06')
  GROUP BY spend_class
), tot AS (SELECT SUM(spend_usd) AS total FROM q)
SELECT q.spend_class,
       q.spend_usd,
       round(q.spend_usd / t.total * 100, 1) AS pct,
       CASE q.spend_class WHEN 'Run' THEN 70.0 WHEN 'Grow' THEN 20.0 ELSE 10.0 END AS target_pct
FROM q CROSS JOIN tot t;

-- AI-value quadrant: revenue-generating vs KTLO  ×  capex vs opex, bubble = spend.
CREATE OR REPLACE VIEW v_tech_ai_quadrant AS
SELECT initiative, business_capability, ai_flag, revenue_generating, capex_opex, spend_class,
       SUM(forecast_usd) AS spend_usd,
       SUM(revenue_enabled_usd) AS revenue_enabled_usd
FROM fact_tech_initiative
WHERE period IN ('2026-04','2026-05','2026-06')
GROUP BY initiative, business_capability, ai_flag, revenue_generating, capex_opex, spend_class;

-- Sankey money-flow edges: Run/Grow/Transform -> Business Capability -> Vendor.
CREATE OR REPLACE VIEW v_tech_sankey AS
WITH q AS (
  SELECT spend_class, business_capability, vendor_name, SUM(forecast_usd) AS spend_usd
  FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06')
  GROUP BY spend_class, business_capability, vendor_name
)
SELECT spend_class AS source, business_capability AS target, spend_usd, 1 AS depth FROM q
UNION ALL
SELECT business_capability AS source, vendor_name AS target, SUM(spend_usd) AS spend_usd, 2 AS depth
FROM q GROUP BY business_capability, vendor_name;

-- Spend by business capability (treemap) with committed/forecast/potential.
CREATE OR REPLACE VIEW v_tech_by_capability AS
SELECT business_capability, spend_class,
       SUM(committed_usd) AS committed_usd,
       SUM(forecast_usd) AS forecast_usd,
       SUM(potential_savings_usd) AS potential_savings_usd,
       SUM(revenue_enabled_usd) AS revenue_enabled_usd
FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06')
GROUP BY business_capability, spend_class;

-- Committed -> Forecast -> Potential-savings bridge inputs (quarter).
CREATE OR REPLACE VIEW v_tech_spend_states AS
SELECT
  SUM(committed_usd) AS committed_usd,
  SUM(forecast_usd)  AS forecast_usd,
  SUM(potential_savings_usd) AS potential_savings_usd,
  SUM(CASE WHEN ai_flag THEN forecast_usd ELSE 0 END) AS ai_spend_usd,
  SUM(CASE WHEN revenue_generating THEN forecast_usd ELSE 0 END) AS revenue_gen_spend_usd,
  SUM(forecast_usd) AS total_usd
FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06');

-- Tech Value KPIs: % innovation (grow+transform), % AI, tech % of revenue, cost per AUM.
CREATE OR REPLACE VIEW v_tech_value_kpis AS
WITH agg AS (
  SELECT
    SUM(forecast_usd) AS total_usd,
    SUM(CASE WHEN spend_class <> 'Run' THEN forecast_usd ELSE 0 END) AS innovation_usd,
    SUM(CASE WHEN ai_flag THEN forecast_usd ELSE 0 END) AS ai_usd,
    SUM(CASE WHEN revenue_generating THEN forecast_usd ELSE 0 END) AS revgen_usd
  FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06')
),
rev AS (
  SELECT SUM(au.aum_usd * f.fee_bps/10000/12) AS q_rev
  FROM fact_aum au JOIN dim_fund f USING (fund_id)
  WHERE au.period IN ('2026-04','2026-05','2026-06')
),
aum AS (
  SELECT AVG(a.aum_usd) AS avg_aum FROM (
    SELECT period, SUM(aum_usd) AS aum_usd FROM fact_aum
    WHERE period IN ('2026-04','2026-05','2026-06') GROUP BY period) a
)
SELECT
  round(agg.total_usd, 2) AS tech_spend_q_usd,
  round(agg.innovation_usd / agg.total_usd * 100, 1) AS innovation_pct,
  round(agg.ai_usd / agg.total_usd * 100, 1) AS ai_pct,
  round(agg.total_usd / rev.q_rev * 100, 1) AS tech_pct_revenue,
  round(agg.total_usd * 4 / aum.avg_aum * 10000, 2) AS tech_cost_per_aum_bps,
  round(agg.revgen_usd / agg.total_usd * 100, 1) AS revenue_gen_pct
FROM agg CROSS JOIN rev CROSS JOIN aum;

-- Vendor consolidation pipeline: overlap-scored savings opportunities.
CREATE OR REPLACE VIEW v_vendor_consolidation AS
WITH v AS (
  SELECT vendor_name, business_capability,
         SUM(forecast_usd) AS spend_usd, SUM(potential_savings_usd) AS potential_savings_usd
  FROM fact_tech_initiative WHERE period IN ('2026-04','2026-05','2026-06')
  GROUP BY vendor_name, business_capability
)
SELECT vendor_name,
       SUM(spend_usd) AS annual_spend_usd,   -- quarter; annualize in app
       SUM(potential_savings_usd) AS potential_savings_usd,
       count(*) AS capability_count,
       round(SUM(potential_savings_usd) / nullif(SUM(spend_usd),0) * 100, 0) AS savings_pct
FROM v GROUP BY vendor_name
HAVING SUM(potential_savings_usd) > 0
ORDER BY potential_savings_usd DESC;
