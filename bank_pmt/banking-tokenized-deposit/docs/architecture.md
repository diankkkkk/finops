# Architecture — Tokenized Deposit Control Tower

**System design: how tokenized deposits, traditional rails, AML, and liquidity interlock.**

---

## Executive Vision

Atlas Global Bank has built a **unified control tower** for multi-rail settlement:

- **Tokenized deposits** move money on-chain (instant, transparent)
- **Traditional rails** (SWIFT, FEDWIRE, ACH) move money off-chain (slower, regulated)
- Both feed the same **lakehouse** for AI-driven risk, settlement, and operations

The result: **One view of all money movement, one source of truth, one AML engine.**

---

## System Diagram

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                           ATLAS GLOBAL BANK                                  │
│                                                                               │
│  Clients (Corporate Treasurers)                                             │
│  ├─ Acme Manufacturing (NY, SG)                                             │
│  ├─ Nova Shipping Ltd (cross-rail risk)                                     │
│  └─ 98+ other corporates                                                    │
│                                                                               │
└────────┬───────────────────────────────────────────────────────────────┬─────┘
         │                                                               │
         │ Liquidity                                                    │ Settlement
         │ Funding                                                      │ Execution
         │                                                              │
    ┌────▼──────┐                                           ┌──────────▼────┐
    │   Core     │                                           │  Tokenized    │
    │  Banking   │                                           │  Smart        │
    │  Ledger    │                                           │  Contract     │
    │            │                                           │               │
    │ DDA        │◄──────────────1:1 backed ─────────────────▶ Wallet       │
    │ Accounts   │                                           │               │
    │ Balances   │                                           │ Token = $     │
    │            │                                           │               │
    └────────────┘                                           └────────────┬──┘
         │                                                               │
         │ SWIFT, FEDWIRE, ACH                              Blockchain Transfer
         │ (FEDWIRE: fast; SWIFT: intl; ACH: batch)        (finality: 5-30s)
         │                                                 │
         └────────────┬─────────────────────────────────────┼─────────────┘
                      │                                     │
                      └────────────┬──────────────┬─────────┘
                                   │              │
              ┌────────────────────▼──────────────▼──────────────┐
              │      BRONZE LAYER (Raw Events)                  │
              │                                                 │
              │  ├─ blockchain_transactions (on-chain raw)      │
              │  ├─ core_payments (SWIFT/FEDWIRE/ACH raw)       │
              │  ├─ kyc_events (compliance lifecycle)           │
              │  └─ fx_transactions (currency conversions)      │
              │                                                 │
              └────────────────────┬─────────────────────────────┘
                                   │
                    ┌──────────────▼──────────────┐
                    │  TRANSFORMATION LAYER       │
                    │  (Wallet ↔ Customer join)   │
                    │  (Rail normalization)       │
                    │  (AML scoring)              │
                    └────────────────┬────────────┘
                                     │
              ┌──────────────────────▼──────────────────────┐
              │      SILVER LAYER (Enriched Events)         │
              │                                             │
              │  ├─ token_transactions_enriched            │
              │  │  (blockchain + customer identity)       │
              │  │                                         │
              │  └─ payment_events_unified                 │
              │     (SWIFT/FEDWIRE/ACH + TOKENIZED in     │
              │      single schema, normalized)            │
              │                                             │
              └────────────────────┬────────────────────────┘
                                   │
                ┌──────────────────▼────────────────────┐
                │   SEMANTIC LAYER (Genie Ontology)    │
                │                                      │
                │   13 Concepts:                       │
                │   ├─ Customer (legal entity)         │
                │   ├─ Account (deposit, traditional)  │
                │   ├─ Wallet (tokenized, on-chain)    │
                │   ├─ Financial Event (unified)       │
                │   ├─ AML Alert (risk signal)         │
                │   ├─ Cross-Rail Activity (pattern)   │
                │   ├─ Liquidity Position (stress)     │
                │   └─ ... (6 more)                    │
                │                                      │
                │   Joins: Customer ↔ Account ↔ Wallet│
                │          Event ↔ Alert ↔ CrossRail  │
                └────────────────────┬─────────────────┘
                                     │
              ┌──────────────────────▼────────────────────────┐
              │      GOLD LAYER (Analytics & Governance)      │
              │                                               │
              │  ├─ transaction_360 (fact table, all rails)   │
              │  ├─ customer_risk_360 (risk roll-up)          │
              │  ├─ aml_alerts (monitoring output)            │
              │  ├─ reconciliation_status (settlement match)  │
              │  ├─ liquidity_positions (ops dashboard)       │
              │  ├─ cross_rail_activity (AML signal)          │
              │  ├─ executive_metrics (daily KPI)             │
              │  └─ metric views (Genie query layer)          │
              │                                               │
              │  Business definitions + Tags (PII, AML, ...) │
              │                                               │
              └────────────────────┬────────────────────────────┘
                                   │
              ┌────────────────────┴───────────────────┐
              │                                        │
              ▼                                        ▼
         ┌─────────────┐                        ┌──────────────┐
         │   Genie     │                        │  Databricks  │
         │   Agent     │                        │  Apps (UI)   │
         │  (AI QA)    │                        │              │
         │             │ Translates Natural    │ ├─ Executive │
         │ "Why is     │ Language to SQL       │ │   Overview  │
         │  Nova       │ Queries               │ │             │
         │  CRITICAL?" │ (Reference: union)   │ ├─ Transaction│
         │             │                       │ │   360       │
         │ "What's     │ ◄────────────────────►│ │             │
         │  liquidity  │    Verified SQL       │ ├─ AML        │
         │  by          │    + Results          │ │  Dashboard  │
         │  location?"  │                       │ │             │
         │             │                        │ ├─ Liquidity  │
         └─────────────┘                        │ │  Dashboard  │
                                                │ │             │
              ┌─────────────────────────────────┤ ├─ Reconcil.  │
              │                                 │ │  Dashboard  │
              │  Lakebase (PostgreSQL)          │ │             │
              │  ├─ aml_cases (opened alerts)   │ └─ Cross-Rail│
              │  ├─ aml_case_notes (narrative)  │    Activity  │
              │  ├─ transaction_exceptions      │              │
              │  └─ payment_instructions        │ Fetches Gold │
              │                                 │ Results via  │
              │  (Operational system of        │ Databricks   │
              │   record for investigation)     │ SDK          │
              │                                 │              │
              │ Genie narrative embedded ────────              │
              │ in case_notes for compliance    │              │
              │ officer review                  │              │
              │                                 │              │
              └──────────────────────────────────┘              │
                                                               │
              ┌────────────────────────────────────────────────┘
              │
              ▼
         ┌──────────────────────┐
         │  Sibos Executive     │
         │  Demo Narrative      │
         │                      │
         │ "Here's how Acme     │
         │ moved $50M on-chain  │
         │ in seconds.          │
         │                      │
         │ Here's why Nova      │
         │ triggered a CRITICAL │
         │ alert (cross-rail).  │
         │                      │
         │ Here's our liquidity │
         │ position by location.│
         │                      │
         │ Tokenization moved   │
         │ the money. It didn't │
         │ move the hard part." │
         └──────────────────────┘
