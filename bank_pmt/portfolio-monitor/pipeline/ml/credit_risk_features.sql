-- ML Feature Pipeline: Credit Risk Early Warning Features
-- Consumes from gold.portfolio_kpis_quarterly and gold.covenant_compliance
-- Produces a feature table for LightGBM credit risk model training & serving
--
-- Features:
--   1. QoQ deltas (leverage, margin, coverage, DSCR)
--   2. Rolling 4Q averages (margin, leverage, coverage, DSCR)
--   3. Trend indicators (consecutive quarters of deterioration)
--   4. Covenant proximity (min headroom, near-breach count)
--   5. Label: next_quarter_deterioration (1 if status worsens next quarter)

CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.ml.credit_risk_features
COMMENT 'Engineered features for credit risk early warning model'
AS
WITH kpis AS (
  SELECT
    company_id,
    company_name,
    quarter,
    quarter_end_date,
    sector,
    fund_name,
    revenue_ltm,
    revenue_growth_yoy,
    revenue_growth_qoq,
    ebitda_ltm,
    ebitda_margin,
    ebitda_margin_change_qoq_bps,
    total_debt,
    net_debt,
    leverage,
    net_leverage,
    interest_coverage,
    dscr,
    free_cash_flow,
    capex_as_pct_revenue,
    headcount,
    top_customer_concentration_pct,
    top_3_customer_concentration_pct,
    ebitda_vs_underwriting_pct,
    status,
    high_leverage_flag,
    low_coverage_flag,
    low_dscr_flag,
    concentration_risk_flag,
    margin_decline_flag,
    -- QoQ deltas via LAG
    leverage - LAG(leverage) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS leverage_delta_qoq,
    ebitda_margin - LAG(ebitda_margin) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS margin_delta_qoq,
    interest_coverage - LAG(interest_coverage) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS interest_coverage_delta_qoq,
    dscr - LAG(dscr) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS dscr_delta_qoq,
    free_cash_flow - LAG(free_cash_flow) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS fcf_delta_qoq,
    -- Rolling 4Q averages
    AVG(ebitda_margin) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS margin_rolling_4q_avg,
    AVG(leverage) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS leverage_rolling_4q_avg,
    AVG(interest_coverage) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS interest_coverage_rolling_4q_avg,
    AVG(dscr) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS dscr_rolling_4q_avg,
    -- Current vs rolling average (deviation signals)
    leverage - AVG(leverage) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS leverage_vs_rolling_avg,
    ebitda_margin - AVG(ebitda_margin) OVER (PARTITION BY company_id ORDER BY quarter_end_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
      AS margin_vs_rolling_avg,
    -- Quarter sequence number (for model to learn time effects)
    ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS quarter_seq,
    -- Next quarter status for label
    LEAD(status) OVER (PARTITION BY company_id ORDER BY quarter_end_date)
      AS next_quarter_status
  FROM ironshore_capital_catalog.gold.portfolio_kpis_quarterly
),

-- Covenant proximity features: aggregate per company per quarter
covenant_agg AS (
  SELECT
    company_id,
    quarter,
    -- Minimum headroom across all covenants (most stressed)
    MIN(headroom) AS min_covenant_headroom,
    -- Minimum headroom as pct of threshold
    MIN(headroom_pct) AS min_covenant_headroom_pct,
    -- Number of covenants within 15% of threshold (near-breach)
    SUM(CASE WHEN headroom_pct < 0.15 THEN 1 ELSE 0 END) AS covenants_near_breach,
    -- Number of actual breaches
    SUM(CASE WHEN compliance_status = 'Breach' THEN 1 ELSE 0 END) AS covenant_breach_count,
    -- Any cure rights available
    MAX(CASE WHEN cure_right_available THEN 1 ELSE 0 END) AS has_cure_right
  FROM ironshore_capital_catalog.gold.covenant_compliance
  GROUP BY company_id, quarter
),

-- Trend indicators: count consecutive quarters of deterioration
trends AS (
  SELECT
    company_id,
    quarter,
    quarter_end_date,
    -- Consecutive quarters where leverage increased
    CASE WHEN leverage > LAG(leverage) OVER w
      AND LAG(leverage) OVER w > LAG(leverage, 2) OVER w
      AND LAG(leverage, 2) OVER w > LAG(leverage, 3) OVER w THEN 4
    WHEN leverage > LAG(leverage) OVER w
      AND LAG(leverage) OVER w > LAG(leverage, 2) OVER w THEN 3
    WHEN leverage > LAG(leverage) OVER w THEN 2
    ELSE 0 END AS consecutive_leverage_increases,
    -- Consecutive quarters where margin declined
    CASE WHEN ebitda_margin < LAG(ebitda_margin) OVER w
      AND LAG(ebitda_margin) OVER w < LAG(ebitda_margin, 2) OVER w
      AND LAG(ebitda_margin, 2) OVER w < LAG(ebitda_margin, 3) OVER w THEN 4
    WHEN ebitda_margin < LAG(ebitda_margin) OVER w
      AND LAG(ebitda_margin) OVER w < LAG(ebitda_margin, 2) OVER w THEN 3
    WHEN ebitda_margin < LAG(ebitda_margin) OVER w THEN 2
    ELSE 0 END AS consecutive_margin_declines,
    -- Consecutive quarters where DSCR declined
    CASE WHEN dscr < LAG(dscr) OVER w
      AND LAG(dscr) OVER w < LAG(dscr, 2) OVER w THEN 3
    WHEN dscr < LAG(dscr) OVER w THEN 2
    ELSE 0 END AS consecutive_dscr_declines
  FROM ironshore_capital_catalog.gold.portfolio_kpis_quarterly
  WINDOW w AS (PARTITION BY company_id ORDER BY quarter_end_date)
)

SELECT
  -- Keys
  k.company_id,
  k.quarter,
  k.quarter_end_date,

  -- Context (not features, but useful for joins)
  k.company_name,
  k.sector,
  k.fund_name,

  -- Raw KPIs (model features)
  k.revenue_ltm,
  k.revenue_growth_yoy,
  k.revenue_growth_qoq,
  k.ebitda_ltm,
  k.ebitda_margin,
  k.leverage,
  k.net_leverage,
  k.interest_coverage,
  k.dscr,
  k.free_cash_flow,
  k.capex_as_pct_revenue,
  k.top_customer_concentration_pct,
  k.top_3_customer_concentration_pct,
  k.ebitda_vs_underwriting_pct,

  -- QoQ deltas
  k.leverage_delta_qoq,
  k.margin_delta_qoq,
  k.interest_coverage_delta_qoq,
  k.dscr_delta_qoq,
  k.fcf_delta_qoq,

  -- Rolling averages
  k.margin_rolling_4q_avg,
  k.leverage_rolling_4q_avg,
  k.interest_coverage_rolling_4q_avg,
  k.dscr_rolling_4q_avg,

  -- Deviation from rolling average
  k.leverage_vs_rolling_avg,
  k.margin_vs_rolling_avg,

  -- Trend indicators
  t.consecutive_leverage_increases,
  t.consecutive_margin_declines,
  t.consecutive_dscr_declines,

  -- Covenant proximity
  c.min_covenant_headroom,
  c.min_covenant_headroom_pct,
  c.covenants_near_breach,
  c.covenant_breach_count,
  c.has_cure_right,

  -- Boolean risk flags (from gold)
  k.high_leverage_flag,
  k.low_coverage_flag,
  k.low_dscr_flag,
  k.concentration_risk_flag,
  k.margin_decline_flag,

  -- Sequence
  k.quarter_seq,

  -- Current status
  k.status AS current_status,

  -- LABEL: next quarter deterioration
  -- 1 if status worsens: On Track -> Watch/Action Required, or Watch -> Action Required
  CASE
    WHEN k.next_quarter_status IS NULL THEN NULL  -- last quarter, no label
    WHEN k.status = 'On Track' AND k.next_quarter_status IN ('Watch', 'Action Required') THEN 1
    WHEN k.status = 'Watch' AND k.next_quarter_status = 'Action Required' THEN 1
    ELSE 0
  END AS next_quarter_deterioration

FROM kpis k
LEFT JOIN covenant_agg c
  ON k.company_id = c.company_id AND k.quarter = c.quarter
LEFT JOIN trends t
  ON k.company_id = t.company_id AND k.quarter = t.quarter
ORDER BY k.company_id, k.quarter_end_date;
