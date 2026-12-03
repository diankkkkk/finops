# Office of the CFO — Beacon Data Group Edition: SETUP.md

# Office of the CFO — Beacon Data Group Edition

**Sub-industry:** Fintech / Data Provider  
**Use case:** CFO financial intelligence — product P&L, revenue leakage, vendor cost modeling, client profitability, and pricing approval workflows for a data-licensing business

---

## Overview

This demo is a Databricks-native "art of the possible" application for the **data-provider CFO archetype** — where revenue is data licensing, cost is content acquisition, and the "balance sheet" is the product catalog and entitlement graph. It is built entirely on Databricks products and reads every metric live from Unity Catalog or Lakebase; there is no mock JSON.

### Databricks Products Used

| Layer | Product |
|---|---|
| Data ingestion | **Lakeflow Connect** (Salesforce, NetSuite, ServiceNow, Workday HCM) + **Auto Loader** (cloud billing file exports) |
| Data transformation | **Delta Live Tables (DLT)** — bronze → silver → gold |
| Storage & governance | **Unity Catalog** (Delta tables, volumes, model registry, metric views) |
| ML | **MLflow** + **UC Model Registry** — three registered models |
| AI / NL query | **Genie** — three spaces backed by curated UC metric views |
| Transactional serving | **Lakebase** (Postgres) — sub-second product drill-down + approval workflow |
| SQL serving | **Databricks SQL Warehouse** |
| Application | **Databricks Apps** — Flask backend, vanilla HTML + Tailwind frontend |
| Orchestration | **Databricks Asset Bundles (DAB)** + **Databricks Workflows** |

### Demo Scenes

| Scene | Route | What it shows |
|---|---|---|
| FP&A Morning View | `/` | Company OpEx vs. plan by function, operating income, forecast |
| Product P&L Command Center | `/product-pl` | Per-product margin, TCO waterfall (content + cloud + personnel), click-through drill-down |
| Revenue Assurance | `/assurance` | Recognized vs. invoiced vs. observed usage; billing reconciliation exceptions |
| Usage Monitoring & Leakage | `/usage` | Entitlement vs. actual usage; ML-flagged overage anomalies |
| Vendor Cost Intelligence | `/vendors` | Content vendor spend, live what-if re-pricing scenario, 6-month ML forecast |
| Client Profitability & Renewal | `/clients` | Fully-loaded margin per client, ML churn propensity, recommended actions |
| Pricing Approval Workflow | `/approvals` | Maker-checker approval queue backed by Lakebase Postgres |
| Genie Conversation | `/chat` | Natural-language queries across three governed Genie spaces |

---

## Architecture & Data Flow

```
Source systems
  Salesforce (Lakeflow Connect)  ──▶  bronze_sfdc_*  ──▶  conform (01e)  ──▶  canonical bronze
  NetSuite   (Lakeflow Connect)  ──▶  bronze_netsuite_*  ──▶  conform (01f)  ──▶  canonical bronze
  ServiceNow (Lakeflow Connect)  ──▶  bronze_servicenow_*  ──▶  conform (01g)  ──▶  canonical bronze
  Workday HCM (Lakeflow Connect) ──▶  bronze_workday_get_workers  ──▶  conform (01h)  ──▶  canonical bronze
  AWS/Azure/GCP billing files    ──▶  UC Volume  ──▶  Auto Loader (01c)  ──▶  bronze_aws_cur / azure / gcp
  API gateway telemetry          ──▶  api_gateway_logs (direct)

Canonical bronze  ──▶  DLT silver views (in-memory)  ──▶  DLT gold tables (persisted)
                                                              │
                          ┌───────────────────────────────────┤
                          ▼                                    ▼
                   Lakebase Postgres                    Genie Spaces
                   (serving tables +                   (UC metric views)
                    approval workflow)                         │
                          └──────────────────────────────────────────▶  Databricks App (Flask)
```

The **conform pattern** is the key architectural decision: Lakeflow Connect lands native-schema objects; conform notebooks rename native fields to canonical column names, overwriting the canonical table. Everything downstream of bronze (DLT, ML, Genie, app) is unchanged when you swap in real customer data — you only edit the conform `SELECT`.

---

## Prerequisites

### 1. Databricks CLI

Install and configure the Databricks CLI (v0.200+):

```bash
pip install databricks-cli
databricks configure --profile <your-workspace-profile>
```

Verify:

```bash
databricks auth env --profile <your-workspace-profile>
```

### 2. Unity Catalog

