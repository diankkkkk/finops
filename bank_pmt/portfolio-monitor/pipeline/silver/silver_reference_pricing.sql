-- Silver: Bloomberg reference data joined with securities master
-- Cross-source enrichment: Bloomberg pricing + GoldenSource master attributes
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.silver.reference_pricing (
  CONSTRAINT valid_identifier EXPECT (ID_BB_UNIQUE IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_price EXPECT (PX_LAST > 0 OR SECURITY_TYP = 'Private') ON VIOLATION DROP ROW,
  CONSTRAINT price_not_stale EXPECT (DATEDIFF(current_date(), PRICING_DATE) <= 5),
  CONSTRAINT bid_ask_valid EXPECT (PX_ASK >= PX_BID OR PX_ASK IS NULL),
  CONSTRAINT reasonable_spread EXPECT ((PX_ASK - PX_BID) / NULLIF(PX_LAST, 0) < 0.10 OR PX_LAST IS NULL)
)
COMMENT 'Bloomberg pricing enriched with GoldenSource master data via CUSIP join'
CLUSTER BY (PRICING_DATE, MARKET_SECTOR_DES)
AS
SELECT
  bb.ID_BB_UNIQUE,
  bb.FIGI,
  bb.COMPOSITE_FIGI,
  bb.ID_ISIN,
  bb.ID_CUSIP,
  bb.ID_SEDOL1,
  bb.TICKER,
  bb.NAME,
  bb.SECURITY_TYP,
  bb.MARKET_SECTOR_DES,
  bb.CRNCY,
  bb.EXCH_CODE,
  bb.COUNTRY_ISO,
  bb.INDUSTRY_SECTOR,
  bb.INDUSTRY_GROUP,
  bb.INDUSTRY_SUBGROUP,
  bb.RTG_SP,
  bb.RTG_MOODY,
  bb.RTG_FITCH,
  CAST(bb.PX_LAST AS DECIMAL(18,4)) AS px_last,
  CAST(bb.PX_BID AS DECIMAL(18,4)) AS px_bid,
  CAST(bb.PX_ASK AS DECIMAL(18,4)) AS px_ask,
  CAST(bb.PX_VOLUME AS DECIMAL(18,0)) AS px_volume,
  CAST(bb.PX_CLOSE_1D AS DECIMAL(18,4)) AS px_close_1d,
  CAST(bb.CPN AS DECIMAL(8,4)) AS coupon,
  bb.MATURITY,
  CAST(bb.YLD_YTM_MID AS DECIMAL(8,4)) AS yield_to_maturity,
  bb.PRICING_DATE,
  -- GoldenSource enrichment
  gs.GS_SECURITY_ID,
  gs.SECURITY_NAME AS gs_security_name,
  gs.ASSET_CLASS AS gs_asset_class,
  gs.INSTRUMENT_TYPE AS gs_instrument_type,
  gs.ISSUER_NAME AS gs_issuer_name,
  gs.GOLDEN_COPY_FLAG,
  -- Quality flags
  CASE
    WHEN bb.PX_LAST IS NOT NULL AND bb.PX_CLOSE_1D IS NOT NULL
      AND ABS((bb.PX_LAST - bb.PX_CLOSE_1D) / NULLIF(bb.PX_CLOSE_1D, 0)) > 0.20 THEN 'OUTLIER'
    WHEN bb.PRICING_DATE IS NOT NULL AND DATEDIFF(current_date(), bb.PRICING_DATE) > 3 THEN 'STALE'
    WHEN bb.PX_LAST IS NULL THEN 'NO_PRICE'
    ELSE 'VALID'
  END AS price_quality_flag
FROM ironshore_capital_catalog.bronze_pipeline.bloomberg_reference bb
LEFT JOIN ironshore_capital_catalog.silver.securities_master gs
  ON bb.ID_CUSIP = gs.CUSIP
  AND gs.IS_CURRENT = TRUE;