```

---

## Data Flow: Transaction to Dashboard

### Scenario 1: Acme's $50M Intragroup Transfer (0xSIBOSDEMO001)

```
1. Acme Treasury Initiates Transfer
   └─ Account: Acme Singapore DDA (USD)
   └─ Amount: $50,000,000
   └─ Recipient: Acme New York DDA (USD)

2. Core Banking Debit
   └─ Account_id: acme_sg_usd → balance reduced by $50M
   └─ Payment_id generated (core ledger)
   └─ Time: DEMO_DATE 09:30 UTC

3. Tokenization Event (On-Chain)
   └─ Acme mints $50M token on blockchain (wallet_acme_sg → wallet_acme_us)
   └─ Smart contract processes TRANSFER txn_type
   └─ Status: SETTLED (5 seconds, blockchain finality)
   └─ tx_hash: 0xSIBOSDEMO001

4. Bronze Layer Capture
   ├─ blockchain_transactions
   │  └─ (tx_hash, from_wallet, to_wallet, amount=$50M, status=SETTLED)
   │
   └─ core_payments
      └─ (payment_id, customer_id=acme, account_id=acme_sg_usd, amount=-$50M, channel=TOKENIZED)

5. Silver Layer Enrichment
   ├─ token_transactions_enriched
   │  └─ (tx_hash, from_wallet, from_customer_id=acme, from_country=SG, 
   │     to_wallet, to_customer_id=acme, to_country=US, wallet_age_days=XXX, ...)
   │
   └─ payment_events_unified
      └─ (transaction_id=0xSIBOSDEMO001, rail=TOKENIZED, customer_id=acme, amount=$50M)

