-- Tokenized Deposit Control Tower — table DDL (canonical schema contract)
-- All Delta. Idempotent. Data is loaded by setup/05 & 06 and the src/ pipelines.
USE CATALOG tokenized_deposits_demo;

-- ============================================================
-- REFERENCE
-- ============================================================
CREATE TABLE IF NOT EXISTS reference.customers (
  customer_id            STRING,
  legal_name             STRING,
  country                STRING,
  industry               STRING,
  risk_rating            STRING,   -- LOW | MEDIUM | HIGH
  kyc_status             STRING,   -- VERIFIED | PENDING | REVIEW
  beneficial_owner       STRING,
  customer_since         DATE,
  expected_monthly_volume DOUBLE
) USING DELTA
COMMENT 'Legal corporate customers of Atlas Global Bank. A customer is the legal entity, never a wallet address.';

CREATE TABLE IF NOT EXISTS reference.accounts (
  account_id    STRING,
  customer_id   STRING,
  currency      STRING,
  account_type  STRING,   -- DDA | OPERATING | LIQUIDITY | NOSTRO
  balance       DOUBLE,
  country       STRING,
  bank_location STRING    -- New York | London | Singapore | Hong Kong
) USING DELTA
COMMENT 'Traditional deposit / operating accounts. Balances are the funding source that tokenized deposits are minted 1:1 against.';

CREATE TABLE IF NOT EXISTS reference.wallets (
  wallet_id      STRING,
  customer_id    STRING,
  account_id     STRING,
  wallet_address STRING,
  currency       STRING,
  wallet_status  STRING,  -- ACTIVE | FROZEN | CLOSED
  created_at     TIMESTAMP
) USING DELTA
COMMENT 'Tokenized-deposit wallets. wallet_address links on-chain activity to a known banking customer via the wallet registry.';

CREATE TABLE IF NOT EXISTS reference.synthetic_sanctions (
  entity_name     STRING,
  country         STRING,
  sanction_program STRING,
  risk_level      STRING
) USING DELTA
COMMENT 'SYNTHETIC SANCTIONS DATA FOR DEMONSTRATION ONLY. NOT AN ACTUAL OFAC OR REGULATORY LIST. Used to demonstrate name-screening logic.';

-- ============================================================
-- BRONZE
-- ============================================================
CREATE TABLE IF NOT EXISTS bronze.blockchain_transactions (
  tx_hash          STRING,
  block_number     BIGINT,
  event_timestamp  TIMESTAMP,
  from_wallet      STRING,
  to_wallet        STRING,
  token            STRING,
  amount           DOUBLE,
  currency         STRING,
  smart_contract   STRING,
  transaction_type STRING,  -- TOKENIZE | TRANSFER | REDEEM | PROGRAMMABLE_PAYMENT | ATOMIC_SETTLEMENT
  status           STRING   -- SETTLED | PENDING | FAILED
) USING DELTA
COMMENT 'Raw tokenized-deposit ledger events (simulated). On-chain signal only — no customer identity. WHAT happened, not WHO.';

CREATE TABLE IF NOT EXISTS bronze.core_payments (
  payment_id          STRING,
  customer_id         STRING,
  account_id          STRING,
  event_timestamp     TIMESTAMP,
  amount              DOUBLE,
  currency            STRING,
  payment_type        STRING,  -- CREDIT | DEBIT
  counterparty        STRING,
  counterparty_country STRING,
  channel             STRING   -- SWIFT | FEDWIRE | ACH | TOKENIZED
) USING DELTA
COMMENT 'Core banking payment postings across traditional rails and the tokenized rail bridge.';

CREATE TABLE IF NOT EXISTS bronze.kyc_events (
  kyc_event_id    STRING,
  customer_id     STRING,
  event_timestamp TIMESTAMP,
  event_type      STRING,  -- ONBOARD | PERIODIC_REVIEW | REFRESH | ESCALATION
  kyc_status      STRING,
  reviewer        STRING
) USING DELTA
COMMENT 'KYC lifecycle events per customer.';

CREATE TABLE IF NOT EXISTS bronze.fx_transactions (
  fx_id           STRING,
  customer_id     STRING,
  event_timestamp TIMESTAMP,
  base_currency   STRING,
  quote_currency  STRING,
  base_amount     DOUBLE,
  quote_amount    DOUBLE,
  rate            DOUBLE,
  bank_location   STRING
) USING DELTA
COMMENT 'FX conversions, used in liquidity analytics.';

-- ============================================================
-- SILVER
-- ============================================================
CREATE TABLE IF NOT EXISTS silver.token_transactions_enriched (
  tx_hash          STRING,
  block_number     BIGINT,
  event_timestamp  TIMESTAMP,
  transaction_type STRING,
  status           STRING,
  from_wallet      STRING,
  to_wallet        STRING,
  amount           DOUBLE,
  currency         STRING,
  smart_contract   STRING,
  from_customer_id   STRING,
  from_customer_name STRING,
  from_country       STRING,
  to_customer_id     STRING,
  to_customer_name   STRING,
  to_country         STRING,
  from_risk_rating   STRING,
  from_kyc_status    STRING,
  from_beneficial_owner STRING,
  from_account_id    STRING,
  wallet_age_days    INT
) USING DELTA
COMMENT 'Wallet-resolved tokenized transactions: every blockchain address is joined to a known customer, KYC, beneficial owner, risk rating, geography and deposit account. Turns on-chain WHAT into banking WHO.';

