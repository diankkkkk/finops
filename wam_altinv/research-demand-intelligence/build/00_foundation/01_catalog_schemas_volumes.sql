-- Phase 0: schema + volumes
-- Target: catalog ${catalog}, single schema ${schema}
-- The demo lives in ONE Unity Catalog schema (all fact/dim/gold tables + volumes
-- are uniquely named, so no medallion sub-schemas are needed). We do NOT create
-- the catalog (point ${catalog} at one you can write to); the schema is created
-- if it does not already exist.

CREATE SCHEMA IF NOT EXISTS ${catalog}.${schema}
  COMMENT 'Investment Research & Demand Intelligence — all demo tables, volumes, functions';

-- Volumes for raw SEC filings + house style guides (landing zone).
CREATE VOLUME IF NOT EXISTS ${catalog}.${schema}.filings
  COMMENT '10-K / 10-Q filings (PDF/HTML)';
CREATE VOLUME IF NOT EXISTS ${catalog}.${schema}.transcripts
  COMMENT 'Earnings call transcripts';
CREATE VOLUME IF NOT EXISTS ${catalog}.${schema}.credit_agreements
  COMMENT 'Redacted credit agreements with covenant limits';
CREATE VOLUME IF NOT EXISTS ${catalog}.${schema}.style_guides
  COMMENT 'Research-note examples for house-tone mimicry';
