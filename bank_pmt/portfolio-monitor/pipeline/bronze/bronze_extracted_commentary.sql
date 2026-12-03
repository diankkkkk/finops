-- Bronze: Mosaic AI NLP-extracted themes from management letters
-- Narrate as: "NLP pipeline extracting themes and sentiment from management commentary"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.extracted_commentary
COMMENT 'Mosaic AI NLP-extracted themes and sentiment from management letters'
CLUSTER BY (quarter_end_date, company_id)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'mosaic_ai_extraction' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.extracted_commentary;
