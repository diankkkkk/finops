-- Silver: Validated NLP-extracted management commentary themes
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.extracted_commentary (
  CONSTRAINT valid_company EXPECT (company_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_theme EXPECT (theme IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_sentiment EXPECT (sentiment IN ('Positive', 'Neutral', 'Negative', 'Concerning')) ON VIOLATION DROP ROW
)
COMMENT 'Validated NLP-extracted management commentary themes with sentiment scoring'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  company_id,
  company_name,
  quarter,
  quarter_end_date,
  theme,
  sentiment,
  CAST(confidence_score AS DECIMAL(6,2)) AS confidence_score,
  source_text_excerpt,
  source_document,
  source_page,
  extracted_at,
  -- Theme category for dashboard filtering
  CASE
    WHEN theme IN ('Revenue Growth', 'Market Share Gain', 'New Contract Win') THEN 'Growth'
    WHEN theme IN ('Margin Expansion', 'Operational Efficiency') THEN 'Profitability'
    WHEN theme IN ('Margin Compression', 'Competitive Pressure', 'Supply Chain Risk') THEN 'Risk'
    WHEN theme IN ('One-Time Charges', 'Capex Acceleration') THEN 'Investment'
    WHEN theme IN ('Management Transition', 'Regulatory Update') THEN 'Governance'
    ELSE 'Other'
  END AS theme_category,
  -- Sentiment score for aggregation
  CASE
    WHEN sentiment = 'Positive' THEN 1
    WHEN sentiment = 'Neutral' THEN 0
    WHEN sentiment = 'Concerning' THEN -1
    WHEN sentiment = 'Negative' THEN -2
    ELSE 0
  END AS sentiment_score,
  _ingested_at,
  _source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.extracted_commentary;
