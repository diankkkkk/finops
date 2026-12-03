-- Databricks notebook source
CREATE WIDGET TEXT catalog DEFAULT 'financial_services';
CREATE WIDGET TEXT schema DEFAULT 'front-to-back-office-collaboration';

-- COMMAND ----------

USE CATALOG IDENTIFIER('`' || :catalog || '`');
USE SCHEMA IDENTIFIER('`' || :schema || '`');

-- COMMAND ----------

-- Drop keys from a previous run so this notebook is safe to re-run (CASCADE also drops the foreign keys)
ALTER TABLE transcations DROP PRIMARY KEY IF EXISTS CASCADE;
ALTER TABLE asset_holdings DROP PRIMARY KEY IF EXISTS CASCADE;
ALTER TABLE portfolios DROP PRIMARY KEY IF EXISTS CASCADE;
ALTER TABLE positions DROP PRIMARY KEY IF EXISTS CASCADE;
ALTER TABLE positions DROP CONSTRAINT IF EXISTS fk_positions_portfolioid;
ALTER TABLE positions DROP CONSTRAINT IF EXISTS fk_positions_assetid;
ALTER TABLE transcations DROP CONSTRAINT IF EXISTS fk_transactions_portfolioid;
ALTER TABLE transcations DROP CONSTRAINT IF EXISTS fk_transactions_assetid;

-- COMMAND ----------

ALTER TABLE transcations
ALTER COLUMN TradeKey SET NOT NULL;

ALTER TABLE transcations
ADD PRIMARY KEY (TradeKey);

ALTER TABLE asset_holdings
ALTER COLUMN AssetID SET NOT NULL;

ALTER TABLE asset_holdings
ADD PRIMARY KEY (AssetID);

ALTER TABLE portfolios
ALTER COLUMN PortfolioID SET NOT NULL;

ALTER TABLE portfolios
ADD PRIMARY KEY (PortfolioID);

ALTER TABLE positions
ALTER COLUMN PositionID SET NOT NULL;

ALTER TABLE positions
ADD PRIMARY KEY (PositionID);

-- COMMAND ----------

ALTER TABLE positions
ADD CONSTRAINT fk_positions_portfolioid
FOREIGN KEY (PortfolioID)
REFERENCES portfolios (PortfolioID);

ALTER TABLE transcations
ADD CONSTRAINT fk_transactions_portfolioid
FOREIGN KEY (PortfolioID)
REFERENCES portfolios (PortfolioID);

-- COMMAND ----------

ALTER TABLE positions
ADD CONSTRAINT fk_positions_assetid
FOREIGN KEY (AssetID)
REFERENCES asset_holdings (AssetID);

ALTER TABLE transcations
ADD CONSTRAINT fk_transactions_assetid
FOREIGN KEY (AssetID)
REFERENCES asset_holdings (AssetID);
