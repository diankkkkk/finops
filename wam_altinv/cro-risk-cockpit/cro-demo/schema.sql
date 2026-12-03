-- Global Risk Cockpit — Lakebase Schema

-- Fund-level KPIs
CREATE TABLE IF NOT EXISTS realtime_pnl (
  id              SERIAL PRIMARY KEY,
  fund_id         TEXT NOT NULL,
  fund_name       TEXT NOT NULL,
  total_nav       DOUBLE PRECISION,
  daily_pnl       DOUBLE PRECISION,
  daily_pnl_pct   DOUBLE PRECISION,
  mtd_pnl         DOUBLE PRECISION,
  ytd_pnl         DOUBLE PRECISION,
  var_95_1d       DOUBLE PRECISION,
  var_99_1d       DOUBLE PRECISION,
  sharpe_ratio    DOUBLE PRECISION,
  max_drawdown    DOUBLE PRECISION,
  gross_exposure   DOUBLE PRECISION,
  net_exposure     DOUBLE PRECISION,
  long_short_ratio DOUBLE PRECISION,
  snapshot_ts     TIMESTAMPTZ DEFAULT NOW()
);

-- Position-level detail
CREATE TABLE IF NOT EXISTS positions (
  id              SERIAL PRIMARY KEY,
  fund_id         TEXT NOT NULL,
  ticker          TEXT NOT NULL,
  asset_name      TEXT NOT NULL,
  asset_class     TEXT NOT NULL,
  sector          TEXT,
  region          TEXT,
  quantity        DOUBLE PRECISION,
  avg_cost        DOUBLE PRECISION,
  latest_price    DOUBLE PRECISION,
  market_value    DOUBLE PRECISION,
  weight_pct      DOUBLE PRECISION,
  daily_pnl       DOUBLE PRECISION,
  unrealized_pnl  DOUBLE PRECISION,
  var_contribution DOUBLE PRECISION,
  beta            DOUBLE PRECISION,
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Risk limits and utilization
CREATE TABLE IF NOT EXISTS risk_limits (
  id              SERIAL PRIMARY KEY,
  fund_id         TEXT NOT NULL,
  limit_type      TEXT NOT NULL,
  limit_name      TEXT NOT NULL,
  limit_value     DOUBLE PRECISION NOT NULL,
  current_value   DOUBLE PRECISION NOT NULL,
  utilization_pct DOUBLE PRECISION NOT NULL,
  status          TEXT NOT NULL,
  threshold_warn  DOUBLE PRECISION DEFAULT 0.8,
  threshold_breach DOUBLE PRECISION DEFAULT 1.0,
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Risk limit breach events
CREATE TABLE IF NOT EXISTS risk_limit_breaches (
  id              SERIAL PRIMARY KEY,
  fund_id         TEXT NOT NULL,
  limit_type      TEXT NOT NULL,
  limit_name      TEXT NOT NULL,
  breach_value    DOUBLE PRECISION,
  limit_value     DOUBLE PRECISION,
  excess_amount   DOUBLE PRECISION,
  severity        TEXT NOT NULL,
  explanation     TEXT,
  acknowledged    BOOLEAN DEFAULT FALSE,
  acknowledged_by TEXT,
  acknowledged_at TIMESTAMPTZ,
  breach_ts       TIMESTAMPTZ DEFAULT NOW()
);

-- VaR history for charts
CREATE TABLE IF NOT EXISTS var_history (
  id              SERIAL PRIMARY KEY,
  fund_id         TEXT NOT NULL,
  calc_date       DATE NOT NULL,
  var_95_1d       DOUBLE PRECISION,
  var_99_1d       DOUBLE PRECISION,
  cvar_95         DOUBLE PRECISION,
  portfolio_value DOUBLE PRECISION
);

-- News sentiment feed
CREATE TABLE IF NOT EXISTS news_sentiment (
  id              SERIAL PRIMARY KEY,
  headline        TEXT NOT NULL,
  source          TEXT,
  published_at    TIMESTAMPTZ,
  sentiment_score DOUBLE PRECISION,
  sentiment_label TEXT,
  magnitude       DOUBLE PRECISION,
  affected_tickers TEXT[],
  affected_sectors TEXT[],
  summary         TEXT,
  category        TEXT
);

-- Indexes for high-concurrency access
CREATE INDEX IF NOT EXISTS idx_positions_fund ON positions(fund_id);
CREATE INDEX IF NOT EXISTS idx_pnl_fund ON realtime_pnl(fund_id);
CREATE INDEX IF NOT EXISTS idx_limits_fund ON risk_limits(fund_id);
CREATE INDEX IF NOT EXISTS idx_breaches_fund_time ON risk_limit_breaches(fund_id, breach_ts DESC);
CREATE INDEX IF NOT EXISTS idx_breaches_unresolved ON risk_limit_breaches(acknowledged) WHERE acknowledged = FALSE;
CREATE INDEX IF NOT EXISTS idx_var_history_fund_date ON var_history(fund_id, calc_date);
CREATE INDEX IF NOT EXISTS idx_news_published ON news_sentiment(published_at DESC);
