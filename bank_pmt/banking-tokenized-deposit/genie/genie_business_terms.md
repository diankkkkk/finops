# Business Terms & Definitions — Atlas Tokenized Banking

Glossary for Genie agent and operators. **Authoritative definitions for AML rules, settlement terms, and risk bands.**

---

## Payment Rails

| Term | Definition | Table | Example | Notes |
|------|-----------|-------|---------|-------|
| **Tokenized** | Blockchain-settled deposit transfer (1:1 backed, instant finality) | bronze.blockchain_transactions | Customer mints $1M token, sends to counterparty wallet | `transaction_type = 'TRANSFER'`, `status = 'SETTLED'` |
| **SWIFT** | Society for Worldwide Interbank Financial Telecommunication (international wire) | bronze.core_payments | $50M from New York to London | `channel = 'SWIFT'` |
| **FEDWIRE** | US Federal Reserve domestic wire (same-day settlement) | bronze.core_payments | $10M from NY to Chicago | `channel = 'FEDWIRE'` |
| **ACH** | Automated Clearinghouse (US batch clearing, slower) | bronze.core_payments | $500K payroll deposit | `channel = 'ACH'` |

---

## Settlement & Reconciliation Status

| Term | Definition | Table.Column | When It Occurs | Business Impact |
|------|-----------|---|---|---|
| **MATCHED** | Blockchain transaction settled + core banking posting confirmed, amounts agree | reconciliation_status.reconciliation_status | Normal flow; most transactions | No action needed |
| **TOKEN_SETTLED_CORE_PENDING** | Blockchain finality achieved; core posting still processing | reconciliation_status.reconciliation_status | < 1 hour after blockchain | Temporary; watch for stuck txns |
| **CORE_POSTED_TOKEN_FAILED** | Core account debited; blockchain transaction failed or reverted | reconciliation_status.reconciliation_status | Rare; smart contract error or gas failure | **ESCALATE**: customer may claim duplicate debit |
| **AMOUNT_MISMATCH** | Blockchain amount ≠ core posting amount | reconciliation_status.reconciliation_status | Data entry error or FX rounding | **INVESTIGATE**: possible fraud signal or system bug |
| **DUPLICATE_PAYMENT** | Same transaction posted twice in core or blockchain | reconciliation_status.reconciliation_status | Idempotency failure or manual retry | **INVESTIGATE**: refund duplicate to customer |

---

## AML Risk Bands & Scoring

### Risk Band Definitions

| Band | Score Range | Typical Trigger | Action | Table |
|------|-------------|---|--------|-------|
| **LOW** | 0–29 | Normal activity (1 rule or none) | Monitor only | aml_alerts.risk_band |
| **MEDIUM** | 30–59 | Elevated activity (2–3 rules) | Flag for periodic review | aml_alerts.risk_band |
| **HIGH** | 60–79 | Suspicious pattern (4+ rules) | Escalate to AML officer | aml_alerts.risk_band |
| **CRITICAL** | 80–100 | Multiple high-value rules + cross-rail | **Immediate investigation** (24-hour SLA) | aml_alerts.risk_band |

---

## AML Rules (Scoring Rules)

| Rule Code | Trigger | Points | Window | Rationale | Example |
|-----------|---------|--------|--------|-----------|---------|
| **LARGE_TRANSACTION** | Single amount > $5,000,000 | +20 | Per transaction | Structuring indicator (amounts just below thresholds) | $6M wire = triggers |
| **RAPID_MOVEMENT** | ≥3 transfers by same customer | +20 | 30-minute window | Velocity inconsistent with baseline; potential manipulation | 3 transfers in 15 min |
| **STRUCTURING** | ≥2 transactions within 10% below $10M | +20 | Rolling 30-day | Deliberate avoidance of $10M reporting threshold | $9.5M + $9.3M in same week |
| **HIGH_RISK_JURISDICTION** | Counterparty/customer country in HRJ | +25 | Per transaction | Sanctioned or high-risk entity | Counterparty in "Zephyria" |
| **NEW_WALLET** | Wallet age < 7 days | +10 | Per transaction | New on-chain presence; unproven actor | Wallet created 4 days ago |
| **VELOCITY_ANOMALY** | Window volume > 3× baseline | +15 | Rolling 30-day | Unusual surge in activity | Customer baseline = $1M/day; today = $4M |
| **CROSS_RAIL_MOVEMENT** | Tokenized activity → SWIFT/FEDWIRE within 60 min | +20 | 60-minute window | Potential layering (blur audit trail across rails) | Token transfer → SWIFT wire 11 min later |