CREATE TABLE IF NOT EXISTS silver.payment_events_unified (
  transaction_id     STRING,
  event_timestamp    TIMESTAMP,
  rail               STRING,  -- SWIFT | FEDWIRE | ACH | TOKENIZED
  customer_id        STRING,
  counterparty       STRING,
  source_account     STRING,
  source_wallet      STRING,
  destination_account STRING,
  destination_wallet STRING,
  amount             DOUBLE,
  currency           STRING,
  source_country     STRING,
  destination_country STRING,
  transaction_type   STRING,
  status             STRING
) USING DELTA
COMMENT 'THE cross-rail model. SWIFT, FEDWIRE, ACH and tokenized deposits normalized into one financial-event schema so a single query spans every rail.';

-- ============================================================
-- GOLD
-- ============================================================
CREATE TABLE IF NOT EXISTS gold.transaction_360 (
  transaction_id       STRING,
  event_timestamp      TIMESTAMP,
  rail                 STRING,
  customer_id          STRING,
  customer_name        STRING,
  counterparty         STRING,
  amount               DOUBLE,
  currency             STRING,
  wallet               STRING,
  account              STRING,
  source_country       STRING,
  destination_country  STRING,
  customer_risk        STRING,
  kyc_status           STRING,
  aml_risk_score       INT,
  sanctions_score      INT,
  liquidity_impact     DOUBLE,
  reconciliation_status STRING
) USING DELTA
COMMENT 'One row per financial event with full banking context: customer, wallet, account, geography, AML risk, sanctions, liquidity impact and reconciliation status. Powers the Transaction 360 experience.';

CREATE TABLE IF NOT EXISTS gold.customer_risk_360 (
  customer_id          STRING,
  customer_name        STRING,
  country              STRING,
  risk_rating          STRING,
  kyc_status           STRING,
  aml_risk_score       INT,
  risk_band            STRING,
  alert_count          INT,
  critical_alert_count INT,
  cross_rail_flag      BOOLEAN,
  txn_count_30d        INT,
  total_volume_30d     DOUBLE,
  tokenized_volume_30d DOUBLE,
  traditional_volume_30d DOUBLE
) USING DELTA
COMMENT 'Customer-level risk rollup across both rails: composite AML score, alerts, cross-rail behavior and 30-day volumes.';

CREATE TABLE IF NOT EXISTS gold.liquidity_positions (
  bank_location         STRING,
  currency              STRING,
  as_of_date            DATE,
  opening_liquidity     DOUBLE,
  traditional_inflows   DOUBLE,
  traditional_outflows  DOUBLE,
  tokenized_inflows     DOUBLE,
  tokenized_outflows    DOUBLE,
  fx_impact             DOUBLE,
  securities_settlement DOUBLE,
  current_liquidity     DOUBLE,
  forecast_liquidity    DOUBLE
) USING DELTA
COMMENT 'Intraday liquidity by location and currency, decomposed by rail. current_liquidity defaults to available liquidity for a location/currency.';

CREATE TABLE IF NOT EXISTS gold.aml_alerts (
  alert_id         STRING,
  customer_id      STRING,
  customer_name    STRING,
  event_timestamp  TIMESTAMP,
  aml_risk_score   INT,
  risk_band        STRING,  -- LOW | MEDIUM | HIGH | CRITICAL
  rules_triggered  STRING,  -- comma-separated rule codes
  total_amount     DOUBLE,
  rail_mix         STRING,  -- e.g. 'TOKENIZED+SWIFT'
  cross_rail       BOOLEAN,
  transaction_ids  STRING,
  narrative        STRING
) USING DELTA
COMMENT 'AML alerts from synthetic transaction-monitoring rules. risk_band CRITICAL means aml_risk_score >= 80. Demonstration model, not a production AML system.';

CREATE TABLE IF NOT EXISTS gold.reconciliation_status (
  transaction_id       STRING,
  tx_hash              STRING,
  payment_id           STRING,
  event_timestamp      TIMESTAMP,
  amount               DOUBLE,
  currency             STRING,
  blockchain_status    STRING,  -- SETTLED | PENDING | FAILED
  core_status          STRING,  -- POSTED | PENDING | FAILED
  reconciliation_status STRING, -- MATCHED | TOKEN_SETTLED_CORE_PENDING | CORE_POSTED_TOKEN_FAILED | AMOUNT_MISMATCH | DUPLICATE_PAYMENT
  exception_value      DOUBLE
) USING DELTA
COMMENT 'Reconciliation between tokenized settlement and core banking posting. Most rows MATCHED; a handful of deterministic exceptions.';

CREATE TABLE IF NOT EXISTS gold.cross_rail_activity (
  customer_id        STRING,
  customer_name      STRING,
  window_start       TIMESTAMP,
  window_end         TIMESTAMP,
  elapsed_minutes    INT,
  tokenized_amount   DOUBLE,
  traditional_amount DOUBLE,
  total_amount       DOUBLE,
  rails_used         STRING,
  wallet_count       INT,
  alert_id           STRING
) USING DELTA
COMMENT 'Customer money movement involving more than one payment rail within a defined time window. The cross-rail AML signal no single-rail monitor can see.';

CREATE TABLE IF NOT EXISTS gold.executive_metrics (
  metric_date            DATE,
  tokenized_volume       DOUBLE,
  traditional_volume     DOUBLE,
  total_volume           DOUBLE,
  tokenized_share        DOUBLE,
  tokenized_txn_count    BIGINT,
  traditional_txn_count  BIGINT,
  active_wallets         BIGINT,
  aml_alerts             BIGINT,
  critical_aml_alerts    BIGINT,
  cross_rail_alerts      BIGINT,
  recon_exceptions       BIGINT,
  recon_exception_value  DOUBLE,
  reconciliation_rate    DOUBLE
) USING DELTA
COMMENT 'One row per day of headline executive metrics: volumes by rail, tokenized share, active wallets, AML alert counts and reconciliation rate.';
