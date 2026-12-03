-- Governance layer: column-level business definitions and table-level tags
-- Enables Genie to understand the business context of every column.
USE CATALOG tokenized_deposits_demo;

-- ============================================================
-- REFERENCE SCHEMA
-- ============================================================

-- reference.customers
COMMENT ON COLUMN reference.customers.customer_id IS 'Unique identifier for a legal corporate customer of Atlas Global Bank. Never a wallet address. Used for AML risk tracking and regulatory reporting.';
COMMENT ON COLUMN reference.customers.legal_name IS 'Official registered corporate name.';
COMMENT ON COLUMN reference.customers.country IS 'Country of incorporation or primary business location.';
COMMENT ON COLUMN reference.customers.industry IS 'Industry classification (e.g., Manufacturing, Shipping, Energy, Retail, Pharmaceuticals).';
COMMENT ON COLUMN reference.customers.risk_rating IS 'Enterprise risk classification: LOW (standard corporate), MEDIUM (elevated profile, higher volumes), HIGH (restricted access, enhanced monitoring). Assigned by KYC and updated annually or on material change.';
COMMENT ON COLUMN reference.customers.kyc_status IS 'Customer Due Diligence status: VERIFIED (cleared for full operations), PENDING (initial review in flight), REVIEW (triggered by alert or change).';
COMMENT ON COLUMN reference.customers.beneficial_owner IS 'Natural person(s) with ultimate beneficial ownership (UBO) of the corporate entity. Regulated PII. Used in KYC and sanctions screening.';
COMMENT ON COLUMN reference.customers.customer_since IS 'Account opening date at Atlas Global Bank.';
COMMENT ON COLUMN reference.customers.expected_monthly_volume IS 'Baseline monthly payment volume in USD (in millions), used in AML velocity calculations and stress testing.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE reference.customers SET TAGS (CUSTOMER = 'true', PII = 'high');

-- reference.accounts
COMMENT ON COLUMN reference.accounts.account_id IS 'Core deposit or operating account identifier in traditional banking system.';
COMMENT ON COLUMN reference.accounts.customer_id IS 'Foreign key to reference.customers. Links the deposit account to a known legal entity.';
COMMENT ON COLUMN reference.accounts.currency IS 'Currency of the account: USD, EUR, GBP, SGD.';
COMMENT ON COLUMN reference.accounts.account_type IS 'DDA (Demand Deposit Account—used for liquidity), OPERATING (working capital), LIQUIDITY (sweep/reserve), NOSTRO (interbank correspondent).';
COMMENT ON COLUMN reference.accounts.balance IS 'Current available balance. Tokenized deposits are minted 1:1 against DDA balances.';
COMMENT ON COLUMN reference.accounts.country IS 'Country where the account is held or its primary regulatory jurisdiction.';
COMMENT ON COLUMN reference.accounts.bank_location IS 'Physical bank location managing the account: New York, London, Singapore, Hong Kong. Used in liquidity and settlement management.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE reference.accounts SET TAGS (FINANCIAL = 'true', CUSTOMER = 'true', OPERATIONAL = 'true');

-- reference.wallets
COMMENT ON COLUMN reference.wallets.wallet_id IS 'Internal identifier for a tokenized-deposit wallet (the issuer''s view).';
COMMENT ON COLUMN reference.wallets.customer_id IS 'Foreign key to reference.customers. Links the on-chain wallet to a known banking customer.';
COMMENT ON COLUMN reference.wallets.account_id IS 'Foreign key to reference.accounts. The deposit account funding this wallet.';
COMMENT ON COLUMN reference.wallets.wallet_address IS 'On-chain wallet address (blockchain public key or contract reference). Enables on-chain transaction tracing.';
COMMENT ON COLUMN reference.wallets.currency IS 'Tokenized currency (USD, EUR, GBP, SGD). Must match the funding account.';
COMMENT ON COLUMN reference.wallets.wallet_status IS 'ACTIVE (operational), FROZEN (hold pending investigation), CLOSED (deactivated).';
COMMENT ON COLUMN reference.wallets.created_at IS 'Wallet creation timestamp. Used to calculate wallet_age_days for the NEW_WALLET AML rule.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE reference.wallets SET TAGS (BLOCKCHAIN = 'true', CUSTOMER = 'true', PII = 'high');

