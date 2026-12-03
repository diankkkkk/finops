# AFC Suite (Anti‑Financial‑Crime Suite) — Setup

This document is a **general, reusable** setup guide for the AFC Suite demo as shipped in this repo. It describes how to deploy the Databricks Asset Bundle (DAB), generate/seed data, and run the Databricks Apps that make up the end-to-end narrative.

> Constraints for this guide:
>
> - No hard-coded catalog/schema/table paths. Use `{catalog}.{schema}` placeholders.
> - No workspace paths, app/endpoint instance names, or source file names. Files are described by **function**.
> - If something is not present in the repo, it is stated plainly.

---

## 1) What this demo is (products + use cases)

### Business use case (Banking & Payments / Anti‑Financial‑Crime)
The demo tells a continuous AFC story across the lifecycle:

- **Onboarding & KYC** (CDD/EDD intake, document parsing, screening, human review)
- **Payment screening** (real-time payment message screening)
- **Transaction monitoring** (alert generation and prioritization)
- **Investigations** (case file assembly, evidence, agentic reasoning with traceability)
- **Regulatory reporting** (SAR/STR workflow and artifacts)
- **Always-on platform layer**
  - **Risk Engine** (customer risk scoring used across modules)
  - **Agent Decision Ledger** (auditable agent steps/decisions extracted from traces)
  - **Insights** (AI/BI dashboard)

### Databricks products exercised
Grounded in the repo’s configuration and code:

- **Databricks Asset Bundles (DAB)** for deployment and orchestration
- **Databricks Apps** (FastAPI-based) for the UI/API experience
- **Unity Catalog** for governed tables, views, constraints, and masking
- **Databricks SQL Warehouse** for statement execution from jobs/apps (no notebook state dependency)
- **Lakebase (Postgres)** for app state and “live” operational tables (including synced tables)
- **Model Serving** for LLM-backed reasoning and transcription (bundle-managed resources)
- **MLflow Tracing (UC-backed)** as the source for Agent Ledger extraction
- **Genie** spaces embedded/proxied in the app (space creation is a one-time bootstrap step)
- **Structured Streaming** for the payment network real-time message generator
- **AI/BI dashboards** (Lakeview) deployed via the bundle

---

## 2) Prerequisites

### Workspace prerequisites
You need a Databricks workspace with:

- **Unity Catalog enabled**
- Ability to use **Jobs compute** and **Serverless SQL** (or equivalent)
- Permissions to create/manage bundle-managed resources (varies by workspace policy), including:
  - Jobs
  - SQL warehouses
  - Model Serving endpoints (or access to existing ones if your org pre-provisions them)
  - Lakebase instances/projects (as used by the demo)
  - Dashboards

> This repo supports a “single physical schema” mode where **all logical layers** (silver/gold/audit/etc.) are folded into one schema via table-name prefixes. Some environments may restrict schema creation; this mode exists to operate within that constraint.

### Local prerequisites
Install and configure:

- **Databricks CLI** (recent version)
- Auth configured for your workspace, e.g.:
  ```bash
  databricks auth login -p <profile>
  ```
- **uv** (used by the bundle to build Python wheels)
- Python 3 environment suitable for running small helper scripts (some steps use `python3 ...` locally)

---

## 3) Repository structure (what you will deploy)

At a high level:

- **Bundle + main demo app**: a DAB that deploys jobs, apps, endpoints, warehouses, dashboards, and Lakebase resources.
- **Data model contracts**: YAML contracts that generate DDL notebooks and an ERD viewer app.
- **Shared libraries and modules**: packaged as wheels and deployed/used by jobs/apps.

Key functional components present in the repo:

- A **data model contract system**:
  - YAML contracts define tables, constraints, views, and invariants.
  - A generator produces DDL notebooks and an ERD HTML.
  - A separate lightweight **ERD viewer Databricks App** serves the ERD and validates contracts at request time.
