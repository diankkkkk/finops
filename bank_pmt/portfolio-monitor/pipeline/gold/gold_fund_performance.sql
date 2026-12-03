-- Gold: Fund-level performance aggregated from SEI fund accounting + extracted financials
-- Joins: silver.fund_accounting (NAV/positions) + silver.extracted_financials (portfolio company values)
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.fund_performance
COMMENT 'Fund performance metrics aggregated from SEI positions and extracted portfolio company KPIs'
CLUSTER BY (ACCOUNT_ID)
AS
WITH fund_nav AS (
  -- Get fund-level NAV from SEI (one row per fund)
  SELECT
    ACCOUNT_ID,
    ACCOUNT_NAME AS fund_name,
    AS_OF_DATE,
    MAX(TOTAL_NAV) AS total_nav,
    MAX(NAV_PER_SHARE) AS nav_per_share,
    MAX(SHARES_OUTSTANDING) AS shares_outstanding,
    COUNT(*) AS num_positions,
    SUM(market_value_local) AS total_market_value,
    SUM(cost_basis) AS total_cost_basis,
    SUM(unrealized_gl) AS total_unrealized_gl
  FROM ironshore_capital_catalog.silver.fund_accounting
  GROUP BY ACCOUNT_ID, ACCOUNT_NAME, AS_OF_DATE
),
pe_holdings AS (
  -- PE positions specifically (Alternative asset class)
  SELECT
    ACCOUNT_ID,
    COUNT(*) AS num_pe_holdings,
    SUM(market_value_local) AS pe_market_value,
    SUM(cost_basis) AS pe_cost_basis,
    SUM(unrealized_gl) AS pe_unrealized_gl
  FROM ironshore_capital_catalog.silver.fund_accounting
  WHERE ASSET_CLASS = 'Alternative'
  GROUP BY ACCOUNT_ID
),
public_holdings AS (
  -- Public market positions
  SELECT
    ACCOUNT_ID,
    COUNT(*) AS num_public_holdings,
    SUM(market_value_local) AS public_market_value,
    SUM(CASE WHEN ASSET_CLASS = 'Equity' THEN market_value_local ELSE 0 END) AS equity_value,
    SUM(CASE WHEN ASSET_CLASS = 'Fixed Income' THEN market_value_local ELSE 0 END) AS fixed_income_value
  FROM ironshore_capital_catalog.silver.fund_accounting
  WHERE ASSET_CLASS != 'Alternative'
  GROUP BY ACCOUNT_ID
)
SELECT
  fn.ACCOUNT_ID,
  fn.fund_name,
  fn.AS_OF_DATE,
  fn.total_nav,
  fn.nav_per_share,
  fn.shares_outstanding,
  fn.num_positions,
  fn.total_market_value,
  fn.total_cost_basis,
  fn.total_unrealized_gl,
  -- PE allocation
  pe.num_pe_holdings,
  pe.pe_market_value,
  pe.pe_cost_basis,
  pe.pe_unrealized_gl,
  CAST(pe.pe_market_value / NULLIF(fn.total_nav, 0) AS DECIMAL(6,4)) AS pe_allocation_pct,
  -- Public allocation
  pub.num_public_holdings,
  pub.public_market_value,
  pub.equity_value,
  pub.fixed_income_value,
  CAST(pub.public_market_value / NULLIF(fn.total_nav, 0) AS DECIMAL(6,4)) AS public_allocation_pct,
  -- MOIC from PE holdings
  CAST(pe.pe_market_value / NULLIF(pe.pe_cost_basis, 0) AS DECIMAL(6,2)) AS pe_moic
FROM fund_nav fn
LEFT JOIN pe_holdings pe ON fn.ACCOUNT_ID = pe.ACCOUNT_ID
LEFT JOIN public_holdings pub ON fn.ACCOUNT_ID = pub.ACCOUNT_ID;
