-- Unity Catalog + schemas for FP&A banking demo (PRD: Modern FP&A for Banking and Payments)
-- Requires: UC metastore, permission to create catalog (or use existing catalog + schemas only).

CREATE CATALOG IF NOT EXISTS fpa_demo_v2;
CREATE SCHEMA IF NOT EXISTS fpa_demo_v2.bronze COMMENT 'Raw-ish extracts (processor, GL, channel)';
CREATE SCHEMA IF NOT EXISTS fpa_demo_v2.silver COMMENT 'Conformed / typed views over bronze';
CREATE SCHEMA IF NOT EXISTS fpa_demo_v2.gold COMMENT 'Curated KPIs & registers for the FP&A app';
