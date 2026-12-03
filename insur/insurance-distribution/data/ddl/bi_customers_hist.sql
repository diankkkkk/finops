CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  customer_id STRING COLLATE UTF8_BINARY,
  name STRING COLLATE UTF8_BINARY,
  email STRING COLLATE UTF8_BINARY,
  phone STRING COLLATE UTF8_BINARY,
  years_in_business BIGINT,
  revenue DOUBLE,
  past_claims BIGINT,
  policy_type STRING COLLATE UTF8_BINARY,
  zip_code BIGINT,
  policy_issued_date DATE,
  agent STRING COLLATE UTF8_BINARY,
  state STRING COLLATE UTF8_BINARY)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

