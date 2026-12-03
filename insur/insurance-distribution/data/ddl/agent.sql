CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  agent_id BIGINT,
  agent_name STRING COLLATE UTF8_BINARY,
  expertise STRING COLLATE UTF8_BINARY,
  supervisor_id BIGINT,
  location STRING COLLATE UTF8_BINARY,
  ratings DOUBLE,
  requests_assigned BIGINT)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

