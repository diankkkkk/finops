-- Silver: Charles River compliance checks enriched with securities master
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.compliance_checks (
  CONSTRAINT valid_check EXPECT (CHECK_ID IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_result EXPECT (RESULT IN ('Pass', 'Fail', 'Warning', 'Override')) ON VIOLATION DROP ROW,
  CONSTRAINT valid_account EXPECT (ACCOUNT_CODE IS NOT NULL) ON VIOLATION DROP ROW
)
COMMENT 'Charles River compliance checks enriched with GoldenSource security details'
CLUSTER BY (CHECK_TIMESTAMP, RESULT)
AS
SELECT
  chk.CHECK_ID,
  chk.CHECK_TYPE,
  chk.CHECK_TIMESTAMP,
  chk.ACCOUNT_CODE,
  chk.ACCOUNT_NAME,
  chk.ORDER_ID,
  chk.SECURITY_ID,
  chk.TICKER,
  chk.RULE_ID,
  chk.RULE_NAME,
  chk.RULE_CATEGORY,
  chk.REGULATION,
  chk.LIMIT_TYPE,
  chk.LIMIT_VALUE,
  chk.ACTUAL_VALUE,
  chk.RESULT,
  chk.SEVERITY,
  chk.OVERRIDE_BY,
  chk.OVERRIDE_REASON,
  chk.RESOLUTION_STATUS,
  chk.RESOLUTION_NOTES,
  -- GoldenSource enrichment
  gs.GS_SECURITY_ID,
  gs.SECURITY_NAME AS gs_security_name,
  gs.INDUSTRY_SECTOR AS gs_industry_sector,
  -- Action classification
  CASE
    WHEN chk.RESULT = 'Fail' AND chk.SEVERITY IN ('Critical', 'High') THEN 'ESCALATE'
    WHEN chk.RESULT = 'Fail' THEN 'REVIEW'
    WHEN chk.RESULT = 'Warning' THEN 'MONITOR'
    WHEN chk.RESULT = 'Override' THEN 'AUDIT'
    ELSE 'OK'
  END AS action_required,
  chk._ingested_at,
  chk._source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.charles_river_compliance chk
LEFT JOIN ironshore_capital_catalog.silver.securities_master gs
  ON chk.SECURITY_ID = gs.CUSIP
  AND gs.IS_CURRENT = TRUE;
