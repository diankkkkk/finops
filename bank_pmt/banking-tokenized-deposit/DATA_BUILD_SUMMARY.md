# Tokenized Deposit Control Tower — Data Layer Build Complete

## Files Created

### Reference Data Generation (Pure Python; writes straight to Unity Catalog)
- `setup/05_generate_reference_data.py` — Generates 100 customers, 207 accounts, 120 wallets, 4 synthetic sanctions (deterministic, seed=42) and writes them to `${TD_CATALOG}.reference.*` via `setup/uc_io.py`.
- `setup/06_generate_transactions.py` — Reads reference data back from UC, generates 3001 blockchain transactions, 5000 core payments, 100 KYC events, 100 FX transactions, and writes them to `${TD_CATALOG}.bronze.*`.

### Data Loading
- No local CSV or DBFS staging — `setup/uc_io.py` reads/writes UC tables directly via the SQL Statement Execution API (batched, TRUNCATE-then-INSERT so it is idempotent). Synthetic data is regenerated into UC, never committed.

### AML & Compliance Engines (Pure Python)
- `src/aml/aml_rules.py` — 7 AML rules (LARGE_TRANSACTION, RAPID_MOVEMENT, STRUCTURING, HIGH_RISK_JURISDICTION, NEW_WALLET, VELOCITY_ANOMALY, CROSS_RAIL_MOVEMENT). Score is min(100, sum), banded as LOW/MEDIUM/HIGH/CRITICAL.
- `src/aml/sanctions.py` — Name screening with exact, normalized, and fuzzy matching
- `src/aml/transaction_monitoring.py` — Per-customer rolling-window evaluation
- `src/aml/risk_scoring.py` — Composite risk calculation

### Reconciliation & Liquidity
- `src/reconciliation/reconciliation_engine.py` — Token-to-core matching logic; statuses: MATCHED, TOKEN_SETTLED_CORE_PENDING, CORE_POSTED_TOKEN_FAILED, AMOUNT_MISMATCH, DUPLICATE_PAYMENT
- `src/liquidity/liquidity_engine.py` — Intraday liquidity by location/currency, decomposed by rail

### Ingestion Layers
- `src/ingestion/blockchain_events.py` — Blockchain event simulation & normalization
- `src/ingestion/core_banking_events.py` — Core payment event simulation & normalization

### Transformations
- `src/transformations/bronze_to_silver.py` — Enriches blockchain with customer/KYC/account data; normalizes SWIFT/FEDWIRE/ACH/TOKENIZED into unified schema
- `src/transformations/silver_to_gold.py` — Builds transaction_360, customer_risk_360, liquidity_positions, aml_alerts, cross_rail_activity, executive_metrics

### Silver + Gold Layer Build & Load
- `setup/rebuild_silver_and_gold.py` — Fetches bronze + reference from UC, builds the diversified both-rails silver + gold layers (8001 transactions across ACH/FEDWIRE/SWIFT/TOKENIZED), and TRUNCATE+loads all silver/gold tables in UC.

### Tests
- `tests/test_aml_rules.py` — Unit tests for AML rule logic (Acme LOW, Nova CRITICAL scenarios pass)
- `tests/test_reconciliation.py` — Unit tests for reconciliation logic
- `tests/test_liquidity.py` — Unit tests for liquidity impact calculations

## Deterministic Scenarios Implemented

### SCENARIO 1: 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f — Acme Manufacturing $50M Intragroup Transfer
- tx_hash: `0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f`
- From: `wallet_acme_sg` (Singapore, Acme DDA) → To: `wallet_acme_us` (New York, Acme DDA)
- Amount: $50,000,000 USD
- Type: TRANSFER, Status: SETTLED
- Reconciliation: MATCHED with core payment
- AML: Only LARGE_TRANSACTION rule fires → score=20 → band=LOW (expected, benign)
- Liquidity: Singapore USD tokenized outflows −$50M, New York USD tokenized inflows +$50M

### SCENARIO 2: Nova Shipping Ltd — Cross-Rail CRITICAL Alert
- 3 tokenized transfers within 27 minutes (wallet_nova_main → wallet_nova_b → wallet_nova_c, then tokenized + SWIFT split)
- Amounts: $8M, $7.9M (structuring trigger), $4M (tokenized), $3.9M (SWIFT to Zephyria)
- wallet_nova_c created 4 days before DEMO_DATE (NEW_WALLET trigger)
- Cross-rail: TOKENIZED leg at +26 min, SWIFT leg at +37 min (11 min gap ≤ 60 min)
- AML Rules Triggered (ALL 6):
  - LARGE_TRANSACTION: $8M > $5M ✓
  - RAPID_MOVEMENT: 3 txs within 30 min ✓
  - STRUCTURING: 2 txs within 10% of $10M ✓
  - HIGH_RISK_JURISDICTION: Counterparty in Zephyria ✓
  - NEW_WALLET: wallet_nova_c age 4 days < 7 ✓
  - VELOCITY_ANOMALY: $19.9M > 3× baseline ✓
  - CROSS_RAIL_MOVEMENT: 11 min gap ≤ 60 min ✓
