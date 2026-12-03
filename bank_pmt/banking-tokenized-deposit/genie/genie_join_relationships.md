# Join Relationships — SQL Navigation Guide

**How to navigate between tables**. Every join is verified against the schema in `setup/02_create_tables.sql`.

---

## Reference Layer Joins

### customers ↔ accounts
```sql
SELECT c.customer_id, c.legal_name, a.account_id, a.currency, a.balance
FROM reference.customers c
JOIN reference.accounts a ON c.customer_id = a.customer_id;
```
- **Cardinality**: 1 customer → N accounts (per currency/location)
- **Use Case**: Find all deposit accounts for a customer

### customers ↔ wallets
```sql
SELECT c.customer_id, c.legal_name, w.wallet_id, w.wallet_address, w.currency
FROM reference.customers c
JOIN reference.wallets w ON c.customer_id = w.customer_id;
```
- **Cardinality**: 1 customer → N wallets
- **Use Case**: Find all wallets owned by a customer

### accounts ↔ wallets
```sql
SELECT a.account_id, a.currency, w.wallet_id, w.wallet_address, w.created_at
FROM reference.accounts a
JOIN reference.wallets w ON a.account_id = w.account_id;
```
- **Cardinality**: 1 account → N wallets (one wallet per account per currency)
- **Use Case**: Find which wallet is backed by which deposit account

---

## Bronze to Reference (Customer & Wallet Linkage)

### blockchain_transactions ↔ wallets ↔ customers
```sql
SELECT bt.tx_hash, bt.from_wallet, w.wallet_id, w.customer_id, c.legal_name
FROM bronze.blockchain_transactions bt
JOIN reference.wallets w ON bt.from_wallet = w.wallet_address
JOIN reference.customers c ON w.customer_id = c.customer_id;
```
- **Journey**: On-chain address → wallet registry → legal entity
- **Critical**: `wallet_address` is the join key (on-chain public key)
- **Use Case**: "Who sent this transaction?" (on-chain WHAT → banking WHO)

### core_payments ↔ accounts ↔ customers
```sql
SELECT cp.payment_id, cp.customer_id, a.account_id, c.legal_name
FROM bronze.core_payments cp
JOIN reference.accounts a ON cp.account_id = a.account_id
JOIN reference.customers c ON cp.customer_id = c.customer_id;
```
- **Journey**: Core payment → deposit account → customer
- **Use Case**: "Which customer initiated this traditional payment?"

---

## Silver Layer Joins (Enriched Views)

### silver.token_transactions_enriched (all-in-one)
```sql
-- Already enriched; contains:
-- from_customer_id, from_customer_name, from_country, from_risk_rating, from_kyc_status
-- to_customer_id, to_customer_name, to_country (nullable if to_wallet not in registry)
-- wallet_age_days (calculated: event_timestamp - wallet.created_at)
SELECT * FROM silver.token_transactions_enriched WHERE tx_hash = '0xSIBOSDEMO001';
```
- **Use Case**: "Tell me everything about this blockchain transaction" (no additional joins needed)

### silver.payment_events_unified (all rails normalized)
```sql
-- Normalized SWIFT/FEDWIRE/ACH + TOKENIZED into one schema
SELECT * FROM silver.payment_events_unified WHERE rail = 'TOKENIZED' ORDER BY event_timestamp DESC LIMIT 100;
```
- **Join key**: `transaction_id` (unifies tx_hash and payment_id)
- **Use Case**: "Show me all payments across all rails in the same query"

---

## Gold Layer Joins (Analytics & Investigation)

### gold.transaction_360 (master fact table)
```sql
-- Central join hub; contains EVERYTHING for one financial event:
-- transaction_id, event_timestamp, rail, customer_id, customer_name
-- amount, currency, wallet, account, source_country, destination_country
-- customer_risk, kyc_status, aml_risk_score, sanctions_score
-- liquidity_impact, reconciliation_status
SELECT * FROM gold.transaction_360 WHERE transaction_id = '0xSIBOSDEMO001';
```
- **Cardinality**: One row per financial event (across all rails)
- **Use Case**: Starting point for almost every query (no further joins often needed)

