# AFC Suite — Anti‑Financial‑Crime Demo

An end‑to‑end anti‑financial‑crime (AFC) narrative built entirely on Databricks. The AFC Suite
follows **one criminal through one lifecycle** — from account opening, through real‑time payment
screening and transaction monitoring, into investigation, regulatory filing, and relationship exit —
so a Solutions Architect can tell a single, continuous story instead of stitching together disconnected
feature demos.

The demo runs as a **single Databricks App** (FastAPI) that stitches together several scenes and an
always‑on platform layer (a risk engine, an agent decision ledger, and executive insights). Every scene
is backed by real governed data in Unity Catalog, real Lakebase (Postgres) tables, Genie spaces, model‑
serving endpoints, and an AI/BI dashboard — and each screen deep‑links out to the underlying Databricks
asset so you can prove there is genuine substance behind the UI.

> **Setup, data‑generation, grants and teardown are documented in [SETUP.md](./SETUP.md).**

---

## Business context

Financial‑crime teams at a mid‑size bank face a structural squeeze: alert volumes climb faster than
headcount, investigators juggle a dozen disconnected tools (screening, case management, graph analytics,
document review, filing), and every suspicious case runs against a hard **30‑day regulatory clock** to
file a Suspicious Activity Report. The cost is real — a missed filing carries regulatory penalties, while
over‑alerting buries the genuine smoking gun under false positives.

- **Who it’s for:** AFC / BSA operations leaders, MLROs, investigators, and the platform teams that
  support them.
- **What it shows:** one governed Databricks platform carrying a case **end‑to‑end** — onboarding →
  screening → monitoring → investigation → filing → exit — so the analyst never leaves the workflow and
  every automated decision is logged and auditable.
- **Measurable outcome (in the demo narrative):** the round‑trip laundering loop across three accounts is
  detected in **7 hours** instead of days of manual reconciliation; the enhanced‑due‑diligence case is
  assembled from **eight workstreams** into a single recommended disposition; and the SAR is filed on
  **day 18 of the 30‑day clock** — surfacing **\$1.28M** of activity from a customer whose declared income
  is **\$43,700**.

---

## The story

A high‑school chemistry teacher — **Walter Hartwell White** — earns \$43,700 a year but moves roughly
\$1.28M through **three accounts he controls**, in a circle, mostly in cash, and none of it is reported.
The suite plays this out across three related customers:

| Persona | Account | Role in the scheme |
|---|---|---|
| **Walter H. White** (`PERS‑8841`) | Personal checking | The individual at the centre of the loop |
| **A1A Car Wash LLC** (`BUS‑2207`) | Business current account | Cash‑intensive front that receives structured deposits |
| **Blue Sky Trust Inc.** (`NPO‑0417`) | Non‑profit / charity | Adds a “charitable” cross‑border corridor |

The narrative surfaces four classic typologies — **structuring** (deposits below the \$10,000 CTR
threshold), **round‑tripping** through a related party, **trade‑based money laundering** (a cross‑border
corridor), and **micro‑deposit aggregation** — and carries the case all the way to a filed SAR.

---

## Walk‑through

The app opens on the **narrative timeline** with a play/pause/step control, so a presenter can move
through the scenes at their own pace. The left rail lists the scene **modules** and the always‑on
platform components.

### 1 · Onboarding & KYC

Three journeys of increasing complexity — **personal → business → non‑profit** — each shown as a
**customer view** (what the applicant sees) beside an **operations view** (the deterministic control
checklist an agent works through: capture, parse, screen, assess, score, guardrail, record).

![Onboarding & KYC — personal journey with the parsed identity document](docs/images/01_onboarding_personal.png)

A live **verification call** is transcribed and structured in‑flight for the higher‑risk non‑profit
journey:

![Onboarding — live verification call](docs/images/02_onboarding_verification_call.png)

The business journey (A1A Car Wash LLC) works document requests and extraction against the same control
set:

![Onboarding — business journey](docs/images/03_onboarding_business.png)

### 2 · Screening

A **live payment flow** streams ISO 20022 / SWIFT / ACH messages across a US map of geographic
corridors, screening each against sanctions, PEP and AML signals in real time. Clean payments and
flagged corridors are contrasted side by side.

![Screening — live payment flow](docs/images/04_screening.png)

### 3 · Monitoring

The alert **queue** is ordered by regulatory urgency, each alert carrying its SAR‑clock countdown rather
than a meaningless elapsed timer.

![Monitoring — alert queue](docs/images/05_monitoring_queue.png)

Opening a case reveals the **smoking gun**: a round‑trip loop across the three controlled accounts,
closing in 7 hours with **94% of value retained** — activity materially inconsistent with the customer’s
KYC profile.

