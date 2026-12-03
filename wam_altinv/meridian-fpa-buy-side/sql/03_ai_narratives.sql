-- =====================================================================================
-- Meridian FP&A — AI variance narratives (Phase 5), grounded in the driver data so every
-- narrative is literally true. Uses ai_query() with a foundation model endpoint.
-- The prompt is fed the ACTUAL numbers + drivers, so the model explains, it doesn't invent.
-- Replace {{CATALOG}}/{{SCHEMA}} before running.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- Assemble grounded facts per category for the current quarter, then ask the model to
-- write a 2-3 sentence board-ready explanation using ONLY those facts.
CREATE OR REPLACE TABLE fact_variance_narrative AS
WITH ctx AS (
  SELECT
    v.cost_category,
    v.actual_usd, v.budget_usd, v.variance_usd, v.variance_pct, v.variance_flag,
    -- driver context: research headcount + research cloud growth (for comp/tech)
    (SELECT headcount FROM fact_headcount
       WHERE team='Quant Research' AND period='2026-06')                        AS research_hc_jun,
    (SELECT headcount FROM fact_headcount
       WHERE team='Quant Research' AND period='2026-03')                        AS research_hc_mar,
    (SELECT round(SUM(amount_usd),0) FROM fact_cloud_billing
       WHERE cost_center_id='CC11' AND period IN ('2026-04','2026-05','2026-06')) AS research_cloud_q2,
    (SELECT round(SUM(amount_usd),0) FROM fact_cloud_billing
       WHERE cost_center_id='CC11' AND period IN ('2026-01','2026-02','2026-03')) AS research_cloud_q1
  FROM v_variance_by_category v
  WHERE v.period = '2026-06'
),
prompted AS (
  SELECT *,
    concat(
      'You are an FP&A analyst writing 2-3 sentence board commentary for Meridian Capital. ',
      'Explain the variance using ONLY these facts, no invention. Category: ', cost_category,
      '. Actual $', cast(actual_usd as string), ', Budget $', cast(budget_usd as string),
      ', Variance $', cast(variance_usd as string), ' (', cast(variance_pct as string), '%, ', variance_flag, '). ',
      'Context: Quant Research headcount went from ', cast(research_hc_mar as string), ' (Mar) to ',
      cast(research_hc_jun as string), ' (Jun) due to a 45-person research expansion. ',
      'Research cost-center cloud spend was $', cast(research_cloud_q1 as string), ' in Q1 and $',
      cast(research_cloud_q2 as string), ' in Q2. Be specific and quantitative.'
    ) AS prompt
  FROM ctx
)
SELECT
  cost_category, actual_usd, budget_usd, variance_usd, variance_pct, variance_flag,
  ai_query('databricks-claude-sonnet-4-6', prompt) AS narrative,
  prompt AS narrative_prompt   -- kept for the glass box: shows exactly what grounded the model
FROM prompted;

-- Board commentary draft: one paragraph summarizing the whole quarter, grounded in the KPIs.
CREATE OR REPLACE VIEW v_board_commentary AS
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'Write a 4-5 sentence board variance commentary for Meridian Capital''s CFO. Use ONLY these facts. ',
    'Q1 2026 expense ratio ', cast((SELECT expense_ratio_bps FROM v_expense_ratio_quarterly WHERE fiscal_quarter='2026-Q1') as string),
    ' bps, Q2 2026 ', cast((SELECT expense_ratio_bps FROM v_expense_ratio_quarterly WHERE fiscal_quarter='2026-Q2') as string),
    ' bps. Drivers: a 45-person quant research expansion lifted compensation and drove a model-training compute spike, ',
    'while net AUM outflows shrank the denominator. Recommend a credible path back toward plan by Q4 via vendor consolidation and right-sizing compute.'
  )
) AS board_commentary;