### gold.transaction_360 ↔ gold.aml_alerts
```sql
SELECT t.transaction_id, t.customer_name, t.amount, a.alert_id, a.aml_risk_score, a.rules_triggered
FROM gold.transaction_360 t
JOIN gold.aml_alerts a ON t.customer_id = a.customer_id AND t.event_timestamp >= a.event_timestamp - INTERVAL 1 HOUR AND t.event_timestamp <= a.event_timestamp + INTERVAL 1 HOUR
WHERE a.risk_band = 'CRITICAL';
```
- **Join logic**: By customer + time proximity (AML alerts aggregate transactions over windows)
- **Use Case**: "Which transactions triggered this alert?"

### gold.transaction_360 ↔ gold.reconciliation_status
```sql
SELECT t.transaction_id, t.amount, t.currency, r.reconciliation_status, r.exception_value
FROM gold.transaction_360 t
JOIN gold.reconciliation_status r ON t.transaction_id = r.transaction_id;
```
- **Cardinality**: 1:1 for tokenized transactions; gold.transaction_360 may include traditional payments (no recon row)
- **Use Case**: "Did this transaction reconcile?"

### gold.transaction_360 ↔ gold.liquidity_positions
```sql
SELECT t.transaction_id, t.customer_name, t.amount, t.liquidity_impact,
       l.bank_location, l.currency, l.current_liquidity, l.tokenized_outflows
FROM gold.transaction_360 t
JOIN gold.liquidity_positions l ON t.currency = l.currency AND DATE(t.event_timestamp) = l.as_of_date
WHERE t.rail = 'TOKENIZED';
```
- **Join logic**: By currency + date (liquidity is per-location, per-currency, per-date)
- **Use Case**: "How did this transaction impact liquidity?"