![Monitoring — round‑trip loop case](docs/images/06_monitoring_case_loop.png)

### 4 · Investigations

A first‑line worklist of cases awaiting enhanced due diligence:

![Investigations — backlog](docs/images/07_investigations_backlog.png)

The **EDD case file** brings every workstream together — beneficial ownership, link analysis, adverse
media, network of linked entities, transaction structuring, source of funds/wealth, cross‑border
escalation and the shell entity — and produces a **recommended disposition** with a residual‑risk score.

![Investigations — EDD case file](docs/images/08_investigations_case.png)

### 5 · Disclosure (Regulatory Filing)

The Suspicious Activity Report is assembled and moves through a swimlane — prepared, QA sign‑off, filed —
with a **30‑day clock** that joins up with the investigation. Where law enforcement requests it, the
**account relationship remains open** under a watchlist condition rather than being exited.

![Disclosure — SAR filing swimlane](docs/images/09_filing_sar.png)

### Always‑on: Risk Engine

A residual‑risk calculation, broken down by factor and named clearly (not a debug log), backing the risk
tier shown throughout the scenes.

![Risk Engine — residual‑risk calculation](docs/images/10_risk_engine.png)

### Always‑on: Agent Ledger

Every automated decision is logged to a governed **decision ledger** — showing agent recommendation vs.
final human decision, human‑review state, and outcome variance across use cases (including quarantined
runs).

![Agent Ledger — decision ledger](docs/images/11_agent_ledger.png)

Each run opens into a **trace inspector**: the decision graph plus a step‑by‑step view of the tool calls
and reasoning behind the outcome, with the evidence each step relied on.

![Agent Ledger — trace inspector](docs/images/12_agent_ledger_trace.png)

### Always‑on: Insights

Role‑based **AI/BI dashboards** (Operations, Executive, Board & Audit) summarising queue health, SAR
timeliness, detection effectiveness and target‑vs‑actual operational metrics.

![Insights — Financial Crime Operations dashboard](docs/images/13_insights.png)

---

## Built on the Databricks platform

The suite is not a front‑end that calls an external service — it exercises the platform directly:

| Capability | How the suite uses it |
|---|---|
| **Databricks Apps** | The whole suite runs as one FastAPI app (`demo/boot.py` → `onboarding.api`), mounting each scene as a sub‑app. |
| **Unity Catalog** | All governed data lives in the one provided schema — tables, volumes and UC functions for every logical layer (`silver`, `reference`, `gold`, `audit`, `investigations_demo`, `reporting_demo`), folded in with layer name-prefixes. |
| **Lakebase (Postgres)** | The live payment stream (`payments_live`) and the Agent Ledger both read from Lakebase synced tables via per‑connection OAuth. |
| **Model Serving / AI Gateway** | Agent reasoning runs on `databricks-claude-sonnet-4-5`; call transcription and the risk/monitoring endpoints are served endpoints, granted to the app. |
| **Genie** | In‑app “Ask the Ledger” and “Ask the Data” proxy Genie spaces over the investigation and screening data. |
| **Structured Streaming** | A streaming job (`afc_demo_payment_network_rtm`) generates the ISO 20022 / MT103 / ACH payment messages that feed Screening, sinking to Lakebase. |
| **AI/BI dashboards** | The Insights scene embeds a Lakeview dashboard deployed with the bundle. |

Each scene also deep‑links to the underlying asset (UC table, ML experiment, Genie room, Delta share),
with every link built from the app’s runtime workspace host — never a hardcoded URL.

---

## Prerequisites

- A **Databricks workspace** with **Unity Catalog** enabled and **serverless** compute available.
- The **Databricks CLI** (recent version) configured with a profile for the target workspace via U2M
  OAuth: `databricks auth login -p <profile>`.
- **`uv`** installed locally — the bundle builds the shared wheels with `uv build`.
- A **provided** UC catalog and one **provided** writable schema (the demo creates neither), plus
  permission in that workspace to create: **jobs** (incl. the RTM streaming job), **model‑serving endpoints**,
  a **SQL warehouse**, and **Lakebase** database instances. The **Databricks App** already exists and is
  bound (not created). The deploy identity needs to create tables/functions/volumes **within** the
  provided schema; it does not need `MANAGE` on the schema (see SETUP.md for the object-level grants).

## Setup & deployment

The suite is a **Databricks Asset Bundle** (`demo/databricks.yml`). A fresh workspace rebuilds the entire
demo from this repo — nothing is copied from another workspace. Run these from the `demo/` directory:

```bash
# 0. Authenticate (once) and choose a target
databricks auth login -p <profile>

# 1. Validate the bundle resolves for your target
databricks bundle validate -t <target> -p <profile>

# 2. Deploy bundle-managed resources
#    (jobs incl. the RTM streaming job, serving/transcription endpoints, SQL warehouses,
#     AI/BI dashboard, and Lakebase instances; the app is bound, not created)
databricks bundle deploy -t <target> -p <profile>

# 3. Run the setup job — DDL for all governed tables (into the provided schema, layer-prefixed),
#    ALL reference data, the risk model, wheels + app service-principal grants, and the Agent Ledger
databricks bundle run afc_demo_setup -t <target> -p <profile>

# 4. Deploy the app THROUGH the bundle so it gets its env config
databricks bundle run afc_demo_onboarding -t <target> -p <profile>

# 5. Seed the scenes + analytics (each a visible job)
databricks bundle run afc_demo_investigation_seed -t <target> -p <profile>
databricks bundle run afc_demo_reporting_seed      -t <target> -p <profile>
databricks bundle run afc_demo_ledger_demo_records -t <target> -p <profile>
databricks bundle run afc_demo_monitoring          -t <target> -p <profile>
databricks bundle run afc_insights_data_setup      -t <target> -p <profile>
databricks bundle run afc_demo_link_trace_locations -t <target> -p <profile>  # live MLflow UC traces → Agent Ledger

# 6. Get the running app URL
databricks apps get <app-name> -p <profile>   # → .url
```

**Target** (`demo/databricks.yml`):

| Target | Catalog | Schema | Use |
|---|---|---|---|
| `fins-demo` | `bank_pmt` | `anti_financial_crime_suite` (provided) | workspace provisioned by an FSI SME: one writable schema, existing app bound |

**One provided schema.** The workspace provides the catalog and a single writable schema;
the demo creates neither and cannot create more. Every logical layer folds into that one
schema with a table-name prefix (`silver_customers`, `gold_alerts`, `inv_transactions`, …),
resolved centrally by `agent_framework.schema` (`schema_mode=single`). See
**[SETUP.md](./SETUP.md)** for the resolver, the object-level grants used in the provided
schema, and the metastore-admin actions that unlock Delta Sharing / a live-trace `CREATE
TABLE` grant (both optional — the demo runs without them).

All jobs are **idempotent** and safe to re‑run between demos. For the full per‑dataset
generation, service‑principal grants, data‑reproducibility notes and teardown, see
**[SETUP.md](./SETUP.md)**.

### Teardown

```bash
# Removes bundle-managed resources (jobs, pipeline, endpoints, warehouse, dashboard, Lakebase).
# The app is provided (bound, not created) — unbind it to keep it, rather than letting destroy remove it.
databricks bundle destroy -t <target> -p <profile>

# The catalog and schema are institution-owned and are NOT dropped. To remove the demo's data, drop only
# the objects the suite created in the provided schema — all layer-prefixed (silver_, gold_, inv_, rep_,
# pg_, audit_, agent_ledger_, …): the tables, the UC functions, and the volumes.
```

---

## Repository layout

```
demo/                     the bundle + the suite app
  boot.py, onboarding/    app entrypoint and the KYC/onboarding scene
  investigation/          investigations scene (+ Genie, seed scripts)
  payment_network/        screening scene + live payment streaming job
  monitoring/             monitoring scene
  reporting/              disclosure / SAR filing scene
  agent_ledger/           agent decision ledger (FastAPI + React UI)
  dashboards/             AI/BI (Lakeview) dashboards
  notebooks/              catalog + table DDL, setup, seed notebooks
  resources/              bundle resource definitions (app, jobs, pipelines, endpoints)
data_model/               shared reference/seed data model
libs/                     shared agent framework (wheel)
modules/                  KYC / risk‑engine / monitoring / agent‑ledger components (wheels)
SETUP.md                  setup, data reproducibility, grants and teardown
```

---

## Enablement assets

- **[Pitch deck — AMER](docs/AFC-Suite-Pitch-AMER.pdf)** — the customer‑facing AFC Suite pitch.
- **[Personas — US](docs/AFC-Suite-Personas-US.pdf)** — the demo personas and how they map to the narrative.

---

## Contact & ownership

Maintained by **Databricks Field Engineering — Financial Services (FINS)**. For questions, issues, or
enhancement requests, open an issue in the
[afc‑suite repository](https://github.com/databricks-field-eng/afc-suite).

---

*Personas and entities in this demo are synthetic and illustrative; any resemblance to real people or
organisations is coincidental.*

## Data collection

To measure this demo's adoption, its apps report a usage event when a page is opened (each app of the suite), through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