-- reference.synthetic_sanctions
COMMENT ON COLUMN reference.synthetic_sanctions.entity_name IS 'Name of a sanctioned or high-risk entity (fictional data for demonstration only).';
COMMENT ON COLUMN reference.synthetic_sanctions.country IS 'Country associated with the entity.';
COMMENT ON COLUMN reference.synthetic_sanctions.sanction_program IS 'Example program type (e.g., OFAC, EU, UN). Demonstration only—not a real regulatory list.';
COMMENT ON COLUMN reference.synthetic_sanctions.risk_level IS 'Severity: CRITICAL (entity), HIGH (family), MEDIUM (watch).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE reference.synthetic_sanctions SET TAGS (OPERATIONAL = 'true');

-- ============================================================
-- BRONZE SCHEMA
-- ============================================================

-- bronze.blockchain_transactions
COMMENT ON COLUMN bronze.blockchain_transactions.tx_hash IS 'On-chain transaction hash (unique per blockchain transaction). Immutable ledger reference.';
COMMENT ON COLUMN bronze.blockchain_transactions.block_number IS 'Blockchain block number in which this transaction was mined/settled.';
COMMENT ON COLUMN bronze.blockchain_transactions.event_timestamp IS 'Transaction timestamp in UTC (when the block was mined).';
COMMENT ON COLUMN bronze.blockchain_transactions.from_wallet IS 'Source wallet address (on-chain public key).';
COMMENT ON COLUMN bronze.blockchain_transactions.to_wallet IS 'Destination wallet address (on-chain public key).';
COMMENT ON COLUMN bronze.blockchain_transactions.token IS 'Token symbol or contract address being transferred (e.g., ATLAS_USD for Atlas USD token).';
COMMENT ON COLUMN bronze.blockchain_transactions.amount IS 'Transaction amount in the smallest unit (e.g., cents for USD).';
COMMENT ON COLUMN bronze.blockchain_transactions.currency IS 'Currency represented by this token.';
COMMENT ON COLUMN bronze.blockchain_transactions.smart_contract IS 'Smart contract address that executed the transaction (e.g., tokenization contract).';
COMMENT ON COLUMN bronze.blockchain_transactions.transaction_type IS 'TOKENIZE (mint), TRANSFER (P2P), REDEEM (burn), PROGRAMMABLE_PAYMENT (conditional), ATOMIC_SETTLEMENT (cross-rail).';
COMMENT ON COLUMN bronze.blockchain_transactions.status IS 'SETTLED (on-chain finality), PENDING (awaiting confirmation), FAILED (reverted).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE bronze.blockchain_transactions SET TAGS (BLOCKCHAIN = 'true', FINANCIAL = 'true');

-- bronze.core_payments
COMMENT ON COLUMN bronze.core_payments.payment_id IS 'Unique identifier in the core banking system.';
COMMENT ON COLUMN bronze.core_payments.customer_id IS 'Originating customer ID (banking customer, not wallet).';
COMMENT ON COLUMN bronze.core_payments.account_id IS 'Core account ID from which the payment originated or was received.';
COMMENT ON COLUMN bronze.core_payments.event_timestamp IS 'Settlement timestamp in the core system.';
COMMENT ON COLUMN bronze.core_payments.amount IS 'Payment amount (positive for credit, negative for debit from account perspective).';
COMMENT ON COLUMN bronze.core_payments.currency IS 'Currency of the payment.';
COMMENT ON COLUMN bronze.core_payments.payment_type IS 'CREDIT (inflow to customer account), DEBIT (outflow from customer account).';
COMMENT ON COLUMN bronze.core_payments.counterparty IS 'Name or ID of the external entity (another bank, vendor, beneficiary).';
COMMENT ON COLUMN bronze.core_payments.counterparty_country IS 'Country of the counterparty, used in AML jurisdiction screening.';
COMMENT ON COLUMN bronze.core_payments.channel IS 'Payment rail: SWIFT (international interbank), FEDWIRE (US domestic), ACH (automated clearinghouse), TOKENIZED (blockchain settlement).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE bronze.core_payments SET TAGS (FINANCIAL = 'true', CUSTOMER = 'true', AML = 'true');

