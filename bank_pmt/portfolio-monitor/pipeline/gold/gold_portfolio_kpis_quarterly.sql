-- Gold: All companies x all KPIs, current + trailing quarters
-- Built FROM silver.extracted_financials + silver.deals for company metadata
-- Enriched with QoQ trends and risk flags
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.portfolio_kpis_quarterly
COMMENT 'Portfolio KPIs with trailing trends and risk flags - built from AI-extracted financials joined with deal metadata'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  ef.company_id,
  ef.company_name,
  ef.quarter,
  ef.quarter_end_date,
  d.sector,
  d.fund_name,
  d.deal_lead AS deal_team_lead,
  ef.revenue_ltm,
  ef.revenue_qtr,
  ef.revenue_growth_yoy,
  ef.revenue_growth_qoq,
  ef.ebitda_ltm,
  ef.ebitda_qtr,
  ef.ebitda_margin,
  ef.ebitda_margin_change_qoq_bps,
  ef.net_debt,
  ef.total_debt,
  ef.cash,
  ef.revolver_drawn,
  ef.revolver_capacity,
  ef.total_debt_ebitda AS leverage,
  ef.net_debt_ebitda AS net_leverage,
  ef.interest_expense_ltm,
  ef.interest_coverage,
  ef.total_debt_service,
  ef.operating_cash_flow,
  ef.dscr,
  ef.free_cash_flow,
  ef.capex,
  ef.capex_as_pct_revenue,
  ef.headcount,
  ef.top_customer_concentration_pct,
  ef.top_3_customer_concentration_pct,
  ef.ebitda_vs_underwriting_pct,
  ef.status,
  ef.extraction_source,
  ef.extraction_confidence,
  ef.confidence_tier,
  ef.source_document,
  -- Risk flags (from silver)
  ef.high_leverage_flag,
  ef.low_coverage_flag,
  ef.low_dscr_flag,
  ef.concentration_risk_flag,
  ef.margin_decline_flag
FROM ironshore_capital_catalog.silver.extracted_financials ef
LEFT JOIN ironshore_capital_catalog.silver.deals d
  ON ef.company_name = d.account_name
  AND d.stage = 'Signed/Closed';
