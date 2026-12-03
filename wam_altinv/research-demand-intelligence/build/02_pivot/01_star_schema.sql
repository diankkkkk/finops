-- ACME AI Demo Suite — Pivot: UDP-style star schema (mirrors GDS_ETL gold/DaaS).
-- Multi-asset wholesale flow model. Synthetic, shaped to re-point onto real DaaS.

CREATE SCHEMA IF NOT EXISTS ${catalog}.${schema}
  COMMENT 'UDP-style gold star schema (mirror of GDS_ETL DaaS) — Fact*/Dim* for flow intelligence';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.DimExchange (
  exchange_id STRING NOT NULL COMMENT 'Exchange/venue code',
  name        STRING COMMENT 'Venue name',
  mic         STRING COMMENT 'Market identifier code',
  region      STRING COMMENT 'NAM | EMEA | LATAM | APAC',
  venue_type  STRING COMMENT 'Exchange | OTC | Crypto'
) USING DELTA COMMENT 'Execution venues (OneTick exchange feeds + OTC/crypto).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.DimInstrument (
  instrument_id STRING NOT NULL COMMENT 'Instrument id',
  symbol        STRING COMMENT 'Ticker/symbol',
  name          STRING COMMENT 'Instrument name',
  asset_class   STRING COMMENT 'Futures | FX | Rates | Equities | Crypto | Commodities',
  product       STRING COMMENT 'Product line within asset class',
  sector        STRING COMMENT 'Sector (equities) or null',
  currency      STRING COMMENT 'Quote currency'
) USING DELTA COMMENT 'Instrument master (securities/instrument reference).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.DimAccount (
  account_id     STRING NOT NULL COMMENT 'Client account id',
  client_name    STRING COMMENT 'Client display name (PII — mask for business side)',
  segment        STRING COMMENT 'Hedge Fund | Asset Manager | Bank | Corporate | Prop',
  coverage_rep   STRING COMMENT 'ACME coverage / sales rep',
  region         STRING COMMENT 'NAM | EMEA | LATAM | APAC',
  tier           STRING COMMENT 'Platinum | Gold | Silver',
  onboarded_date DATE   COMMENT 'Relationship start'
) USING DELTA COMMENT 'Client account master (DimAccount).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.FactTrades (
  trade_id     STRING COMMENT 'Trade id',
  account_id   STRING COMMENT 'FK DimAccount',
  instrument_id STRING COMMENT 'FK DimInstrument',
  exchange_id  STRING COMMENT 'FK DimExchange',
  asset_class  STRING COMMENT 'Denormalized asset class (cross-sell unit)',
  trade_date   DATE   COMMENT 'Trade date',
  side         STRING COMMENT 'Buy | Sell',
  quantity     BIGINT COMMENT 'Quantity/contracts',
  price        DOUBLE COMMENT 'Execution price',
  notional_usd DOUBLE COMMENT 'Notional in USD',
  revenue_usd  DOUBLE COMMENT 'Commission/revenue in USD'
) USING DELTA COMMENT 'Executed trades (FactTrades) — the flow spine.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.FactRevenue (
  account_id    STRING COMMENT 'FK DimAccount',
  product       STRING COMMENT 'Asset class / product',
  revenue_month DATE   COMMENT 'Month (first of month)',
  revenue_usd   DOUBLE COMMENT 'Revenue in USD'
) USING DELTA COMMENT 'Revenue by client/product/month (Revenue domain).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.FactPositions (
  account_id      STRING COMMENT 'FK DimAccount',
  instrument_id   STRING COMMENT 'FK DimInstrument',
  as_of_date      DATE   COMMENT 'Snapshot date',
  quantity        DOUBLE COMMENT 'Position quantity',
  market_value_usd DOUBLE COMMENT 'Position market value USD'
) USING DELTA COMMENT 'Client positions (FactPositions).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.FactBalances (
  account_id  STRING COMMENT 'FK DimAccount',
  as_of_date  DATE   COMMENT 'Snapshot date',
  currency    STRING COMMENT 'Currency',
  balance_usd DOUBLE COMMENT 'Cash balance USD equiv'
) USING DELTA COMMENT 'Client balances (FactBalances).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.FactExchangeRates (
  ccy_pair  STRING COMMENT 'Currency pair',
  rate_date DATE   COMMENT 'Date',
  rate      DOUBLE COMMENT 'FX rate'
) USING DELTA COMMENT 'FX rates (FactExchangeRates).';
