CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  customer_id BIGINT,
  customer_name STRING COLLATE UTF8_BINARY,
  region STRING COLLATE UTF8_BINARY,
  ratings DOUBLE)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

