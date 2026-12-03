-- Bronze: Aladdin / Charles River IMS IBOR positions
-- Narrate as: "Aladdin / Charles River IMS real-time position feed"
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.bronze_pipeline.charles_river_positions
COMMENT 'Aladdin / Charles River IMS IBOR positions - investment book of record'
CLUSTER BY (POSITION_DATE, ACCOUNT_CODE)
AS
SELECT
  *,
  current_timestamp() AS _ingested_at,
  'charles_river_ims' AS _source_system
FROM STREAM ironshore_capital_catalog.bronze.charles_river_positions;
