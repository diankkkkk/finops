-- Silver: Validated extracted covenant data with severity classification
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.extracted_covenants (
  CONSTRAINT valid_company EXPECT (company_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_covenant EXPECT (covenant_name IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_threshold EXPECT (threshold > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_status EXPECT (compliance_status IN ('Pass', 'Breach')) ON VIOLATION DROP ROW
)
COMMENT 'Validated AI-extracted covenant compliance data with severity classification'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  company_id,
  company_name,
  quarter,
  quarter_end_date,
  covenant_name,
  covenant_type,
  covenant_direction,
  CAST(threshold AS DECIMAL(8,2)) AS threshold,
  CAST(tested_value AS DECIMAL(8,2)) AS tested_value,
  CAST(headroom AS DECIMAL(8,2)) AS headroom,
  CAST(headroom_pct AS DECIMAL(8,4)) AS headroom_pct,
  compliance_status,
  step_down_schedule,
  source_document,
  source_page,
  extraction_confidence,
  cure_right_available,
  cure_right_reference,
  notes,
  extracted_at,
  -- Severity classification
  CASE
    WHEN compliance_status = 'Breach' AND cure_right_available = FALSE THEN 'CRITICAL'
    WHEN compliance_status = 'Breach' AND cure_right_available = TRUE THEN 'WARNING'
    WHEN headroom_pct < 0.10 THEN 'WATCH'
    ELSE 'OK'
  END AS severity,
  -- Headroom category
  CASE
    WHEN headroom_pct < 0.10 THEN 'Tight'
    WHEN headroom_pct < 0.25 THEN 'Adequate'
    ELSE 'Comfortable'
  END AS headroom_category,
  _ingested_at,
  _source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.extracted_covenants;
