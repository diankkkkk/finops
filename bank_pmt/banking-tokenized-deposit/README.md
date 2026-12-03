# Tokenized Deposit Control Tower — Atlas Global Bank

> **Tokenization moved the money. It didn't move the hard part.**

A runnable Databricks demonstration for banking executives (Sibos). It shows a bank operating across **both** rails — traditional (SWIFT / FEDWIRE / ACH / core deposits) and **tokenized deposits** — with Databricks providing the governed data, cross-rail intelligence, AML monitoring, liquidity analytics, reconciliation, and natural-language access that tokenization does **not** solve.

A tokenized deposit here is a **commercial-bank deposit liability** on a programmable ledger — not a cryptocurrency. Databricks is the intelligence/operational layer **around** the rail, never the blockchain, token ledger, or settlement asset. All data is **synthetic**; no real blockchain is required.

## Business story
**Atlas Global Bank** (New York, London, Singapore, Hong Kong) serves multinational corporates who move money on both rails and convert deposits 1:1 into tokenized deposits. Two scripted scenarios anchor the demo:
- **`0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f`** — Acme Manufacturing moves **$50M** Singapore→New York as a tokenized deposit: instant, `SETTLED`, `MATCHED` on reconciliation, `LOW` AML — and the lakehouse still answers *who / why / risk / liquidity impact*.
- **Nova Shipping Ltd** — a **CRITICAL** cross-rail laundering pattern: $8M → $7.9M → split into a tokenized transfer and a **SWIFT** payment to a high-risk jurisdiction, in ~27 minutes, via a 4-day-old wallet. Six AML rules fire → score **100**.

## Architecture
```
Banking clients → [ Traditional rails: SWIFT/FEDWIRE/ACH/core ] + [ Tokenized rail: wallets/tokens/ledger events ]
        → Databricks Lakehouse (bronze→silver→gold)  → Unity Catalog (governance/lineage/semantics)
        → Genie Ontology (business meaning) → Genie One ("ask the bank anything")
        → Analytics (cross-rail, AML, liquidity, reconciliation)   +   Lakebase (operational state: cases, notes, exceptions)
```
- **Lakehouse** = historical/analytical system of record and cross-rail intelligence.
- **Lakebase** = low-latency operational state (AML cases, investigator notes, exceptions, wallet registry, payment instructions).
- **Unity Catalog** = governance, lineage, column-level business definitions, semantics.
- **Genie Ontology + Genie One** = governed business meaning + natural-language interface.
See `docs/architecture.md`, `docs/data_model.md` (the schema/scenario contract), `docs/demo_script.md`, `docs/sibos_story.md`.

## Data model
- **Catalog** `tokenized_deposits_demo` · schemas `reference`, `bronze`, `silver`, `gold`.
- **Reference**: customers (~100), accounts, wallets, synthetic_sanctions (demo-only).
- **Bronze**: blockchain_transactions (~3k), core_payments (~5k), kyc_events, fx_transactions (30 deterministic days).
- **Silver**: `token_transactions_enriched` (wallet→customer resolution), `payment_events_unified` (SWIFT/FEDWIRE/ACH/TOKENIZED in one schema — the cross-rail model).
- **Gold**: `transaction_360`, `customer_risk_360`, `liquidity_positions`, `aml_alerts`, `reconciliation_status`, `cross_rail_activity`, `executive_metrics`, plus 12 `mv_*` metric views.

## AML design
Seven additive rules (LARGE_TRANSACTION +20, RAPID_MOVEMENT +20, STRUCTURING +20, HIGH_RISK_JURISDICTION +25, NEW_WALLET +10, VELOCITY_ANOMALY +15, CROSS_RAIL_MOVEMENT +20), composite `min(100, sum)`, bands LOW/MEDIUM/HIGH/CRITICAL (≥80). Scored on a customer's worst single day; the alert queue is the curated top set, with all customers risk-scored in `customer_risk_360`. Synthetic — not a production AML model.

## Genie
`genie/` contains the agent instructions ("ATLAS TOKENIZED BANKING INTELLIGENCE"), ontology (13 concepts + relationships), business terms, join relationships, 30+/50+ sample questions, verified example SQL, and `genie_setup.md` (how to create the space and capture `GENIE_SPACE_ID`). The app's **Ask Genie** page integrates the Genie API when `GENIE_SPACE_ID` is set, and otherwise answers via the Foundation Model over curated SQL — so the demo runs either way.

## Prerequisites
- Databricks CLI authenticated to profile `fe-vm-naeem-serverless-demo` (`databricks auth login`).
- Python 3.11+ with `databricks-sdk`; `psql` (16) for Lakebase provisioning; Node 18+ for the app frontend.

## Deploy / run
Fully scripted — **no manual UI steps**. The Databricks App deploys from the **Asset
Bundle** (`databricks.yml`); the Unity Catalog data, Lakebase, and the Genie space are
provisioned by the idempotent `setup/` scripts. Full matrix in **`MANUAL_DEPLOY.md`**.
Auth comes from your CLI profile (no workspace URL is hardcoded); override with
`-p <profile>` / `DATABRICKS_CONFIG_PROFILE`.

1. **Data + Lakebase + Genie (from zero, safe to re-run)** — `python setup/setup_all.py`
   (catalog + schemas + tables + synthetic data + AML + metric views, then the Lakebase
   instance/schema/seed and the Genie space). Verify with `python setup/verify.py`. Target
   a throwaway copy with `TD_CATALOG=<scratch>` / `LAKEBASE_INSTANCE=<scratch>`; skip parts
   with `TD_SKIP_LAKEBASE=1` / `TD_SKIP_GENIE=1`. Lakebase needs `psql` on PATH.
2. **App** — `databricks bundle deploy -t dev` (isolated `td-control-tower-dev`) or
   `-t fevm` (the shared live `td-control-tower`). The warehouse / Lakebase /
   serving-endpoint resources are attached by the bundle; grant the app SP SELECT on the catalog.

**Teardown (removes everything, no orphans):** `python setup/teardown.py --yes` (UC catalog
CASCADE + Lakebase instance + Genie space) and `databricks bundle destroy -t <target>`
(the app).

## Tests
`python -m pytest tests/ -q` — AML rules, reconciliation, liquidity.

## Demo walkthrough
`docs/demo_script.md` — a ~7-minute, 10-step flow ending on the core message. Run `0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f`, open Transaction 360, run the Nova simulation, show the unified AML alert and the Lakebase case, then ask Genie the two cross-domain questions.

## Troubleshooting
- **Empty app data** → confirm the app SP has SELECT on `tokenized_deposits_demo` and the resources are attached.
- **Lakebase auth** → tokens are minted per connection via `generate_database_credential`; ensure the SP can connect to `atlas_control_tower`.
- **Genie page falls back** → `GENIE_SPACE_ID` not set; create the space per `genie/genie_setup.md`.
- **UC `SET TAGS` unsupported** on this workspace version → governance is captured in column COMMENTs instead (see `setup/04`).

_Synthetic data for demonstration only. The sanctions list is not a real OFAC/regulatory list; AML scores are not a production model._

## Data collection

To measure this demo's adoption, its app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
