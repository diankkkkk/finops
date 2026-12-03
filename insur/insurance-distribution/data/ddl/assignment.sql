CREATE TABLE {catalog}.{schema}.{table}{suffix} (
  request_id BIGINT,
  assignment_id BIGINT,
  assigned_agent_id BIGINT,
  supervisor_id BIGINT,
  assignment_date TIMESTAMP,
  reassigned_agent_id DOUBLE,
  reassigned_date TIMESTAMP,
  matching_score BIGINT)
USING delta
COMMENT 'Created by the file upload UI'
TBLPROPERTIES (
  'delta.checkpoint.writeStatsAsJson' = 'false',
  'delta.checkpoint.writeStatsAsStruct' = 'true',
  'delta.minReaderVersion' = '1',
  'delta.minWriterVersion' = '2')