6. Gold Layer Analytics
   ├─ transaction_360
   │  └─ (transaction_id=0xSIBOSDEMO001, customer_name="Acme Manufacturing",
   │     amount=$50M, rail=TOKENIZED, aml_risk_score=20 [only LARGE_TRANSACTION fires],
   │     liquidity_impact=-$50M [outflow from SG])
   │
   ├─ reconciliation_status
   │  └─ (transaction_id=0xSIBOSDEMO001, blockchain_status=SETTLED, core_status=POSTED, 
   │     reconciliation_status=MATCHED, exception_value=0)
   │
   ├─ liquidity_positions
   │  └─ [SG, USD] tokenized_outflows += $50M
   │     [NY, USD] tokenized_inflows += $50M
   │
   └─ executive_metrics
      └─ tokenized_volume += $50M, tokenized_share updated, cross_rail_alerts=0

7. Dashboard Display
   └─ Executive sees: "Acme moved $50M via tokenized rail. Matched 1:1 to core. No alerts."
   └─ Operators see: Liquidity impact by location (SG ↓, NY ↑)
   └─ Genie can answer: "Tell me everything about 0xSIBOSDEMO001"
```

### Scenario 2: Nova's CRITICAL Cross-Rail Pattern

```
1. Nova Initiates Multi-Leg Transfer Chain (27-minute window)

   Leg 1: wallet_nova_main → $8M (tokenized TRANSFER) → wallet_nova_b
   └─ Blockchain settled, posted to core

   Leg 2: wallet_nova_b → $7.9M (tokenized TRANSFER) → wallet_nova_c
   └─ Blockchain settled, posted to core
   └─ Structured: $7.9M ≈ $10M threshold

   Leg 3a: wallet_nova_c → $4M (tokenized TRANSFER) → external_counterparty_wallet
   └─ Blockchain settled (11 min after Leg 3b)

   Leg 3b: Nova's account → $3.9M (SWIFT wire) → high-risk-jurisdiction counterparty
   └─ Core posted; SWIFT sent

2. AML Rules Evaluation (Rolling 30-day window)
   ├─ LARGE_TRANSACTION: $8M > $5M ✓ (+20)
   ├─ RAPID_MOVEMENT: 3 transfers in 27 min ✓ (+20)
   ├─ STRUCTURING: $7.9M & $3.9M near $10M ✓ (+20)
   ├─ HIGH_RISK_JURISDICTION: SWIFT counterparty in HRJ ✓ (+25)
   ├─ NEW_WALLET: wallet_nova_c age = 4 days ✓ (+10)
   ├─ VELOCITY_ANOMALY: $15.8M in 27 min >> 6× baseline ✓ (+15)
   └─ CROSS_RAIL_MOVEMENT: tokenized + SWIFT in 11 min ✓ (+20)
   │
   └─ **Score = 130 → capped at 100 → CRITICAL band**

3. Bronze Layer
   ├─ blockchain_transactions (3 rows for Legs 1–3a)
   │  └─ (tx_hash, amounts, wallet addresses, status=SETTLED)
   │
   └─ core_payments (2 rows for Leg 3b + core posting)
      └─ (payment_id, channel=SWIFT, destination_country=HRJ)

4. Silver Layer
   ├─ token_transactions_enriched
   │  └─ (3 token events with wallet ages, customer=Nova, risk_rating=MEDIUM → escalated)
   │
   └─ payment_events_unified
      └─ (unified TOKENIZED + SWIFT events in same schema for cross-rail detection)

