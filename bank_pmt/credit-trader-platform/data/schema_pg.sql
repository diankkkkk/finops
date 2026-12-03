-- Postgres / Lakebase schema for Credit Trader
-- Run inside the `credit_trader` database (CREATE DATABASE credit_trader; first).

CREATE TABLE IF NOT EXISTS clients (
  id      INTEGER PRIMARY KEY,
  name    TEXT NOT NULL,
  segment TEXT,
  region  TEXT,
  tier    TEXT
);

CREATE TABLE IF NOT EXISTS dealers (
  id      INTEGER PRIMARY KEY,
  name    TEXT NOT NULL,
  region  TEXT
);

CREATE TABLE IF NOT EXISTS securities (
  cusip            TEXT PRIMARY KEY,
  issuer           TEXT,
  security_name    TEXT,
  sector           TEXT,
  rating_bucket    TEXT,
  rating           TEXT,
  coupon           DOUBLE PRECISION,
  maturity_years   INTEGER,
  product_type     TEXT
);

CREATE TABLE IF NOT EXISTS rfqs (
  id                BIGINT PRIMARY KEY,
  rfq_id            TEXT NOT NULL,
  trade_date        TIMESTAMPTZ,
  client_id         INTEGER REFERENCES clients(id),
  dealer_id         INTEGER REFERENCES dealers(id),
  cusip             TEXT,
  security_name     TEXT,
  side              TEXT,
  notional          DOUBLE PRECISION,
  quoted_spread_bps DOUBLE PRECISION,
  status            TEXT,
  trader_name       TEXT,
  product_category  TEXT,
  venue             TEXT,
  rating_bucket     TEXT,
  sector            TEXT
);
CREATE INDEX IF NOT EXISTS idx_rfqs_trade_date ON rfqs (trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_rfqs_client     ON rfqs (client_id);
CREATE INDEX IF NOT EXISTS idx_rfqs_status     ON rfqs (status);
CREATE INDEX IF NOT EXISTS idx_rfqs_sector     ON rfqs (sector);

CREATE TABLE IF NOT EXISTS trades (
  id              BIGINT PRIMARY KEY,
  rfq_id_fk       BIGINT REFERENCES rfqs(id),
  trade_date      TIMESTAMPTZ,
  cusip           TEXT,
  side            TEXT,
  notional        DOUBLE PRECISION,
  exec_spread_bps DOUBLE PRECISION,
  pnl_bps         DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_trades_rfq ON trades (rfq_id_fk);

CREATE TABLE IF NOT EXISTS briefings (
  id            BIGINT PRIMARY KEY,
  persona       TEXT,
  briefing_date DATE,
  headline      TEXT,
  body          TEXT,
  generated_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_briefings_persona_date ON briefings (persona, briefing_date DESC);

CREATE TABLE IF NOT EXISTS citations (
  id      BIGINT PRIMARY KEY,
  source  TEXT,
  ref_id  TEXT,
  snippet TEXT,
  venue   TEXT
);