-- bronze.kyc_events
COMMENT ON COLUMN bronze.kyc_events.kyc_event_id IS 'Unique event identifier.';
COMMENT ON COLUMN bronze.kyc_events.customer_id IS 'Customer undergoing KYC process.';
COMMENT ON COLUMN bronze.kyc_events.event_timestamp IS 'When the KYC event occurred.';
COMMENT ON COLUMN bronze.kyc_events.event_type IS 'ONBOARD (initial), PERIODIC_REVIEW (annual), REFRESH (material change), ESCALATION (triggered by alert).';
COMMENT ON COLUMN bronze.kyc_events.kyc_status IS 'Result status: VERIFIED, PENDING, REVIEW.';
COMMENT ON COLUMN bronze.kyc_events.reviewer IS 'Compliance officer or system that conducted the review.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE bronze.kyc_events SET TAGS (CUSTOMER = 'true', PII = 'high', OPERATIONAL = 'true');

-- bronze.fx_transactions
COMMENT ON COLUMN bronze.fx_transactions.fx_id IS 'Unique FX transaction identifier.';
COMMENT ON COLUMN bronze.fx_transactions.customer_id IS 'Customer who initiated the FX conversion.';
COMMENT ON COLUMN bronze.fx_transactions.event_timestamp IS 'FX execution timestamp.';
COMMENT ON COLUMN bronze.fx_transactions.base_currency IS 'Currency being converted from.';
COMMENT ON COLUMN bronze.fx_transactions.quote_currency IS 'Currency being converted to.';
COMMENT ON COLUMN bronze.fx_transactions.base_amount IS 'Amount in base currency.';
COMMENT ON COLUMN bronze.fx_transactions.quote_amount IS 'Amount received in quote currency.';
COMMENT ON COLUMN bronze.fx_transactions.rate IS 'Conversion rate applied.';
COMMENT ON COLUMN bronze.fx_transactions.bank_location IS 'Bank location where the FX was executed.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE bronze.fx_transactions SET TAGS (FINANCIAL = 'true', CUSTOMER = 'true');

-- ============================================================
-- SILVER SCHEMA
-- ============================================================

-- silver.token_transactions_enriched
COMMENT ON COLUMN silver.token_transactions_enriched.tx_hash IS 'On-chain transaction hash (immutable ledger reference).';
COMMENT ON COLUMN silver.token_transactions_enriched.block_number IS 'Blockchain block number.';
COMMENT ON COLUMN silver.token_transactions_enriched.event_timestamp IS 'Transaction settlement timestamp (UTC).';
COMMENT ON COLUMN silver.token_transactions_enriched.transaction_type IS 'TOKENIZE, TRANSFER, REDEEM, PROGRAMMABLE_PAYMENT, ATOMIC_SETTLEMENT.';
COMMENT ON COLUMN silver.token_transactions_enriched.status IS 'SETTLED, PENDING, FAILED.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_wallet IS 'Source on-chain wallet address.';
COMMENT ON COLUMN silver.token_transactions_enriched.to_wallet IS 'Destination on-chain wallet address.';
COMMENT ON COLUMN silver.token_transactions_enriched.amount IS 'Transaction amount.';
COMMENT ON COLUMN silver.token_transactions_enriched.currency IS 'Currency.';
COMMENT ON COLUMN silver.token_transactions_enriched.smart_contract IS 'Smart contract address.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_customer_id IS 'Customer (legal entity) associated with from_wallet. This join is the key difference from bronze: blockchain is now linked to banking identity.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_customer_name IS 'Legal name of the originating customer.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_country IS 'Country of the originating customer (jurisdiction for sanctions/AML screening).';
COMMENT ON COLUMN silver.token_transactions_enriched.to_customer_id IS 'Customer associated with to_wallet (if destination is a known banking customer).';
COMMENT ON COLUMN silver.token_transactions_enriched.to_customer_name IS 'Legal name of the destination customer.';
COMMENT ON COLUMN silver.token_transactions_enriched.to_country IS 'Country of the destination customer.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_risk_rating IS 'Enterprise risk rating of the originating customer (LOW, MEDIUM, HIGH).';
COMMENT ON COLUMN silver.token_transactions_enriched.from_kyc_status IS 'KYC clearance status of the originating customer.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_beneficial_owner IS 'Beneficial owner name (PII) of the originating customer.';
COMMENT ON COLUMN silver.token_transactions_enriched.from_account_id IS 'Deposit account ID funding the originating wallet.';
COMMENT ON COLUMN silver.token_transactions_enriched.wallet_age_days IS 'Age of from_wallet at event_timestamp (used in NEW_WALLET AML rule: if age < 7 days, +10 points).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE silver.token_transactions_enriched SET TAGS (BLOCKCHAIN = 'true', CUSTOMER = 'true', FINANCIAL = 'true', AML = 'true', PII = 'high');