5. Gold Layer
   ├─ aml_alerts (1 row)
   │  └─ (alert_id, customer_name=Nova Shipping Ltd, aml_risk_score=100, risk_band=CRITICAL,
   │     rules_triggered="LARGE_TRANSACTION, RAPID_MOVEMENT, ...",
   │     total_amount=$15.8M, rail_mix="TOKENIZED+SWIFT", cross_rail=TRUE,
   │     narrative="Nova Shipping triggered CRITICAL alert due to 6 AML rules (score 100). 
   │               Cross-rail pattern detected: $4M tokenized transfer followed 11 minutes later by 
   │               $3.9M SWIFT wire to high-risk jurisdiction. Wallet age 4 days (NEW_WALLET). 
   │               Activity 6× customer's baseline velocity. Recommend immediate investigation.")
   │
   ├─ cross_rail_activity (1 row)
   │  └─ (customer_id=nova, window_start=[timestamp], window_end=[timestamp], 
   │     elapsed_minutes=27, tokenized_amount=$4M, traditional_amount=$3.9M, 
   │     rails_used="TOKENIZED|SWIFT", wallet_count=3, alert_id=[reference])
   │
   ├─ customer_risk_360 (Nova row updated)
   │  └─ (customer_id=nova, aml_risk_score=100, risk_band=CRITICAL, 
   │     alert_count++, critical_alert_count++, cross_rail_flag=TRUE)
   │
   └─ reconciliation_status (3 tokenized rows)
      └─ All matched (blockchain ↔ core agreement within tolerance)

6. Lakebase Integration
   ├─ aml_cases (new case created)
   │  └─ (case_id, alert_id=[reference], customer_id=nova, status=OPEN, priority=HIGH, 
   │     assigned_to=[compliance officer], created_at=[now])
   │
   ├─ aml_case_notes (auto-generated initial note)
   │  └─ (note_id, case_id=[reference], author="Genie", note=[narrative from aml_alerts])
   │
   └─ action_required: Compliance officer opens case and reviews narrative

7. Dashboard Display
   ├─ Executive: "1 CRITICAL alert today (Nova Shipping)"
   ├─ Operators: Cross-rail activity flagged; liquidity impact assessed ($7.9M on-chain, $3.9M off-chain)
   ├─ Compliance: Case auto-opened with AI-generated narrative; officer reviews & documents findings
   └─ Genie: Can answer "Why is Nova CRITICAL?" with rules + narrative
```

---

## Key Architectural Principles

### 1. Single Source of Truth (Lakehouse)
- **Bronze** captures raw events (as-is from blockchain & core systems)
- **Silver** enriches with customer identity & normalization
- **Gold** provides governed analytics layer (with tags, comments, metrics)
- No data duplication; all views derive from gold tables

### 2. Multi-Rail Normalization
- `silver.payment_events_unified` normalizes SWIFT, FEDWIRE, ACH, TOKENIZED into one schema
- Genie & dashboards query one table for cross-rail analytics (no rail-specific logic needed)
- AML rules applied consistently across rails

### 3. AI-Driven Semantics (Genie)
- **Ontology** (13 concepts) models the business domain
- **Joins** explicitly defined (customer ↔ account ↔ wallet)
- **Natural-language translation** (Genie understands "Nova is CRITICAL" = "aml_risk_score >= 80")
- **Narrative generation** (Genie explains rules + context, not just scores)

### 4. Governance by Design
- **Tags** (PII, FINANCIAL, AML, BLOCKCHAIN, CUSTOMER, OPERATIONAL) guide access control
- **Comments** (COMMENT ON COLUMN) provide business definitions for tools + humans
- **Metric views** pre-aggregate for fast executive queries (no scanning raw tables)

### 5. Real-Time Reconciliation
- Every tokenized transaction must reconcile with core banking (blockchain ↔ core)
- Reconciliation status tracked in gold layer (MATCHED, exceptions flagged for investigation)
- Enables liquidity & settlement auditing

### 6. Operational Lakebase Integration
- **Lakebase** (PostgreSQL) holds case management state (aml_cases, aml_case_notes)
- **Genie narrative** auto-populates case notes for compliance review
- **Bi-directional sync**: case updates feed back to data warehouse (for audit trail)

---

## Scalability & Extensibility

### Current Scope
- 100 customers, 150 accounts, 120 wallets
- 30-day analysis window (deterministic)
- ~5,000 core payments + ~3,000 tokenized transactions
- 7 AML rules, 5 reconciliation statuses

### Extensibility
- **New AML rules**: Add to gold.aml_alerts scoring logic; update ontology
- **New rails**: Extend silver.payment_events_unified schema; update Genie joins
- **New metrics**: Create new metric views in gold; register with Genie
- **New tables**: Add to bronze/silver as source systems evolve; join in gold

---

## Performance Targets

| Query | Target | Notes |
|-------|--------|-------|
| Executive KPI (daily) | < 2 sec | Pre-aggregated in gold.executive_metrics |
| Transaction 360 lookup | < 1 sec | Single-table query on gold.transaction_360 |
| AML alert search | < 5 sec | Filtered aml_alerts; may join cross_rail_activity |
| Liquidity by location | < 2 sec | Aggregate liquidity_positions by bank_location |
| Customer risk roll-up | < 5 sec | Single-table customer_risk_360 (pre-calculated) |
| Genie question (avg) | < 10 sec | Multiple joins, aggregations; Genie caches complex queries |

---

## Security & Compliance

- **Audit trail**: All queries logged; Genie transcripts + SQL captured
- **PII protection**: wallet_address, beneficial_owner tagged PII; access audited
- **Segregation**: Reference tables read-only; gold tables append-only (no updates)
- **Regulatory alignment**: Reconciliation + liquidity tracking meet regulatory requirements (LCR, settlement risk)
