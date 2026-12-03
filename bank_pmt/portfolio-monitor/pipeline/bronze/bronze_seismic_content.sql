-- Bronze: Seismic sales enablement / content management
-- Narrate as: "Seismic tracks every IC memo, tearsheet, and pitch deck shared with investors"
-- Ironshore Row 190: Seismic integration
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.seismic_content
COMMENT 'Seismic content management - pitch decks, IC memos, tearsheets, and investor materials'
CLUSTER BY (category, content_type)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'seismic' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.seismic_content;
