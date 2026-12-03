-- Bronze: 1:1 ingestion of the 6 raw parquet tables (preserve native_object_id — simulates Lakeflow Connect)
CREATE OR REFRESH STREAMING TABLE bronze_people
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/people/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze_engagements
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/engagements/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze_assets
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/assets/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze_sanitization_log
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/sanitization_log/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze_access_requests
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/access_requests/', format => 'parquet');

CREATE OR REFRESH STREAMING TABLE bronze_retrieval_events
AS SELECT *, current_timestamp() AS _ingested_at
FROM STREAM read_files('/Volumes/proserv/knowledge_intelligence_hub/raw_data/retrieval_events/', format => 'parquet');
