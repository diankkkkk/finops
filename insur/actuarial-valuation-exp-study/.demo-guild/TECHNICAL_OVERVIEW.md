# Technical Overview: Actuarial Valuation & Experience Study

## Table of Contents

1. [Business Context](#1-business-context)
2. [Solution Summary](#2-solution-summary)
3. [Databricks Products Used](#3-databricks-products-used)
4. [Architecture](#4-architecture)
5. [Data Model & Medallion Flow](#5-data-model--medallion-flow)
6. [Component Deep-Dives](#6-component-deep-dives)
   - 6.1 [Lakeflow / Serverless Jobs — VA Valuation Pipeline](#61-lakeflow--serverless-jobs--va-valuation-pipeline)
   - 6.2 [Unity Catalog & Volumes](#62-unity-catalog--volumes)
   - 6.3 [AI/BI Dashboards (Lakeview)](#63-aibi-dashboards-lakeview)
   - 6.4 [Genie (Data Assistant)](#64-genie-data-assistant)
   - 6.5 [Knowledge Assistants](#65-knowledge-assistants)
   - 6.6 [Multi-Agent Supervisors (Augmented Actuary)](#66-multi-agent-supervisors-augmented-actuary)
   - 6.7 [Model Serving](#67-model-serving)
   - 6.8 [Databricks Apps (Flask)](#68-databricks-apps-flask)
   - 6.9 [MLflow](#69-mlflow)
7. [Governance & Security Model](#7-governance--security-model)
8. [Deployment — Databricks Asset Bundle](#8-deployment--databricks-asset-bundle)
9. [Prerequisites](#9-prerequisites)
10. [Setup & Teardown](#10-setup--teardown)

---

## 1. Business Context

Insurance actuaries running principle-based / stochastic reserves face three recurring pain points:

| Pain | Root cause |
|---|---|
| **Slow, manual close** | Projection output lands as flat files; aggregation and exhibit-building are manual, spreadsheet-driven steps |
| **Questions queue behind the valuation team** | Ad-hoc queries ("which product drove the reserve change?") require an actuary who knows where the files are |
| **Management adjustments live in email** | Top-side payoff adjustments and LTC assumption changes are agreed outside any system, so the audit trail is reconstructed after the fact |

The demo addresses all three for two product lines:

- **Variable Annuity (VA) valuation** — a synthetic block of ~9,550 in-force contracts projected across 1,000 real-world economic scenarios × 361 monthly time steps (≈ 3.4 billion projected payoff cells, ~17 GB of raw output per cycle).
- **Long-Term Care (LTC) experience study** — incidence and claim-termination experience used for assumption setting.

All data is synthetic. The VA block is derived from the public Gan & Valdez (2017) dataset.

---

## 2. Solution Summary

The demo takes raw projection output (CSV flat files) all the way to a reviewed, approved reserve — and lets actuaries interrogate the results in natural language — entirely on Databricks:

| Pain | Demo capability | Databricks product |
|---|---|---|
| Slow, manual close | File-arrival–triggered serverless job builds all reserve tables with no manual hand-offs; year-end branch runs only when `month = 12` | Lakeflow / Serverless Jobs |
| Questions queue behind actuaries | **Data Assistant** (Genie) and **Augmented Actuary** (multi-agent supervisor) answer natural-language questions against governed tables and guideline documents | Genie, Knowledge Assistants, Multi-Agent Supervisors, Model Serving |
| Adjustments in email | **Approval** pages capture per-product payoff adjustments (VA) and full assumption tables (LTC) with a timestamped change log | Databricks Apps |

---

## 3. Databricks Products Used

| Product | Role in this demo |
|---|---|
| **Lakeflow / Serverless Jobs** | Orchestrates the end-to-end VA valuation pipeline; file-arrival trigger; conditional year-end branch |
| **Unity Catalog** | Single governance layer for all tables, volumes, and AI assets; service-principal–based access control |
| **Unity Catalog Volumes** | Stores raw source CSVs (`raw_data`), app configuration (`app_config`), and PDF knowledge documents |
| **Delta Lake** | Storage format for all managed tables; enables time-travel (used in the claim-report notebook) |
| **AI/BI Dashboards (Lakeview)** | Two pre-built dashboards — VA projections and LTC incidence — embedded in the app |
| **Genie** | Natural-language data assistant over VA and LTC tables; two Genie spaces, one per product line |
| **Knowledge Assistants** | RAG over PDF guideline documents (VA valuation guidelines; LTC experience study references) |
| **Multi-Agent Supervisors** | Supervisor agent combining a Genie space + Knowledge Assistant per product line; exposed as a Model Serving endpoint |
| **Model Serving** | Hosts the multi-agent supervisor endpoints; also hosts the foundation LLM used to summarise Genie answers |
| **Databricks Apps** | Hosts the Flask web application; runs as its own service principal; no per-user table grants required |
| **MLflow** | Client library used by the app to call Model Serving endpoints (`mlflow.deployments.get_deploy_client`) |
| **Databricks Asset Bundle (DAB)** | Packages and deploys all resources (jobs, dashboards, app) as a single versioned unit |
| **SQL Warehouse (Serverless)** | Executes dashboard queries and Genie space queries |

> **Note:** Vector Search is **not** used in this demo. The Knowledge Assistants index PDF documents directly via the Knowledge Assistant API; there is no explicit Vector Search index resource defined in the bundle.

---

## 4. Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│  Unity Catalog                                                                      │
│                                                                                     │
│  {catalog}.{schema}                                                                 │
│  ┌──────────────────┐  ┌──────────────────────────────────────────────────────────┐ │
│  │  Volumes          │  │  Managed Delta Tables                                    │ │
│  │  ─────────────── │  │  ──────────────────────────────────────────────────────  │ │
│  │  raw_data/        │  │  BRONZE (raw loads)                                      │ │
│  │   ├ inforce CSV   │  │    va_inforce, va_fund_fee, va_fund_map, va_products      │ │
│  │   ├ scenario CSVs │  │    va_payoff_seriatim, va_disc_fac                        │ │
│  │   ├ payoff CSVs   │  │    va_scenarios_cumulative                                │ │
│  │   ├ va_docs/ PDFs │  │    ltc_incidence_w_comment, ltc_termination_w_comment     │ │
│  │   └ ltc_docs/ PDFs│  │                                                          │ │
│  │                   │  │  SILVER (transformed)                                    │ │
│  │  app_config/      │  │    va_disc_fac_long, va_pv_seriatim_long                  │ │
│  │   └ agents.json   │  │                                                          │ │
│  └──────────────────┘  │  GOLD (aggregated / reserve outputs)                     │ │
│                         │    va_pv_seriatim  (pivoted by scenario)                  │ │
│                         │    [monthly / annual reserve exhibits — simulated]        │ │
│                         └──────────────────────────────────────────────────────────┘ │
└──────────────────────────────────┬──────────────────────────────────────────────────┘
                                   │ reads / writes
          ┌────────────────────────▼────────────────────────────────────────────────┐
          │  Lakeflow — VA_Valuation Job (Serverless)                               │
          │                                                                         │
          │  file-arrival trigger on raw_data volume                                │
          │                                                                         │
          │  ┌──────────────┐  ┌──────────────────┐  ┌──────────────────────────┐  │
          │  │Load_claim_data│  │Load_inforce_data  │  │Load_scenarios_projections│  │
          │  └──────┬───────┘  └────────┬──────────┘  └────────────┬─────────────┘  │
          │         │                   │                           │               │
          │         │           ┌───────▼──────────┐               │               │
          │         │           │Load_product_mapping│              │               │
          │         │           └───────┬──────────┘               │               │
          │         │                   │                           │               │
          │  ┌──────▼───────────────────▼───────────────────────────▼────────────┐  │
          │  │                    Claim_report                                    │  │
          │  └──────────────────────────────────────────────────────────────────┘  │
          │                                                                         │
          │  ┌──────────────────────────────────────────────────────────────────┐  │
          │  │              Process_seriatim_projection                          │  │
          │  │  (discount factors × payoffs → present values, long & wide)      │  │
          │  └──────────────────────────┬───────────────────────────────────────┘  │
          │                             │                                           │
          │              ┌──────────────▼──────────────┐                           │
          │              │       is_year_end?            │                          │
          │              │  (month == 12 condition task) │                          │
          │              └──────┬───────────────┬────────┘                          │
          │                  true│               │false                             │
          │         ┌────────────▼──┐    ┌───────▼──────────────┐                  │
          │         │Annual_reserve │    │Monthly_reserve_reports│                  │
          │         │_exhibits      │    └───────────────────────┘                  │
          │         └───────────────┘                                               │
          └─────────────────────────────────────────────────────────────────────────┘

          ┌─────────────────────────────────────────────────────────────────────────┐
          │  AI Layer (created by demo_setup / agents script)                       │
          │                                                                         │
          │  Genie Space (VA)  ◄──────────────────────────────────────────────────┐ │
          │  Genie Space (LTC) ◄──────────────────────────────────────────────────┤ │
          │                                                                        │ │
          │  Knowledge Assistant (VA)  ← indexes va_docs/ PDFs in UC Volume       │ │
          │  Knowledge Assistant (LTC) ← indexes ltc_docs/ PDFs in UC Volume      │ │
          │                                                                        │ │
          │  Multi-Agent Supervisor (VA)  = Genie(VA)  + KA(VA)  → Model Serving  │ │
          │  Multi-Agent Supervisor (LTC) = Genie(LTC) + KA(LTC) → Model Serving  │ │
          │                                                                        │ │
          │  Foundation LLM endpoint (summarisation)  ─────────────────────────── │ │
          └────────────────────────────────────────────────────────────────────────┘
                                         │ REST / SDK calls
          ┌──────────────────────────────▼──────────────────────────────────────────┐
          │  Databricks App (Flask, service principal)                               │
          │                                                                          │
          │  /analytics          → embedded AI/BI Dashboard (VA or LTC)             │
          │  /augmented_actuary  → Multi-Agent Supervisor via Model Serving          │
          │  /genie (link)       → Genie Space (opens in workspace tab)              │
          │  /approval           → VA payoff adjustment + review log                 │
          │  /approval_ltc       → LTC assumption review + change log                │
          └──────────────────────────────────────────────────────────────────────────┘
                                         ▲
                                  browser (viewer's own OAuth)
```

---

## 5. Data Model & Medallion Flow

The pipeline follows a logical medallion pattern within a single Unity Catalog schema. There is no explicit "bronze/silver/gold" naming convention in the table names, but the layers are functionally distinct:

### Bronze — Raw Loads

These tables are written directly from source files with minimal transformation (date parsing, column renaming, type casting):

| Logical content | Notes |
|---|---|
| In-force contract records | 9,550 contracts; dates converted from Excel serial integers; fund values and fund fees split into separate tables |
| Fund-to-asset-class mapping | Maps 10 fund numbers to 5 asset classes (Large Cap Equity, Small Cap Equity, International Equity, Fixed Income, Money Market) |
| Product / rider lookup | Derived from the in-force distinct product types; GMDB/GMIB/GMMB/GMWB flags added |
| Seriatim rider payoffs | Monthly payoffs per contract per scenario (10 CSV files, ~17 GB, appended into one Delta table) |
| Discount factors (wide) | One row per scenario, one column per monthly time step (T0–T360) |
| Economic scenarios | 1,000 real-world paths × 361 months × 5 asset classes; cumulative returns computed during load |
| LTC incidence experience | Loaded from Parquet; claim counts and exposures by demographic and product segment |
| LTC claim termination experience | Loaded from Parquet; deaths, recoveries, benefit expiries, other terminations |

### Silver — Transformed

| Logical content | Notes |
|---|---|
| Discount factors (long / normalised) | Wide discount-factor table unpivoted to `(Month, DiscFactor)` for dashboard and Genie use |
| Present values (long) | Seriatim payoffs multiplied by discount factors, summed to `sumPV` per `(recordID, rwpath)` |

### Gold — Aggregated / Reserve Outputs

| Logical content | Notes |
|---|---|
| Present values (wide / pivoted) | Long PV table pivoted so each scenario is a column; one row per contract — the primary reserve input |
| Monthly reserve reports | Simulated in the demo (placeholder notebook with a sleep); represents the month-end reserve exhibit |
| Annual reserve exhibits | Simulated in the demo (placeholder notebook with a sleep); runs only when `month = 12` |

> **Note:** The monthly and annual reserve exhibit notebooks in the repo are placeholder stubs (they simulate processing time with a sleep). The demo's narrative value is in the pipeline orchestration and the AI layer, not in the exhibit computation itself.

---

## 6. Component Deep-Dives

### 6.1 Lakeflow / Serverless Jobs — VA Valuation Pipeline

**Job definition:** Declared in the bundle as a serverless job with a **file-arrival trigger** watching the `raw_data` Unity Catalog volume. When new files land (e.g., fresh projection output from a vendor engine), the job starts automatically after a configurable quiet period.

**Task graph:**

```
Load_claim_data ──────────────────────────────────────────────────────┐
Load_inforce_data ──► Load_product_mapping ──► Claim_report ◄─────────┘
Load_scenarios_projections ──────────────────────────────────────────────┐
Load_inforce_data ──────────────────────────────────────────────────────►│
                                                                          ▼
                                                         Process_seriatim_projection
                                                                          │
                                                               is_year_end? (condition task)
                                                              true │        │ false
                                                    Annual_reserve_exhibits  Monthly_reserve_reports
```

**Key design choices:**

- **Condition task** (`is_year_end`): A native Databricks condition task compares the `month` job parameter to `"12"`. The year-end branch (`Annual_reserve_exhibits`) runs only when true; the month-end branch (`Monthly_reserve_reports`) runs otherwise. No custom branching logic is needed in notebook code.
- **Serverless compute**: All tasks run on serverless jobs compute; no cluster configuration is required.
- **Parameterised**: `catalog`, `schema`, `year`, and `month` are job parameters with defaults set in the bundle; they can be overridden at run time (e.g., `--params month=12` for a year-end run).
- **Re-runnable**: The inforce and payoff load notebooks use `DELETE` + `append` or `overwrite` patterns so the job is safe to re-run.
- **Time travel**: The claim-report notebook reads the in-force table `VERSION AS OF 0` to demonstrate Delta Lake time travel.

**Notebooks / tasks by function:**

| Task | Function |
|---|---|
| Claims data retrieval | Simulates retrieval of claims data (placeholder in demo) |
| In-force data loader | Reads the in-force CSV; parses dates; splits fund values and fund fees; writes two Delta tables |
| Product mapping loader | Reads the fund-map CSV; derives the product/rider lookup table from distinct product types in the in-force table |
| Claim report | Demonstrates a query against the in-force table with time travel; appends a product-type slice |
| Scenarios loader | Reads five asset-class return CSVs; computes cumulative returns month-by-month; melts to long format; appends to the scenarios table |
| Seriatim projection transformer | Joins payoffs × discount factors; computes per-contract per-scenario present values; writes long and wide PV tables; also writes the long discount-factor table |
| Annual reserve exhibits | Placeholder (simulates year-end exhibit generation) |
| Monthly reserve reports | Placeholder (simulates month-end report generation) |

### 6.2 Unity Catalog & Volumes

All demo assets live in a single `{catalog}.{schema}`:

- **Managed Delta tables** — all VA and LTC tables described above.
- **`raw_data` volume** — receives the source CSVs copied from `source_data_path` during setup; also serves as the file-arrival trigger target for the VA Valuation job.
- **`source_data` volume** (pre-existing, not created by the bundle) — holds the original source files including PDF documents for the Knowledge Assistants. Teardown never touches this volume.
- **`app_config` volume** — created by the agents setup script; holds `agents.json`, which maps Genie space IDs and supervisor endpoint names so the app can discover them at runtime without hard-coded IDs.

Unity Catalog enforces all access control. The app's service principal is granted `USE CATALOG`, `USE SCHEMA`, `SELECT`, and `READ VOLUME` on the demo schema. Dashboard viewers query with the publisher's embedded credentials (no per-viewer table grants needed). Genie spaces, Knowledge Assistants, and supervisor endpoints each have explicit `CAN_RUN` / `CAN_QUERY` grants for the app service principal.

### 6.3 AI/BI Dashboards (Lakeview)

Two dashboards are defined as `.lvdash.json` files and deployed by the bundle:

| Dashboard | Content |
|---|---|
| **VA Projections** | In-force portfolio overview (account value by product, fund, asset class; policy count; GB/GMWB base); scenario fan charts and distribution statistics; CTE-75/90/95 reserve by product type; present-value distribution |
| **LTC Incidence** | Base incidence rates by age and gender; actual-to-expected (A/E) ratios by calendar year, policy year, and other rating factors; dynamic factor split (user selects the variable) |

Both dashboards are:
- Pointed at the demo schema via `dataset_catalog` / `dataset_schema` in the bundle.
- Published with `embed_credentials: true` so they can be embedded in the Flask app without per-viewer table grants.
- Shared with all workspace users (`CAN_RUN`).
- Embedded in the app's Analytics page via an `<iframe>` using the workspace embed URL.

The LTC dashboard uses parameterised SQL with `IDENTIFIER()` to allow the user to switch claim type (NH / ALF / HHC) and the split variable dynamically.

### 6.4 Genie (Data Assistant)

Two Genie spaces are created by the agents setup script, one per product line:

| Space | Tables covered | Sample questions |
|---|---|---|
| **VA Valuation** | All VA tables (in-force, fund map, products, payoffs, discount factors, scenarios, PV tables) | "What are the similarities among the worst scenarios for GMWB policies?", "How does fund value distribution vary by product type?" |
| **LTC Experience Study** | LTC incidence and termination tables | "What's the incidence rate and termination rate by incurred age bucket?", "Help me set incidence assumptions leveraging key demographic and product features" |

Each Genie space is configured with:
- **Text instructions** — domain-specific rules (e.g., "define incidence rate as claim count over total exposure", "the worst scenario is defined as having the highest present value of payoff").
- **Example question/SQL pairs** — seed the space with correct SQL patterns for common actuarial queries.
- **Benchmark questions** — used to evaluate Genie answer quality.
- **Column-level configuration** — format assistance and entity matching enabled per column.

The Genie spaces are linked from the app's sidebar (open in a new workspace tab) and are also used as tools by the multi-agent supervisors.

### 6.5 Knowledge Assistants

Two Knowledge Assistants are created, one per product line:

| Assistant | Document source | Instructions |
|---|---|---|
| **VA Knowledge Assistant** | VA valuation guideline PDFs in the `va_docs/` folder of the source data volume | General VA valuation guidance |
| **LTC Knowledge Assistant** | LTC experience study reference PDFs in the `ltc_docs/` folder | Warns if questions are about non-LTC products |

Each Knowledge Assistant has one knowledge source of type `files`, pointing to the relevant subfolder of the Unity Catalog volume. The setup script triggers a sync after creating or updating the source.

> **Note:** The Knowledge Assistants use the Databricks Knowledge Assistant API to index documents. There is no explicit Databricks Vector Search index resource in the bundle; indexing is managed internally by the Knowledge Assistant service.

### 6.6 Multi-Agent Supervisors (Augmented Actuary)

Two multi-agent supervisors are created, one per product line. Each supervisor combines:

- A **Genie space tool** (structured data queries against the VA or LTC tables)
- A **Knowledge Assistant tool** (unstructured document retrieval from guideline PDFs)

The supervisor routes each user question to the appropriate tool (or both) and synthesises a response. Each supervisor is automatically provisioned as a **Model Serving endpoint** by the platform.

The app's "Augmented Actuary Experience" page calls the supervisor endpoint via the MLflow deployments client. The endpoint supports both `chat/completions` (ChatModel / ChatAgent) and `agent/v1/responses` (ResponsesAgent) formats; the app detects the task type at runtime and uses the appropriate request/response format.

Suggested questions for the VA supervisor:
- "How many economic scenarios are used to calculate rider payoff and is that sufficient for VA valuation?"
- "What's the worst scenario in my projection for policies with GMWB, and is that reasonable based on asset returns?"

Suggested questions for the LTC supervisor:
- "What's my incidence rate by elimination period and is that consistent with industry experience?"
- "Using standard industry definition, is my incidence data credible by age and gender?"

The app also surfaces a link to the Databricks Playground pre-loaded with the supervisor endpoint, which is recommended for live demos because it shows the full agent reasoning trace.

### 6.7 Model Serving

Model Serving is used in two ways:

1. **Multi-agent supervisor endpoints** — automatically provisioned when each supervisor is created; the app queries them via the MLflow deployments client. The app service principal is granted `CAN_QUERY` on each supervisor endpoint.
2. **Foundation LLM endpoint** — a foundation model endpoint (a Meta Llama model, as an illustrative example) is used by the app to summarise raw Genie query results into natural-language answers before returning them to the browser. The app service principal is granted `CAN_QUERY` on this endpoint by the bundle at deploy time.

The app's model serving utility module handles both `chat/completions` and `agent/v1/responses` endpoint formats, including streaming variants, and supports submitting thumbs-up/thumbs-down feedback to endpoints that expose a feedback served entity.

### 6.8 Databricks Apps (Flask)

The web application is a Flask app deployed as a Databricks App. It runs as its own dedicated service principal (provisioned automatically by the bundle).

**Pages / routes:**

| Route | Function |
|---|---|
| `/` or `/analytics` | Embeds the AI/BI dashboard (VA or LTC, selected via query parameter) |
| `/augmented_actuary` | Chat interface backed by the multi-agent supervisor endpoint; includes suggested questions and a Playground link |
| `/genie` | Redirect link to the Genie space in the workspace (opens in a new tab) |
| `/approval` | VA payoff approval form: shows modelled payoffs by product type, accepts per-product adjustments and comments, records action (Approve/Reject) and reviewer identity in a session-level review log |
| `/approval_ltc` | LTC assumption approval form: shows existing vs. actual vs. proposed base incidence rates (by age/gender), selection factors, morbidity improvement, and marital status adjustments; records changes in a session-level change log |

**Authentication:** The app reads the viewer's identity from the `X-Forwarded-Email` / `X-Forwarded-Preferred-Username` headers injected by the Databricks Apps proxy. No separate login is required.

**Resource discovery:** Genie space IDs and supervisor endpoint names are written to a JSON file in a Unity Catalog volume by the agents setup script. The app reads this file at startup via the Databricks SDK. Environment variables (set in the bundle's app resource definition) override the file for dashboard IDs and the LLM endpoint name.

**Dependencies:** Flask, Databricks SDK, MLflow, pandas, requests, python-dotenv.

### 6.9 MLflow

MLflow is used as the **deployment client** for calling Model Serving endpoints from the app (`mlflow.deployments.get_deploy_client("databricks")`). It is not used for experiment tracking or model registration in this demo. The app sets `MLFLOW_HTTP_REQUEST_TIMEOUT` and `MLFLOW_DEPLOYMENT_PREDICT_TIMEOUT` to accommodate the latency of multi-agent supervisor calls.

---

## 7. Governance & Security Model

```
Principal                  Granted by          Permissions
─────────────────────────  ──────────────────  ──────────────────────────────────────────────
App service principal      demo_setup job      USE CATALOG, USE SCHEMA, SELECT, READ VOLUME
                                               on the demo catalog/schema
App service principal      agents setup step   CAN_USE on the SQL warehouse
                                               CAN_RUN on each Genie space
                                               CAN_QUERY on each Knowledge Assistant
                                               CAN_QUERY on each supervisor endpoint
App service principal      bundle deploy       CAN_QUERY on the LLM foundation model endpoint
Dashboard viewers          bundle deploy       CAN_RUN on both dashboards (all workspace users)
                                               Embedded credentials: viewers query with
                                               publisher's credentials — no table grants needed
```

- The catalog and schema are typically pre-provisioned (e.g., by the FINS Demo Gateway). If setup creates them, it tags them with a marker comment so teardown can drop them; pre-existing objects are left alone.
- Teardown revokes all grants and drops all demo-created tables, volumes, Genie spaces, Knowledge Assistants, and supervisor endpoints. The `source_data` volume is never touched by teardown.

---

## 8. Deployment — Databricks Asset Bundle

The entire demo is packaged as a **Databricks Asset Bundle (DAB)**. The bundle defines:

| Resource type | What is defined |
|---|---|
| Jobs | VA Valuation pipeline job; demo_setup job; demo_teardown job |
| Dashboards | VA projections dashboard; LTC incidence dashboard |
| App | Flask actuarial app (source code path, environment variables, service principal permissions) |

**Bundle variables** (all overridable via `--var` at deploy time):

| Variable | Purpose |
|---|---|
| `catalog` | Unity Catalog catalog for all demo assets |
| `schema` | Schema within the catalog |
| `source_data_path` | UC volume path holding the original source files (not touched by teardown) |
| `name_prefix` | Prefix for Genie spaces, Knowledge Assistants, and supervisors (ensures workspace-unique names) |
| `warehouse_id` | SQL warehouse for dashboards and Genie spaces (looked up by name if not specified) |
| `llm_endpoint` | Foundation model endpoint for summarisation |

**Targets:** `dev` (default; prefixes resources with `[dev <username>]`, pauses triggers) and `prod`.

**Genie spaces, Knowledge Assistants, and supervisors** are not bundle resource types; they are created by the `demo_setup` job's agents step using the Databricks SDK and REST APIs. Their IDs are written to the `app_config` volume so the app can discover them without hard-coded values.

---

## 9. Prerequisites

The following must exist **before** running `bundle deploy`:

1. **Databricks CLI** with bundle support, authenticated to the target workspace (`databricks auth login --host <workspace-url> --profile <profile>`).

2. **Unity Catalog catalog and schema** with write access. The FINS Demo Gateway provisions these; pass `--var catalog=<catalog> --var schema=<schema>` if not using the defaults.

3. **Serverless jobs compute** enabled in the workspace.

4. **Source data** uploaded once to a Unity Catalog volume at `source_data_path` (default: `/Volumes/{catalog}/{schema}/source_data`). Expected layout:

   ```
   source_data/
   ├── inforce_9550.csv
   ├── FundMap.csv
   ├── FixedIncome.csv, IntlEquity.csv, LargeCapEquity.csv, Money.csv, SmallCapEquity.csv
   ├── payoff_pol1_pol1000.csv … payoff_pol9001_pol9550.csv   (10 files, ~17 GB total)
   ├── ltc/
   │   ├── ltc_incidence_w_comment/      (Parquet)
   │   └── ltc_termination_w_comment/    (Parquet)
   ├── va_docs/                          (PDFs for the VA Knowledge Assistant)
   └── ltc_docs/                         (PDFs for the LTC Knowledge Assistant)
   ```

   The Knowledge Assistants index `va_docs/` and `ltc_docs/` in place, so `source_data_path` **must** be a Unity Catalog volume path (not a DBFS or workspace path).

5. **A SQL warehouse** accessible to the deploying user. The bundle looks up a warehouse named `Serverless Starter Warehouse` by default; override with `--var warehouse_id=<id>`.

6. **A foundation model serving endpoint** for LLM summarisation. The bundle defaults to a Meta Llama model endpoint (as an illustrative example); override with `--var llm_endpoint=<endpoint-name>`.

---

## 10. Setup & Teardown

### One-command setup (safe to re-run)

```bash
bash setup/setup.sh -t dev -p <profile>
# Pass additional bundle vars as needed, e.g.:
# bash setup/setup.sh -t dev -p <profile> --var catalog=<catalog> --var schema=<schema>
```

This script:
1. Validates the bundle.
2. Deploys the bundle (jobs, dashboards, app).
3. Runs the `demo_setup` job, which:
   - Creates the schema and `raw_data` volume (if not pre-existing).
   - Copies source CSVs into the `raw_data` volume.
   - Loads LTC Parquet tables.
   - Grants the app service principal read access to the schema.
   - Runs the `VA_Valuation` job to build all VA tables.
   - Creates Genie spaces, Knowledge Assistants, and multi-agent supervisors.
   - Grants the app service principal access to all AI assets.
   - Writes `app_config/agents.json`.
4. Starts the Databricks App.

### Step-by-step

```bash
# 1. Validate
databricks bundle validate -t dev --profile <profile>

# 2. Deploy resources
databricks bundle deploy -t dev --profile <profile>

# 3. Run setup (data + AI assets)
databricks bundle run demo_setup -t dev --profile <profile>

# 4. Start the app
databricks bundle run actuarial_app -t dev --profile <profile>

# 5. Re-run valuation for a specific month (e.g., year-end)
databricks bundle run VA_Valuation -t dev --profile <profile> --params month=12
```

### One-command teardown (safe to re-run)

```bash
bash setup/teardown.sh -t dev -p <profile>
```

This script:
1. Runs the `demo_teardown` job, which deletes supervisors, Knowledge Assistants, and Genie spaces; drops all demo tables and volumes; revokes app grants; drops the schema/catalog only if setup created them.
2. Destroys the bundle (removes jobs, dashboards, and the app).

The `source_data` volume and any pre-provisioned schema are never touched by teardown. Running teardown followed by setup rebuilds the demo from scratch.