-- silver.payment_events_unified
COMMENT ON COLUMN silver.payment_events_unified.transaction_id IS 'Unified transaction identifier across all rails. For tokenized, this is tx_hash; for traditional, it''s payment_id.';
COMMENT ON COLUMN silver.payment_events_unified.event_timestamp IS 'Settlement timestamp.';
COMMENT ON COLUMN silver.payment_events_unified.rail IS 'Payment rail: SWIFT, FEDWIRE, ACH, TOKENIZED. Enables cross-rail analytics in one query.';
COMMENT ON COLUMN silver.payment_events_unified.customer_id IS 'Originating customer.';
COMMENT ON COLUMN silver.payment_events_unified.counterparty IS 'External recipient or sending institution (for traditional rails).';
COMMENT ON COLUMN silver.payment_events_unified.source_account IS 'Traditional deposit account (if rail != TOKENIZED).';
COMMENT ON COLUMN silver.payment_events_unified.source_wallet IS 'Tokenized wallet (if rail = TOKENIZED).';
COMMENT ON COLUMN silver.payment_events_unified.destination_account IS 'Receiving traditional account.';
COMMENT ON COLUMN silver.payment_events_unified.destination_wallet IS 'Receiving tokenized wallet.';
COMMENT ON COLUMN silver.payment_events_unified.amount IS 'Transaction amount.';
COMMENT ON COLUMN silver.payment_events_unified.currency IS 'Currency.';
COMMENT ON COLUMN silver.payment_events_unified.source_country IS 'Country of source customer or institution.';
COMMENT ON COLUMN silver.payment_events_unified.destination_country IS 'Country of destination customer or institution.';
COMMENT ON COLUMN silver.payment_events_unified.transaction_type IS 'Type of transaction (TRANSFER, PAYMENT, etc.).';
COMMENT ON COLUMN silver.payment_events_unified.status IS 'Settlement status (SETTLED, PENDING, FAILED).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE silver.payment_events_unified SET TAGS (FINANCIAL = 'true', CUSTOMER = 'true', AML = 'true', BLOCKCHAIN = 'true');

-- ============================================================
-- GOLD SCHEMA
-- ============================================================

