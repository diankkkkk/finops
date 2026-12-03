-- Gold: Aggregated health scorecard per portfolio company
-- THE key executive dashboard table - aggregates KPIs, covenants, commentary, and positions
-- Joins across ALL silver tables: extracted_financials + extracted_covenants + extracted_commentary + positions + deals
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.portfolio_health_scorecard
COMMENT 'Portfolio health scorecard - aggregated from extracted financials, covenants, commentary, and fund positions'
CLUSTER BY (status, sector)
AS
WITH latest_kpis AS (
  SELECT *
  FROM ironshore_capital_catalog.silver.extracted_financials
  WHERE quarter = (SELECT quarter FROM ironshore_capital_catalog.silver.extracted_financials ORDER BY quarter_end_date DESC LIMIT 1)
),
prev_kpis AS (
  SELECT company_id, total_debt_ebitda AS prev_leverage
  FROM ironshore_capital_catalog.silver.extracted_financials
  WHERE quarter = (
    SELECT quarter FROM ironshore_capital_catalog.silver.extracted_financials
    WHERE quarter < (SELECT quarter FROM ironshore_capital_catalog.silver.extracted_financials ORDER BY quarter_end_date DESC LIMIT 1)
    ORDER BY quarter_end_date DESC LIMIT 1
  )
),
covenant_summary AS (
  SELECT
    company_id,
    quarter,
    MIN(headroom) AS min_covenant_headroom,
    CASE WHEN SUM(CASE WHEN compliance_status = 'Breach' THEN 1 ELSE 0 END) > 0 THEN 'Breach' ELSE 'Pass' END AS covenant_status,
    COUNT(*) AS covenants_tested,
    SUM(CASE WHEN compliance_status = 'Pass' THEN 1 ELSE 0 END) AS covenants_passed
  FROM ironshore_capital_catalog.silver.extracted_covenants
  WHERE quarter = (SELECT quarter FROM ironshore_capital_catalog.silver.extracted_covenants ORDER BY quarter_end_date DESC LIMIT 1)
  GROUP BY company_id, quarter
),
sentiment_summary AS (
  SELECT
    company_id,
    quarter,
    FIRST_VALUE(sentiment) OVER (PARTITION BY company_id ORDER BY COUNT(*) DESC) AS dominant_sentiment,
    AVG(confidence_score) AS avg_confidence
  FROM ironshore_capital_catalog.silver.extracted_commentary
  WHERE quarter = (SELECT quarter FROM ironshore_capital_catalog.silver.extracted_commentary ORDER BY quarter_end_date DESC LIMIT 1)
  GROUP BY company_id, quarter, sentiment
),
dominant_sentiment AS (
  SELECT DISTINCT company_id, FIRST_VALUE(dominant_sentiment) OVER (PARTITION BY company_id ORDER BY avg_confidence DESC) AS mgmt_sentiment
  FROM sentiment_summary
),
position_values AS (
  -- Get current position values from Charles River (cross-referenced with securities master)
  SELECT
    ACCOUNT_CODE,
    CUSIP,
    market_value,
    cost_basis,
    unrealized_pnl,
    gs_security_name
  FROM ironshore_capital_catalog.silver.positions
  WHERE ASSET_CLASS = 'Alternative'
)
SELECT
  k.company_id,
  k.company_name,
  d.sector,
  d.fund_name,
  k.status,
  k.quarter,
  k.revenue_ltm,
  k.revenue_growth_yoy,
  k.ebitda_ltm,
  k.ebitda_margin,
  k.ebitda_margin_change_qoq_bps,
  k.total_debt_ebitda,
  CAST(k.total_debt_ebitda - COALESCE(pk.prev_leverage, k.total_debt_ebitda) AS DECIMAL(8,2)) AS leverage_change_qoq,
  k.interest_coverage,
  k.dscr,
  k.free_cash_flow,
  k.top_customer_concentration_pct,
  CAST(COALESCE(cs.min_covenant_headroom, 0) AS DECIMAL(8,2)) AS min_covenant_headroom,
  COALESCE(cs.covenant_status, 'No Data') AS covenant_status,
  COALESCE(cs.covenants_tested, 0) AS covenants_tested,
  COALESCE(cs.covenants_passed, 0) AS covenants_passed,
  k.ebitda_vs_underwriting_pct,
  COALESCE(ds.mgmt_sentiment, 'No Data') AS mgmt_sentiment,
  k.extraction_confidence AS extraction_confidence_avg,
  d.deal_lead AS deal_team_lead,
  d.entry_ev,
  d.equity_check AS equity_invested,
  d.investment_thesis AS description,
  k.confidence_tier,
  -- Composite risk score (0-100, higher = more risk)
  CAST(
    (CASE WHEN k.total_debt_ebitda > 4.5 THEN 25 WHEN k.total_debt_ebitda > 3.5 THEN 10 ELSE 0 END) +
    (CASE WHEN k.interest_coverage < 2.5 THEN 25 WHEN k.interest_coverage < 3.0 THEN 10 ELSE 0 END) +
    (CASE WHEN k.dscr < 1.25 THEN 20 WHEN k.dscr < 1.5 THEN 8 ELSE 0 END) +
    (CASE WHEN COALESCE(cs.covenant_status, 'Pass') = 'Breach' THEN 20 ELSE 0 END) +
    (CASE WHEN COALESCE(ds.mgmt_sentiment, 'Neutral') IN ('Negative', 'Concerning') THEN 10 ELSE 0 END)
  AS INT) AS composite_risk_score
FROM latest_kpis k
LEFT JOIN ironshore_capital_catalog.silver.deals d
  ON k.company_name = d.account_name
  AND d.stage = 'Signed/Closed'
LEFT JOIN prev_kpis pk
  ON k.company_id = pk.company_id
LEFT JOIN covenant_summary cs
  ON k.company_id = cs.company_id
LEFT JOIN dominant_sentiment ds
  ON k.company_id = ds.company_id;