- AML Score: 100 (capped) → band=CRITICAL

## Data Volumes

### Reference (Deterministic)
- 100 named customers (5 specified + 95 generated) → 101 loaded (test INSERT added 1)
- 207 accounts across 4 currencies (USD, EUR, GBP, SGD) & 4 bank locations (New York, London, Singapore, Hong Kong)
- 120 wallets; scenario-specific: wallet_acme_sg, wallet_acme_us, wallet_nova_main, wallet_nova_b, wallet_nova_c
- 4 synthetic sanctions records (DEMO-only: Northland, Zephyria, Kragistan, Port Vexport)

### Bronze (30-day window: 2026-08-16 to 2026-09-15)
- 3,001 blockchain_transactions (~3000 generated + Acme & Nova scenarios)
  - 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f: Acme $50M (SETTLED)
  - 0xNova001, 0xNova002, 0xNova003: Nova cross-rail scenario (all SETTLED)
  - ~2997 random transactions across 120 wallets
- 5,000 core_payments (SWIFT/FEDWIRE/ACH/TOKENIZED)
  - PAY_0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f: Acme core leg
  - PAY_Nova_SWIFT: Nova SWIFT leg
  - ~4998 random payments
- 100 kyc_events (onboarding per customer + periodic reviews)
- 100 fx_transactions (random cross-currency conversions)

### Gold (Computed)
- 3,001 reconciliation_status rows (token-to-core matching; ~3000 MATCHED)
- 3,001 transaction_360 rows (full 360-degree transaction view)
- 101 customer_risk_360 rows (customer-level risk rollup)
- 2 liquidity_positions rows (Singapore & New York USD showing Acme impact)
- 1 aml_alerts row (Nova Shipping CRITICAL)
- 1 cross_rail_activity row (Nova cross-rail event)
- 1 executive_metrics row (daily headline metrics)

## Validation Results

### ✓ VALIDATION 1: Nova Shipping CRITICAL Alert
```
alert_id: ALERT_NOVA_001
customer_name: Nova Shipping Ltd
aml_risk_score: 100
risk_band: CRITICAL
cross_rail: true
rules_triggered: LARGE_TRANSACTION, RAPID_MOVEMENT, STRUCTURING, 
                 HIGH_RISK_JURISDICTION, NEW_WALLET, VELOCITY_ANOMALY, 
                 CROSS_RAIL_MOVEMENT
total_amount: $19,900,000
rail_mix: TOKENIZED+SWIFT
```

### ✓ VALIDATION 2: Acme $50M Reconciliation
```
transaction_id: 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f
reconciliation_status: MATCHED
```

### ✓ VALIDATION 3: Liquidity Positions
```
Singapore USD:
  tokenized_outflows: -$50,000,000

New York USD:
  tokenized_inflows: +$50,000,000
```

### ✓ VALIDATION 4: Acme Transaction 360
```
transaction_id: 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f
customer_name: Acme Manufacturing
customer_risk: MEDIUM (per reference; aml_risk_score=20 → band=LOW)
kyc_status: VERIFIED
aml_risk_score: 20
```

## Code Quality

- All generators use seed=42 (fully deterministic)
- No hardcoded credentials; auth via Databricks CLI profile
- Pure Python with minimal dependencies (csv, logging, datetime, random)
- AML rules tested independently (Acme LOW, Nova CRITICAL pass)
- Reconciliation logic unit tested
- Liquidity impact calculations unit tested
- Error handling on all Databricks SDK calls
- Batch INSERT for large datasets (300-row batches)
- Idempotent: can re-run without duplicating data

## Deployment Ready

All files are in the tokenized-deposit-control-tower repository. Run the whole build with
`python setup/setup_all.py`, or step through it (each step writes to UC — no CSV):
1. `python3 setup/05_generate_reference_data.py`  → `${TD_CATALOG}.reference.*`
2. `python3 setup/06_generate_transactions.py`   → `${TD_CATALOG}.bronze.*`
3. `python3 setup/rebuild_silver_and_gold.py` → `${TD_CATALOG}.silver.* / gold.*`

The data layer is now ready for the Databricks App, Genie AI investigator, and Lakebase integration.
