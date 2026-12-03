CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  product_id BIGINT,
  product_type STRING COLLATE UTF8_BINARY,
  category STRING COLLATE UTF8_BINARY)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

