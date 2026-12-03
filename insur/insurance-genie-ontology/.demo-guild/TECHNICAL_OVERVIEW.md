# Technical Overview: Insurance Genie Ontology Demo

## Table of Contents

1. [Purpose and Core Argument](#1-purpose-and-core-argument)
2. [Architecture Overview](#2-architecture-overview)
3. [Databricks Products Used](#3-databricks-products-used)
4. [Data Flow: Medallion Architecture](#4-data-flow-medallion-architecture)
5. [The Ontology Layer (20 Components)](#5-the-ontology-layer-20-components)
6. [Application Architecture](#6-application-architecture)
7. [The Parallel Ungoverned Baseline](#7-the-parallel-ungoverned-baseline)
8. [Governance and Security](#8-governance-and-security)
9. [Prerequisites and Deployment](#9-prerequisites-and-deployment)
10. [Key Architectural Decisions](#10-key-architectural-decisions)
11. [Known Constraints and Hard-Won Facts](#11-known-constraints-and-hard-won-facts)

---

## 1. Purpose and Core Argument

This demo proves that the **Databricks Genie Ontology** — the governed semantic layer in Unity Catalog — is what transforms natural-language data access from a party trick into something a regulated P&C insurer can trust.

The entire demo turns on a single question:

> **"What was our loss ratio for Commercial General Liability, accident year 2025?"**

That question has **at least six defensible answers** from the same underlying rows — depending on choices (paid vs. incurred vs. ultimate losses, gross vs. net of reinsurance, accident-year vs. calendar-year) that an actuary makes without thinking but an AI has no way to know. On a long-tail line like General Liability, the naive answer (~10.6%, paid basis) and the correct answer (~52.1%, ultimate basis) differ by roughly 5×. The fix is not a smarter model — it is writing the definitions down in a place both people *and* the AI can read.

**The honest-demo principle** is load-bearing throughout: every figure is a live query (no hard-coded numbers), the Maturity Ladder shows flat rungs as flat (not faked as a smooth climb), the "before" case queries a genuinely ungoverned copy of the data, and failing validation checks are published rather than hidden.

---

## 2. Architecture Overview

```
 Synthetic data (deterministic, seeded)
 ┌─────────────────────────────────────────────────────────────────────┐
 │  Notebook: Bronze generator                                         │
 │  (frequency × severity × development — never back-solved)          │
 └──────────────────────┬──────────────────────────────────────────────┘
                        │
 ┌──────────────────────▼──────────────────────────────────────────────┐
 │  Notebook: Silver / Gold pipeline                                   │
 │  (pro-rated earned exposure, accident + transaction dates,          │
 │   pre-aligned fact table, table/column comments, PK/FK)             │
 └──────────────────────┬──────────────────────────────────────────────┘
                        │
 ┌──────────────────────▼──────────────────────────────────────────────┐
 │  Notebook: Validation gate  ← BLOCKS if data is actuarially         │
 │  (33 plausibility checks)     implausible                           │
 └──────┬───────────────────────────────────────────────────────────────┘
        │
        ├──────────────────────────────────────────────────────────────┐
        │                                                              │
 ┌──────▼──────────────┐   ┌──────────────────┐   ┌──────────────────┐│
 │ Notebook:           │   │ Notebook:        │   │ Notebook:        ││
 │ Metric views        │   │ Domains / tags / │   │ Ungoverned twin  ││
 │ (5 views, 110       │   │ certification /  │   │ (raw_-prefixed   ││
 │  synonyms, 6 LR     │   │ ABAC             │   │  tables, same    ││
 │  bases)             │   │                  │   │  rows, cryptic   ││
 └──────┬──────────────┘   └────────┬─────────┘   │  column names)   ││
        │                           │              └──────────────────┘│
        │                  ┌────────▼─────────┐                        │
        │                  │ Notebook:        │                        │
        │                  │ Pages glossary   │                        │
        │                  │ (staged to       │                        │
        │                  │  Volume; bulk    │                        │
        │                  │  import is       │                        │
        │                  │  MANUAL)         │                        │
        │                  └────────┬─────────┘                        │
        │                           │                                  │
        └──────────────┬────────────┘                                  │
                       │                                               │
 ┌─────────────────────▼──────────────────────────────────────────────┐│
 │  Notebook: Genie Agents                                            ││
 │  (5 agents: Underwriting, Claims, Actuarial, Cat Response,         ││
 │   + 1 raw/ungoverned control; 30-question eval benchmark)          ││
 └─────────────────────┬──────────────────────────────────────────────┘│
                       │                                               │
        ┌──────────────┴──────────────────────────────────────────────┘
        │
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │  FastAPI backend  (app/server/)                                     │
 │  • Calls Databricks AS THE SIGNED-IN VIEWER (forwarded OAuth token) │
 │  • Every number is a live query — zero result literals              │
 │  • Bounded concurrency (semaphore of 6) + one retry on transient    │
 │  • SP fallback if viewer token lacks sql/genie scope                │
 │  • Delta-persisted A/B cache for instant cold-start                 │
 └──────┬──────────────────────────────────────────────────────────────┘
        │
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │  React SPA (10 tabs)                                                │
 │  Why Ontology · The Problem · The Fix (Ladder) · Proof: Ask Genie  │
 │  Metric Views · Domains · Pages · Trust & Access                   │
 │  Ontology Health · Background                                       │
 └──────────────────────────────────────────────────────────────────────┘
        │
 ┌──────▼──────────────────────────────────────────────────────────────┐
 │  AI/BI Dashboard                                                    │
 │  (reads the same metric views the Genie Agents answer from —        │
 │   dashboard and AI cannot disagree)                                 │
 └──────────────────────────────────────────────────────────────────────┘
```

---

## 3. Databricks Products Used

| Product | Role in this demo |
|---|---|
| **Unity Catalog** | Single governance layer for all tables, metric views, tags, certification, deprecation, column masks, and row filters |
| **Unity Catalog Metric Views** | Five governed KPI views defining six separately named loss-ratio bases; queried via `MEASURE()` |
| **Unity Catalog Semantic Metadata** | Synonyms, display names, and format strings on every measure and dimension (110 synonyms total) |
| **Unity Catalog Domains & Subdomains** | Account-level business-area grouping built on governed tags; scopes Genie Agents to the right assets |
| **Unity Catalog Pages (Beta)** | 27 authoritative term definitions that Genie cites in answers; authored via Genie Code bulk import (no create API exists) |
| **Unity Catalog Certification / Deprecation** | Trust signals (`system.certification_status` tag) steering Genie toward the correct source |
| **Unity Catalog ABAC** | Column masks on claimant PII; row filters scoping one persona to a subset of states; both survive the AI layer |
| **Genie Agents** | Five curated natural-language interfaces: Underwriting, Claims, Actuarial, Catastrophe Response, and one ungoverned control; created via REST API in a notebook |
| **Genie One** | Unified plain-English entry point over all governed context; cites Pages in answers |
| **Genie Conversation API** | Backend calls for the A/B comparison tab; polled to completion, SQL extracted from response |
| **AI/BI Dashboards (Lakeview)** | Executive Loss Ratio & Reserve Health dashboard reading the same metric views as the agents |
| **Databricks Apps** | Hosts the FastAPI + React SPA; runs as the signed-in viewer via forwarded OAuth token |
| **Delta Lake** | Storage format for all bronze/silver/gold tables, reference tables, and the persisted A/B cache |
| **Lakeflow / DAB Jobs** | Eight-notebook build pipeline with dependency ordering and a blocking validation gate |
| **Databricks Asset Bundles (DAB)** | Manages the build job, AI/BI dashboard, and Databricks App as code; single `dev` target |
| **SQL Statement Execution API** | All data queries from the FastAPI backend; parameterized to prevent injection |
| **Unity Catalog Lineage** | Bronze → silver → gold → metric view → dashboard → agent provenance chain |
| **Serverless SQL Warehouse** | Query execution for all demo surfaces; auto-stop enabled |

**Products explicitly NOT used** (out of scope per the project's intent document): Vector Search, Model Serving endpoints, Knowledge Assistants, Supervisor Agents, unstructured-document RAG. This demo is specifically about the *structured* ontology.

---

## 4. Data Flow: Medallion Architecture

### Bronze Layer

A notebook generates ~120K synthetic policy terms across four lines of business (Personal Auto, Homeowners, Farm & Ag, Commercial Lines) for policy years 2022–2026. Key design principle: **losses are generated from frequency × severity × development first principles, never back-solved from a target loss ratio.** Loss ratios are emergent properties.

All randomness is derived from `xxhash64(stable_key, salt)` mapped to `[0,1)` — partition-independent and fully reproducible from a fixed seed. Actuarial assumptions (frequency, severity, development patterns, large-loss thresholds, catastrophe events, reinsurance treaties) are written to `ref_*` parameter tables in Delta so the app and validation report read the same values the generator used.

The data includes five planted stories discoverable only through the ontology:
1. **Cat distortion** — a fictional hailstorm (Storm Corwin, Q2 2025) makes calendar-year loss ratio look catastrophic while accident-year ex-cat is near plan
2. **Long-tail trap** — Commercial GL paid loss ratio ~10–20% at 12 months vs. ~52% ultimate
3. **Reserve strengthening** — Personal Auto bodily injury in select states: paid flat, incurred climbing
4. **Gross/net inversion** — Farm & Ag cat quarter: gross loss ratio >100%, net near plan
5. **Mix-shift masking** — blended loss ratio stable while a segment deteriorates

### Silver Layer

Two key tables:
- **Earned exposure table** at policy-term × month grain — earned premium and exposure pro-rated by actual days, not approximated by `written / 12`. This is the single most important table; incorrect pro-ration makes every partial-term loss ratio wrong.
- **Claim transaction table** carrying both `accident_date` (when the loss occurred) and `transaction_date` (when it was booked). This duality makes accident-year vs. calendar-year and loss triangles *derivable* rather than asserted.

### Gold Layer

- **Combined underwriting fact table** at monthly grain — premium and losses pre-aligned, with accident-basis (`ay_*`) and calendar-basis (`cy_*`) loss columns side by side. This pre-alignment is what makes a loss ratio a governed measure rather than a join Genie has to guess.
- **Loss triangle fact table** — used by the chain-ladder estimation in the validation gate.
- **Dimension tables** — agency, catastrophe event, line of business, state.

Business comments are applied to every gold table and column (O1). Primary and foreign key constraints are declared across the star schema (O2).

### Validation Gate (Blocking)

A notebook runs 33 actuarial plausibility checks before any downstream work begins. The gate **fails the build job** if data is implausible. Checks include: LDF monotonicity, paid-to-ultimate ratios by line and maturity, frequency/severity bands, premium reconciliation, exposure pro-ration accuracy, catastrophe event containment, and reproduction of all five planted insights. Chain-ladder estimates are validated against the generator's known true values (within ~1.93% on mature years).

### Metric Views (Governed KPI Layer)

Five metric views are created via SQL DDL:

| View | Purpose |
|---|---|
| `mv_loss_ratio` | Six separately named loss-ratio bases: `paid_lr`, `incurred_lr`, `ultimate_lr`, `net_lr`, `ex_cat_lr`, `loss_and_lae_ratio` (plus `calendar_year_lr`, `capped_lr`) |
| `mv_underwriting_performance` | Frequency and pure premium (both require earned exposure as denominator) |
| `mv_claims_performance` | Claim counts, severity, closure rates |
| `mv_reserve_development` | Paid-to-ultimate ratios, development factors |
| `mv_combined_ratio` | Loss ratio plus expense ratio |

**Critical design choice:** no measure is named bare `loss_ratio`. The ambiguity is structurally unrepresentable — an ambiguous request *must* be resolved by something accountable (a Page, an agent instruction), never silently by whichever measure the model happened to pick.

Each view carries `synonyms`, `display_name`, and `format` metadata (110 synonyms total) so jargon like `AY LR`, `booked loss ratio`, and `loss & LAE ratio` resolve to the correct governed measure.

---

## 5. The Ontology Layer (20 Components)

The demo maps all 20 components of a complete Genie Ontology to a live artifact **and a falsification test** — remove the component and a specific named answer degrades. This is the bar for inclusion.

### Human-Modeled Layer (O1–O12)

| ID | Component | Artifact | What breaks without it |
|---|---|---|---|
| O1 | Table & column comments | Business comments on all gold tables/columns | Genie cannot distinguish `inc_loss_amt` from `pd_loss_amt` |
| O2 | PK / FK constraints | Star-schema constraints | Genie fans out claims→policy and double-counts earned premium |
| O3 | Metric views | 5 views with 6+ named loss-ratio bases | "Loss ratio" becomes a coin flip across six defensible definitions |
| O4 | Semantic metadata | 110 synonyms, display names, formats | Three analysts asking in three dialects get three different measures |
| O5 | Certification | `mv_loss_ratio` certified | Genie picks the stale deprecated view — looks equally plausible |
| O6 | Deprecation | `loss_ratio_v1` deprecated with genuinely wrong logic | Nothing steers Genie away from last year's wrong numbers |
| O7 | Domains | `{catalog}.{schema}` assets tagged to parent domain | Genie searches 400+ workspace tables instead of the right 9 |
| O8 | Subdomains | Four `P&C *` subdomains under shared parent | Actuarial and underwriting assets blur; persona scoping impossible |
| O9 | Governed tags | Tag policies backing every domain | The "domains are governed tags with a UI" reveal |
| O10 | Pages | 27 published term definitions | Genie answers with a number but cannot say why that basis — no citation |
| O11 | Page synonyms | Alternate names/acronyms on each Page | Jargon-as-typed fails to resolve to the governed concept |
| O12 | Page related assets | Pages linked to metric views, tables, dashboards | The definition floats free of the data that implements it |

### Inferred + Consumption Layer (O13–O20)

| ID | Component | Artifact |
|---|---|---|
| O13 | Genie Agents | 4 governed agents (Underwriting, Claims, Actuarial, Cat Response) + 1 ungoverned control |
| O14 | Agent instructions | Per-agent business rules (e.g., "GL is reported on an ultimate basis") |
| O15 | Verified answers | ~8 human-approved question/SQL pairs for highest-stakes questions |
| O16 | Eval benchmark | ~30-question benchmark with expected answers; quality measured, not asserted |
| O17 | Genie One | Unified plain-English entry point over all governed context |
| O18 | Lineage | Bronze → silver → gold → metric view → dashboard → agent |
| O19 | ABAC masks / row filters | Column mask on claimant PII; state-scoped row filter; both survive the AI layer |
| O20 | AI/BI dashboard | Executive dashboard reading the same metric views as the agents |

**Live coverage:** 18 of 20 components have a live artifact. Genie One (O17) and lineage (O18) are real but not countable from system tables; the scorecard shows them as "unknown" rather than asserting their presence.

---

## 6. Application Architecture

### Backend (FastAPI)

The backend is a Python FastAPI application with three server modules:

**Query layer** — Every number the app shows comes from a live query. There are no numeric result literals anywhere in the backend. Key behaviors:
- Calls Databricks **as the signed-in viewer** using the `X-Forwarded-Access-Token` header forwarded by Databricks Apps. This is required for three reasons: ABAC row filters and column masks must apply to the person on screen; Genie usage by users is free while service-principal usage is billed; an app querying as a service principal shows every viewer identical data.
- Service-principal fallback: if the viewer token lacks the `sql` or `genie` scope (a known workspace-specific issue), queries are transparently retried as the app's service principal so numbers always render. The Trust & ABAC tab notes this.
- Bounded concurrency via a semaphore (limit of 6 concurrent SQL statements) to prevent the warehouse from refusing statements during the scorecard's ~20-statement fan-out.
- One retry on transient errors (429, 503, timeout, connection reset).
- TTL cache (10-minute default) for ontology metadata, the Maturity Ladder grid, and the Loss Ratio Roulette grid — so a rung drag or toggle flip reads memory rather than re-querying.

**Genie module** — Drives the Conversation API for the A/B comparison tab. Asks the governed Actuarial agent and the ungoverned control concurrently (not sequentially, to prevent the suspicion that one answer influenced the other). Extracts prose, SQL, and Page citations from the response. Persists clean A/B runs to a Delta table so cold app starts are instant rather than requiring a 15-second live Genie round-trip.

**Degradation** — Every route catches exceptions and returns a rendered error rather than a 500 blank screen. A failed call shows the error and the SQL it attempted; the rest of the surface keeps working.

### Frontend (React + TypeScript)

A React 18 / TypeScript / Vite single-page application with ten tabs following the demo narrative:

| Tab | What it shows |
|---|---|
| Why Ontology | The argument: semantics moved from the BI layer to the data layer; interactive semantic-altitude slider |
| The Problem | Loss Ratio Roulette — six toggles, six defensible answers from the same rows |
| The Fix | Maturity Ladder — nine rungs, one question, live value at each; flat rungs shown as flat |
| Proof: Ask Genie | Governed vs. ungoverned agent side-by-side; both answers and both SQL queries shown |
| Metric Views | YAML of each metric view beside live `MEASURE()` results |
| Domains | Live domain tree from the workspace API; asset drill-down per domain |
| Pages | 27 governed term definitions with synonyms and related assets |
| Trust & Access | Certification/deprecation comparison; ABAC mask and row filter functions |
| Ontology Health | Coverage scorecard across all 20 components; validation gate results |
| Background | Insurance and platform glossary; detailed ER / architecture diagram |

Key frontend design choices:
- Hand-drawn inline SVG (no chart library) for the Maturity Ladder and architecture diagrams
- Dependency-free YAML and SQL syntax highlighters built as React components
- Every surface renders loading, empty, and error states — a failed call never blanks the screen
- Cached values are always labelled as cached with their age — never silently presented as live
- Persistent "Illustrative synthetic data" disclaimer in the masthead on every screen

### Deployment

The application is deployed as a **Databricks App** managed by a Databricks Asset Bundle. The React frontend is built with Vite (`npm run build`) and the `dist/` directory is explicitly included in the bundle sync (it is gitignored but must be shipped). The warehouse is injected through the app's `sql-warehouse` resource declaration.

---

## 7. The Parallel Ungoverned Baseline

A deliberately ungoverned twin lives in the same provisioned schema as the governed tables, distinguished by a configurable table-name prefix (default: `raw_`). This is what makes the Maturity Ladder's lower rungs *measurements* rather than staged dramatizations.

**What is removed:** business column names (replaced with `amt_1`, `dt_3`, `cd_a`-style names), table and column comments, primary and foreign key constraints, metric views, domain membership, governed tags, certification.

**What is emphatically NOT removed:** any data. Row counts must reconcile exactly with the governed schema. The only difference between the two sets of tables is semantics. If the data differed, every rung comparison would be confounded.

The twin also includes a stale legacy view with **genuinely wrong logic** — paid losses divided by written premium. Both errors push the ratio down, so it reads as unusually good news. It carries no comment warning of this. In the ungoverned schema there is nothing to warn anybody — that is the point.

A real Genie Agent points only at the ungoverned twin. When a skeptic asks "did you rig the 'before' case?" — the right question — the presenter can show the raw schema, show its SQL, and let the skeptic drive.

---

## 8. Governance and Security

### Unity Catalog Governance

- All governed objects live in one provisioned schema (`{catalog}.{schema}`). The demo writes into but does not own the schema — it never creates or drops the schema itself.
- Certification is implemented via the `system.certification_status` system tag (`certified` / `deprecated`).
- ABAC is implemented as SQL functions (column masks and row filters) registered in the schema and applied to the relevant gold tables.
- The ABAC demo is only real because the app calls Databricks as the signed-in viewer — the same row filters and column masks that apply to a direct query apply to Genie's query.

### Domain Governance

Domains are an **account-level** construct shared across every workspace in the account. This account enforces a combined cap of 1,000 domains and subdomains. The demo attaches to a shared parent domain (human-created, read-only to this demo) and creates four namespaced subdomains:

| Subdomain | Purpose |
|---|---|
| `{parent}/P&C Underwriting` | Premium, exposure, rate, retention |
| `{parent}/P&C Claims` | Payments, reserves, perils, litigation |
| `{parent}/P&C Actuarial` | Loss ratios, triangles, LDFs, IBNR |
| `{parent}/P&C Reinsurance` | Treaties, ceded premium, gross vs. net |

All tag keys are namespaced to avoid collision with the 1,000+ existing domains from other demos. The demo never modifies or deletes any domain, tag, or asset it did not create. A teardown script removes only the demo's own artifacts.

### Pages Safety

Page content is stored in plain text and may be replicated globally. A PII scan runs on every Page definition before staging. No real names, addresses, policy numbers, claim numbers, VINs, agency names, or real catastrophe event names appear anywhere in the data or metadata.

### Security

- No tokens, secrets, or connection strings in the repository.
- The app authenticates via OAuth as the signed-in user; all SQL and Genie calls run with that user's permissions.
- Parameterized queries throughout — no user input is interpolated into SQL text.

---

## 9. Prerequisites and Deployment

### Workspace Prerequisites

- Databricks CLI authenticated to the target workspace
- A provisioned Unity Catalog schema with permissions to create tables, views, functions, and a volume
- A Serverless SQL Warehouse (PRO channel, current channel, DBSQL ≥17.3 for metric-view semantic metadata)
- A Databricks App provisioned for the workspace (the bundle adopts it via `bundle deployment bind`)

### Account-Level Preview Features (Admin, No API)

These must be enabled before running the build:
- **Domains and Discover Page** — account level
- **Discover Page** — workspace level  
- **Pages (Beta)** — account console → Previews

### Build Order

The DAB job runs eight notebooks in dependency order:

```
01 Bronze generator
    └── 02 Silver/gold pipeline
            └── 03 Validation gate  ← BLOCKS if implausible
                    ├── 04 Metric views
                    │       └── 05 Domains / tags / certification / ABAC
                    │               └── 06 Pages glossary staging (bulk import is MANUAL)
                    │               └── 07 Genie Agents + eval benchmark
                    └── 08 Ungoverned twin
```

### Two Irreducibly Manual Steps

1. **Pages bulk import** (~1 hour): The glossary notebook stages source material to a Unity Catalog Volume. A human runs Genie Code → Bulk import pages, reviews proposed Pages, and publishes them. **Publication state is demo-breaking**: published Pages cite in all Genie One conversations; draft Pages only for the owner. No create API exists for Pages (verified against REST, CLI, and Python SDK).

2. **Preview feature toggles**: Account/workspace admin console only; no API.

### Local Development

The backend can be run locally against live workspace data by setting environment variables for the workspace host, catalog, schema, and warehouse ID, then running the FastAPI server with uvicorn. The React frontend proxies `/api` calls to the local FastAPI process during development.

---

## 10. Key Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Lines of business scope | All four P&C lines (Personal Auto, Homeowners, Farm & Ag, Commercial Lines); Pet excluded | Commercial Lines brings long-tail development alongside short-tail Auto — the combination makes the central question *provably* unanswerable without an ontology |
| Ungoverned baseline | Real parallel twin (same schema, `raw_`-prefixed tables) rather than a toggle or recording | Every rung on the Maturity Ladder is a live measurement, not a dramatization; a skeptic can read the raw SQL |
| Pages authoring | Generated glossary + Genie Code bulk import | No create API exists; bulk import is a real product capability most customers don't know about |
| Branding | Full customer branding with persistent synthetic-data disclaimer | Feels like their system; the disclaimer is load-bearing — a branded app showing loss ratios must never be mistakable for real reporting |
| App stack | Python/FastAPI backend + React frontend | Actuarial logic written for data generation can be reused server-side; React provides the interaction quality the centerpiece surfaces need |
| Domain tag namespace | All tag keys namespaced under a customer-specific prefix | Account holds 1,000+ domains from other demos; collision would silently attach assets to another demo's domain |
| Authority-ranking mechanism | Shown as "Which source does Genie believe?" — mechanism described, no algorithm name used | The source brief flags "OntoRank" as an unverified internal engineering name; customer-facing assets contain only publicly sourceable claims |
| Domain hierarchy | Attach to shared parent domain (read-only); four namespaced subdomains | Account is at the 1,000-domain hard cap; parent is shared across multiple demos and must not be modified |

---

## 11. Known Constraints and Hard-Won Facts

These are issues discovered during build that cost significant time. Anyone deploying this demo should know them before starting.

**Pages have no create API.** Verified against ~40 REST candidate paths, the Databricks CLI, and the Python SDK. UI/Genie-Code only. The notebook re-probes the API on every run and carries a dormant `create_pages_via_api()` function ready to activate if an endpoint ships.

**Genie benchmark questions have no create API.** UI only. Same pattern as Pages.

**Domains: hard account cap of 1,000** (subdomains count against it). The same quota condition returns HTTP 429 *and* HTTP 500 interchangeably — a 500 from the domains API is not necessarily a transient error.

**`serialized_space` requires every repeated field SORTED by key** (tables by identifier, column configs by column name) — undocumented; the API rejects the payload otherwise.

**Tag policies use `/api/2.1/tag-policies`** with a flat body `{tag_key, description}`. The 2.0 path is deprecated and returns `FEATURE_DISABLED`.

**Metric views are `table_type='METRIC_VIEW'` in `information_schema.tables`** and are absent from `information_schema.views`. Their YAML is only retrievable via `SHOW CREATE TABLE`, between the `$$` delimiters. Metric view YAML uses spec `version: 1.1` (not 0.1); `fields` is preferred over `dimensions`; `'on'` must be quoted (YAML 1.1 reads bare `on` as boolean).

**Certification** is implemented as the `system.certification_status` system tag with values `certified` or `deprecated`.

**Serverless rejects `.cache()`/PERSIST**. `rand(seed)` is not partition-stable — derive all randomness from `xxhash64(key, salt)`. Arrow backs `date` columns with int32 — never pass a date string directly to a `date` column.

**`functools.wraps` on FastAPI route decorators is mandatory** — FastAPI builds the request model from the handler signature; without it, the wrapper's `(*args, **kwargs)` becomes the signature and FastAPI demands query parameters literally named `args` and `kwargs`.

**`databricks sync` respects `.gitignore`** — the root `dist/` ignore silently skips the built React frontend on app deploy. The bundle's `sync.include` must explicitly include `app/frontend/dist/**`.

**Viewer OAuth token scope**: On some workspaces the on-behalf-of-user token is minted without the `sql` scope even after declaring `user_api_scopes` and re-consenting. The backend detects scope denials and falls back to the app's service principal transparently, so numbers always render. The Trust & ABAC tab notes this so the one place per-viewer identity matters stays honest.

**The validation gate catches check logic errors, not just data errors.** An early "reserve strengthening" check compared accident years at different maturities — the exact error the Accident-Year-vs-Calendar-Year Page exists to warn against. Checks now bound both directions (not just lower bounds), and a local pre-flight script runs sub-second assumption checks before any cluster run.