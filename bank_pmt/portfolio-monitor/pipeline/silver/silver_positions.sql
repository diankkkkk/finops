-- Silver: Charles River IBOR positions enriched with securities master + Bloomberg pricing
-- KEY cross-source join: CR positions + GoldenSource master + Bloomberg pricing via CUSIP
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.silver.positions (
  CONSTRAINT valid_account EXPECT (ACCOUNT_CODE IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_security EXPECT (SECURITY_ID IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_market_value EXPECT (MARKET_VALUE > 0 OR INSTRUMENT_TYPE = 'Cash') ON VIOLATION DROP ROW,
  CONSTRAINT valid_pct_nav EXPECT (PCT_OF_NAV BETWEEN 0 AND 100),
  CONSTRAINT compliant_position EXPECT (COMPLIANCE_STATUS != 'Breach')
)
COMMENT 'Charles River positions enriched with GoldenSource master data and Bloomberg pricing via CUSIP'
CLUSTER BY (POSITION_DATE, ACCOUNT_CODE)
AS
SELECT
  pos.ACCOUNT_CODE,
  pos.ACCOUNT_NAME,
  pos.SECURITY_ID,
  pos.CUSIP,
  pos.ISIN,
  pos.SEDOL,
  pos.TICKER,
  pos.SECURITY_DESC,
  pos.ASSET_CLASS,
  pos.INSTRUMENT_TYPE,
  pos.POSITION_DATE,
  CAST(pos.QUANTITY AS DECIMAL(18,4)) AS quantity,
  CAST(pos.MARKET_VALUE AS DECIMAL(18,2)) AS market_value,
  CAST(pos.COST_BASIS AS DECIMAL(18,2)) AS cost_basis,
  CAST(pos.UNREALIZED_PNL AS DECIMAL(18,2)) AS unrealized_pnl,
  CAST(pos.REALIZED_PNL_YTD AS DECIMAL(18,2)) AS realized_pnl_ytd,
  CAST(pos.ACCRUED_INTEREST AS DECIMAL(18,2)) AS accrued_interest,
  CAST(pos.PRICE AS DECIMAL(18,6)) AS price,
  pos.PRICE_SOURCE,
  pos.CURRENCY,
  CAST(pos.MARKET_VALUE_BASE AS DECIMAL(18,2)) AS market_value_base,
  CAST(pos.PCT_OF_NAV AS DECIMAL(8,4)) AS pct_of_nav,
  pos.SECTOR_CLASSIFICATION,
  pos.CREDIT_RATING,
  pos.MATURITY_DATE,
  CAST(pos.DURATION AS DECIMAL(8,4)) AS duration,
  CAST(pos.YIELD AS DECIMAL(8,4)) AS yield,
  pos.COMPLIANCE_STATUS,
  pos.POSITION_SOURCE,
  -- GoldenSource securities master enrichment
  gs.GS_SECURITY_ID,
  gs.SECURITY_NAME AS gs_security_name,
  gs.ISSUER_NAME AS gs_issuer_name,
  gs.INDUSTRY_SECTOR AS gs_industry_sector,
  gs.INDUSTRY_GROUP AS gs_industry_group,
  gs.CREDIT_RATING_SP AS gs_credit_rating,
  gs.GOLDEN_COPY_FLAG,
  -- Bloomberg pricing enrichment
  bb.PX_LAST AS bb_last_price,
  bb.PX_BID AS bb_bid,
  bb.PX_ASK AS bb_ask,
  bb.PRICING_DATE AS bb_pricing_date,
  -- Price variance detection: CR price vs Bloomberg price
  CASE
    WHEN bb.PX_LAST IS NOT NULL AND pos.PRICE IS NOT NULL AND pos.PRICE > 0
    THEN CAST(ABS(pos.PRICE - bb.PX_LAST) / pos.PRICE AS DECIMAL(8,4))
    ELSE NULL
  END AS price_variance_pct,
  CASE
    WHEN bb.PX_LAST IS NOT NULL AND pos.PRICE IS NOT NULL AND pos.PRICE > 0
      AND ABS(pos.PRICE - bb.PX_LAST) / pos.PRICE > 0.05 THEN 'PRICE_MISMATCH'
    WHEN gs.GS_SECURITY_ID IS NULL THEN 'NO_MASTER_MATCH'
    ELSE 'CLEAN'
  END AS enrichment_status
FROM ironshore_capital_catalog.bronze_pipeline.charles_river_positions pos
LEFT JOIN ironshore_capital_catalog.silver.securities_master gs
  ON pos.CUSIP = gs.CUSIP
  AND gs.IS_CURRENT = TRUE
LEFT JOIN ironshore_capital_catalog.bronze_pipeline.bloomberg_reference bb
  ON pos.CUSIP = bb.ID_CUSIP;
