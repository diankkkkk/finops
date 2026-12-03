-- =====================================================================
-- __CATALOG__.__SCHEMA__ — UC Metric Views
-- =====================================================================
-- Canonical governed measures for the Helix demo. Same definition
-- resolved by every consumer: Genie spaces (via MEASURE()), AI/BI
-- dashboards, the SQL workbench, MCP agents.
--
-- This file is the source of truth. Re-run against a fresh workspace
-- to reproduce the deployed shape. The Genie spaces' table_identifiers
-- include each of these — `docs/bundle/genie-knowledge.md` Section A
-- shows the current per-space list.
--
-- Requires Databricks Runtime 17.2+ for METRIC_VIEW objects + the
-- MEASURE() syntax.
--
-- Last verified against live data: 2026-05-28
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS __CATALOG__.__SCHEMA__
  COMMENT 'Governed metric views — single source of truth for measures consumed by Genie spaces, AI/BI dashboards, the SQL workbench, and external MCP agents';

-- ---------------------------------------------------------------------
-- ig_hy_oas_spread — credit risk premium
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.ig_hy_oas_spread
WITH METRICS
LANGUAGE YAML
COMMENT 'Option-Adjusted Spread differential between High Yield and Investment Grade indices. Implements ontology concept: OAS.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.fred_series
filter: series_id IN ('BAMLC0A0CM', 'BAMLH0A0HYM2')
dimensions:
  - name: date
    expr: date
  - name: series_id
    expr: series_id
measures:
  - name: ig_oas_bp
    expr: MAX(CASE WHEN series_id = 'BAMLC0A0CM' THEN value END)
  - name: hy_oas_bp
    expr: MAX(CASE WHEN series_id = 'BAMLH0A0HYM2' THEN value END)
  - name: hy_minus_ig_bp
    expr: MAX(CASE WHEN series_id = 'BAMLH0A0HYM2' THEN value END) - MAX(CASE WHEN series_id = 'BAMLC0A0CM' THEN value END)
$$;

-- ---------------------------------------------------------------------
-- treasury_curve_2s10s — yield curve shape
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.treasury_curve_2s10s
WITH METRICS
LANGUAGE YAML
COMMENT 'Spread between the 10-Year and 2-Year US Treasury constant-maturity yields. Negative values signal a yield-curve inversion. Implements ontology concept: Treasury Constant Maturity.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.fred_series
filter: series_id IN ('DGS2', 'DGS10')
dimensions:
  - name: date
    expr: date
  - name: series_id
    expr: series_id
measures:
  - name: dgs10_pct
    expr: MAX(CASE WHEN series_id = 'DGS10' THEN value END)
  - name: dgs2_pct
    expr: MAX(CASE WHEN series_id = 'DGS2' THEN value END)
  - name: spread_bp
    expr: (MAX(CASE WHEN series_id = 'DGS10' THEN value END) - MAX(CASE WHEN series_id = 'DGS2' THEN value END)) * 100
$$;

-- ---------------------------------------------------------------------
-- policy_rate_path — Fed policy stance
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.policy_rate_path
WITH METRICS
LANGUAGE YAML
COMMENT 'Effective Federal Funds rate path. Implements ontology concept: Federal Funds Rate.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.fred_series
filter: series_id = 'FEDFUNDS'
dimensions:
  - name: date
    expr: date
measures:
  - name: effr_pct
    expr: AVG(value)
$$;

-- ---------------------------------------------------------------------
-- bank_net_income_qoq — quarterly bank earnings (joined for rollups)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.bank_net_income_qoq
WITH METRICS
LANGUAGE YAML
COMMENT 'Quarterly net income per bank with the bank universe joined for category-level rollups. Implements ontology concept: Net Income.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.bank_financials_quarterly
filter: statement = 'income' AND line_item = 'Net Income'
joins:
  - name: u
    source: __CATALOG__.__SCHEMA__.bank_universe
    using: [ticker]
dimensions:
  - name: ticker
    expr: ticker
  - name: bank_name
    expr: u.name
  - name: category
    expr: u.category
  - name: period_end
    expr: period_end
measures:
  - name: net_income_usd
    expr: SUM(value)
$$;

-- ---------------------------------------------------------------------
-- sector_ytd_total_return — YTD performance rollup
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.sector_ytd_total_return
WITH METRICS
LANGUAGE YAML
COMMENT 'Year-to-date total return by GICS sector. MIN_BY/MAX_BY pin to first and latest trading day in the YTD window. Implements ontology concept: Total Return.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.equity_prices_daily
filter: date >= date_trunc('YEAR', current_date())
joins:
  - name: u
    source: __CATALOG__.__SCHEMA__.equity_universe
    using: [ticker]
dimensions:
  - name: sector
    expr: u.sector
  - name: ticker
    expr: ticker
  - name: date
    expr: date
measures:
  - name: ytd_total_return_pct
    expr: (MAX_BY(adj_close, date) / MIN_BY(adj_close, date) - 1) * 100
  - name: latest_close
    expr: MAX_BY(adj_close, date)
$$;

-- ---------------------------------------------------------------------
-- sector_dividend_yield_ttm — TTM dividend yield by sector
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW __CATALOG__.__SCHEMA__.sector_dividend_yield_ttm
WITH METRICS
LANGUAGE YAML
COMMENT 'Trailing-twelve-month dividend yield proxy by GICS sector, computed from declared cash dividends and the latest enriched close. Implements ontology concept: Dividend.'
AS $$
version: 1.1
source: __CATALOG__.__SCHEMA__.corporate_actions
filter: dividends > 0 AND date >= current_date() - INTERVAL 12 MONTH
joins:
  - name: u
    source: __CATALOG__.__SCHEMA__.equity_universe_enriched
    using: [ticker]
dimensions:
  - name: sector
    expr: u.sector
  - name: ticker
    expr: ticker
  - name: date
    expr: date
measures:
  - name: ttm_dividends_per_share
    expr: SUM(dividends)
  - name: ttm_dividend_yield_pct
    expr: (SUM(dividends) / NULLIF(AVG(u.last_close), 0)) * 100
$$;

-- =====================================================================
-- Smoke checks — run after deployment to confirm each view is queryable
-- =====================================================================
--
-- SELECT date, MEASURE(ig_oas_bp), MEASURE(hy_oas_bp), MEASURE(hy_minus_ig_bp)
-- FROM __CATALOG__.__SCHEMA__.ig_hy_oas_spread
-- WHERE date >= DATEADD(MONTH, -3, CURRENT_DATE)
-- GROUP BY date ORDER BY date DESC LIMIT 5;
--
-- SELECT sector, ROUND(MEASURE(ytd_total_return_pct), 2) AS avg_ytd_pct
-- FROM __CATALOG__.__SCHEMA__.sector_ytd_total_return
-- GROUP BY sector ORDER BY avg_ytd_pct DESC;
--
-- SELECT category, MEASURE(net_income_usd) AS total_ni
-- FROM __CATALOG__.__SCHEMA__.bank_net_income_qoq
-- GROUP BY category ORDER BY total_ni DESC;