- A **suite demo Databricks App** (FastAPI) that mounts multiple “scenes” (onboarding, investigations, reporting, monitoring, etc.).
- A **payment network** service and streaming pipeline that writes “live” payment messages into Lakebase and/or governed tables (depending on the scene).
- An **agent ledger** service (FastAPI + prebuilt React assets) that reads ledger tables (and Lakebase synced tables) and proxies Genie.

---

## 4) Configuration model (placeholders you must decide)

The bundle is parameterized. You will need values for:

- `{catalog}`: UC catalog used for governed objects
- `{schema_mode}`: `single` or `multi`
  - `single`: all tables land in one physical schema; logical schema becomes a table-name prefix
  - `multi`: tables land in multiple UC schemas (silver/gold/reference/etc.)
- `{demo_schema}`: required when `{schema_mode}=single`
- `{dataset_schema}`: schema used by the Insights dashboard datasets to resolve unqualified names
- Genie space IDs:
  - Investigation Genie space ID (created via a one-time bootstrap script)
  - Screening Genie space ID (if used in your environment)

> The repo includes a target configuration that uses `schema_mode=single`. Your environment may differ; use placeholders and set variables accordingly.

---

## 5) Step-by-step setup from scratch

### Step 0 — Clone repo and choose a working directory
You will run DAB commands from the directory that contains the bundle configuration (the repo includes a bundle definition under the demo component).

### Step 1 — Authenticate to Databricks
```bash
databricks auth login -p <profile>
```

### Step 2 — Validate the bundle
```bash
databricks bundle validate -t <target> -p <profile>
```

### Step 3 — Deploy bundle-managed resources
This creates/updates the resources defined by the bundle (jobs, apps, endpoints, warehouses, dashboards, Lakebase resources, etc.) and builds wheel artifacts using `uv`.

```bash
databricks bundle deploy -t <target> -p <profile>
```

#### If your workspace uses an existing Databricks App
Some environments pre-create the Databricks App and require **binding** rather than creation. If so, bind the deployment to the existing app resource:

```bash
databricks bundle deployment bind <bundle-app-resource-key> <existing-app-name> -t <target> --auto-approve
```

- `<bundle-app-resource-key>` is the bundle resource key for the app (defined in bundle resources).
- `<existing-app-name>` is the already-provisioned Databricks App in the workspace.

> If your environment does not pre-provision an app, this bind step may not be needed. The repo supports both patterns depending on target configuration.

---

## 6) Create governed schema objects (DDL + constraints + views + masking)

### What happens
The demo’s governed schema is defined by **contract YAMLs** and deployed via generated DDL notebooks. The DDL process:

- Creates tables (Delta) with comments and properties (including Change Data Feed where specified)
- Reconciles additive schema changes on redeploy (fails loud on breaking drift)
- Applies FK constraints after all tables exist
- Creates derived “current-state” views
- Applies **PII masking** using UC column masks for columns marked as PII in contracts

### How to run it
The repo provides a **bundle job** that runs the full setup sequence (DDL + reference seed + additional bootstraps). Run the suite setup job:

```bash
databricks bundle run <setup-job-key> -t <target> -p <profile>
```

This job is the canonical “from scratch” initializer and is designed to be **idempotent**.

> The exact job key is defined in bundle resources. In this repo, the setup job orchestrates:
> - governed DDL deployment
> - reference/list seeding
> - risk engine registration/serving
> - app/service principal grants
> - agent ledger bootstrap (Lakebase + synced tables + optional extras like Vector Search and Genie proxying)

---

## 7) Seed the narrative datasets (scenes + analytics)

After the platform layer and schema exist, run the seed jobs that populate the demo narrative.

Run each as a bundle job (each is visible and re-runnable):

```bash
databricks bundle run <investigation-seed-job-key> -t <target> -p <profile>
databricks bundle run <reporting-seed-job-key>     -t <target> -p <profile>
databricks bundle run <ledger-demo-seed-job-key>   -t <target> -p <profile>
databricks bundle run <monitoring-job-key>         -t <target> -p <profile>
databricks bundle run <insights-setup-job-key>     -t <target> -p <profile>
```

