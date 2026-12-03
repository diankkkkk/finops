# Tokenized Deposit Control Tower — Technical Overview

## Table of Contents
1. [Demo Summary](#demo-summary)
2. [Business Narrative](#business-narrative)
3. [Architecture Overview](#architecture-overview)
4. [Databricks Products Used](#databricks-products-used)
5. [Data Model & Medallion Architecture](#data-model--medallion-architecture)
6. [Data Flow](#data-flow)
7. [Application Layer](#application-layer)
8. [Genie Integration](#genie-integration)
9. [Lakebase (Operational State)](#lakebase-operational-state)
10. [AML Engine](#aml-engine)
11. [Persona-Based Access Model](#persona-based-access-model)
12. [Deployment & Infrastructure](#deployment--infrastructure)
13. [Prerequisites](#prerequisites)
14. [Testing](#testing)

---

## Demo Summary

**Banking sub-industry:** Banking & Payments  
**Fictional bank:** Atlas Global Bank (New York, London, Singapore, Hong Kong)  
**Audience:** C-suite treasurers, AML/compliance officers, operations leads, digital-asset product heads  
**Core message:** *Tokenization moved the money. It didn't move the hard part.*

This demo shows a bank operating simultaneously on **traditional payment rails** (SWIFT, FEDWIRE, ACH) and a **tokenized-deposit rail** (blockchain-settled, 1:1 backed commercial-bank deposits), with Databricks providing the unified governance, cross-rail intelligence, AML monitoring, liquidity analytics, reconciliation, and natural-language access that tokenization alone does not solve.

All data is **fully synthetic**. No real blockchain, no real customer data, no real sanctions list.

---

## Business Narrative

### The Pain

Banks adopting tokenized deposits face a structural blind spot: traditional AML monitors watch SWIFT/FEDWIRE/ACH but cannot see on-chain wallets; blockchain monitors see wallet addresses but have no customer identity. A bad actor can layer funds across both rails — moving money on-chain to obscure the trail, then exiting via a traditional wire — and neither monitor alone will catch it.

Beyond AML, tokenized settlement introduces new operational challenges: blockchain finality must be reconciled against core banking postings, intraday liquidity positions must account for on-chain outflows, and executives need a single governed view of all money movement regardless of rail.

### The Two Scripted Scenarios

**Scenario A — Benign treasury move:** A multinational corporate moves $50M intragroup (Singapore → New York) on the tokenized rail. Settlement is instant, reconciliation is `MATCHED`, AML score is `LOW` (only the large-transaction rule fires). The lakehouse answers *who, why, risk, and liquidity impact* — things the blockchain alone cannot.

**Scenario B — Cross-rail laundering pattern:** A shipping company layers $8M → $7.9M → splits into a tokenized transfer and a SWIFT wire to a high-risk jurisdiction, all within 27 minutes, using a 4-day-old wallet. Six AML rules fire, composite score reaches 100 (`CRITICAL`). Neither rail alone tells this story; only the unified cross-rail model does.

### The Outcome

A single governed Databricks platform — lakehouse + Unity Catalog + Genie + Lakebase + a Databricks App — serves every desk (CFO, AML officer, operations, digital-assets product) from the same source of truth, with role-appropriate views and natural-language access.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         ATLAS GLOBAL BANK                                   │
│  Corporate clients (multinational treasurers)                               │
└──────────────────┬──────────────────────────────────┬───────────────────────┘
                   │                                  │
         Traditional rails                    Tokenized rail
    SWIFT / FEDWIRE / ACH                  Wallets / Tokens / Ledger events
    (core banking postings)                (blockchain transactions)
                   │                                  │
                   └──────────────┬───────────────────┘
                                  │
              ┌───────────────────▼────────────────────────┐
              │         BRONZE LAYER (Raw Events)          │
              │  blockchain_transactions  core_payments    │
              │  kyc_events               fx_transactions  │
              └───────────────────┬────────────────────────┘
                                  │  wallet→customer join
                                  │  rail normalization
              ┌───────────────────▼────────────────────────┐
              │         SILVER LAYER (Conformed)           │
              │  token_transactions_enriched               │
              │  payment_events_unified  (all 4 rails)     │
              └───────────────────┬────────────────────────┘
                                  │  AML scoring, recon,
                                  │  liquidity, risk rollup
              ┌───────────────────▼────────────────────────┐
              │         GOLD LAYER (Governed Analytics)    │
              │  transaction_360    customer_risk_360       │
              │  aml_alerts         reconciliation_status  │
              │  liquidity_positions cross_rail_activity   │
              │  executive_metrics  mv_* metric views (12) │
              └──────┬────────────────────────┬────────────┘
                     │                        │
          ┌──────────▼──────────┐   ┌─────────▼──────────────┐
          │   Unity Catalog     │   │   Genie (AI analyst)   │
          │   Governance layer  │   │   Ontology: 13 concepts │
          │   Lineage, tags,    │   │   Natural-language SQL  │
          │   column comments,  │   │   30+ sample questions  │
          │   access control    │   │   FM fallback if needed │
          └──────────┬──────────┘   └─────────┬──────────────┘
                     │                        │
          ┌──────────▼────────────────────────▼──────────────┐
          │         Databricks App (Control Tower UI)        │
          │  FastAPI backend  +  React/TypeScript frontend   │
          │  Overview · Payments · Tx360 · AML · Liquidity  │
          │  Reconciliation · Ask Genie · Architecture       │
          │  Persona switcher: CFO / AML / Ops / Product     │
          └──────────────────────┬────────────────────────────┘
                                 │
              ┌──────────────────▼──────────────────────────┐
              │   Lakebase (Managed PostgreSQL)             │
              │   Operational state: AML cases, notes,      │
              │   exceptions, wallet registry,              │
              │   payment instructions                      │
              └─────────────────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Delta Lake / Lakehouse** | Medallion storage (bronze/silver/gold) for all payment events across both rails |
| **Unity Catalog** | Single governance domain: lineage, column-level business definitions (via `COMMENT ON COLUMN`), access control, table/column tagging (PII, AML, FINANCIAL, BLOCKCHAIN) |
| **Databricks SQL (Serverless Warehouse)** | Query engine for all gold-layer reads; Statement Execution API used by the app backend |
| **Databricks Apps** | Hosts the full-stack Control Tower application (FastAPI + React SPA); deployed via Asset Bundle |
| **Databricks Asset Bundles (DAB)** | Infrastructure-as-code for the app deployment; declares attached resources (warehouse, Lakebase database, serving endpoint) |
| **Genie** | Natural-language question answering over the governed gold layer; 13-concept ontology, 30+ sample questions, verified example SQL; graceful FM fallback when space is not attached |
| **Mosaic AI Model Serving** | Foundation Model endpoint (Claude Sonnet, illustrative example) used for AML investigation summaries and as the Genie fallback; accessed via OpenAI-compatible API |
| **Lakebase (Managed PostgreSQL)** | Low-latency operational store for AML cases, investigator notes, reconciliation exceptions, wallet registry, payment instructions; OAuth tokens minted per connection via the SDK |
| **Databricks SDK (Python)** | Used throughout: Statement Execution API, Lakebase credential generation, Genie API, workspace client |

> **Note:** Vector Search and MLflow are **not used** in this demo. The AML scoring is a deterministic rule engine (not an ML model), and there is no embedding or retrieval-augmented generation component.

---

## Data Model & Medallion Architecture

The data is organized in a single Unity Catalog catalog across four schemas. The catalog and schema names below use placeholder notation; the demo uses one concrete catalog name throughout.

```
{catalog}
├── reference/          # Static master data
│   ├── customers       # ~100 legal entities, risk ratings, KYC status
│   ├── accounts        # ~207 deposit/operating accounts (4 currencies × 4 locations)
│   ├── wallets         # ~120 tokenized wallets linked to accounts + customers
│   └── synthetic_sanctions  # 4 fictional high-risk entities (demo only)
│
├── bronze/             # Raw ingested events (as-is)
│   ├── blockchain_transactions   # ~3,001 on-chain events
│   ├── core_payments             # ~5,000 SWIFT/FEDWIRE/ACH/TOKENIZED postings
│   ├── kyc_events                # ~100 KYC lifecycle events
│   └── fx_transactions           # ~100 FX conversions
│
├── silver/             # Conformed, enriched
│   ├── token_transactions_enriched   # Blockchain + wallet→customer resolution
│   └── payment_events_unified        # All 4 rails in one normalized schema
│
└── gold/               # Governed analytics + semantic layer
    ├── transaction_360         # One row per financial event, full context
    ├── customer_risk_360       # Customer-level 30-day risk rollup
    ├── aml_alerts              # AML monitoring output
    ├── reconciliation_status   # Blockchain-vs-core matching
    ├── liquidity_positions     # Intraday liquidity by location/currency
    ├── cross_rail_activity     # Cross-rail pattern detection
    ├── executive_metrics       # Daily headline KPIs
    └── mv_* (12 metric views)  # Pre-aggregated semantic layer for Genie
```

### Key Design Decisions

- **`{catalog}.silver.payment_events_unified`** is the cross-rail backbone: SWIFT, FEDWIRE, ACH, and TOKENIZED are normalized into one schema so a single query spans every rail. This is what makes cross-rail AML detection possible.
- **`{catalog}.gold.transaction_360`** is the master fact table: every financial event carries pre-joined customer identity, AML score, sanctions score, liquidity impact, and reconciliation status. The app rarely needs multi-table joins.
- **12 metric views** (`mv_*`) in the gold schema form the semantic layer for Genie — pre-aggregated KPIs that answer executive questions in under 2 seconds without scanning raw tables.
- All data is **deterministic** (global seed 42, fixed 30-day window ending on a fixed anchor date). The two scripted scenarios are embedded as named rows with fixed identifiers.

---

## Data Flow

### Bronze Ingestion

Two ingestion paths land raw events in bronze:

1. **Blockchain events** — simulated on-chain transactions (wallet addresses, amounts, tx hashes, block numbers, settlement status). No customer identity at this layer — only pseudonymous wallet addresses.
2. **Core banking events** — SWIFT, FEDWIRE, ACH, and TOKENIZED postings from the core ledger (customer IDs, account IDs, counterparty countries, channels).

Supporting bronze tables capture KYC lifecycle events and FX conversions.

Data is generated by Python scripts using the Databricks SDK's Statement Execution API (batched `INSERT` statements, TRUNCATE-then-INSERT for idempotency). No local CSV files or DBFS staging — data lands directly in Unity Catalog Delta tables.

### Bronze → Silver Transformation

The silver transformation layer performs two critical operations:

1. **Wallet-to-customer resolution** (`token_transactions_enriched`): joins `blockchain_transactions` to `reference.wallets` to `reference.customers`, enriching every on-chain event with legal entity, KYC status, risk rating, beneficial owner, and wallet age. This is the step that turns on-chain *what* into banking *who*.

2. **Rail normalization** (`payment_events_unified`): maps SWIFT, FEDWIRE, ACH, and TOKENIZED postings into a single unified schema with a common `transaction_id`, `rail`, `customer_id`, `amount`, `currency`, `source_country`, `destination_country`, and `status`. This is the foundation for cross-rail analytics.

### Silver → Gold Transformation

The gold layer builds seven curated tables and twelve metric views from the silver layer:

- **`transaction_360`**: joins silver events with customer risk, AML scores, sanctions scores, liquidity impact, and reconciliation status into one wide fact table.
- **`customer_risk_360`**: aggregates per-customer 30-day metrics — composite AML score, alert counts, cross-rail flag, volume by rail.
- **`aml_alerts`**: applies the seven AML rules (see [AML Engine](#aml-engine)) to produce alert records with scores, triggered rule codes, narratives, and cross-rail flags.
- **`reconciliation_status`**: matches blockchain `SETTLED` events against core `POSTED` events by transaction ID, producing one of five statuses.
- **`liquidity_positions`**: aggregates intraday liquidity by bank location and currency, decomposed by rail (tokenized inflows/outflows vs. traditional).
- **`cross_rail_activity`**: detects customers who moved money on both tokenized and traditional rails within a configurable time window — the primary cross-rail AML signal.
- **`executive_metrics`**: one row per day with headline KPIs (volumes by rail, tokenized share, active wallets, alert counts, reconciliation rate).

---

## Application Layer

### Backend (FastAPI)

The application backend is a Python FastAPI service running under `uvicorn` inside the Databricks App container. It exposes a REST API under `/api/` with the following route groups:

| Route group | Data source | Purpose |
|---|---|---|
| `/api/overview` | Gold (SQL warehouse) | Executive KPIs and rail volume breakdown |
| `/api/payments` | Gold (SQL warehouse) | Tokenized payment list with AML/recon status |
| `/api/transaction360/{id}` | Gold (SQL warehouse) | Full 360-degree view of a single transaction |
| `/api/aml` | Gold + Lakebase | Alert queue, risk bands, Nova case detail |
| `/api/aml/investigate` | Gold + Model Serving | AI-generated AML investigation summary |
| `/api/liquidity` | Gold (SQL warehouse) | Intraday liquidity by location/currency |
| `/api/reconciliation` | Gold (SQL warehouse) | Reconciliation distribution and exceptions |
| `/api/genie/ask` | Genie API or Model Serving | Natural-language question answering |
| `/api/genie/config` | Config | Genie space availability and showcase questions |
| `/api/architecture` | Config | Platform layer metadata for the architecture page |
| `/api/demo/tokenized` | Gold + scenarios | Scripted Acme $50M walkthrough |
| `/api/demo/suspicious` | Gold + Lakebase | Scripted Nova cross-rail walkthrough |

**Lakehouse reads** use the Databricks SDK's Statement Execution API with an in-memory result cache (configurable TTL, default 30 minutes). Because the demo dataset is deterministic, results never change within a run — the warehouse is queried once per statement and subsequent page loads are served from memory.

**Lakebase reads** use `psycopg` (PostgreSQL driver) with a connection pool. OAuth tokens are minted per connection via the SDK's `generate_database_credential` API, recycled before the 1-hour token expiry.

**Model Serving** is accessed via the OpenAI-compatible API. Two uses: AML investigation summaries (grounded strictly in retrieved aggregates, never inventing evidence) and Genie fallback answers (over curated SQL results).

On startup, the app warms the serverless SQL warehouse and pre-fills the query cache by self-requesting key API endpoints in a background thread.

### Frontend (React/TypeScript)

The frontend is a React 18 single-page application built with:

- **TanStack Router** — file-based routing with type-safe search parameters
- **TanStack Query** — data fetching with a 5-minute stale time (deterministic data)
- **Recharts** — bar charts for rail volume and liquidity
- **Tailwind CSS v4** — utility-first styling
- **Vite** — build tooling

The compiled `dist/` directory is served as static files by the FastAPI backend (catch-all SPA route).

**Routes:**

| Route | Page |
|---|---|
| `/` | Executive overview with persona-specific KPI ordering |
| `/payments` | Tokenized payment list with search |
| `/transaction360` | Single-transaction 360-degree view (deep-linkable by ID) |
| `/aml` | AML control center: risk bands, alert queue, inline detail |
| `/liquidity` | Intraday liquidity by location and currency |
| `/reconciliation` | Reconciliation distribution and exception workqueue |
| `/genie` | Natural-language question interface (deep-linkable by question) |
| `/architecture` | Interactive platform architecture diagram with live asset links |

---

## Genie Integration

### Space Configuration

The Genie space is named **Atlas Tokenized Banking Intelligence** and is configured entirely by script — no manual UI steps. The space definition (linked tables, system prompt, verified example SQL) is serialized to a JSON file and applied by the setup script. The space is idempotent: re-running the setup script finds an existing space by title and returns its ID.

**Tables linked to the Genie space:**
- All seven gold tables
- Five metric views (`mv_tokenized_share_of_volume`, `mv_critical_aml_alert_count`, `mv_reconciliation_rate`, `mv_current_liquidity`, `mv_tokenized_liquidity_outflow`)
- Three reference tables (`customers`, `accounts`, `wallets`)

### Ontology

The Genie configuration includes a 13-concept business ontology:

| Concept | Source table(s) |
|---|---|
| Customer | `reference.customers`, `gold.customer_risk_360` |
| Account | `reference.accounts` |
| Wallet | `reference.wallets`, `silver.token_transactions_enriched` |
| Transaction (Blockchain) | `bronze.blockchain_transactions`, `gold.transaction_360` |
| Traditional Payment | `bronze.core_payments`, `gold.transaction_360` |
| Financial Event (Unified) | `silver.payment_events_unified`, `gold.transaction_360` |
| AML Alert | `gold.aml_alerts` |
| AML Rule | Implicit in `gold.aml_alerts.rules_triggered` |
| Cross-Rail Activity | `gold.cross_rail_activity` |
| Reconciliation Record | `gold.reconciliation_status` |
| Liquidity Position | `gold.liquidity_positions` |
| Liquidity Impact | `gold.transaction_360.liquidity_impact` |
| Metric | `gold.executive_metrics`, `gold.mv_*` |

The configuration also includes explicit join relationships between all tables, 30+ sample questions grouped by topic (executive, AML, transaction, liquidity, reconciliation), and verified example SQL for the ten hardest questions.

### Fallback Behavior

When `GENIE_SPACE_ID` is not set, the `/api/genie/ask` endpoint falls back to the Foundation Model over curated SQL results. The backend gathers relevant evidence by running targeted gold-layer queries based on keywords in the question, then passes the evidence to the model with a strict grounding prompt. The app UI indicates which mode is active.

---

## Lakebase (Operational State)

Lakebase (Databricks-managed PostgreSQL) holds the live operational state that the analytics lakehouse does not own:

| Table | Purpose |
|---|---|
| `wallet_registry` | Wallet status and customer linkage (operational view) |
| `aml_cases` | Investigation cases opened from AML alerts (status, priority, assignee) |
| `aml_case_notes` | Investigator notes per case (author, timestamp, narrative) |
| `transaction_exceptions` | Reconciliation exceptions routed to operations |
| `payment_instructions` | Pending payment instructions |

The demo seeds a `CRITICAL` AML case for the Nova Shipping scenario (status `OPEN`, priority `HIGH`) with pre-written investigator notes, so the AML page shows a live operational case alongside the analytics alert.

The Lakebase instance is provisioned by a setup script. The app connects using OAuth tokens minted per connection via `generate_database_credential` — no static passwords. The connection pool recycles connections before the 1-hour token expiry.

---

## AML Engine

The AML engine is a deterministic Python rule engine (not an ML model). Seven additive rules are applied per customer over a rolling 30-day window:

| Rule | Trigger | Points |
|---|---|---|
| `LARGE_TRANSACTION` | Any single amount > $5,000,000 | +20 |
| `RAPID_MOVEMENT` | ≥3 transfers by same customer within 30 minutes | +20 |
| `STRUCTURING` | ≥2 transactions within 10% below a $10M monitoring threshold | +20 |
| `HIGH_RISK_JURISDICTION` | Counterparty/customer country in the synthetic high-risk list | +25 |
| `NEW_WALLET` | Any wallet used with age < 7 days | +10 |
| `VELOCITY_ANOMALY` | Window volume > 3× the customer's 30-day daily-volume baseline | +15 |
| `CROSS_RAIL_MOVEMENT` | Tokenized activity followed by SWIFT/FEDWIRE within 60 minutes | +20 |

Composite score = `min(100, sum(points))`. Risk bands: **LOW** (0–29) · **MEDIUM** (30–59) · **HIGH** (60–79) · **CRITICAL** (≥80).

The `CROSS_RAIL_MOVEMENT` rule is the key differentiator: it is only detectable because `silver.payment_events_unified` normalizes all rails into one schema. Neither a blockchain-only monitor nor a traditional AML monitor alone can fire this rule.

The AI investigation summary (generated by the Foundation Model endpoint) is grounded strictly in computed aggregates retrieved from the gold layer — total amount, elapsed minutes, velocity multiple, wallet count, newest wallet age, cross-rail leg gap. The model is explicitly instructed never to invent counterparties, amounts, or facts not present in the retrieved evidence.

---

## Persona-Based Access Model

The application implements a four-persona switcher that reorders the navigation and KPI emphasis to match each role's priorities:

| Persona | Role | Primary tabs | Signature question |
|---|---|---|---|
| **CFO** | CFO / Treasury | Overview, Liquidity, Payments, Tx360 | "Why did New York liquidity fall today?" |
| **AML** | AML officer | AML, Tx360, Ask Genie | "Which customers show linked tokenized and SWIFT activity?" |
| **Ops** | Operations lead | Reconciliation, Tx360, Liquidity | "Which tokenized transactions haven't matched to core yet?" |
| **Product** | Head of digital assets | Overview, Payments, Architecture | "How is tokenized adoption trending?" |

The persona switcher also gates **identity resolution** on the Transaction 360 page: only the AML persona can resolve a wallet address to a customer name, KYC status, and risk history. Other personas see the wallet address and a "restricted — governed by Unity Catalog" affordance. In the demo this is implemented as frontend masking; the accompanying documentation notes that in production this would be enforced by Unity Catalog column masks and row filters tied to the viewer's Databricks identity.

---

## Deployment & Infrastructure

### Databricks Asset Bundle

The Databricks App is deployed via a Databricks Asset Bundle (`databricks.yml`). The bundle declares:

- The app source code path
- Three attached resources: a serverless SQL warehouse (`CAN_USE`), a Lakebase database (`CAN_CONNECT_AND_CREATE`), and a Foundation Model serving endpoint (`CAN_QUERY`)
- Two deployment targets: an isolated development target and a shared live target

All workspace-specific values (warehouse ID, catalog name, Lakebase instance, serving endpoint name) are bundle variables with environment-overridable defaults. The workspace URL is resolved from the Databricks CLI profile — nothing workspace-specific is hardcoded in the repository.

### Setup Scripts

Everything outside the app (Unity Catalog data, Lakebase, Genie space) is provisioned by idempotent Python scripts:

| Script | What it creates |
|---|---|
| SQL DDL scripts | Catalog, schemas, all Delta tables, metric views, column comments |
| Reference data generator | ~100 customers, ~207 accounts, ~120 wallets, 4 synthetic sanctions records |
| Transaction generator | ~3,001 blockchain transactions, ~5,000 core payments, ~100 KYC events, ~100 FX transactions |
| Silver/gold builder | Enriched silver tables and all seven gold tables + metric views |
| AML rebuild script | Recomputes AML alerts and customer risk scores |
| Lakebase setup script | Provisions the managed PostgreSQL instance, applies schema, seeds operational data |
| Genie setup script | Creates the Genie space from the serialized space definition (idempotent by title) |
| Master setup script | Runs all of the above in order; supports `TD_SKIP_LAKEBASE` and `TD_SKIP_GENIE` flags |
| Teardown script | Drops the UC catalog (CASCADE), deletes the Lakebase instance, trashes the Genie space |
| Verify script | Validates data readiness in Unity Catalog |

Data is written directly to Unity Catalog via the Statement Execution API (batched 300-row `INSERT` statements). No local CSV files, no DBFS staging.

### Full Lifecycle

```bash
# Provision everything
python setup/setup_all.py

# Deploy the app
databricks bundle deploy -t {target}

# Tear down the app
databricks bundle destroy -t {target}

# Tear down data + Lakebase + Genie
python setup/teardown.py --yes
```

---

## Prerequisites

| Requirement | Details |
|---|---|
| **Databricks workspace** | With serverless SQL warehouse, Databricks Apps enabled, Lakebase enabled, and a Foundation Model serving endpoint available |
| **Databricks CLI** | Authenticated to the target workspace profile |
| **Python** | 3.11+ with `databricks-sdk`, `psycopg[binary,pool]`, `fastapi`, `uvicorn`, `openai`, `pydantic` |
| **PostgreSQL client** | `psql` 16+ on PATH (required for Lakebase provisioning) |
| **Node.js** | 18+ (for building the React frontend) |
| **Unity Catalog** | Permissions to create a catalog, schemas, tables, and views; `SET TAGS` is used where supported (gracefully falls back to column `COMMENT`s) |
| **Service principal** | The app service principal needs `SELECT` on the demo catalog and `CAN_CONNECT_AND_CREATE` on the Lakebase instance |

---

## Testing

The repository includes a unit test suite covering the three core analytical engines:

| Test module | Coverage |
|---|---|
| AML rules tests | Verifies that the Acme scenario produces `LOW` (score 20) and the Nova scenario produces `CRITICAL` (score 100); tests each rule in isolation |
| Reconciliation tests | Verifies `MATCHED`, `TOKEN_SETTLED_CORE_PENDING`, `AMOUNT_MISMATCH`, `DUPLICATE_PAYMENT`, and `CORE_POSTED_TOKEN_FAILED` logic |
| Liquidity tests | Verifies intraday liquidity impact calculations for tokenized inflows/outflows by location and currency |

Run with:
```bash
python -m pytest tests/ -q
```

All tests are pure Python with no Databricks dependency — they test the rule logic directly against in-memory data structures.