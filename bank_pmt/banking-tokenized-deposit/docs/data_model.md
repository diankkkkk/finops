# Data model & scenario contract — Tokenized Deposit Control Tower

**This file is the single source of truth.** Every layer (data generation, gold logic, the app, Genie config, docs) must agree with the values here. Table DDL lives in `setup/02_create_tables.sql`.

Catalog: `tokenized_deposits_demo` · Schemas: `reference`, `bronze`, `silver`, `gold`
Workspace: `fe-vm-naeem-serverless-demo` · Warehouse: `19878da49c41243d`
Lakebase instance: `cfo-treasury-tokens-db` · Lakebase database (new): `atlas_control_tower`
Serving endpoint (AI investigator / Genie fallback): `databricks-claude-sonnet-5`

## Determinism
- Global seed **42**. `random.Random(42)` / `numpy.random.default_rng(42)`. No wall-clock randomness.
- History window: **30 days** ending on a fixed anchor date `DEMO_DATE = 2026-09-15` (i.e. days `2026-08-16 .. 2026-09-15`). All "today" = `DEMO_DATE`.
- Volumes: **~100 customers, ~150 accounts, ~120 wallets, ~5,000 core payments, ~3,000 tokenized transactions**, plus KYC and FX events.
- Currencies: `USD, EUR, GBP, SGD`. Bank locations: `New York, London, Singapore, Hong Kong`.
- Traditional channels: `SWIFT, FEDWIRE, ACH`. Tokenized channel/rail: `TOKENIZED`.
- Named customers must include: Acme Manufacturing, Nova Shipping Ltd, Atlas Energy, Global Retail Corp, Orion Pharmaceuticals (plus ~95 generated corporates).

## High-risk jurisdictions (synthetic)
`HRJ = {"Northland", "Zephyria", "Kragistan", "Port Vexport"}` — fictional; used only to demonstrate jurisdiction screening. Never presented as a real list.

## AML rules (composite score, applied per customer over a rolling window)
| Code | Trigger | Points |
|---|---|---|
| LARGE_TRANSACTION | any single amount > $5,000,000 | +20 |
| RAPID_MOVEMENT | ≥3 transfers by same customer within 30 minutes | +20 |
| STRUCTURING | ≥2 transactions within 10% below a $10M monitoring threshold | +20 |
| HIGH_RISK_JURISDICTION | counterparty/customer country in HRJ | +25 |
| NEW_WALLET | any wallet used with age < 7 days | +10 |
| VELOCITY_ANOMALY | window volume > 3× the customer's 30-day daily-volume baseline | +15 |
| CROSS_RAIL_MOVEMENT | tokenized activity followed by SWIFT/FEDWIRE within 60 minutes | +20 |

Score is `min(100, sum(points))`. Bands: **0–29 LOW · 30–59 MEDIUM · 60–79 HIGH · 80+ CRITICAL**.
`critical AML` == score ≥ 80. Sanctions score is separate (name-screening match 0–100).

## Reconciliation statuses
`MATCHED` (default), `TOKEN_SETTLED_CORE_PENDING`, `CORE_POSTED_TOKEN_FAILED`, `AMOUNT_MISMATCH`, `DUPLICATE_PAYMENT`.
Reconciliation rate = matched / eligible (tokenized) transactions. Most reconcile; ~5–8 deterministic exceptions seeded. `exception_value` = |token amount − core amount| (or full amount for failed/duplicate).

---

## SCENARIO 1 — `0xSIBOSDEMO001` (primary executive transaction) — MUST reconcile
- **tx_hash:** `0xSIBOSDEMO001` · type `TRANSFER` · status `SETTLED` · currency `USD` · amount **50,000,000**
- **From** wallet `wallet_acme_us` (Acme Manufacturing, New York account, DDA) → **To** wallet `wallet_acme_sg` (Acme Manufacturing, Singapore account). Intragroup liquidity transfer.
- **Customer:** Acme Manufacturing · risk `LOW` · KYC `VERIFIED` · sanctions_score `0`.
- **AML:** only `LARGE_TRANSACTION` fires → score **20** → band `LOW` (expected, benign treasury movement).
- **Liquidity:** New York USD **−$50M** (tokenized outflow); Singapore USD **+$50M** (tokenized inflow). Must be visible in `gold.liquidity_positions`.
- **Reconciliation:** blockchain `SETTLED` + core `POSTED` → `MATCHED`. `exception_value = 0`.
- Appears in `silver.token_transactions_enriched`, `silver.payment_events_unified` (rail=TOKENIZED), `gold.transaction_360`, `gold.reconciliation_status`.
- `transaction_id` in unified/gold = `0xSIBOSDEMO001`.

## SCENARIO 2 — Nova Shipping Ltd (cross-rail) — MUST produce a CRITICAL alert
- Customer **Nova Shipping Ltd**, base risk `MEDIUM`. Chain within a ~27-minute window on `DEMO_DATE`:
  - `wallet_nova_main` → **$8,000,000** (tokenized TRANSFER) → `wallet_nova_b`
  - `wallet_nova_b` → **$7,900,000** (tokenized TRANSFER) → `wallet_nova_c`  *(near the $10M threshold → structuring/rapid)*
  - `wallet_nova_c` splits → **tokenized** transfer (~$4.0M) **and** a **traditional SWIFT** payment (~$3.9M) to a counterparty in a high-risk jurisdiction, within ~11 minutes of the tokenized leg (cross-rail).
- `wallet_nova_c` created **4 days** before DEMO_DATE (NEW_WALLET). Three wallets involved.
- Nova's 30-day baseline daily volume is small so this window is ≈ **6× baseline** (VELOCITY_ANOMALY).
- Rules that MUST fire: `LARGE_TRANSACTION, RAPID_MOVEMENT, HIGH_RISK_JURISDICTION, NEW_WALLET, VELOCITY_ANOMALY, CROSS_RAIL_MOVEMENT` → score **100** → band `CRITICAL`.
- Produces one row in `gold.aml_alerts` (cross_rail=true, rail_mix `TOKENIZED+SWIFT`) and one row in `gold.cross_rail_activity`. A matching `aml_cases` row is seeded in Lakebase.
- The AI investigator narrative is **generated from computed aggregates** (total amount, elapsed minutes, velocity multiple, wallet count, newest wallet age, cross-rail leg gap) — never hardcoded.

---

## Lakebase (operational state) — PostgreSQL on `cfo-treasury-tokens-db`, db `atlas_control_tower`
`wallet_registry(wallet_id, customer_id, wallet_address, status, created_at)`
`aml_cases(case_id, alert_id, customer_id, status, priority, assigned_to, created_at, updated_at)`
`aml_case_notes(note_id, case_id, author, note, created_at)`
`transaction_exceptions(exception_id, transaction_id, exception_type, status, assigned_to)`
`payment_instructions(instruction_id, customer_id, amount, currency, status, created_at)`
Seed: a CRITICAL Nova Shipping case (OPEN, HIGH priority) + notes; a couple of transaction_exceptions matching the seeded recon exceptions.

## Metric views (`gold`, semantic layer for Genie)
total_payment_volume, tokenized_payment_volume, traditional_payment_volume, tokenized_share_of_volume,
active_wallets, aml_alert_count, critical_aml_alert_count, cross_rail_alert_count,
reconciliation_rate, reconciliation_exception_value, current_liquidity, tokenized_liquidity_outflow.
