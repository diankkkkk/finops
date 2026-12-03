-- Ironshore Capital Partners — Workspace Setup
-- Run this in a SQL Editor or notebook to create schemas and volumes
-- before uploading data and running the pipeline.

-- ============================================================================
-- SCHEMAS
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS ironshore_capital_catalog.bronze
  COMMENT 'Raw ingested data — as-is from source systems';

CREATE SCHEMA IF NOT EXISTS ironshore_capital_catalog.silver
  COMMENT 'Cleansed, validated, enriched data — SCD Type 2, quality expectations';

CREATE SCHEMA IF NOT EXISTS ironshore_capital_catalog.gold
  COMMENT 'Consumption-ready tables — powers the Portfolio Monitor Hub app';

CREATE SCHEMA IF NOT EXISTS ironshore_capital_catalog.ml
  COMMENT 'ML features, predictions, and model artifacts';

CREATE SCHEMA IF NOT EXISTS ironshore_capital_catalog.document_intelligence
  COMMENT 'Document processing — UC Volumes for PDFs, extraction staging';

-- ============================================================================
-- UC VOLUMES (Landing Zones for Auto Loader + Document Storage)
-- ============================================================================

-- Bronze landing zone — Auto Loader reads from subdirectories here
CREATE VOLUME IF NOT EXISTS ironshore_capital_catalog.bronze.landing
  COMMENT 'Landing zone for all source system feeds — Auto Loader ingestion';

-- Document intelligence volumes
CREATE VOLUME IF NOT EXISTS ironshore_capital_catalog.document_intelligence.quarterly_packages
  COMMENT 'Quarterly document packages — financial statements, compliance certs, management letters, credit agreements';

-- ============================================================================
-- VERIFY
-- ============================================================================

SHOW SCHEMAS IN ironshore_capital_catalog;
SHOW VOLUMES IN ironshore_capital_catalog.bronze;
SHOW VOLUMES IN ironshore_capital_catalog.document_intelligence;
