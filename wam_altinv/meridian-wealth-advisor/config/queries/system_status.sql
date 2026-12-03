-- system_status (+*_ago pre-formatted labels 2026-07-21; comment busts appkit md5 result cache)
SELECT docs_ingested, docs_ingested_at, docs_ingested_ago,
       model_refreshed_at, model_refreshed_ago, model_name
FROM {{SCHEMA_FQN}}.gold_app_system_status
