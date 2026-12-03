# Atlas Tokenized Banking Ontology

**13 Business Concepts** and their relationship edges (Genie reasoning model)

---

## Concepts (Nodes)

### 1. **Customer**
- *Entity*: Legal corporate customer of Atlas Global Bank
- *Primary Key*: `customer_id`
- *Key Attributes*: legal_name, country, risk_rating (LOW/MEDIUM/HIGH), kyc_status (VERIFIED/PENDING/REVIEW)
- *Source*: `reference.customers`, `gold.customer_risk_360`
- *Represents*: The party conducting payments; subject of AML rules and risk assessment

### 2. **Account**
- *Entity*: Deposit or operating account (traditional banking)
- *Primary Key*: `account_id`
- *Key Attributes*: account_type (DDA/OPERATING/LIQUIDITY/NOSTRO), currency, balance, bank_location
- *Source*: `reference.accounts`
- *Represents*: Source of funds for tokenized deposits; tracks core banking balance

### 3. **Wallet**
- *Entity*: Tokenized-deposit wallet (on-chain identity)
- *Primary Key*: `wallet_id`
- *Key Attributes*: wallet_address (on-chain), wallet_status (ACTIVE/FROZEN/CLOSED), created_at, currency
- *Source*: `reference.wallets`, `silver.token_transactions_enriched`
- *Represents*: Customer's on-chain identity; link between blockchain and banking

### 4. **Transaction (Blockchain)**
- *Entity*: Tokenized-deposit payment event on-chain
- *Primary Key*: `tx_hash`
- *Key Attributes*: event_timestamp, from_wallet, to_wallet, amount, status (SETTLED/PENDING/FAILED), transaction_type (TRANSFER/REDEEM/TOKENIZE)
- *Source*: `bronze.blockchain_transactions`, `silver.token_transactions_enriched`, `gold.transaction_360`
- *Represents*: On-chain settlement (immutable ledger)

### 5. **Traditional Payment**
- *Entity*: Core banking payment (SWIFT, FEDWIRE, ACH)
- *Primary Key*: `payment_id`
- *Key Attributes*: event_timestamp, channel (SWIFT/FEDWIRE/ACH), amount, counterparty, status
- *Source*: `bronze.core_payments`, `silver.payment_events_unified`, `gold.transaction_360`
- *Represents*: Traditional settlement leg (for comparison with tokenized)

### 6. **Financial Event (Unified)**
- *Entity*: Logical payment (tokenized or traditional, normalized)
- *Primary Key*: `transaction_id` (unifies tx_hash and payment_id)
- *Key Attributes*: rail (TOKENIZED/SWIFT/FEDWIRE/ACH), amount, event_timestamp, customer_id
- *Source*: `silver.payment_events_unified`, `gold.transaction_360`
- *Represents*: Single abstraction for all-rail analytics

### 7. **AML Alert**
- *Entity*: Transaction-monitoring alert triggered by one or more AML rules
- *Primary Key*: `alert_id`
- *Key Attributes*: aml_risk_score (0–100), risk_band (LOW/MEDIUM/HIGH/CRITICAL), rules_triggered (comma-separated codes)
- *Source*: `gold.aml_alerts`
- *Represents*: Risk signal requiring investigation (CRITICAL = immediate escalation)

### 8. **AML Rule**
- *Entity*: Monitoring rule that assigns points to customer transactions
- *Primary Key*: `rule_code` (LARGE_TRANSACTION, RAPID_MOVEMENT, STRUCTURING, HIGH_RISK_JURISDICTION, NEW_WALLET, VELOCITY_ANOMALY, CROSS_RAIL_MOVEMENT)
- *Key Attributes*: trigger condition, point value (10–25), comment (rule definition)
- *Source*: Implicit in `gold.aml_alerts.rules_triggered`
- *Represents*: Regulatory heuristic for detecting suspicious activity

### 9. **Cross-Rail Activity**
- *Entity*: Customer moving money on multiple rails (tokenized + traditional) in same time window
- *Primary Key*: Composite (customer_id, window_start, window_end)
- *Key Attributes*: tokenized_amount, traditional_amount, elapsed_minutes, rails_used
- *Source*: `gold.cross_rail_activity`
- *Represents*: High-risk pattern (potential layering or obfuscation)

### 10. **Reconciliation Record**
- *Entity*: Blockchain transaction matched against core banking posting
- *Primary Key*: `transaction_id`
- *Key Attributes*: tx_hash, payment_id, blockchain_status, core_status, reconciliation_status (MATCHED/TOKEN_SETTLED_CORE_PENDING/CORE_POSTED_TOKEN_FAILED/AMOUNT_MISMATCH/DUPLICATE_PAYMENT)
- *Source*: `gold.reconciliation_status`
- *Represents*: Settlement reliability (most are MATCHED; exceptions need investigation)

### 11. **Liquidity Position**
- *Entity*: Available funds at a specific location, currency, and date
- *Primary Key*: (bank_location, currency, as_of_date)
- *Key Attributes*: opening_liquidity, traditional_inflows, traditional_outflows, tokenized_inflows, tokenized_outflows, current_liquidity, forecast_liquidity
- *Source*: `gold.liquidity_positions`
- *Represents*: Operational liquidity tracking (regulatory requirement; stress signal if depleted)