### gold.aml_alerts ↔ gold.cross_rail_activity
```sql
SELECT a.alert_id, a.customer_name, a.aml_risk_score, c.window_start, c.elapsed_minutes, c.rails_used, c.total_amount
FROM gold.aml_alerts a
LEFT JOIN gold.cross_rail_activity c ON a.alert_id = c.alert_id;
```
- **Join logic**: `alert_id` (some alerts have cross-rail, some don't)
- **Use Case**: "Is this CRITICAL alert linked to cross-rail activity?"

### gold.customer_risk_360 (customer roll-up)
```sql
-- Pre-aggregated; contains customer-level 30-day metrics:
-- aml_risk_score, risk_band, alert_count, critical_alert_count
-- cross_rail_flag, txn_count_30d, total_volume_30d, tokenized_volume_30d
SELECT * FROM gold.customer_risk_360 WHERE risk_band = 'CRITICAL';
```
- **Cardinality**: One row per customer
- **Use Case**: "Which customers are CRITICAL?" (single query, no joins needed)

### gold.executive_metrics (daily KPI)
```sql
-- Pre-aggregated daily snapshot; no joins needed
SELECT * FROM gold.executive_metrics WHERE metric_date = '2026-09-15';
```
- **Use Case**: "What are today's headline KPIs?"

---

## Multi-Table Query Patterns

### Pattern 1: "Everything about a specific transaction"
```sql
SELECT
  t.transaction_id, t.event_timestamp, t.rail, t.customer_name, t.amount,
  t.aml_risk_score, r.reconciliation_status, r.exception_value,
  l.bank_location, l.current_liquidity
FROM gold.transaction_360 t
LEFT JOIN gold.reconciliation_status r ON t.transaction_id = r.transaction_id
LEFT JOIN gold.liquidity_positions l ON t.currency = l.currency AND DATE(t.event_timestamp) = l.as_of_date
WHERE t.transaction_id = '0xSIBOSDEMO001';
```

### Pattern 2: "CRITICAL customers + their cross-rail activity + alerts"
```sql
SELECT
  cr.customer_id, cr.customer_name, cr.aml_risk_score, cr.risk_band,
  cra.window_start, cra.elapsed_minutes, cra.total_amount, cra.rails_used,
  aa.alert_id, aa.rules_triggered
FROM gold.customer_risk_360 cr
LEFT JOIN gold.cross_rail_activity cra ON cr.customer_id = cra.customer_id
LEFT JOIN gold.aml_alerts aa ON cr.customer_id = aa.customer_id
WHERE cr.risk_band = 'CRITICAL'
ORDER BY cr.aml_risk_score DESC;
```

### Pattern 3: "Liquidity impact by rail, by location"
```sql
SELECT
  DATE(t.event_timestamp) AS date,
  l.bank_location,
  t.rail,
  COUNT(*) AS txn_count,
  SUM(t.amount) AS total_amount,
  SUM(t.liquidity_impact) AS total_impact,
  l.current_liquidity,
  l.tokenized_outflows
FROM gold.transaction_360 t
JOIN gold.liquidity_positions l ON t.currency = l.currency AND DATE(t.event_timestamp) = l.as_of_date
WHERE t.event_timestamp >= '2026-08-16' AND t.event_timestamp < '2026-09-16'
GROUP BY DATE(t.event_timestamp), l.bank_location, t.rail
ORDER BY date DESC, total_impact DESC;
```

### Pattern 4: "Reconciliation exceptions + customer risk"
```sql
SELECT
  r.transaction_id, r.reconciliation_status, r.exception_value,
  t.customer_name, t.aml_risk_score, cr.risk_band,
  t.amount, t.rail
FROM gold.reconciliation_status r
JOIN gold.transaction_360 t ON r.transaction_id = t.transaction_id
JOIN gold.customer_risk_360 cr ON t.customer_id = cr.customer_id
WHERE r.reconciliation_status != 'MATCHED'
ORDER BY r.exception_value DESC;
```

---

## Bronze Layer Details (Reference for Data Pipeline)

### bronze.blockchain_transactions
- **Primary Key**: tx_hash
- **Foreign Keys**: from_wallet, to_wallet (reference.wallets.wallet_address)
- **Time**: event_timestamp (UTC, blockchain mined time)

### bronze.core_payments
- **Primary Key**: payment_id
- **Foreign Keys**: customer_id (reference.customers), account_id (reference.accounts)
- **Time**: event_timestamp (UTC, core posting time)

### bronze.kyc_events
- **Primary Key**: kyc_event_id
- **Foreign Key**: customer_id (reference.customers)

### bronze.fx_transactions
- **Primary Key**: fx_id
- **Foreign Key**: customer_id (reference.customers), bank_location (reference.accounts)

---

## Join Performance Notes

1. **Prefer gold.transaction_360** — pre-joined, pre-calculated (aml_risk_score, liquidity_impact, reconciliation_status already there)
2. **Avoid repeated blockchain_transactions → wallets → customers joins** — use silver.token_transactions_enriched or gold.transaction_360 instead
3. **Use gold.customer_risk_360 for customer-level metrics** — pre-aggregated, fast
4. **Use gold.executive_metrics for daily KPIs** — single-table query
5. **LEFT JOIN for optional relationships** — cross_rail_activity, reconciliation_status (not all transactions have these)

---

## Testing Joins

Verify joins work by running sample queries:

```sql
USE CATALOG tokenized_deposits_demo;

-- Test 1: Customer → Accounts → Wallets
SELECT c.legal_name, COUNT(DISTINCT a.account_id) AS account_count, COUNT(DISTINCT w.wallet_id) AS wallet_count
FROM reference.customers c
LEFT JOIN reference.accounts a ON c.customer_id = a.customer_id
LEFT JOIN reference.wallets w ON a.account_id = w.account_id
GROUP BY c.legal_name LIMIT 10;

-- Test 2: Transaction 360 (should cover all rails)
SELECT rail, COUNT(*) AS txn_count, SUM(amount) AS total_amount
FROM gold.transaction_360
GROUP BY rail;

-- Test 3: Cross-table reconciliation query
SELECT r.reconciliation_status, COUNT(*) AS count, SUM(r.exception_value) AS total_exception_value
FROM gold.reconciliation_status r
GROUP BY r.reconciliation_status;
```
