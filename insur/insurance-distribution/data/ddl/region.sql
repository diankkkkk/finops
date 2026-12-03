CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  region_id STRING COLLATE UTF8_BINARY,
  region_name STRING COLLATE UTF8_BINARY,
  latitude DOUBLE,
  longitude DOUBLE)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