A Unity Catalog-enabled workspace with a catalog you own or have `CREATE SCHEMA` on. The bundle variable `catalog` defaults to an illustrative example value; override it for your workspace (see [Configuration](#configuration)).

### 3. SQL Warehouse

A running SQL Warehouse. Note its ID (visible in the warehouse URL or via `databricks warehouses list`). You will set this as the `warehouse_id` bundle variable.

### 4. Lakebase Instance *(manual prerequisite — cannot be expressed as a DAB resource)*

Create a Lakebase database instance in the workspace UI (Compute → Database Instances → Create) or via the Database API. Note the instance name. The setup job connects to it by name.

> **Why manual:** the bundle references the instance by name but does not provision it. The setup notebook creates the `beacon_cfo` schema and seeds the `pricing_approval_workflow` table inside it.

### 5. Genie Spaces *(manual prerequisite — cannot be expressed as a DAB resource)*

Three Genie spaces must be created manually **after** the data setup job runs (the metric views they attach to are created by the job). See [Step 4: Create Genie Spaces](#step-4-create-genie-spaces) below.

### 6. App Service Principal Permissions

The Databricks App runs as a service principal. The grant notebook (run as part of the setup job) issues `GRANT SELECT` on all gold and bronze tables to the app SP. Ensure the identity running the setup job has `GRANT` privilege on the catalog.

---

## Configuration

All environment-specific values are bundle variables in `databricks.yml`. Override them per workspace using `--var` flags or `DATABRICKS_BUNDLE_VAR_*` environment variables. Do **not** hardcode workspace-specific values in the bundle file itself.

| Variable | Purpose | Default (illustrative) |
|---|---|---|
| `catalog` | Unity Catalog catalog name | *(illustrative example)* |
| `bronze_schema` | Bronze schema name | `beacon_bronze` |
| `silver_schema` | Silver schema name | `beacon_silver` |
| `gold_schema` | Gold schema name | `beacon_gold` |
| `audit_schema` | Audit schema name | `beacon_audit` |
| `warehouse_id` | SQL Warehouse ID for app queries | *(your warehouse ID)* |
| `lakebase_instance_name` | Lakebase instance name | *(your instance name)* |
| `product_pl_genie_space_id` | Genie space ID — Product P&L | *(set after creating spaces)* |
| `usage_revenue_genie_space_id` | Genie space ID — Usage & Leakage | *(set after creating spaces)* |
| `renewal_strategy_genie_space_id` | Genie space ID — Renewal Strategy | *(set after creating spaces)* |

To override variables at deploy time:

```bash
databricks bundle deploy \
  --profile <your-workspace-profile> \
  --var="catalog={your_catalog}" \
  --var="warehouse_id={your_warehouse_id}" \
  --var="lakebase_instance_name={your_lakebase_instance}"
```

---

## Step-by-Step Setup

### Step 1: Clone the Repository and Deploy the Bundle

```bash
git clone <repo-url>
cd office-of-cfo-data-providers

databricks bundle deploy --profile <your-workspace-profile>
```

This deploys:
- The **data setup job** (`beacon_data_setup`) — 16 notebook tasks
- The **DLT pipeline** (`beacon_cfo_dlt_pipeline`)
- The **teardown job** (`beacon_teardown`)
- The **Databricks App** resource definition (`beacon-cfo-pulse`)

### Step 2: Run the Data Setup Job

```bash
databricks bundle run beacon_data_setup --profile <your-workspace-profile>
```

This job runs all setup notebooks in dependency order (serverless compute throughout):

| Task | What it does |
|---|---|
| `setup_catalog_and_schemas` | Creates the four UC schemas (`CREATE SCHEMA IF NOT EXISTS`) |
| `generate_synthetic_data` | Generates ~1M API log rows, 600 clients, ~2–3K contracts, vendor costs, GL revenue, and native Salesforce/NetSuite object shapes in bronze |
| `generate_cost_feeds` | Generates provider-native cloud billing files (AWS CUR parquet, Azure Cost CSV, GCP billing JSON) into a UC Volume; generates the Workday HCM native Delta object (`bronze_workday_get_workers`); writes `fx_rates` and `cost_center_map` reference tables |
| `ingest_cost_feeds` | Auto Loader (`cloudFiles`) ingests the three cloud billing file feeds into `bronze_aws_cur`, `bronze_azure_cost`, `bronze_gcp_billing` |
| `conform_workday` | Renames Workday native fields → canonical `bronze_workday_workers` |
| `conform_salesforce` | Renames Salesforce native fields → `client_master`, `product_catalog`, `contracts_clm`, `entitlements` |
| `generate_finance_ops` | Generates `finance_opex_other`, `support_tickets`, `invoices`; also generates native NetSuite/ServiceNow object shapes |
| `conform_netsuite` | Renames NetSuite native fields → `gl_revenue`, `invoices`, `finance_opex_other`, `vendor_content_costs` |
| `conform_servicenow` | Renames ServiceNow native fields → `support_tickets` |
| `run_dlt_pipeline` | Runs the DLT pipeline: bronze → silver views → gold tables |
| `train_overage_detector` | Trains Isolation Forest anomaly detector; registers to UC Model Registry; writes `overage_anomaly_scores` to gold |
| `train_vendor_forecast` | Trains HistGradientBoosting vendor cost forecaster with lag/seasonality features; registers to UC Model Registry; writes `vendor_cost_forecast` to gold |
| `train_propensity_model` | Trains GradientBoosting churn propensity classifier; registers to UC Model Registry; writes `client_propensity_scores` to gold |
| `create_metric_views` | Creates three curated SQL views in the gold schema for Genie: `genie_product_pl`, `genie_usage_revenue`, `genie_renewal_strategy` |
| `grant_app_sp` | Grants `SELECT` on all gold and bronze tables to the app service principal |
| `setup_lakebase` | Runs DDL on the Lakebase instance (creates `beacon_cfo` schema + `pricing_approval_workflow` table); seeds curated pending approval rows |
| `sync_lakebase_serving` | Materializes TTM product TCO aggregates from gold into Lakebase serving tables (`serving_product_tco`, `serving_product_cost_components`, `serving_product_tco_trend`) for sub-second app drill-down |

> **Re-running is safe.** Every table write uses `overwrite` / `CREATE OR REPLACE`. All drops are `IF EXISTS`. The job is fully idempotent.

### Step 3: Deploy the App

```bash
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>
```

This deploys the Flask application as a Databricks App. The app reads environment variables injected by the bundle (`CATALOG`, `GOLD_SCHEMA`, `WAREHOUSE_ID`, `LAKEBASE_INSTANCE_NAME`, Genie space IDs, etc.).

### Step 4: Create Genie Spaces *(manual)*

The data setup job must complete before this step — it creates the metric views the spaces attach to.

1. In the Databricks workspace UI, navigate to **Genie** and create three spaces:

   | Space | Attach to metric view |
   |---|---|
   | Product P&L | `{catalog}.{gold_schema}.genie_product_pl` |
   | Usage & Revenue Leakage | `{catalog}.{gold_schema}.genie_usage_revenue` |
   | Renewal Strategy | `{catalog}.{gold_schema}.genie_renewal_strategy` |

2. Copy each space's ID from its URL.

3. Update `databricks.yml` with the three space IDs (or pass via `--var`):

   ```bash
   databricks bundle deploy \
     --profile <your-workspace-profile> \
     --var="product_pl_genie_space_id={space_id_1}" \
     --var="usage_revenue_genie_space_id={space_id_2}" \
     --var="renewal_strategy_genie_space_id={space_id_3}"
   ```

4. Redeploy the app so it picks up the new IDs:

   ```bash
   databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>
   ```

### Step 5: Verify the App

Navigate to the deployed app URL. The `/health` endpoint returns the active catalog, gold schema, warehouse ID, and Genie space IDs:

```
GET /health
```

Each scene's KPI cards should populate with live numbers from Unity Catalog within a few seconds of page load.

---

## Data: Synthetic Generation Approach

All data is **fully synthetic** — no real customer data is required. The generation approach mirrors the real source systems a data-provider CFO org would ingest:

### What is Generated

| Source system | Generation approach | Bronze landing |
|---|---|---|
| **Salesforce** (CRM) | Spark-native `spark.range()` + weighted probability expressions; no Python row loops; deterministic via `rand(SEED)` | Native SFDC object schema (`bronze_sfdc_account`, `bronze_sfdc_product2`, etc.) |
| **NetSuite** (ERP) | Derived from contracts and GL patterns; native NetSuite field names | `bronze_netsuite_gl`, `bronze_netsuite_invoice`, etc. |
| **ServiceNow** (ITSM) | Ticket volume by priority/channel/tier; native incident field names | `bronze_servicenow_incident` |
| **Workday HCM** | Monthly worker roster snapshots; cost centers; base pay in local currency (USD/EUR/GBP); native `Get_Workers` field names | `bronze_workday_get_workers` (Delta table, connector shape) |
| **AWS CUR** | Provider-native CUR column names; resource tags; ~15% untagged spend | Parquet files → UC Volume → Auto Loader |
| **Azure Cost Management** | Meter categories; `Tags` JSON string; some EUR billing | CSV files → UC Volume → Auto Loader |
| **GCP Billing** | `labels[]` JSON array; some EUR billing | JSON files → UC Volume → Auto Loader |
| **API gateway logs** | ~1M call rows; over/under/normal usage patterns per contract | `api_gateway_logs` (direct Delta) |

### Key Generation Properties

- **Deterministic:** `rand(SEED)` throughout — same seed produces the same synthetic population
- **Spark-native:** all generation uses `spark.range()`, `crossJoin`, broadcast lookups, and Spark expressions — no Python `for` loops over rows
- **Connector-faithful:** native object schemas mirror what Lakeflow Connect actually lands, so the demo can be re-pointed at real customer data by editing only the conform notebooks
- **Realistic magnitudes:** cost realism scale factors are applied in the DLT silver layer to bring gross margin (~74.5%) and cost ratios in line with a real data-provider P&L

### Regenerating Synthetic Data

Re-run the setup job at any time:

```bash
databricks bundle run beacon_data_setup --profile <your-workspace-profile>
```

> **Note:** the synthetic data generator uses `rand(SEED)` which is not reproducible across Spark runs (Spark's random number generation is partition-order-dependent). A full rebuild reshuffles the synthetic population and gold metrics shift a few percent on the revenue/contract side; the cost side is stable. This is a property of the generator, not the conform layer.

To reset completely before regenerating:

```bash
# 1. Drop all data-plane objects
databricks bundle run beacon_teardown --profile <your-workspace-profile>

# 2. Rebuild from zero
databricks bundle run beacon_data_setup --profile <your-workspace-profile>
```

---

## Bringing Your Own Data

The raw/bronze layer is designed to be swapped for real customer data. The **single point of change is the conform step**:

1. Create Lakeflow Connect connections for Salesforce, NetSuite, ServiceNow, and Workday HCM; build ingestion pipelines selecting the objects listed in `docs/SOURCES.md`
2. Land cloud billing file exports (AWS/Azure/GCP) into the `cost_feeds` UC Volume subdirectories
3. Edit the conform notebooks so each canonical column is fed from the matching field in your landed objects — this is the only code change required
4. Keep join keys consistent: `client_id`, `product_id`, `contract_id`, and `product_family` must match across all tables
5. Re-run the setup job — silver/gold/Lakebase/Genie/app are unchanged

See `docs/BRING_YOUR_OWN_DATA.md` for the full input contract (required columns per canonical table) and `docs/SOURCES.md` for the exact native-field → canonical-column mapping.

---

## Teardown

### Data-plane teardown (UC schemas + Lakebase schema)

```bash
databricks bundle run beacon_teardown --profile <your-workspace-profile>
```

This drops the four `beacon_*` UC schemas `CASCADE` (removing all tables, views, the `cost_feeds` volume, and the three registered UC models) and the `beacon_cfo` schema inside the Lakebase instance. All drops are `IF EXISTS` — safe to re-run.

### Control-plane teardown (job, DLT pipeline, app)

```bash
databricks bundle destroy --profile <your-workspace-profile>
```

### What teardown does NOT remove

- The catalog itself (shared/user-owned)
- The Lakebase instance (a manual prerequisite)
- The three Genie spaces (delete in the workspace UI if desired)

### Full rebuild cycle

```bash
databricks bundle destroy --profile <your-workspace-profile>
databricks bundle run beacon_teardown --profile <your-workspace-profile>
databricks bundle deploy --profile <your-workspace-profile>
databricks bundle run beacon_data_setup --profile <your-workspace-profile>
# Then recreate Genie spaces and redeploy app with space IDs
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>
```

---

## DLT Pipeline Details

The DLT pipeline (`pipelines/dlt_bronze_silver_gold.py`) runs with Photon and serverless compute.

**Silver layer** (`@dlt.view` — in-memory, visible in UC lineage, not persisted):

| View | Grain | Purpose |
|---|---|---|
| `silver_api_usage_monthly` | client × product × month | Aggregates raw API call rows |
| `silver_entitlement_monthly` | client × product × contract × month | Derives monthly entitlement cap from contracts |
| `silver_revenue_monthly` | client × product × month | Sums GL revenue lines |
| `silver_content_cost_family_monthly` | product_family × month | Sums vendor costs; applies cost realism scale |
| `silver_cloud_cost_unified` | line item | Normalizes AWS/Azure/GCP to one schema; FX-converts to USD |
| `silver_cloud_cost_provider_family_monthly` | provider × family × month | Allocates untagged cloud spend by tagged-cost share |
| `silver_personnel_cost_family_monthly` | family × month | Fully-loaded Workday cost; allocates shared cost centers |
| `silver_product_revenue_share` | product × family × month | Revenue share driver for cost allocation |

**Gold layer** (`@dlt.table` — persisted Delta tables):

| Table | Grain | Consumers |
|---|---|---|
| `product_pl_monthly` | product × month × region | Product P&L scene, Genie, dashboard |
| `product_tco_monthly` | product × month | TCO drill-down, Lakebase serving |
| `product_cost_detail_monthly` | product × month × category × component | Lakebase serving |
| `usage_vs_entitlement` | client × product × month | Usage scene, Genie |
| `client_profitability` | client (TTM) | Client scene, Genie |
| `vendor_margin_attribution` | vendor × month | Vendor scene, Genie |
| `support_cost_client_monthly` | client × month | Client profitability, FP&A |
| `revenue_assurance_monthly` | client × product × month | Revenue Assurance scene |
| `fpa_expense_monthly` | function × month | FP&A scene |
| `overage_anomaly_scores` | client × product × month | ML scores from overage detector |
| `vendor_cost_forecast` | vendor × month (6-month horizon) | Vendor scene forecast chart |
| `client_propensity_scores` | client | Client scene churn risk |

---

## ML Models

Three models are trained, registered to the UC Model Registry, and scored back to gold tables:

| Model | Algorithm | Registered as | Scores table |
|---|---|---|---|
| Overage anomaly detector | Isolation Forest | `{catalog}.{gold_schema}.overage_anomaly_detector` | `overage_anomaly_scores` |
| Vendor cost forecaster | HistGradientBoosting with lag/seasonality features; iterative 6-month horizon | `{catalog}.{gold_schema}.vendor_cost_forecaster` | `vendor_cost_forecast` |
| Client renewal propensity | GradientBoosting binary classifier | `{catalog}.{gold_schema}.client_renewal_propensity` | `client_propensity_scores` |

Every ML prediction displayed in the app includes the MLflow run ID (visible on row hover) so claims are traceable to a specific training run.

---

## Lakebase Postgres Details

The Lakebase instance serves two purposes:

1. **Sub-second product drill-down** — three read-only serving tables (`serving_product_tco`, `serving_product_cost_components`, `serving_product_tco_trend`) are materialized from gold by the sync notebook and rebuilt on each setup run. They reconcile exactly to the gold layer.

2. **Pricing approval workflow** — `pricing_approval_workflow` is the only read-write table. The app writes approval decisions (approve/deny) back to Postgres; the table persists human decisions across runs. It is seeded with curated pending approvals by the setup job.

The app uses short-lived OAuth credentials (minted via `generate_database_credential`) cached in-process with a 45-minute TTL.

---

## Persona Switcher

The app includes a simulated persona switcher (cookie-backed) that demonstrates row-level and column-level security patterns:

| Persona | Data access |
|---|---|
| CFO | Full access — no row filter, no column mask |
| VP Revenue Operations | RLS: filtered to specific client segments (territory scope) |
| Group Controller | CLS: client/AM names masked; churn predictions hidden (separation of duties) |

> In production these become Unity Catalog row filters and column masks bound to the user's identity via OBO auth. The demo replicates the policy in backend SQL based on the persona cookie.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| KPI cards show `—` | Warehouse not running or wrong `WAREHOUSE_ID` | Start the warehouse; verify `warehouse_id` variable |
| Genie chat returns errors | Genie space IDs not set or spaces not created | Complete Step 4; redeploy app |
| Product drill-down fails | Lakebase not running or `sync_lakebase_serving` not run | Verify Lakebase instance state; re-run setup job |
| Approval workflow errors | `pricing_approval_workflow` table missing | Re-run `setup_lakebase` task |
| App SP has no data access | `grant_app_sp` task failed or ML tables were recreated | Re-run `grant_app_sp` notebook manually |
| Gold metrics differ from baseline | Synthetic data reshuffled (expected) | See note in [Regenerating Synthetic Data](#regenerating-synthetic-data) |