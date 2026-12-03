-- Silver: Charles River orders enriched with securities master + compliance checks
-- Cross-source joins: orders + GoldenSource master via CUSIP + compliance via ORDER_ID
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.orders (
  CONSTRAINT valid_order EXPECT (ORDER_ID IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_quantity EXPECT (ORDER_QTY > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_status EXPECT (ORDER_STATUS IN ('New', 'Partially Filled', 'Filled', 'Cancelled', 'Rejected')),
  CONSTRAINT compliance_passed EXPECT (COMPLIANCE_CHECK != 'Failed')
)
COMMENT 'Charles River orders enriched with GoldenSource master and compliance check results'
CLUSTER BY (SETTLEMENT_DATE, ORDER_STATUS)
AS
SELECT
  ord.ORDER_ID,
  ord.PARENT_ORDER_ID,
  ord.ACCOUNT_CODE,
  ord.ACCOUNT_NAME,
  ord.SECURITY_ID,
  ord.CUSIP,
  ord.ISIN,
  ord.TICKER,
  ord.SECURITY_DESC,
  ord.ASSET_CLASS,
  ord.SIDE,
  ord.ORDER_TYPE,
  CAST(ord.ORDER_QTY AS DECIMAL(18,4)) AS order_qty,
  CAST(ord.FILLED_QTY AS DECIMAL(18,4)) AS filled_qty,
  CAST(ord.REMAINING_QTY AS DECIMAL(18,4)) AS remaining_qty,
  CAST(ord.LIMIT_PRICE AS DECIMAL(18,6)) AS limit_price,
  CAST(ord.AVG_EXEC_PRICE AS DECIMAL(18,6)) AS avg_exec_price,
  CAST(ord.GROSS_AMOUNT AS DECIMAL(18,2)) AS gross_amount,
  CAST(ord.NET_AMOUNT AS DECIMAL(18,2)) AS net_amount,
  CAST(ord.COMMISSION AS DECIMAL(18,2)) AS commission,
  CAST(ord.FEES AS DECIMAL(18,2)) AS fees,
  ord.CURRENCY,
  ord.ORDER_STATUS,
  ord.ORDER_CREATED_TS,
  ord.ORDER_SENT_TS,
  ord.FIRST_FILL_TS,
  ord.LAST_FILL_TS,
  ord.SETTLEMENT_DATE,
  ord.BROKER_CODE,
  ord.BROKER_NAME,
  ord.TRADER,
  ord.PORTFOLIO_MANAGER,
  ord.ALLOCATION_STATUS,
  ord.FIX_EXEC_ID,
  ord.VENUE,
  ord.COMPLIANCE_CHECK,
  ord.COMPLIANCE_RULE_ID,
  -- GoldenSource enrichment
  gs.GS_SECURITY_ID,
  gs.SECURITY_NAME AS gs_security_name,
  gs.INDUSTRY_SECTOR AS gs_industry_sector,
  gs.GOLDEN_COPY_FLAG,
  -- Execution quality metrics
  CASE
    WHEN ord.FILLED_QTY = ord.ORDER_QTY THEN 1.0
    WHEN ord.FILLED_QTY > 0 THEN CAST(ord.FILLED_QTY / ord.ORDER_QTY AS DECIMAL(6,4))
    ELSE 0.0
  END AS fill_rate,
  CASE
    WHEN ord.LIMIT_PRICE IS NOT NULL AND ord.AVG_EXEC_PRICE IS NOT NULL
    THEN CAST((ord.AVG_EXEC_PRICE - ord.LIMIT_PRICE) / NULLIF(ord.LIMIT_PRICE, 0) AS DECIMAL(8,6))
    ELSE NULL
  END AS price_improvement,
  -- Compliance summary from pre-trade checks
  comp.most_severe_result AS compliance_worst_result,
  comp.total_checks AS compliance_checks_count,
  comp.failed_checks AS compliance_failures,
  ord._ingested_at,
  ord._source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.charles_river_orders ord
LEFT JOIN ironshore_capital_catalog.silver.securities_master gs
  ON ord.CUSIP = gs.CUSIP
  AND gs.IS_CURRENT = TRUE
LEFT JOIN (
  SELECT
    ORDER_ID,
    COUNT(*) AS total_checks,
    SUM(CASE WHEN RESULT = 'Fail' THEN 1 ELSE 0 END) AS failed_checks,
    CASE
      WHEN SUM(CASE WHEN RESULT = 'Fail' AND SEVERITY = 'Critical' THEN 1 ELSE 0 END) > 0 THEN 'Critical Fail'
      WHEN SUM(CASE WHEN RESULT = 'Fail' THEN 1 ELSE 0 END) > 0 THEN 'Fail'
      WHEN SUM(CASE WHEN RESULT = 'Warning' THEN 1 ELSE 0 END) > 0 THEN 'Warning'
      WHEN SUM(CASE WHEN RESULT = 'Override' THEN 1 ELSE 0 END) > 0 THEN 'Override'
      ELSE 'Pass'
    END AS most_severe_result
  FROM ironshore_capital_catalog.bronze_pipeline.charles_river_compliance
  WHERE ORDER_ID IS NOT NULL
  GROUP BY ORDER_ID
) comp ON ord.ORDER_ID = comp.ORDER_ID;