### How seeding works (grounded in repo behavior)
- Seeds are executed via **SQL statement execution** against a SQL warehouse (not notebook state), using a shared SQL helper.
- Seeds are designed to be **idempotent** (overwrite/replace or delete-and-reinsert scoped rows).
- Investigation seeding is deterministic (the repo documents a fixed seed value for reproducibility).

---

## 8) MLflow UC trace linking (Agent Ledger integration)

### Why this exists
MLflow UC-backed tracing creates trace tables as the **caller**. If the Databricks App service principal cannot `CREATE TABLE` in the target schema, live tracing may fail to initialize tables.

### What the repo provides
A job that links MLflow experiments to UC trace locations **as the deploy identity**, creating the trace tables and then granting the app principal the ability to append.

Run:

```bash
databricks bundle run <trace-link-job-key> -t <target> -p <profile>
```

This is idempotent and skips already-linked experiments.

---

## 9) Payment screening scene (real-time payment network)

### What happens
The screening scene uses:

- A **FastAPI service** for payment network APIs
- A **Structured Streaming job** that generates payment messages continuously
- A **Lakebase (Postgres)** database for “live” payment tables (and/or mirrored governed tables depending on the pipeline)

### Setup steps in this repo
This scene includes local Python setup scripts that provision the Lakebase-side database objects and grants. These are **not** currently expressed as bundle jobs in the repo (the repo explicitly notes converting them to SDK-backed jobs would make it one-command).

Run the Lakebase provisioning scripts locally (placeholders shown):

1) Provision Lakebase database objects and tables, and configure streaming checkpoint placement:
```bash
python3 <lakebase-setup-script> \
  --profile <profile> \
  --checkpoint-catalog <catalog> \
  --schema-mode <single|multi> \
  --demo-schema <demo_schema_if_single>
```

2) Grant the payment network app principal access in Lakebase:
```bash
python3 <lakebase-grant-script> --profile <profile> --app-name <app-name>
```

3) Seed subject/reference rows used by the payment network:
```bash
python3 <payment-network-seed-script> --profile <profile>
```

4) Start the continuous streaming job:
```bash
databricks bundle run <payment-streaming-job-key> -t <target> -p <profile>
```

> Compute note (from repo): some Lakebase sync/projection steps can block for minutes during initial sync. The repo recommends running those tasks on a **classic single-node cluster** rather than serverless notebook execution to avoid “stuck kernel” termination.

---

## 10) One-time bootstraps (manual IDs you wire back)

Some assets are created once and then referenced by ID in configuration.

### Genie space creation
The repo includes a local script that creates a Genie space and prints the resulting space ID. Run it and then set the resulting ID into the bundle variable for your target, then redeploy.

Illustrative pattern:
```bash
python3 <genie-setup-script> \
  --profile <profile> \
  --catalog <catalog> \
  --warehouse-id <warehouse-id>
```

Then update your bundle variable (e.g., `investigation_genie_space_id`) and redeploy:
```bash
databricks bundle deploy -t <target> -p <profile>
```

> Genie space creation is explicitly noted as **not** being a first-class bundle resource in this repo.

### Optional: richer evidence artifacts
The repo includes an optional local generator that can replace seeded text evidence with richer formats (PDF/image/audio). This is not required for the demo to function.

---

## 11) Deploy and run the Databricks Apps

### Main suite app
Deploy the app **through the bundle** so it receives the required environment configuration (catalog/schema mode, warehouse name, endpoint names, Genie IDs, etc.):

```bash
databricks bundle run <app-deploy-job-key> -t <target> -p <profile>
```

> The repo notes that deploying an app “manually” without the bundle-provided env can cause startup failure due to missing required environment variables.

### Agent Ledger app
The repo includes a separate app for the Agent Ledger experience (FastAPI backend serving prebuilt React assets). It reads from Lakebase synced tables and proxies Genie.

If your bundle deploy includes it, it will be deployed/updated as part of `bundle deploy` and/or via a bundle run step depending on resource definitions.

### ERD viewer app (data model)
The repo includes a lightweight Databricks App that:
- regenerates the ERD HTML from contracts on each request
- exposes a `/health` endpoint that validates contracts and reports table counts

