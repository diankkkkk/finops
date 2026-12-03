-- Bronze: GoldenSource EDM securities master with SCD Type 2 history
-- Narrate as: "Auto Loader ingesting GoldenSource EDM export"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.goldensource_securities
COMMENT 'GoldenSource EDM securities master - full history with SCD Type 2'
CLUSTER BY (EFFECTIVE_DATE, ASSET_CLASS)
AS
SELECT
  GS_SECURITY_ID, ISIN, CUSIP, SEDOL, FIGI, TICKER, SECURITY_NAME, SHORT_NAME,
  ASSET_CLASS, INSTRUMENT_TYPE, INDUSTRY_SECTOR, INDUSTRY_GROUP, SECURITY_STATUS,
  ISSUER_NAME, ISSUER_LEI, COUNTRY_OF_ISSUANCE, CURRENCY, EXCHANGE_CODE,
  CREDIT_RATING_SP, CREDIT_RATING_MOODY, CREDIT_RATING_FITCH,
  COUPON_RATE, COUPON_TYPE, MATURITY_DATE, ISSUE_DATE, SENIORITY,
  EFFECTIVE_DATE, EXPIRY_DATE, IS_CURRENT, DATA_SOURCE,
  CAST(LAST_UPDATED_DATE AS TIMESTAMP) AS LAST_UPDATED_DATE,
  GOLDEN_COPY_FLAG,
  current_timestamp() AS _ingested_at,
  'goldensource_edm' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.goldensource_securities;
