CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  request_id BIGINT,
  request_date TIMESTAMP,
  customer_id BIGINT,
  customer_name STRING COLLATE UTF8_BINARY,
  product_id BIGINT,
  product_type STRING COLLATE UTF8_BINARY,
  agent_id BIGINT,
  agent_name STRING COLLATE UTF8_BINARY,
  supervisor_name STRING COLLATE UTF8_BINARY,
  status STRING COLLATE UTF8_BINARY,
  region STRING COLLATE UTF8_BINARY,
  amount DOUBLE,
  conversion_flag BIGINT,
  request_type STRING COLLATE UTF8_BINARY,
  closed_date TIMESTAMP)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

