-- Silver: SEI fund accounting enriched with securities master via CUSIP
-- Cross-source join: SEI positions + GoldenSource master for security classification
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.fund_accounting (
  CONSTRAINT valid_account EXPECT (ACCOUNT_ID IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_security EXPECT (SECURITY_ID IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_market_value EXPECT (MARKET_VALUE_LOCAL > 0 OR ASSET_CLASS = 'Cash') ON VIOLATION DROP ROW,
  CONSTRAINT valid_nav EXPECT (TOTAL_NAV > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_price EXPECT (PRICE >= 0),
  CONSTRAINT valid_shares EXPECT (SHARES_UNITS >= 0)
)
COMMENT 'SEI fund accounting enriched with GoldenSource securities master via CUSIP'
CLUSTER BY (AS_OF_DATE, ACCOUNT_ID)
AS
SELECT
  sei.ACCOUNT_ID,
  sei.ACCOUNT_NAME,
  sei.AS_OF_DATE,
  sei.SECURITY_ID,
  sei.CUSIP,
  sei.ISIN,
  sei.TICKER,
  sei.SECURITY_DESC,
  sei.ASSET_CLASS,
  sei.SECURITY_TYPE,
  sei.CURRENCY,
  CAST(sei.SHARES_UNITS AS DECIMAL(18,4)) AS shares_units,
  CAST(sei.PRICE AS DECIMAL(18,6)) AS price,
  sei.PRICE_DATE,
  CAST(sei.MARKET_VALUE_LOCAL AS DECIMAL(18,2)) AS market_value_local,
  CAST(sei.MARKET_VALUE_BASE AS DECIMAL(18,2)) AS market_value_base,
  CAST(sei.COST_BASIS AS DECIMAL(18,2)) AS cost_basis,
  CAST(sei.UNREALIZED_GL AS DECIMAL(18,2)) AS unrealized_gl,
  CAST(sei.ACCRUED_INCOME AS DECIMAL(18,2)) AS accrued_income,
  sei.NAV_DATE,
  CAST(sei.TOTAL_NAV AS DECIMAL(18,2)) AS total_nav,
  CAST(sei.NAV_PER_SHARE AS DECIMAL(18,6)) AS nav_per_share,
  CAST(sei.SHARES_OUTSTANDING AS DECIMAL(18,4)) AS shares_outstanding,
  -- GoldenSource enrichment
  gs.GS_SECURITY_ID,
  gs.SECURITY_NAME AS gs_security_name,
  gs.INDUSTRY_SECTOR AS gs_industry_sector,
  gs.ISSUER_NAME AS gs_issuer_name,
  gs.GOLDEN_COPY_FLAG,
  -- Reconciliation flag: does this SEI position exist in GoldenSource?
  CASE
    WHEN gs.GS_SECURITY_ID IS NOT NULL THEN 'MATCHED'
    ELSE 'UNMATCHED'
  END AS master_match_status,
  sei._ingested_at,
  sei._source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.sei_fund_accounting sei
LEFT JOIN ironshore_capital_catalog.silver.securities_master gs
  ON sei.CUSIP = gs.CUSIP
  AND gs.IS_CURRENT = TRUE;