### 12. **Liquidity Impact**
- *Entity*: Aggregate liquidity change from payment activity
- *Primary Key*: Derived from transaction_id
- *Key Attributes*: liquidity_impact (amount), rail (TOKENIZED/SWIFT/FEDWIRE/ACH), bank_location, currency
- *Source*: Computed in `gold.transaction_360.liquidity_impact`
- *Represents*: How a single transaction affects bank's available funds

### 13. **Metric**
- *Entity*: Executive KPI snapshot (daily or per-query)
- *Primary Key*: metric_date
- *Key Attributes*: tokenized_volume, traditional_volume, tokenized_share, active_wallets, aml_alerts, critical_aml_alerts, reconciliation_rate
- *Source*: `gold.executive_metrics`, metric views (mv_*)
- *Represents*: High-level adoption, risk, and operational health

---

## Relationship Edges

### Core Entity Relationships

| From | To | Edge | Foreign Key | Cardinality |
|------|----|----|-------------|------------|
| **Customer** | Account | owns | customer_id in accounts | 1:N |
| **Customer** | Wallet | funds | customer_id in wallets | 1:N |
| **Account** | Wallet | backs | account_id in wallets | 1:N |
| **Wallet** | Transaction (Blockchain) | originates | from_wallet in token_txns | 1:N |
| **Wallet** | Transaction (Blockchain) | receives | to_wallet in token_txns | 1:N |
| **Customer** | Traditional Payment | originates | customer_id in core_payments | 1:N |
| **Customer** | Financial Event (Unified) | originates | customer_id in payment_events | 1:N |

### Risk & Monitoring

| From | To | Edge | Logic |
|------|----|----|-------|
| **Customer** | AML Alert | triggers | SUM(aml_rules) >= 30 → alert |
| **Financial Event** | AML Alert | contributes | Event transactions → alert.transaction_ids |
| **AML Rule** | AML Alert | fires | Rule condition met → rule_code in rules_triggered |
| **Cross-Rail Activity** | AML Alert | escalates | cross_rail = TRUE → typically CRITICAL |

### Settlement & Reconciliation

| From | To | Edge | Logic |
|------|----|----|-------|
| **Transaction (Blockchain)** | Reconciliation Record | settles_on | tx_hash ↔ blockchain_status + core_status |
| **Traditional Payment** | Reconciliation Record | posts_via | payment_id ↔ core_status |
| **Financial Event** | Reconciliation Record | reconciles_with | transaction_id → reconciliation_status |

### Liquidity

| From | To | Edge | Logic |
|------|----|----|-------|
| **Financial Event** | Liquidity Position | impacts | event → (location, currency) → liquidity_impact |
| **Liquidity Impact** | Liquidity Position | settles_into | rail == TOKENIZED → tokenized_outflows; else → traditional_outflows |

### Analytics & Reporting

| From | To | Edge | Logic |
|------|----|----|-------|
| **Customer** | Metric | aggregated_into | SUM(customer volumes) → metric KPIs |
| **Financial Event** | Metric | counted_in | COUNT(txns) + SUM(amounts) |
| **AML Alert** | Metric | measured_in | COUNT(alerts) + COUNT(CRITICAL) |
| **Reconciliation Record** | Metric | tracked_in | reconciliation_rate = MATCHED / total |

---

## Query Patterns by Concept

### Customer-Centric
*Q: "Tell me everything about customer X"*  
→ Join: `customers` → `accounts` → `wallets` → `token_transactions_enriched` → `transaction_360` + `customer_risk_360` + `aml_alerts`

### Transaction-Centric
*Q: "What happened in transaction Y?"*  
→ Join: `transaction_360` (tx_id) → `silver.token_transactions_enriched` or `payment_events_unified` → `reconciliation_status`

### Risk-Centric
*Q: "Which customers are CRITICAL?"*  
→ Filter: `aml_alerts` WHERE risk_band = 'CRITICAL' → JOIN `customers` + `cross_rail_activity` + `customer_risk_360`

### Liquidity-Centric
*Q: "Where is liquidity strained?"*  
→ Join: `liquidity_positions` → `transaction_360` (impact by rail) → `cross_rail_activity` (stress by pattern)

### Reconciliation-Centric
*Q: "What didn't reconcile?"*  
→ Filter: `reconciliation_status` WHERE NOT (reconciliation_status = 'MATCHED') → `transaction_360` + `cross_rail_activity`

---

## Knowledge Graph (ASCII Visualization)

```
┌──────────────┐
│  Customer    │◄────────┐
└──────────────┘         │
       │ owns            │ originates
       │                 │
       ├────► Account    │
       │         │       │
       │         │backs  │
       │         ▼       │
       └────► Wallet     │
              │ originates│
              ▼          │
         Blockchain Tx ──┤
              │          │
         settles_on      │
              │          │
              ▼          │
    Reconciliation ◄─────┘
         Record
              │
              ▼
        Liquidity
        Position

Traditional Payment ─────┬────► Financial Event (Unified) ─────► AML Alert
                         │            │                              │
                         │            │ contributes                  │
                         │            ▼                              │
                         └──────► Reconciliation                     │
                                       │                             │
                                       └────► Cross-Rail Activity ◄──┘
```

---

## Ontology Maintenance

**When to update**: If schema changes (new tables, renamed columns, new AML rules)  
**Who maintains**: Data engineering + compliance teams  
**Validation**: Run `genie_example_sql.sql` to verify all edges still work
