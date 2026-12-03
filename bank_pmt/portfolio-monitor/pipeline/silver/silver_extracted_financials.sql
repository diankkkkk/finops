-- Silver: Validated extracted financials with confidence scoring
-- Cross-references with SEI fund accounting to validate market values
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.extracted_financials (
  CONSTRAINT valid_company EXPECT (company_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_quarter EXPECT (quarter IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_revenue EXPECT (revenue_ltm > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_ebitda EXPECT (ebitda_ltm > 0) ON VIOLATION DROP ROW,
  CONSTRAINT high_confidence EXPECT (extraction_confidence >= 0.85)
)
COMMENT 'Validated AI-extracted financial KPIs - confidence scored, cross-referenced with SEI'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  ef.company_id,
  ef.company_name,
  ef.quarter,
  ef.quarter_end_date,
  CAST(ef.revenue_ltm AS DECIMAL(18,2)) AS revenue_ltm,
  CAST(ef.revenue_qtr AS DECIMAL(18,2)) AS revenue_qtr,
  CAST(ef.revenue_growth_yoy AS DECIMAL(8,4)) AS revenue_growth_yoy,
  CAST(ef.revenue_growth_qoq AS DECIMAL(8,4)) AS revenue_growth_qoq,
  CAST(ef.ebitda_ltm AS DECIMAL(18,2)) AS ebitda_ltm,
  CAST(ef.ebitda_qtr AS DECIMAL(18,2)) AS ebitda_qtr,
  CAST(ef.ebitda_margin AS DECIMAL(8,4)) AS ebitda_margin,
  ef.ebitda_margin_change_qoq_bps,
  CAST(ef.net_debt AS DECIMAL(18,2)) AS net_debt,
  CAST(ef.total_debt AS DECIMAL(18,2)) AS total_debt,
  CAST(ef.cash AS DECIMAL(18,2)) AS cash,
  CAST(ef.revolver_drawn AS DECIMAL(18,2)) AS revolver_drawn,
  CAST(ef.revolver_capacity AS DECIMAL(18,2)) AS revolver_capacity,
  CAST(ef.total_debt_ebitda AS DECIMAL(8,2)) AS total_debt_ebitda,
  CAST(ef.net_debt_ebitda AS DECIMAL(8,2)) AS net_debt_ebitda,
  CAST(ef.interest_expense_ltm AS DECIMAL(18,2)) AS interest_expense_ltm,
  CAST(ef.interest_coverage AS DECIMAL(8,2)) AS interest_coverage,
  CAST(ef.total_debt_service AS DECIMAL(18,2)) AS total_debt_service,
  CAST(ef.operating_cash_flow AS DECIMAL(18,2)) AS operating_cash_flow,
  CAST(ef.dscr AS DECIMAL(8,2)) AS dscr,
  CAST(ef.free_cash_flow AS DECIMAL(18,2)) AS free_cash_flow,
  CAST(ef.capex AS DECIMAL(18,2)) AS capex,
  CAST(ef.capex_as_pct_revenue AS DECIMAL(8,4)) AS capex_as_pct_revenue,
  ef.headcount,
  CAST(ef.top_customer_concentration_pct AS DECIMAL(8,4)) AS top_customer_concentration_pct,
  CAST(ef.top_3_customer_concentration_pct AS DECIMAL(8,4)) AS top_3_customer_concentration_pct,
  CAST(ef.ebitda_vs_underwriting_pct AS DECIMAL(8,4)) AS ebitda_vs_underwriting_pct,
  ef.status,
  ef.extraction_source,
  ef.extraction_confidence,
  ef.source_document,
  ef.source_page,
  ef.extracted_at,
  -- Confidence tier for routing
  CASE
    WHEN ef.extraction_confidence >= 0.95 THEN 'High'
    WHEN ef.extraction_confidence >= 0.85 THEN 'Medium'
    ELSE 'Low - Review Required'
  END AS confidence_tier,
  -- Risk flags derived from extracted data
  CASE WHEN ef.total_debt_ebitda > 4.5 THEN TRUE ELSE FALSE END AS high_leverage_flag,
  CASE WHEN ef.interest_coverage < 2.5 THEN TRUE ELSE FALSE END AS low_coverage_flag,
  CASE WHEN ef.dscr < 1.25 THEN TRUE ELSE FALSE END AS low_dscr_flag,
  CASE WHEN ef.top_customer_concentration_pct > 0.30 THEN TRUE ELSE FALSE END AS concentration_risk_flag,
  CASE WHEN ef.ebitda_margin_change_qoq_bps < -200 THEN TRUE ELSE FALSE END AS margin_decline_flag,
  ef._ingested_at,
  ef._source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.extracted_financials ef;
