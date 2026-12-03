-- UC schema for Credit Trader app
-- Catalog: nasir (existing), Schema: trades

CREATE SCHEMA IF NOT EXISTS nasir.trades
COMMENT 'Credit Trader demo: synthetic RFQs, clients, dealers, securities, trades, briefings';

CREATE TABLE IF NOT EXISTS nasir.trades.clients (
  id           INT       NOT NULL,
  name         STRING    NOT NULL,
  segment      STRING    COMMENT 'asset_manager | hedge_fund | pension | insurance',
  region       STRING    COMMENT 'NA | EMEA | APAC',
  tier         STRING    COMMENT 'Tier 1 | Tier 2 | Tier 3'
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.dealers (
  id           INT       NOT NULL,
  name         STRING    NOT NULL,
  region       STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.securities (
  cusip            STRING NOT NULL,
  issuer           STRING,
  security_name    STRING,
  sector           STRING COMMENT 'Financials | Energy | Tech | Industrials | Utilities | Healthcare | Consumer',
  rating_bucket    STRING COMMENT 'IG_HIGH | IG_MID | IG_LOW | HY_HIGH | HY_LOW',
  rating           STRING COMMENT 'Moody''s rating: Aaa..Caa',
  coupon           DOUBLE,
  maturity_years   INT,
  product_type     STRING COMMENT 'CORP_BOND | CDS'
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.rfqs (
  id                 BIGINT NOT NULL,
  rfq_id             STRING NOT NULL,
  trade_date         TIMESTAMP,
  client_id          INT,
  dealer_id          INT,
  cusip              STRING,
  security_name      STRING,
  side               STRING COMMENT 'buy | sell',
  notional           DOUBLE,
  quoted_spread_bps  DOUBLE,
  status             STRING COMMENT 'won | lost | passed | pending',
  trader_name        STRING,
  product_category   STRING COMMENT 'IG_5Y | IG_10Y | HY_5Y | CDS_5Y etc.',
  venue              STRING COMMENT 'tradeweb | bloomberg | marketaxess | voice',
  rating_bucket      STRING,
  sector             STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.trades (
  id              BIGINT NOT NULL,
  rfq_id_fk       BIGINT,
  trade_date      TIMESTAMP,
  cusip           STRING,
  side            STRING,
  notional        DOUBLE,
  exec_spread_bps DOUBLE,
  pnl_bps         DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.briefings (
  id           BIGINT NOT NULL,
  persona      STRING COMMENT 'head_of_credit | credit_trader | credit_sales',
  briefing_date DATE,
  headline     STRING,
  body         STRING,
  generated_at TIMESTAMP
) USING DELTA;

CREATE TABLE IF NOT EXISTS nasir.trades.citations (
  id        BIGINT NOT NULL,
  source    STRING COMMENT 'rfqs | trades | securities',
  ref_id    STRING,
  snippet   STRING,
  venue     STRING
) USING DELTA;
