CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  request_id BIGINT,
  customer_id BIGINT,
  agent_id BIGINT,
  activity_type STRING COLLATE UTF8_BINARY,
  activity_timestamp TIMESTAMP)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

