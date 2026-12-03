CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  social_event_id BIGINT,
  customer_id BIGINT,
  event_type STRING COLLATE UTF8_BINARY,
  event_date TIMESTAMP)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