### Composite Scoring Example

**Nova Shipping** (scenario):
- $8M tokenized transfer → $7.9M tokenized transfer → $4M tokenized + $3.9M SWIFT within 27 min window
- LARGE_TRANSACTION (+20): Yes, $8M > $5M
- RAPID_MOVEMENT (+20): Yes, 3 transfers in 27 min
- STRUCTURING (+20): Yes, $7.9M & $3.9M near $10M threshold
- HIGH_RISK_JURISDICTION (+25): Yes, SWIFT counterparty in HRJ
- NEW_WALLET (+10): Yes, wallet created 4 days ago
- VELOCITY_ANOMALY (+15): Yes, volume 6× baseline
- CROSS_RAIL_MOVEMENT (+20): Yes, tokenized + SWIFT within 11 min
- **Total: 130 → capped at 100 → CRITICAL band**

---

## Customer Risk Classification

| Attribute | Values | Purpose | Source | Notes |
|-----------|--------|---------|--------|-------|
| **risk_rating** | LOW, MEDIUM, HIGH | Enterprise risk classification | reference.customers | Assigned by KYC; updated annually or on material change |
| **kyc_status** | VERIFIED, PENDING, REVIEW | KYC clearance level | reference.customers | VERIFIED = approved for operations; REVIEW = triggered by alert |
| **aml_risk_score** | 0–100 | Composite 30-day AML score | gold.customer_risk_360, gold.aml_alerts | Recalculated daily; rolling window |
| **risk_band** | LOW, MEDIUM, HIGH, CRITICAL | Derived from aml_risk_score | gold.aml_alerts, gold.customer_risk_360 | 0–29=LOW, 30–59=MEDIUM, 60–79=HIGH, 80+=CRITICAL |
| **sanctions_score** | 0–100 | Name-screening match likelihood | gold.transaction_360 | 0 = no match; 100 = definite match |

---

## Account Types

| Type | Purpose | Currency | Balance Profile | Settlement | Notes |
|------|---------|----------|---|---|---|
| **DDA** | Demand Deposit Account (liquidity source) | Multi-currency | High, variable | Daily | Primary account for tokenized deposits |
| **OPERATING** | Working capital & daily operations | Multi-currency | Medium | Rolling | Secondary account for recurring payments |
| **LIQUIDITY** | Liquidity reserve / sweep | Multi-currency | Variable, large | On-demand | Fed reserve requirement buffer |
| **NOSTRO** | Correspondent account (interbank) | Multi-currency | High | Periodic | For SWIFT & FEDWIRE clearing |

---

## Wallet Status

| Status | Meaning | Transactions Allowed | Reversal Possible | Notes |
|--------|---------|---|---|---|
| **ACTIVE** | Operational | Yes (normal flow) | No (blockchain immutable) | Default status |
| **FROZEN** | Hold pending investigation | No (all txns rejected) | N/A | AML escalation; manual unfreeze required |
| **CLOSED** | Deactivated | No (customer departed) | N/A | Wallet never becomes active again |

---

## Liquidity Concepts