-- gold.transaction_360
COMMENT ON COLUMN gold.transaction_360.transaction_id IS 'Unified transaction ID (cross-rail deduplicator).';
COMMENT ON COLUMN gold.transaction_360.event_timestamp IS 'Settlement timestamp.';
COMMENT ON COLUMN gold.transaction_360.rail IS 'Payment rail: SWIFT, FEDWIRE, ACH, TOKENIZED.';
COMMENT ON COLUMN gold.transaction_360.customer_id IS 'Originating customer (legal entity).';
COMMENT ON COLUMN gold.transaction_360.customer_name IS 'Customer legal name.';
COMMENT ON COLUMN gold.transaction_360.counterparty IS 'Receiving entity or institution.';
COMMENT ON COLUMN gold.transaction_360.amount IS 'Transaction amount in currency.';
COMMENT ON COLUMN gold.transaction_360.currency IS 'Currency: USD, EUR, GBP, SGD.';
COMMENT ON COLUMN gold.transaction_360.wallet IS 'Tokenized wallet (if tokenized rail) or NULL.';
COMMENT ON COLUMN gold.transaction_360.account IS 'Traditional account (if traditional rail) or NULL.';
COMMENT ON COLUMN gold.transaction_360.source_country IS 'Country of source (customer or counterparty jurisdiction).';
COMMENT ON COLUMN gold.transaction_360.destination_country IS 'Country of destination.';
COMMENT ON COLUMN gold.transaction_360.customer_risk IS 'Customer risk rating: LOW, MEDIUM, HIGH.';
COMMENT ON COLUMN gold.transaction_360.kyc_status IS 'KYC status of customer: VERIFIED, PENDING, REVIEW.';
COMMENT ON COLUMN gold.transaction_360.aml_risk_score IS 'Composite AML risk score (0–100): LOW (0–29), MEDIUM (30–59), HIGH (60–79), CRITICAL (80+).';
COMMENT ON COLUMN gold.transaction_360.sanctions_score IS 'Name-screening match score (0–100). 0 = no match, 100 = definite match.';
COMMENT ON COLUMN gold.transaction_360.liquidity_impact IS 'Impact on bank liquidity in currency (positive = inflow, negative = outflow). Used in liquidity dashboards.';
COMMENT ON COLUMN gold.transaction_360.reconciliation_status IS 'Cross-ledger reconciliation status: MATCHED, TOKEN_SETTLED_CORE_PENDING, CORE_POSTED_TOKEN_FAILED, AMOUNT_MISMATCH, DUPLICATE_PAYMENT.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.transaction_360 SET TAGS (FINANCIAL = 'true', CUSTOMER = 'true', AML = 'true', BLOCKCHAIN = 'true');

-- gold.customer_risk_360
COMMENT ON COLUMN gold.customer_risk_360.customer_id IS 'Customer identifier.';
COMMENT ON COLUMN gold.customer_risk_360.customer_name IS 'Customer legal name.';
COMMENT ON COLUMN gold.customer_risk_360.country IS 'Country of customer.';
COMMENT ON COLUMN gold.customer_risk_360.risk_rating IS 'Enterprise risk rating (LOW, MEDIUM, HIGH).';
COMMENT ON COLUMN gold.customer_risk_360.kyc_status IS 'KYC status (VERIFIED, PENDING, REVIEW).';
COMMENT ON COLUMN gold.customer_risk_360.aml_risk_score IS 'Composite AML score computed over last 30 days. Updated daily.';
COMMENT ON COLUMN gold.customer_risk_360.risk_band IS 'Derived band from aml_risk_score: LOW, MEDIUM, HIGH, CRITICAL.';
COMMENT ON COLUMN gold.customer_risk_360.alert_count IS 'Total AML alerts in last 30 days.';
COMMENT ON COLUMN gold.customer_risk_360.critical_alert_count IS 'Count of CRITICAL AML alerts (score >= 80).';
COMMENT ON COLUMN gold.customer_risk_360.cross_rail_flag IS 'TRUE if customer had activity on multiple rails in the same window (unusual pattern).';
COMMENT ON COLUMN gold.customer_risk_360.txn_count_30d IS 'Transaction count over last 30 days (velocity baseline).';
COMMENT ON COLUMN gold.customer_risk_360.total_volume_30d IS 'Total payment volume (all rails) last 30 days.';
COMMENT ON COLUMN gold.customer_risk_360.tokenized_volume_30d IS 'Tokenized payment volume last 30 days.';
COMMENT ON COLUMN gold.customer_risk_360.traditional_volume_30d IS 'Traditional-rail volume last 30 days.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.customer_risk_360 SET TAGS (CUSTOMER = 'true', AML = 'true', FINANCIAL = 'true');

