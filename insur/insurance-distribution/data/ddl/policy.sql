CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  policy_id BIGINT,
  customer_id BIGINT,
  customer_name STRING COLLATE UTF8_BINARY,
  agent_id BIGINT,
  agent_name STRING COLLATE UTF8_BINARY,
  product_id BIGINT,
  product_type STRING COLLATE UTF8_BINARY,
  start_date TIMESTAMP,
  end_date TIMESTAMP,
  renewal_date TIMESTAMP,
  premium DOUBLE,
  coverage_amount DOUBLE,
  policy_status STRING COLLATE UTF8_BINARY,
  channel STRING COLLATE UTF8_BINARY)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

