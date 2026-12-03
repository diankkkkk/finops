# Actuarial Valuation & Experience Study — Setup Guide

## Overview

This demo takes a variable annuity (VA) block from raw policy and scenario files to a reviewed, approved reserve on Databricks, then lets actuaries interrogate the results in natural language. A companion long-term care (LTC) experience study shows the same pattern for assumption setting. Everything ships as a single [Databricks Asset Bundle (DAB)](https://docs.databricks.com/dev-tools/bundles/index.html).

**Databricks products used:** Unity Catalog, Delta Lake, Serverless Jobs, AI/BI Dashboards, Genie (Data Assistant), Knowledge Assistants, Multi-Agent Supervisors (Mosaic AI), Model Serving, Databricks Apps, Databricks Asset Bundles.

**Audience:** Chief actuary / valuation & financial reporting actuaries, actuarial modernization leads.

---

## Architecture Summary

```
 Unity Catalog Volume (raw_data)
   ↓ file arrival trigger
 VA_Valuation Job (Serverless)
   Load inforce → Load product mapping → Load scenarios → Process seriatim projections
                                                              ↓
                                                    is_year_end? (month == 12)
                                                    ├─ true  → Annual reserve exhibits
                                                    └─ false → Monthly reserve reports
   Load claims data → Claim report

 Unity Catalog ({catalog}.{schema})
   va_inforce, va_fund_map, va_products, va_fund_fee
   va_scenarios_cumulative
   va_payoff_seriatim, va_disc_fac, va_disc_fac_long
   va_pv_seriatim, va_pv_seriatim_long
   ltc_incidence_w_comment, ltc_termination_w_comment

 Actuarial App (Databricks App — Flask, runs as its own service principal)
   ├── Analytics         — embedded AI/BI dashboards (VA projections, LTC incidence)
   ├── Data Assistant    — Genie spaces over VA and LTC tables
   ├── Augmented Actuary — multi-agent supervisors (Genie space + Knowledge Assistant)
   └── Approval          — adjustment / assumption review with change log
```

---

## Prerequisites

The following must exist **before** running any bundle commands. The bundle does not create them.

### 1. Databricks CLI

Install the Databricks CLI with bundle support and authenticate against your target workspace:

```bash
databricks auth login --host <workspace-url> --profile <profile>
```

### 2. Unity Catalog catalog and schema

You need write access to a Unity Catalog catalog and schema. If you are using the FINS Demo Gateway, use the catalog and schema it provisioned. Pass them as bundle variables (see [Deploy](#deploy) below).

### 3. SQL Warehouse

An existing SQL warehouse is required for the AI/BI dashboards and Genie spaces. By default the bundle looks up a warehouse named `Serverless Starter Warehouse`. To use a different warehouse, pass `--var warehouse_id=<id>` to every bundle command.

### 4. Source data uploaded to a Unity Catalog volume

The source data must be present at `source_data_path` (default: `/Volumes/{catalog}/{schema}/source_data`) **before** running setup. This location is never touched by teardown.

Upload the following layout once:

```
source_data/
├── inforce_9550.csv                        # 9,550 VA contracts (Gan & Valdez 2017 synthetic dataset)
├── FundMap.csv                             # Fund-to-asset-class mapping
├── FixedIncome.csv                         # 1,000 real-world scenarios × 361 months
├── IntlEquity.csv
├── LargeCapEquity.csv
├── Money.csv
├── SmallCapEquity.csv
├── payoff_pol1_pol1000.csv                 # Seriatim rider payoffs — 10 files covering all 9,550 contracts
├── payoff_pol1001_pol2000.csv
├── payoff_pol2001_pol3000.csv
├── payoff_pol3001_pol4000.csv
├── payoff_pol4001_pol5000.csv
├── payoff_pol5001_pol6000.csv
├── payoff_pol6001_pol7000.csv
├── payoff_pol7001_pol8000.csv
├── payoff_pol8001_pol9000.csv
├── payoff_pol9001_pol9550.csv
├── ltc/
│   ├── ltc_incidence_w_comment/            # Parquet — LTC incidence experience
│   └── ltc_termination_w_comment/          # Parquet — LTC claim termination experience
├── va_docs/                                # PDFs indexed by the VA Knowledge Assistant
│   ├── (VA valuation guidelines — 4 PDFs)
└── ltc_docs/                               # PDFs indexed by the LTC Knowledge Assistant
    └── (LTC experience study references — 5 PDFs)
```

> **Note on data:** All data is synthetic. The VA block is the public synthetic dataset from Gan & Valdez, *Valuation of Large Variable Annuity Portfolios* (2017). The LTC tables are pre-generated Parquet files. The PDF documents are publicly available actuarial guidelines and industry reports. No synthetic data generation scripts are included in the repo; the source files must be obtained and placed in the volume manually.

### 5. Serverless compute

The `VA_Valuation` job and setup/teardown jobs all run on serverless jobs compute. No cluster configuration is required.

---

## Bundle Variables

All configurable values are declared in `databricks.yml`. Override any of them with `--var key=value` on the CLI.

| Variable | Default | Description |
|---|---|---|
| `catalog` | *(illustrative example: `my_catalog`)* | Unity Catalog catalog holding the demo schema |
| `schema` | *(illustrative example: `my_schema`)* | Schema for demo tables and volumes |
| `source_data_path` | `/Volumes/{catalog}/{schema}/source_data` | Location of pre-uploaded source files; never deleted by teardown |
| `name_prefix` | `actuarial-val-{target}` | Prefix for Genie spaces, Knowledge Assistants, and supervisors |
| `warehouse_id` | Looked up by name `Serverless Starter Warehouse` | SQL warehouse for dashboards and Genie spaces |
| `llm_endpoint` | `databricks-meta-llama-3-1-8b-instruct` | Foundation model endpoint used to summarize Genie answers |

---

## Step-by-Step Setup

### Option A — One command (recommended)

```bash
bash setup/setup.sh -t dev -p <profile>
```

Pass additional bundle variables as extra arguments, for example:

```bash
bash setup/setup.sh -t dev -p <profile> --var catalog={catalog} --var schema={schema}
```

This script runs the following steps in order and is safe to re-run.

---

### Option B — Step by step

#### Step 1 — Validate the bundle

```bash
databricks bundle validate -t dev --profile <profile>
```

#### Step 2 — Deploy bundle resources

Deploys the `VA_Valuation` job, `demo_setup` / `demo_teardown` jobs, AI/BI dashboards, and the Databricks App.

```bash
databricks bundle deploy -t dev --profile <profile>
```

To override variables at deploy time:

```bash
databricks bundle deploy -t dev --profile <profile> \
  --var catalog={catalog} \
  --var schema={schema} \
  --var warehouse_id={warehouse_id}
```

#### Step 3 — Run demo setup

The `demo_setup` job performs three tasks in sequence:

1. **Schema and volume setup** — Creates the `raw_data` volume (and the schema/catalog if they do not already exist, tagging them so teardown knows to drop them). Copies the required CSV files from `source_data_path` into the `raw_data` volume. Loads the LTC Parquet tables into Delta. Grants the app's service principal read access to the schema.

2. **VA_Valuation run** — Runs the full `VA_Valuation` job (see [Data Pipeline](#data-pipeline) below), building all `va_*` tables.

3. **Agent setup** — Creates (or updates) the Genie spaces, Knowledge Assistants, and multi-agent supervisors. Grants the app service principal access to the warehouse, Genie spaces, Knowledge Assistants, and supervisors. Writes resource IDs to a Unity Catalog volume so the app can discover them at runtime.

```bash
databricks bundle run demo_setup -t dev --profile <profile>
```

#### Step 4 — Start the app

```bash
databricks bundle run actuarial_app -t dev --profile <profile>
```

The command prints the app URL when the app is running. Open it in a browser.

---

## Data Pipeline — VA_Valuation Job

The `VA_Valuation` job can also be run independently (for example, to simulate a new valuation cycle):

```bash
# Default: mid-year run (month=6)
databricks bundle run VA_Valuation -t dev --profile <profile>

# Year-end run — takes the Annual_reserve_exhibits branch
databricks bundle run VA_Valuation -t dev --profile <profile> --params month=12
```

### Job task graph

| Task | What it does |
|---|---|
| **Load inforce data** | Reads the in-force contract CSV from the `raw_data` volume; parses date columns; splits fund values and fund fees into separate tables; appends all 10 seriatim payoff files into a single Delta table; extracts discount factors |
| **Load product mapping** | Reads the fund-to-asset-class mapping CSV; derives the product/rider lookup table from the in-force data |
| **Load claim data** | Simulates claim data retrieval (placeholder notebook with a sleep; extend for real claim feeds) |
| **Claim report** | Joins claim and in-force data to produce a claim report |
| **Load scenarios / projections** | Reads the five asset-class scenario CSVs; computes cumulative returns month by month; melts to long format; writes to `va_scenarios_cumulative` |
| **Process seriatim projection** | Multiplies seriatim payoffs by discount factors; sums to present value per contract per scenario; writes `va_pv_seriatim` (wide) and `va_pv_seriatim_long`; also writes `va_disc_fac_long` |
| **is_year_end** | Condition task: branches on `month == 12` |
| **Annual reserve exhibits** | Year-end branch — produces annual reserve exhibits (placeholder; extend for production) |
| **Monthly reserve reports** | Non-year-end branch — produces monthly reserve reports (placeholder; extend for production) |

The job has a **file-arrival trigger** on the `raw_data` volume (paused by default in `dev` mode). It runs automatically when new files land; the `demo_setup` job triggers it explicitly during setup.

### Tables produced

| Table | Contents |
|---|---|
| `va_inforce` | 9,550 in-force contracts with parsed dates and fund values |
| `va_fund_fee` | Per-fund fee rates |
| `va_fund_map` | Fund-to-asset-class weights |
| `va_products` | Product/rider lookup (GMDB, GMIB, GMMB, GMWB flags) |
| `va_payoff_seriatim` | Monthly rider payoffs per contract per scenario (wide, ~17 GB) |
| `va_disc_fac` | Discount factors per scenario (wide) |
| `va_disc_fac_long` | Discount factors in long format |
| `va_scenarios_cumulative` | Cumulative returns per scenario per month per asset class |
| `va_pv_seriatim` | Present value of payoffs per contract, pivoted by scenario (wide) |
| `va_pv_seriatim_long` | Present value of payoffs per contract per scenario (long) |
| `ltc_incidence_w_comment` | LTC incidence experience (loaded from Parquet by setup) |
| `ltc_termination_w_comment` | LTC claim termination experience (loaded from Parquet by setup) |

---

## AI/BI Dashboards

Two dashboards are deployed by the bundle from the dashboard definition files in `dashboards/`:

| Dashboard | Contents |
|---|---|
| **Variable Annuities Projections** | In-force analytics (account value by product, fund, asset class; policy demographics; scenario fan charts; CTE reserve by product) |
| **LTC Experience Study — Incidence** | Incidence rates by age, gender, and policy characteristics; actual-to-expected analysis; dynamic factor splits |

Dashboards are published with embedded credentials (`embed_credentials: true`) and shared with all workspace users (`CAN_RUN`), so viewers need no table grants. They are embedded in the app's Analytics page via iframe.

---

## AI Agents

The agent setup script creates the following resources, all named with `{name_prefix}`:

### Genie Spaces (Data Assistant)

| Space | Tables covered |
|---|---|
| **Variable Annuity Valuation** | All `va_*` tables |
| **LTC Experience Study** | `ltc_incidence_w_comment`, `ltc_termination_w_comment` |

Each Genie space is configured with sample questions, SQL examples, and text instructions (e.g., how to define present value of payoff, how to handle age buckets).

### Knowledge Assistants

| Assistant | Document source |
|---|---|
| **VA Knowledge Assistant** | VA valuation guidelines and industry reports in `source_data_path/va_docs/` |
| **LTC Knowledge Assistant** | LTC experience study references in `source_data_path/ltc_docs/` |

Documents are indexed in place from the Unity Catalog volume path. The Knowledge Assistants are synced during setup.

### Multi-Agent Supervisors (Augmented Actuary)

| Supervisor | Tools |
|---|---|
| **VA multi-agent supervisor** | VA Genie space + VA Knowledge Assistant |
| **LTC multi-agent supervisor** | LTC Genie space + LTC Knowledge Assistant |

Each supervisor is exposed as a Model Serving endpoint. The app routes questions to the appropriate supervisor based on the active module (VA or LTC). The Databricks Playground link on the Augmented Actuary page lets you inspect full agent reasoning and tool calls.

---

## Databricks App

The app is a Flask application deployed as a Databricks App. It runs as its own service principal (provisioned automatically by the bundle). Key pages:

| Route | Description |
|---|---|
| `/analytics` | Embedded AI/BI dashboard (VA or LTC, selected by `?app=va` or `?app=ltc`) |
| `/augmented_actuary` | Chat interface backed by the multi-agent supervisor endpoint |
| `/approval` | VA payoff adjustment and approval form with change log |
| `/approval_ltc` | LTC incidence assumption review form (base incidence, selection factors, morbidity improvement, marital status) with change log |

The app reads Genie space IDs and supervisor endpoint names from a configuration file written to a Unity Catalog volume by the agent setup step. Environment variables (dashboard IDs, LLM endpoint name) are injected by the bundle at deploy time.

---

## Production Target

To deploy to production, use `-t prod`:

```bash
databricks bundle deploy -t prod --profile <profile>
databricks bundle run demo_setup -t prod --profile <profile>
databricks bundle run actuarial_app -t prod --profile <profile>
```

In `prod` mode, job schedules are active (not paused) and resources are not prefixed with `[dev username]`.

---

## Teardown

### Option A — One command

```bash
bash setup/teardown.sh -t dev -p <profile>
```

### Option B — Step by step

```bash
# 1. Delete supervisors, Knowledge Assistants, Genie spaces; drop all demo tables and volumes;
#    revoke app grants; drop schema/catalog only if setup created them.
#    Keeps a pre-provisioned schema and the source_data volume.
databricks bundle run demo_teardown -t dev --profile <profile>

# 2. Remove the jobs, dashboards, and the app
databricks bundle destroy --auto-approve -t dev --profile <profile>
```

> **What teardown preserves:** The `source_data` volume and any pre-provisioned schema (e.g., from the FINS Demo Gateway) are never deleted. Only objects tagged as created by setup are dropped.

Running `teardown.sh` followed by `setup.sh` fully rebuilds the demo from scratch.

---

## Troubleshooting

| Symptom | Likely cause | Resolution |
|---|---|---|
| `demo_setup` fails at the setup task with "Missing source files" | Source CSVs not present at `source_data_path` | Upload all required files to the volume before running setup |
| `demo_setup` fails at the agents task with "No documents found" | PDF folders missing from `source_data_path/va_docs/` or `source_data_path/ltc_docs/` | Upload the PDF documents to the correct subfolders |
| Bundle deploy fails with warehouse lookup error | No warehouse named `Serverless Starter Warehouse` | Pass `--var warehouse_id=<id>` to all bundle commands |
| App shows blank dashboards | Dashboard IDs not yet set (app started before deploy completed) | Restart the app after `bundle deploy` completes |
| Supervisor endpoint not ready | Supervisor provisioning is asynchronous; setup waits up to 20 minutes | If setup times out, re-run `demo_setup`; it is safe to re-run |
| `REVOKE USE CATALOG` fails during teardown | Catalog owner must revoke catalog-level grants | Revoke manually or ask the catalog owner |

---

## Support

- **Owner:** Shirly Wang (shirly.wang@databricks.com)
- **Slack:** `#fins-demo-creation-community`
- **Pitch deck and demo video:** See the README for links.