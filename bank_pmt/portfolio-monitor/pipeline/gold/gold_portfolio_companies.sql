-- Gold: Master portfolio company entity built from Salesforce deals + latest extracted KPIs
-- Joins: silver.deals (closed deals = portfolio companies) + silver.extracted_financials (latest quarter)
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.portfolio_companies
COMMENT 'Master portfolio company entity - built from Salesforce closed deals enriched with latest extracted KPIs'
CLUSTER BY (status, sector)
AS
SELECT
  d.deal_id,
  d.account_name AS company_name,
  d.sector,
  d.entry_ev,
  d.entry_ebitda_multiple,
  d.equity_check AS equity_invested,
  d.deal_lead AS deal_team_lead,
  d.fund_name,
  d.close_date AS entry_date,
  d.deal_source,
  d.investment_thesis AS description,
  -- Latest quarter KPIs from extracted financials
  ef.company_id,
  ef.quarter AS latest_quarter,
  ef.revenue_ltm AS latest_revenue_ltm,
  ef.ebitda_ltm AS latest_ebitda_ltm,
  ef.ebitda_margin AS latest_ebitda_margin,
  ef.total_debt_ebitda AS latest_leverage,
  ef.interest_coverage AS latest_interest_coverage,
  ef.dscr AS latest_dscr,
  ef.free_cash_flow AS latest_fcf,
  ef.ebitda_vs_underwriting_pct,
  ef.status,
  -- Holding period
  CAST(DATEDIFF(current_date(), d.close_date) / 365.25 AS DECIMAL(4,1)) AS years_held
FROM ironshore_capital_catalog.silver.deals d
LEFT JOIN (
  SELECT *,
    ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY quarter_end_date DESC) AS rn
  FROM ironshore_capital_catalog.silver.extracted_financials
) ef
  ON d.account_name = ef.company_name
  AND ef.rn = 1
WHERE d.stage = 'Signed/Closed';
