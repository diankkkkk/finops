-- Gold: Covenant compliance with breach detection and cure rights
-- Built FROM silver.extracted_covenants + silver.deals for company metadata
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.covenant_compliance
COMMENT 'Covenant compliance - breach detection, headroom tracking, cure rights. Built from AI-extracted covenant data.'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  ec.company_id,
  ec.company_name,
  d.sector,
  d.fund_name,
  ec.quarter,
  ec.quarter_end_date,
  ec.covenant_name,
  ec.covenant_type,
  ec.covenant_direction,
  ec.threshold,
  ec.tested_value,
  ec.headroom,
  ec.headroom_pct,
  ec.compliance_status,
  ec.step_down_schedule,
  ec.source_document,
  ec.extraction_confidence,
  ec.cure_right_available,
  ec.cure_right_reference,
  ec.notes,
  ec.severity,
  ec.headroom_category
FROM ironshore_capital_catalog.silver.extracted_covenants ec
LEFT JOIN ironshore_capital_catalog.silver.deals d
  ON ec.company_name = d.account_name
  AND d.stage = 'Signed/Closed';
