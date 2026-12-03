-- Gold: Cross-source position intelligence
-- Joins Charles River positions + Bloomberg pricing + GoldenSource master + compliance checks
-- + Addepar portfolios into a single governed view showing data quality, price reconciliation,
-- and compliance status across all source systems.
-- KEY DEMO TABLE: proves the pipeline integrates Bloomberg, Charles River, GoldenSource, Addepar
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.position_intelligence
COMMENT 'Cross-source position intelligence — Charles River positions enriched with Bloomberg pricing, GoldenSource master, compliance checks, and Addepar portfolio context'
CLUSTER BY (POSITION_DATE, ACCOUNT_CODE)
AS
WITH positions AS (
  SELECT
    p.ACCOUNT_CODE,
    p.ACCOUNT_NAME,
    p.SECURITY_ID,
    p.CUSIP,
    p.TICKER,
    p.SECURITY_DESC,
    p.ASSET_CLASS,
    p.INSTRUMENT_TYPE,
    p.POSITION_DATE,
    p.quantity,
    p.market_value,
    p.cost_basis,
    p.unrealized_pnl,
    p.price,
    p.PRICE_SOURCE,
    p.CURRENCY,
    p.pct_of_nav,
    p.SECTOR_CLASSIFICATION,
    p.CREDIT_RATING,
    p.COMPLIANCE_STATUS,
    -- GoldenSource enrichment
    p.GS_SECURITY_ID,
    p.gs_security_name,
    p.gs_issuer_name,
    p.gs_industry_sector,
    p.gs_credit_rating,
    p.GOLDEN_COPY_FLAG,
    -- Bloomberg enrichment
    p.bb_last_price,
    p.bb_bid,
    p.bb_ask,
    p.bb_pricing_date,
    p.price_variance_pct,
    p.enrichment_status
  FROM ironshore_capital_catalog.silver.positions p
),
-- Compliance check summary per security
compliance_agg AS (
  SELECT
    SECURITY_ID,
    COUNT(*) AS total_checks,
    SUM(CASE WHEN RESULT = 'Pass' THEN 1 ELSE 0 END) AS passed_checks,
    SUM(CASE WHEN RESULT = 'Fail' THEN 1 ELSE 0 END) AS failed_checks,
    SUM(CASE WHEN RESULT = 'Warning' THEN 1 ELSE 0 END) AS warning_checks,
    SUM(CASE WHEN RESULT = 'Override' THEN 1 ELSE 0 END) AS override_checks,
    MAX(CASE WHEN action_required = 'ESCALATE' THEN 1 ELSE 0 END) AS has_escalation,
    MAX(CHECK_TIMESTAMP) AS latest_check_timestamp
  FROM ironshore_capital_catalog.silver.compliance_checks
  GROUP BY SECURITY_ID
),
-- Addepar portfolio context (latest snapshot per account)
addepar_latest AS (
  SELECT *
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (PARTITION BY entity_id ORDER BY as_of_date DESC) AS _rn
    FROM ironshore_capital_catalog.silver.portfolios
  )
  WHERE _rn = 1
),
-- Bloomberg price quality summary
price_quality AS (
  SELECT
    ID_CUSIP AS cusip,
    price_quality_flag,
    RTG_SP AS bbg_rating_sp,
    RTG_MOODY AS bbg_rating_moody,
    INDUSTRY_SECTOR AS bbg_industry_sector,
    MARKET_SECTOR_DES AS bbg_market_sector
  FROM ironshore_capital_catalog.silver.reference_pricing
)
SELECT
  -- Position identifiers
  pos.ACCOUNT_CODE,
  pos.ACCOUNT_NAME,
  pos.SECURITY_ID,
  pos.CUSIP,
  pos.TICKER,
  pos.SECURITY_DESC,
  pos.ASSET_CLASS,
  pos.INSTRUMENT_TYPE,
  pos.POSITION_DATE,
  -- Position values
  pos.quantity,
  pos.market_value,
  pos.cost_basis,
  pos.unrealized_pnl,
  pos.price AS cr_price,
  pos.PRICE_SOURCE AS cr_price_source,
  pos.CURRENCY,
  pos.pct_of_nav,
  pos.SECTOR_CLASSIFICATION,
  pos.CREDIT_RATING AS cr_credit_rating,
  -- GoldenSource master data
  pos.GS_SECURITY_ID,
  pos.gs_security_name,
  pos.gs_issuer_name,
  pos.gs_industry_sector,
  pos.gs_credit_rating AS gs_credit_rating,
  pos.GOLDEN_COPY_FLAG,
  -- Bloomberg pricing
  pos.bb_last_price,
  pos.bb_bid,
  pos.bb_ask,
  pos.bb_pricing_date,
  pos.price_variance_pct,
  pq.price_quality_flag AS bbg_price_quality,
  pq.bbg_rating_sp,
  pq.bbg_rating_moody,
  pq.bbg_market_sector,
  -- Compliance summary
  COALESCE(comp.total_checks, 0) AS compliance_total_checks,
  COALESCE(comp.passed_checks, 0) AS compliance_passed,
  COALESCE(comp.failed_checks, 0) AS compliance_failed,
  COALESCE(comp.warning_checks, 0) AS compliance_warnings,
  COALESCE(comp.override_checks, 0) AS compliance_overrides,
  COALESCE(comp.has_escalation, 0) AS compliance_has_escalation,
  comp.latest_check_timestamp,
  -- Addepar portfolio context
  adp.display_name AS addepar_portfolio_name,
  adp.strategy AS addepar_strategy,
  adp.total_value AS addepar_aum,
  adp.time_weighted_return AS addepar_twr,
  -- Cross-source data quality scoring
  pos.enrichment_status,
  CASE
    WHEN pos.GS_SECURITY_ID IS NOT NULL AND pos.bb_last_price IS NOT NULL AND comp.total_checks IS NOT NULL
    THEN 'FULL'
    WHEN pos.GS_SECURITY_ID IS NOT NULL AND (pos.bb_last_price IS NOT NULL OR comp.total_checks IS NOT NULL)
    THEN 'PARTIAL'
    WHEN pos.GS_SECURITY_ID IS NOT NULL
    THEN 'MASTER_ONLY'
    ELSE 'CR_ONLY'
  END AS source_coverage,
  -- Source system flags (for heatmap)
  CASE WHEN pos.GS_SECURITY_ID IS NOT NULL THEN 1 ELSE 0 END AS has_goldensource,
  CASE WHEN pos.bb_last_price IS NOT NULL THEN 1 ELSE 0 END AS has_bloomberg,
  CASE WHEN comp.total_checks IS NOT NULL THEN 1 ELSE 0 END AS has_compliance,
  CASE WHEN adp.entity_id IS NOT NULL THEN 1 ELSE 0 END AS has_addepar,
  -- Overall data quality score (0-100)
  CAST(
    (CASE WHEN pos.GS_SECURITY_ID IS NOT NULL THEN 25 ELSE 0 END)
    + (CASE WHEN pos.bb_last_price IS NOT NULL THEN 25 ELSE 0 END)
    + (CASE WHEN pos.GOLDEN_COPY_FLAG = 'Y' THEN 15 ELSE 0 END)
    + (CASE WHEN pq.price_quality_flag = 'VALID' THEN 10 ELSE 0 END)
    + (CASE WHEN comp.total_checks IS NOT NULL AND comp.failed_checks = 0 THEN 15 ELSE
        CASE WHEN comp.total_checks IS NOT NULL THEN 5 ELSE 0 END
      END)
    + (CASE WHEN adp.entity_id IS NOT NULL THEN 10 ELSE 0 END)
  AS INT) AS data_quality_score
FROM positions pos
LEFT JOIN compliance_agg comp
  ON pos.SECURITY_ID = comp.SECURITY_ID
LEFT JOIN addepar_latest adp
  ON pos.ACCOUNT_CODE = adp.entity_id
LEFT JOIN price_quality pq
  ON pos.CUSIP = pq.cusip;
