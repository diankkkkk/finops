CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  customer_id STRING COLLATE UTF8_BINARY,
  name STRING COLLATE UTF8_BINARY,
  email STRING COLLATE UTF8_BINARY,
  phone STRING COLLATE UTF8_BINARY,
  age BIGINT,
  income DOUBLE,
  past_claims BIGINT,
  credit_score BIGINT,
  policy_type STRING COLLATE UTF8_BINARY,
  zip_code BIGINT,
  agent STRING COLLATE UTF8_BINARY,
  policy_issued_date DATE,
  state STRING COLLATE UTF8_BINARY)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