-- gold.liquidity_positions
COMMENT ON COLUMN gold.liquidity_positions.bank_location IS 'Bank location: New York, London, Singapore, Hong Kong.';
COMMENT ON COLUMN gold.liquidity_positions.currency IS 'Currency: USD, EUR, GBP, SGD.';
COMMENT ON COLUMN gold.liquidity_positions.as_of_date IS 'Position date (EOD).';
COMMENT ON COLUMN gold.liquidity_positions.opening_liquidity IS 'Liquidity at start of day.';
COMMENT ON COLUMN gold.liquidity_positions.traditional_inflows IS 'Inflows from SWIFT, FEDWIRE, ACH during the day.';
COMMENT ON COLUMN gold.liquidity_positions.traditional_outflows IS 'Outflows via traditional rails during the day.';
COMMENT ON COLUMN gold.liquidity_positions.tokenized_inflows IS 'Inflows via tokenized deposits during the day (settlement of inbound transfers).';
COMMENT ON COLUMN gold.liquidity_positions.tokenized_outflows IS 'Outflows via tokenized deposits during the day. Negative impact on available liquidity.';
COMMENT ON COLUMN gold.liquidity_positions.fx_impact IS 'Net FX conversion impact on liquidity.';
COMMENT ON COLUMN gold.liquidity_positions.securities_settlement IS 'Securities or collateral settlement impact.';
COMMENT ON COLUMN gold.liquidity_positions.current_liquidity IS 'Calculated: opening + traditional_inflows - traditional_outflows + tokenized_inflows - tokenized_outflows + fx_impact + securities_settlement. Available for lending/payment.';
COMMENT ON COLUMN gold.liquidity_positions.forecast_liquidity IS 'Projected liquidity end-of-next-day based on standing instructions and market forecasts.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.liquidity_positions SET TAGS (FINANCIAL = 'true', OPERATIONAL = 'true');

-- gold.aml_alerts
COMMENT ON COLUMN gold.aml_alerts.alert_id IS 'Unique alert identifier.';
COMMENT ON COLUMN gold.aml_alerts.customer_id IS 'Customer triggering the alert.';
COMMENT ON COLUMN gold.aml_alerts.customer_name IS 'Customer legal name.';
COMMENT ON COLUMN gold.aml_alerts.event_timestamp IS 'Alert creation timestamp.';
COMMENT ON COLUMN gold.aml_alerts.aml_risk_score IS 'Composite score (0–100).';
COMMENT ON COLUMN gold.aml_alerts.risk_band IS 'LOW, MEDIUM, HIGH, or CRITICAL (>= 80).';
COMMENT ON COLUMN gold.aml_alerts.rules_triggered IS 'Comma-separated codes: LARGE_TRANSACTION, RAPID_MOVEMENT, STRUCTURING, HIGH_RISK_JURISDICTION, NEW_WALLET, VELOCITY_ANOMALY, CROSS_RAIL_MOVEMENT.';
COMMENT ON COLUMN gold.aml_alerts.total_amount IS 'Total amount across triggered transactions (in primary currency).';
COMMENT ON COLUMN gold.aml_alerts.rail_mix IS 'Rails involved (e.g., TOKENIZED, SWIFT+TOKENIZED).';
COMMENT ON COLUMN gold.aml_alerts.cross_rail IS 'TRUE if alert involves activity on multiple rails.';
COMMENT ON COLUMN gold.aml_alerts.transaction_ids IS 'Comma-separated transaction IDs involved in the alert.';
COMMENT ON COLUMN gold.aml_alerts.narrative IS 'Computed summary (from Genie or BI system): explains what triggered the alert, velocity context, wallet age, rule points, and recommendation (e.g., "investigate", "escalate to case management", "monitor").';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.aml_alerts SET TAGS (AML = 'true', CUSTOMER = 'true', FINANCIAL = 'true');

-- gold.reconciliation_status
COMMENT ON COLUMN gold.reconciliation_status.transaction_id IS 'Unified transaction ID.';
COMMENT ON COLUMN gold.reconciliation_status.tx_hash IS 'Blockchain transaction hash (if tokenized).';
COMMENT ON COLUMN gold.reconciliation_status.payment_id IS 'Core payment ID (if traditional).';
COMMENT ON COLUMN gold.reconciliation_status.event_timestamp IS 'Settlement timestamp.';
COMMENT ON COLUMN gold.reconciliation_status.amount IS 'Transaction amount.';
COMMENT ON COLUMN gold.reconciliation_status.currency IS 'Currency.';
COMMENT ON COLUMN gold.reconciliation_status.blockchain_status IS 'On-chain status: SETTLED, PENDING, FAILED.';
COMMENT ON COLUMN gold.reconciliation_status.core_status IS 'Core banking status: POSTED, PENDING, FAILED.';
COMMENT ON COLUMN gold.reconciliation_status.reconciliation_status IS 'MATCHED (both ledgers agree), TOKEN_SETTLED_CORE_PENDING (on-chain done, core not yet posted), CORE_POSTED_TOKEN_FAILED (core posted but blockchain transaction failed), AMOUNT_MISMATCH (amounts differ), DUPLICATE_PAYMENT (duplicate detected).';
COMMENT ON COLUMN gold.reconciliation_status.exception_value IS 'Absolute value of difference for mismatches, or full amount for failed/duplicate transactions.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.reconciliation_status SET TAGS (FINANCIAL = 'true', BLOCKCHAIN = 'true', OPERATIONAL = 'true');