| Term | Definition | Formula | Bank Location | Notes |
|------|-----------|---------|---|---|
| **opening_liquidity** | Available funds at start of day | Prior day current_liquidity | Each location | Starting point for daily position |
| **traditional_inflows** | SWIFT + FEDWIRE + ACH deposits | SUM(amount) WHERE channel IN (SWIFT, FEDWIRE, ACH) AND payment_type = CREDIT | Each location, currency | Incoming funds |
| **traditional_outflows** | SWIFT + FEDWIRE + ACH withdrawals | SUM(amount) WHERE channel IN (SWIFT, FEDWIRE, ACH) AND payment_type = DEBIT | Each location, currency | Outgoing funds |
| **tokenized_inflows** | Blockchain token transfers received | SUM(amount) WHERE rail = TOKENIZED AND direction = inbound | Each location, currency | Wallet receipts |
| **tokenized_outflows** | Blockchain token transfers sent | SUM(amount) WHERE rail = TOKENIZED AND direction = outbound | Each location, currency | **Reduces available liquidity** |
| **fx_impact** | Foreign exchange conversion impact | Cumulative FX settlement gain/loss | Each location, currency | May be positive or negative |
| **securities_settlement** | Collateral/securities movement | Signed net movement | Each location, currency | Rare; for stress testing |
| **current_liquidity** | Available funds end-of-day | opening + inflows - outflows + fx + securities | Each location, currency | **Position as of EODOI** |
| **forecast_liquidity** | Projected liquidity tomorrow EOD | current + standing instructions + market forecast | Each location, currency | Forward stress testing |

### Liquidity Stress Indicator
If `tokenized_outflows` in a single location/currency exceeds 50% of `current_liquidity`, the bank may breach **liquidity coverage ratio (LCR)** thresholds (regulatory minimum).

---

## Cross-Rail Patterns (AML Signal)

| Pattern | Time Window | Rails | Risk Signal | Rule Fired |
|---------|-------------|-------|---|---|
| **Tokenized → SWIFT** | < 60 min | TOKENIZED then SWIFT | Potential layering (blur records) | CROSS_RAIL_MOVEMENT (+20) |
| **SWIFT → Tokenized** | < 60 min | SWIFT then TOKENIZED | Potential conversion (AML bypass) | CROSS_RAIL_MOVEMENT (+20) |
| **Rapid on multiple rails** | < 30 min | TOKENIZED + FEDWIRE + ACH | Possible structuring across rails | RAPID_MOVEMENT (+20) + CROSS_RAIL_MOVEMENT (+20) |

**Genie Note**: Cross-rail activity is NOT inherently illegal — it's common for corporates managing multi-rail liquidity. But **coincident large amounts + new wallets + suspicious jurisdictions** = AML escalation.

---

## Reconciliation & Settlement Windows

| Event | Expected Duration | Alert Threshold | Table |
|-------|---|---|---|
| Blockchain finality | 5–30 seconds | 5 min (check node status) | blockchain_transactions.status |
| Core banking posting | 1–4 hours | 24 hours (mark as pending) | core_payments.status → reconciliation_status |
| Reconciliation match | < 2 hours (post + match logic) | 24 hours (mark as exception) | reconciliation_status |

---

## Key Dates & Anchors

| Date | Significance | Context |
|------|---|---|
| **2026-08-16** | Analysis window start (30 days back) | All queries default to this or later |
| **2026-09-15** | DEMO_DATE / "Today" | Analysis window end; fixed for determinism |
| **Wallet age < 7 days** | Triggers NEW_WALLET rule | wallet_age_days in silver.token_transactions_enriched |
| **30-day baseline** | VELOCITY_ANOMALY window | Customer's rolling 30-day volume |

---

## Conversions & Units

| Item | Unit | Conversion | Example |
|------|------|-----------|---------|
| **Amount** | Currency (USD, EUR, GBP, SGD) | Stored in millions in some views | $50M = 50,000,000 (in DB) |
| **Wallet age** | Days | Calculated as (event_date - wallet.created_at) | Wallet 4 days old = 4 |
| **Elapsed time** | Minutes | For window-based rules | 27-minute window for Nova Shipping |
| **Score** | Points | 0–100 (capped) | LARGE_TRANSACTION = 20 points |
| **Liquidity impact** | Currency signed | Positive = inflow; Negative = outflow | -$50M outflow (negative impact) |