If deployed in your environment, it can be used to validate the contract-driven schema visually.

---

## 12) Verify the demo is working

Recommended checks:

1) **Jobs**
- Setup job succeeded (DDL + reference seed + bootstraps)
- Seed jobs succeeded (investigation/reporting/monitoring/insights)
- Streaming job is running (if using payment screening scene)

2) **Unity Catalog**
- Tables and views exist under `{catalog}.{schema}` (or multiple schemas if `schema_mode=multi`)
- PII masks applied (columns marked PII in contracts)

3) **Apps**
- Main suite app loads and scenes render
- Agent Ledger app loads and can query ledger tables
- Genie panels work (only if Genie spaces were created and IDs configured)

4) **Tracing → Ledger**
- UC trace tables exist (created by trace-link job or by an identity with create privileges)
- Ledger extraction jobs populate ledger tables from traces (where applicable)

---

## 13) Data sourcing & (re)generation

### What is synthetic vs. what is “platform config”
Grounded in the repo’s documentation:

- **Governed schema (tables/views/constraints/masks)**: generated from contracts and deployed via DDL notebooks.
- **Reference/config tables** (typologies, risk factor weights, controls quality, country risk, policies, etc.): seeded by setup steps in this repo.
- **Narrative datasets** (customers, cases, alerts, SARs, insights metrics, etc.): seeded by bundle jobs in this repo.
- **Payment messages**: generated continuously by a Structured Streaming pipeline.
- **Agent Ledger**:
  - Can be seeded with demo backlog records
  - Can also be populated from **live MLflow traces** once tracing is linked and the app generates traffic

### How to regenerate everything
Re-run the setup and seed jobs. The repo is designed so these are safe to re-run:

```bash
databricks bundle run <setup-job-key> -t <target> -p <profile>

databricks bundle run <investigation-seed-job-key> -t <target> -p <profile>
databricks bundle run <reporting-seed-job-key>     -t <target> -p <profile>
databricks bundle run <ledger-demo-seed-job-key>   -t <target> -p <profile>
databricks bundle run <monitoring-job-key>         -t <target> -p <profile>
databricks bundle run <insights-setup-job-key>     -t <target> -p <profile>
```

If you rely on live tracing, also re-run:
```bash
databricks bundle run <trace-link-job-key> -t <target> -p <profile>
```

---

## 14) Teardown

### Remove bundle-managed resources
```bash
databricks bundle destroy -t <target> -p <profile>
```

If your environment uses a **bound existing app**, unbind it instead of destroying it (pattern):
```bash
databricks bundle deployment unbind <bundle-app-resource-key> -t <target> -p <profile>
```

### Remove data objects (optional)
The repo’s guidance is to **not** drop institution-owned catalogs/schemas. Instead, drop only the objects created by the demo within the provided schema(s).

Use your environment’s governance policies and remove objects under `{catalog}.{schema}` that were created by the demo (tables, functions, volumes, etc.).

---

## 15) What is *not* in this repo (explicit)

- A fully bundle-managed, one-command setup for the payment network Lakebase provisioning scripts. The repo currently uses local Python scripts for that portion.
- A first-class DAB resource for creating Genie spaces. Genie space creation is handled via a local script and then configured via variables.

---

## Appendix: Common command patterns (placeholders)

### DAB lifecycle
```bash
databricks bundle validate -t <target> -p <profile>
databricks bundle deploy   -t <target> -p <profile>
databricks bundle run      <job-key> -t <target> -p <profile>
databricks bundle destroy  -t <target> -p <profile>
```

### App URL lookup (pattern)
If you need the URL for a deployed Databricks App, use the CLI command appropriate for your Databricks CLI version to retrieve app metadata and read the `url` field.

(Exact command syntax can vary by CLI version and workspace configuration.)

---

If you want this SETUP.md adapted into a **copy/paste runbook** for a specific target (while still keeping placeholders and avoiding instance names), share the bundle resource keys for the jobs/apps in your environment (from `databricks bundle summary` output) and I’ll map the placeholders to those keys without introducing workspace-specific names.