-- gold.cross_rail_activity
COMMENT ON COLUMN gold.cross_rail_activity.customer_id IS 'Customer exhibiting cross-rail behavior.';
COMMENT ON COLUMN gold.cross_rail_activity.customer_name IS 'Customer legal name.';
COMMENT ON COLUMN gold.cross_rail_activity.window_start IS 'Start of activity window.';
COMMENT ON COLUMN gold.cross_rail_activity.window_end IS 'End of activity window.';
COMMENT ON COLUMN gold.cross_rail_activity.elapsed_minutes IS 'Time window (in minutes) between first and last transaction.';
COMMENT ON COLUMN gold.cross_rail_activity.tokenized_amount IS 'Total amount moved via tokenized rail in this window.';
COMMENT ON COLUMN gold.cross_rail_activity.traditional_amount IS 'Total amount moved via traditional rails (SWIFT, FEDWIRE, ACH) in this window.';
COMMENT ON COLUMN gold.cross_rail_activity.total_amount IS 'Sum of tokenized_amount and traditional_amount.';
COMMENT ON COLUMN gold.cross_rail_activity.rails_used IS 'Pipe-delimited rail names (e.g., TOKENIZED|SWIFT). Indicates all rails involved in pattern.';
COMMENT ON COLUMN gold.cross_rail_activity.wallet_count IS 'Number of distinct wallets or accounts involved in the pattern.';
COMMENT ON COLUMN gold.cross_rail_activity.alert_id IS 'Foreign key to gold.aml_alerts (if this pattern triggered an alert).';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.cross_rail_activity SET TAGS (FINANCIAL = 'true', AML = 'true', BLOCKCHAIN = 'true');

-- gold.executive_metrics
COMMENT ON COLUMN gold.executive_metrics.metric_date IS 'Date of the metric snapshot.';
COMMENT ON COLUMN gold.executive_metrics.tokenized_volume IS 'Total USD equivalent tokenized payment volume for the day.';
COMMENT ON COLUMN gold.executive_metrics.traditional_volume IS 'Total USD equivalent traditional-rail volume for the day.';
COMMENT ON COLUMN gold.executive_metrics.total_volume IS 'Sum of tokenized_volume and traditional_volume.';
COMMENT ON COLUMN gold.executive_metrics.tokenized_share IS 'Percentage of volume that was tokenized: tokenized_volume / total_volume.';
COMMENT ON COLUMN gold.executive_metrics.tokenized_txn_count IS 'Count of tokenized transactions.';
COMMENT ON COLUMN gold.executive_metrics.traditional_txn_count IS 'Count of traditional transactions.';
COMMENT ON COLUMN gold.executive_metrics.active_wallets IS 'Count of unique wallets with activity.';
COMMENT ON COLUMN gold.executive_metrics.aml_alerts IS 'Total AML alerts (all risk bands).';
COMMENT ON COLUMN gold.executive_metrics.critical_aml_alerts IS 'CRITICAL alerts (score >= 80).';
COMMENT ON COLUMN gold.executive_metrics.cross_rail_alerts IS 'Alerts triggered by cross-rail activity.';
COMMENT ON COLUMN gold.executive_metrics.recon_exceptions IS 'Count of non-MATCHED reconciliation records.';
COMMENT ON COLUMN gold.executive_metrics.recon_exception_value IS 'Total notional value of reconciliation exceptions.';
COMMENT ON COLUMN gold.executive_metrics.reconciliation_rate IS 'Percentage of reconciled transactions: MATCHED / eligible_tokenized.';
-- SET TAGS is unsupported on this workspace; governance is captured via COMMENTs below.
-- ALTER TABLE gold.executive_metrics SET TAGS (FINANCIAL = 'true', OPERATIONAL = 'true');
