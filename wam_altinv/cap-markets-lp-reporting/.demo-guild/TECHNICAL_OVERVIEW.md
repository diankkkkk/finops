# Technical Overview — LP / Investor Reporting (cap-markets-lp-reporting)

## What This Demo Is

A Databricks implementation of **Limited Partner (LP) investor reporting** for a private-markets fund manager. The deliverable is a per-LP quarterly report following the **ILPA Reporting Template v2.0** (ten sections, metrics at QTD/YTD/ITD across LP/fund/GP grain). The demo is fully synthetic, seeded, and reproducible; it is the depth build on LP reporting within a broader **Buyside Office of the CFO** hub, consuming the fund-accounting foundation produced by a sibling fund-operations demo.

---

## Architecture Overview

```
 ┌─────────────────────────────────────────────────────────────────────────────────┐
 │                        Unity Catalog  ({catalog}.{schema})                      │
 │                                                                                 │
 │  Upstream (fund-ops foundation)          Generated LP-reporting layer           │
 │  ┌──────────────────────────┐            ┌──────────────────────────────────┐   │
 │  │ funds, lp_investors,     │  faithful  │ lp_capital_calls/distributions   │   │
 │  │ lp_commitments,          │──copy────► │ lp_capital_accounts              │   │
 │  │ nav_daily, nav_pack,     │            │ lp_fee_terms, lp_side_letters    │   │
 │  │ benchmarks               │            │ lp_performance, portfolio_cos    │   │
 │  └──────────────────────────┘            │ report_artifacts, approvals      │   │
 │                                          │ audit_chain_of_custody, ...      │   │
 │                                          └──────────────────────────────────┘   │
 │                                                        │                        │
 │                                          ┌─────────────▼──────────────────┐     │
 │                                          │  Governed UC Functions (fn_*)  │     │
 │                                          │  fn_xirr, fn_dpi, fn_rvpi,     │     │
 │                                          │  fn_tvpi, fn_moic              │     │
 │                                          └─────────────┬──────────────────┘     │
 │                                                        │                        │
 │                                          ┌─────────────▼──────────────────┐     │
 │                                          │  Semantic Views (vw_*)         │     │
 │                                          │  vw_lp_capital_account         │     │
 │                                          │  vw_lp_performance             │     │
 │                                          │  vw_lp_fee_reconciliation      │     │
 │                                          │  vw_lp_requirements_matrix     │     │
 │                                          │  vw_schedule_of_investments    │     │
 │                                          │  vw_lp_chain_of_custody        │     │
 │                                          │  vw_lp_expenses                │     │
 │                                          └─────────────┬──────────────────┘     │
 └────────────────────────────────────────────────────────┼────────────────────────┘
                                                          │
              ┌───────────────────────────────────────────┼──────────────────────┐
              │                                           │                      │
              ▼                                           ▼                      ▼
 ┌────────────────────────┐              ┌────────────────────────┐   ┌──────────────────┐
 │   Vector Search Index  │              │  Multi-Agent Supervisor │   │  Genie Space     │
 │  (side-letter clauses, │──retrieval──►│  + 4 Specialist Agents │   │  (ad-hoc Q&A     │
 │   scoped per LP via    │              │  (concurrent, audited, │   │   over governed  │
 │   account_id filter)   │              │   escalating)          │   │   views/fns)     │
 └────────────────────────┘              └──────────┬─────────────┘   └──────────────────┘
                                                    │
                                                    ▼
                                    ┌───────────────────────────────────┐
                                    │  Databricks App                   │
                                    │  FastAPI + React 18 / TypeScript  │
                                    │  (Lakebase-primary,               │
                                    │   SQL Warehouse fallback)         │
                                    │                                   │
                                    │  Scene 1: LP Onboarding           │
                                    │  Scene 2: Portfolio Monitoring    │
                                    │  Scene 3: Agent Orchestration     │
                                    │  Scene 4: Approval & Delivery     │
                                    │  Glass Box: Platform / Lineage    │
                                    └───────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Unity Catalog** | Single governance layer for all Delta tables, views, and Python/SQL functions; column-level PII masking at the queue level; per-LP retrieval scoping enforced at the data layer |
| **Unity Catalog Python/SQL Functions** | The single implementation of `fn_xirr`, `fn_dpi`, `fn_rvpi`, `fn_tvpi`, `fn_moic` — called by Genie, the agents, and the app; never re-implemented elsewhere |
| **Delta Lake** | Storage format for all tables; Change Data Feed enabled on the Vector Search source table; versioned report artifacts and audit trail |
| **Databricks SQL / SQL Warehouse** | Executes all governed views and UC functions; primary query path for the app (with Lakebase as the preferred low-latency path) |
| **Lakebase** | Low-latency PostgreSQL-compatible serving layer for the app (primary path); SQL Warehouse is the fallback when Lakebase is not configured |
| **Vector Search** | DELTA_SYNC, HYBRID index over clause-level side-letter chunks; `databricks-gte-large-en` embedding model; retrieval scoped per LP via `account_id` filter enforced in-process |
| **Mosaic AI / AgentBricks** | Multi-agent supervisor pattern: a Python supervisor fans four specialist agents out concurrently using a thread pool; provenance recorded per tool call; follows the AgentBricks multi-agent supervisor pattern and can be served as a Model Serving endpoint |
| **MLflow** | Model version tracking for the anomaly-detection model (`model_name`, `model_version` recorded on every finding) and agent audit events (`model_version` on every chain-of-custody event) |
| **Genie** | Ad-hoc natural-language Q&A over the same governed semantic views and UC functions the app uses; answers match the app to the penny because they share one metric implementation |
| **Databricks Apps** | Hosts the FastAPI + React workflow application; authenticates via the app service principal (SDK path); declared in the Databricks Asset Bundle |
| **Databricks Asset Bundle (DAB)** | Declares the UC schema and the Databricks App as managed resources; catalog/schema/resource names are DAB variables so the Demo Guild re-point is a one-value change |

---

## Data Flow — Source to Signed Report

### Upstream Foundation (Medallion Bronze/Silver equivalent)

The demo consumes a **faithful local copy** of the fund-operations foundation (the sibling demo's output): `funds`, `lp_investors`, `lp_commitments`, `nav_daily`, `nav_pack`, `benchmarks`, and related tables. These are loaded with identical IDs and values so the build has no runtime dependency on another workspace. A seed-extraction script reads the upstream tables once; a load script materialises them into the demo's own schema. This is the reconciliation anchor: all generated cash flows must tie to these totals to the cent.

### Generated LP-Reporting Layer (Medallion Silver/Gold equivalent)

A deterministic, seeded generator builds the LP-reporting tables on top of the upstream foundation:

| Table Group | ILPA Section | Content |
|---|---|---|
| `lp_capital_calls` / `lp_distributions` | — | Dated cash-flow ledger; Σ calls = `contributed_usd`, Σ distributions = `distributed_usd` at the snapshot date |
| `lp_capital_accounts` | Section 3 | NAV roll: beginning NAV, contributions, distributions, fees, expenses, gains, ending NAV |
| `lp_side_letters` / `lp_side_letter_terms` | — | Lawyer-plausible side-letter documents and extracted structured terms |
| `lp_fee_terms` | Section 6 | Fee basis, rate, carry, hurdle, catch-up, MFN linkage, ambiguity flag |
| `portfolio_companies` / `investment_positions` | Section 4 | Schedule of investments with MOIC |
| `gp_fees_received` | Section 5 | GP/related-person fees from portfolio companies with LP allocation and management-fee offset |
| `lp_expenses` | Section 7 | Internal vs external expense split |
| `lp_performance` | Section 9 | Metrics at QTD/YTD/ITD × LP/fund/GP |
| `lp_unfunded_commitments` | Section 8 | Unfunded commitment reconciliation |
| `lp_regulatory_obligations` | Section 10 | SFDR/Form PF/AIFMD per LP |
| `lp_report_templates` | — | ILPA v2.0 / custom Excel / bespoke PDF preference per LP |
| `report_artifacts` / `report_approvals` / `distribution_log` | — | Versioned artifacts, four-eyes approval records, delivery log |
| `audit_chain_of_custody` | — | Every source read, agent inference, and approval event |
| `side_letter_chunks` | — | Clause-level chunks for Vector Search (CDF enabled) |

### Semantic Layer (Medallion Gold)

Seven governed views expose the model without raw tables. Views recompute ratios through the `fn_*` UC functions, making them self-verifying against stored columns. Genie, the agents, and the app all read through this layer — never the raw tables directly.

### The Two-Date Design

`lp_commitments` carries a mid-year snapshot (contributed, distributed, NAV). The investor letter reports Q1 (quarter-end). The demo models both consistently: the dated ledger spans each fund's whole life and reconciles to the snapshot; the Q1 letter uses the `<= quarter-end` subset valued at quarter-end NAV. ITD figures in the letter deliberately differ from the snapshot ratios because they are at different dates — being able to show both, reconciled, is the point of governed lineage.

---

## Key Components in Detail

### Governed Metric Functions

`fn_xirr` (bisection, ACT/365, bounded search with a horizon guard — returns NULL rather than a misleading annualised number for sub-annual windows), `fn_dpi`, `fn_rvpi`, `fn_tvpi`, `fn_moic`. IRR and the multiples are **ITD-only by construction**: a "QTD DPI" is not a real measure, so views return NULL for ratios on QTD/YTD rows and report period cash-flow amounts instead. Two oracles validate the implementation: Oracle A reproduces published known-answer cases; Oracle B agrees with an independent bisection to 1e-16.

### Vector Search

Clause-level chunks (split on the clause pattern so a chunk never straddles two clauses) across all LP accounts. The index is DELTA_SYNC, HYBRID, using the `databricks-gte-large-en` embedding model on a storage-optimized endpoint. Every chunk carries `account_id`; retrieval is filtered to the requesting LP in-process (storage-optimized endpoints reject server-side filters, so the tool over-fetches and filters locally — the no-leakage guarantee holds regardless of what the ANN returns). A validation check fails the build if retrieval leaks across LP boundaries.

### Multi-Agent Supervisor

A Python supervisor fans four specialist agents out concurrently using a thread pool:

- **Side Letter Agent** — retrieves the LP's clauses via Vector Search, reflects bespoke terms, detects MFN variance. For an LP whose fee basis is genuinely ambiguous, the agent **declines** with a citable reason and routes to human review (`requires_review` status). A control LP proceeds clean, so the refusal is discriminating, not blanket.
- **Capital Account Agent** — computes IRR/DPI/TVPI/RVPI by **calling the governed `fn_*` UC functions** through the semantic view — byte-identical to what Genie returns.
- **Format Agent** — applies the LP's preferred template, builds the Section 4 schedule of investments.
- **Regulatory Agent** — appends required disclosures (SFDR/Form PF/AIFMD) per LP.

Concurrency is real and measured: a validation check asserts the agents' `[started_at, finished_at]` windows genuinely intersect and that speedup ≥ 1.5×. Each tool returns `(payload, audit_events)` so provenance is not optional. The supervisor consolidates results and records the chain of custody.

### Anomaly Detection (Portfolio Monitoring)

Deterministic, threshold-based, versioned rules — not a black-box ML model. Every finding names the metric, its value, the threshold breached, the breach magnitude, and the source clause. The planted anomaly: one LP is overcharged on a management fee because an MFN clause was never applied (illustrative example: ~$1.56M quarterly overcharge). A second LP has genuinely ambiguous fee terms that trigger the agent escalation path.

### The Application

FastAPI backend + React 18 / TypeScript / Tailwind (Vite), served as static from FastAPI. Five scenes matching the demo narrative:

1. **LP Onboarding** — document ingestion, risk checks, regulatory obligations
2. **Portfolio Monitoring** — IR analyst workstation; exception queue with PII masked at the governed layer; anomaly detail with explainability panel
3. **Agent Orchestration** — four concurrent agent lanes with real timing; before/after side-letter beat; chain-of-custody table
4. **Approval & Delivery** — four-eyes approval (two distinct roles); version history with restatement diff; two-LP side-by-side comparison
5. **Platform / Glass Box** — deep links to the schema, Vector Search index, audit table, governed functions, and lineage DAG (rendered with `@xyflow/react`)

A guided tour (opt-in from the header) narrates the story in six steps without dominating the UI.

---

## Three Load-Bearing Design Principles

1. **One metric implementation.** IRR/DPI/TVPI/RVPI/MOIC live in Unity Catalog functions. Genie, the agents, and the app all call them. Nothing recomputes a ratio. Enforced by a validation check (`P3-AGENT-PARITY`).

2. **Numbers tie to the foundation.** The generated cash-flow ledger reconciles to the fund-ops snapshot to the cent. Twelve invariants (I1–I12) are checked at every phase gate, not just at generation time.

3. **Glass box.** The app exposes its own backend — deep links to the schema, the Vector Search index, the audit table, the governed functions, and the lineage DAG — so the demo can always show its work.

---

## Validation and Quality Gates

A single validation script registers checks by the phase that introduces them and runs the **whole suite at every gate** (39 checks total):

| Check Category | Examples |
|---|---|
| Config lint | No hard-coded catalog/schema/resource literals outside the config module; DAB defaults match Python defaults |
| Reconciliation invariants (I1–I12) | Ownership sums to 100% per fund; Σ calls = contributed; Σ distributions = distributed; TVPI = DPI + RVPI; unfunded reconciles; generator is deterministic |
| Upstream copy fidelity | Row counts and money totals match committed seed data |
| Metric oracles (A–D) | Python `xirr` agrees with SQL `fn_xirr` to 1e-16; published known-answer cases pass |
| Agent checks | Real concurrency (windows overlap, speedup ≥ 1.5×); agent parity (agents call UC functions, not re-implementations); escalation is discriminating |
| App checks | Endpoint shapes; PII masking; four-eyes satisfied; ≥5-dimension comparison; real restatement diff; glass-box honesty |
| Vector Search | Per-LP scoping — retrieval does not leak across LP boundaries |

A separate benchmark script grades 20 discovery questions against the live governed layer (target: 20/20).

---

## Prerequisites

The following are **shared workspace infrastructure** — not provisioned by this demo, and not destroyed by teardown:

| Prerequisite | Purpose |
|---|---|
| SQL Warehouse (serverless recommended) | Query execution for all scripts, agents, and the app |
| Vector Search endpoint (storage-optimized) | Hosts the side-letter clause index |
| Lakebase instance | Low-latency serving for the app (app falls back to SQL Warehouse if not configured) |
| Databricks CLI (authenticated) | Used by setup, generate, deploy, and validate scripts locally |

---

## Configuration and Portability

No catalog, schema, warehouse ID, Lakebase instance, or Vector Search endpoint is ever hard-coded. Everything resolves through a single config module (env var override → committed default). The committed defaults are the Demo Guild targets. A build workspace supplies its own resource names via a local, gitignored environment file — no workspace-specific identifier is ever committed. The config-lint validation check fails the build if a literal appears outside the config module. This is what makes the Demo Guild re-point a one-value change at submission.

The Databricks Asset Bundle declares the UC schema and the Databricks App as managed resources, with catalog/schema/resource names as DAB variables. A deployment script stages a self-contained flat tree (the app imports shared packages from the repo root, which must be vendored for the app runtime) and deploys it.

---

## Relationship to the Sibling Fund-Operations Demo

The sibling `cap-markets-buy-side-fund-ops` demo produces the fund-accounting foundation (NAV, positions, commitments) and includes a single LP-letter feature. This demo is the **depth build on LP reporting**: per-LP side letters, governed multi-metric performance, multi-agent assembly, four-eyes approval, restatement, and chain of custody. It consumes the fund-ops foundation as a faithful local copy so it has no runtime dependency on the sibling workspace.