-- Bronze: Aladdin / Charles River IMS compliance checks
-- Narrate as: "Charles River compliance engine results"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.charles_river_compliance
COMMENT 'Aladdin / Charles River IMS pre/post-trade compliance checks'
CLUSTER BY (CHECK_TIMESTAMP, RESULT)
AS
SELECT
  CHECK_ID, CHECK_TYPE,
  CAST(CHECK_TIMESTAMP AS TIMESTAMP) AS CHECK_TIMESTAMP,
  ACCOUNT_CODE, ACCOUNT_NAME, ORDER_ID, SECURITY_ID, TICKER,
  RULE_ID, RULE_NAME, RULE_CATEGORY, REGULATION,
  LIMIT_TYPE, LIMIT_VALUE, ACTUAL_VALUE, RESULT, SEVERITY,
  OVERRIDE_BY, OVERRIDE_REASON, RESOLUTION_STATUS, RESOLUTION_NOTES,
  current_timestamp() AS _ingested_at,
  'charles_river_compliance' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.charles_river_compliance;
