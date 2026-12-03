# Technical Overview: Intelligent Personalization for Insurance

## Overview

This demo delivers an end-to-end **Life Insurance Customer 360** solution on the Databricks Data Intelligence Platform. It unifies structured policy/transaction data with unstructured call transcripts and policy documents, applies ML-based segmentation and propensity scoring, uses LLMs to generate human-readable customer personas, and surfaces insights through an interactive Streamlit activation app, an AI/BI dashboard, and a Genie conversational data assistant.

The business problem addressed: life insurers hold rich but siloed customer signals across policy systems, agent call recordings, and demographic enrichment sources. Without unification, agents cannot identify which customers are ready for cross-sell or upsell, and personalization remains generic. This demo turns those scattered signals into ranked, explainable next-best-action recommendations.

---

## Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Delta Lake / Unity Catalog** | Governed storage for all Bronze → Silver → Gold tables; catalog/schema parameterized via widgets |
| **Databricks Workflows (Lakeflow Jobs)** | Orchestrates the full pipeline as a multi-task job defined in the Asset Bundle |
| **Databricks Asset Bundles (DAB)** | Infrastructure-as-code deployment of jobs and the Streamlit app across dev/prod targets |
| **MLflow** | Experiment tracking, model logging, and metric capture for XGBoost propensity model and clustering runs |
| **Spark MLlib** | Distributed `KMeans` clustering and feature engineering (`VectorAssembler`, `StandardScaler`) |
| **Databricks SQL / SQL Warehouse** | Serverless SQL execution backing the dashboard, Genie space, and app queries |
| **Genie (AI/BI Genie Spaces)** | Natural-language data assistant embedded in the activation app; agents query Gold tables conversationally |
| **AI/BI Dashboards (Lakeview)** | Pre-built dashboard visualizing segment distributions, propensity scores, product recommendations, and risk profiles |
| **Databricks Apps** | Hosts the Streamlit activation app with on-behalf-of-user (OBO) OAuth authorization |
| **Unity Catalog Governance** | Fine-grained access control; all tables registered as managed Delta tables under a parameterized `{catalog}.{schema}` |

> **Note:** The demo does **not** use Databricks Vector Search or a dedicated Model Serving endpoint. LLM-generated persona labels are produced via prompt construction and printed output within notebooks (the LLM call logic is scaffolded but the actual external LLM invocation is not wired to a Model Serving endpoint in the current repo). Vector Search is not present in this implementation.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATA SOURCES (Synthetic)                             │
│  ┌──────────────────┐  ┌──────────────────────┐  ┌────────────────────────┐│
│  │ Structured Data  │  │  Unstructured Data   │  │  Dashboard Seed Data   ││
│  │ (customers,      │  │  (call transcripts,  │  │  (correlated synthetic ││
│  │  policies,       │  │   policy documents)  │  │   customer universe)   ││
│  │  transactions,   │  │                      │  │                        ││
│  │  cross-sell      │  │                      │  │                        ││
│  │  labels)         │  │                      │  │                        ││
│  └────────┬─────────┘  └──────────┬───────────┘  └───────────┬────────────┘│
└───────────┼────────────────────────┼──────────────────────────┼─────────────┘
            │                        │                          │
            ▼                        ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    BRONZE LAYER  (raw generated tables)                     │
│   {catalog}.{schema}.customers        {catalog}.{schema}.call_transcripts   │
│   {catalog}.{schema}.policies         {catalog}.{schema}.policy_documents   │
│   {catalog}.{schema}.transactions     {catalog}.{schema}.synthetic_customers│
│   {catalog}.{schema}.labels_cross_sell                                      │
└──────────────────────────────┬──────────────────────────────────────────────┘
                               │  ETL Notebooks (structured + unstructured)
                               ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    SILVER LAYER  (cleaned, validated tables)                │
│   {catalog}.{schema}.customers_silver                                       │
│   {catalog}.{schema}.policies_silver                                        │
│   {catalog}.{schema}.transactions_silver                                    │
│   {catalog}.{schema}.unstructured_signals  (NLP feature flags)             │
└──────────────────────────────┬──────────────────────────────────────────────┘
                               │  ML + Clustering Notebooks
                               ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    GOLD LAYER  (enriched, scored, segmented)                │
│                                                                             │
│  ┌─────────────────────────┐    ┌──────────────────────────────────────┐   │
│  │  Propensity Model       │    │  Clustering & Persona Pipeline       │   │
│  │  (XGBoost via MLflow)   │    │  KMeans (Spark MLlib) +              │   │
│  │                         │    │  HDBSCAN (scikit-learn) +            │   │
│  │  cross_sell_predictions │    │  LLM persona labeling                │   │
│  └────────────┬────────────┘    │                                      │   │
│               │                 │  customer_features_full              │   │
│               │                 │  customer_segments_hdbscan           │   │
│               │                 │  cluster_personas                    │   │
│               │                 │  final_clustered                     │   │
│               │                 └──────────────────┬───────────────────┘   │
│               └──────────────────────┬─────────────┘                       │
│                                      ▼                                      │
│              {catalog}.{schema}.activation_segments  (Gold output)         │
│              {catalog}.{schema}.segmented_customers  (dashboard Gold)      │
│              {catalog}.{schema}.cluster_summary                            │
└──────────────────────────────┬──────────────────────────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                    ▼
┌──────────────────┐  ┌─────────────────┐  ┌──────────────────────────────┐
│  AI/BI Dashboard │  │  Genie Space    │  │  Databricks App (Streamlit)  │
│  (Lakeview)      │  │  (natural lang  │  │                              │
│                  │  │   queries over  │  │  Tab 1: Embedded AI/BI       │
│  Segment dist.   │  │   Gold tables)  │  │         Dashboard            │
│  Propensity bins │  │                 │  │  Tab 2: Customer upsell      │
│  Portfolio vs    │  │  Backed by SQL  │  │         opportunity table    │
│    income        │  │  Warehouse      │  │  Tab 3: Genie Data Assistant │
│  Risk profiles   │  │                 │  │         (embedded via API)   │
│  Top prospects   │  └─────────────────┘  │                              │
└──────────────────┘                       │  OBO OAuth (user token       │
                                           │  forwarded from App headers) │
                                           └──────────────────────────────┘
```

---

## Data Flow: Medallion Architecture

### Bronze — Raw Synthetic Data Generation

Three data generation notebooks produce all raw source data synthetically (no external data dependencies):

1. **Structured data generator** — Produces customer demographics, policy records, transaction history, and cross-sell labels using seeded random generation. Writes raw managed Delta tables to `{catalog}.{schema}`.

2. **Unstructured data generator** — Simulates call transcripts (customer intent signals: investment interest, upgrade requests, dependent mentions) and policy documents (product type mentions, rider references). Stored as text-column Delta tables, representing what would be parsed PDFs/DOCX files in production.

3. **Dashboard seed data generator** — Produces a larger, correlated synthetic customer universe with pre-computed K-Means cluster assignments, product recommendations, opportunity types (cross-sell vs. upsell), and segment flags. This dataset powers the AI/BI dashboard visualizations directly.

### Silver — Cleansed and Validated

Two ETL notebooks process raw Bronze tables:

- **Structured ETL** — Deduplicates customers using fuzzy name/email matching (`fuzzywuzzy`), filters policies for valid coverage amounts, joins transactions to valid policy IDs only, normalizes column types, and writes `customers_silver`, `policies_silver`, and `transactions_silver`.

- **Unstructured ETL** — Applies keyword-based NLP feature extraction (regex/LIKE patterns) to call transcripts and policy documents, aggregates signals per customer (max aggregation), and writes a unified `unstructured_signals` table with binary feature flags per customer.

### Gold — ML-Enriched, Segmented, Activation-Ready

Two parallel ML notebooks produce the Gold layer:

**Propensity Model (XGBoost + MLflow):**
- Joins Silver customer, policy, and label tables into a feature set
- Applies rule-based high-propensity flags (income + policy count thresholds)
- Trains an XGBoost binary classifier for cross-sell propensity
- Logs model, parameters, and accuracy metric to MLflow
- Writes scored predictions to a Gold predictions table

**Clustering and Persona Pipeline (KMeans + HDBSCAN + LLM labeling):**
- Joins Silver customer, policy, and unstructured signal tables into a full feature table
- Applies Spark MLlib `VectorAssembler` + `StandardScaler` for distributed feature engineering
- Runs Spark MLlib `KMeans` (k=5) with MLflow experiment logging
- Converts to Pandas and runs `HDBSCAN` (density-based clustering) with silhouette score logging
- Constructs structured prompts summarizing each cluster's statistics for LLM persona labeling
- Stores LLM-generated persona names and summaries in a `cluster_personas` table
- Reassigns HDBSCAN noise points (cluster -1) to nearest centroid via Euclidean distance
- Writes final clustered output to Gold

**Activation Layer:**
- Joins propensity predictions with customer metadata
- Applies four binary segmentation flags: high-propensity lead, high-net-worth, professional occupation, uninsured with dependents
- Writes the final `activation_segments` Gold table consumed by the dashboard and app

---

## Component Details

### Databricks Workflows (Lakeflow Jobs)

The pipeline is defined as a multi-task Databricks Job in the Asset Bundle. Task dependencies enforce correct execution order:

```
data_generation_structured ──┬──► etl_structured ──────────────────────┬──► model_training ──────────┐
                              │                                          │                             │
data_generation_unstructured ─┼──► etl_unstructured ────────────────────┼──► clustering_personas ─────┤
                              │                                          │                             │
data_generation_dashboard ────┘                                          └─────────────────────────────┴──► output_activation
```

All tasks pass `catalog` and `schema` as parameters, making the job portable across workspaces.

### MLflow Experiment Tracking

- **XGBoost propensity model**: Logs run name, accuracy metric, and the serialized model artifact under `mlflow.xgboost.log_model`.
- **KMeans clustering**: Logs `k` parameter and the Spark ML model artifact under `mlflow.spark.log_model`.
- **HDBSCAN**: Logs silhouette score as a metric.
- All runs are tracked in the workspace MLflow experiment associated with the notebook.

### Unity Catalog Governance

- All tables are written as managed Delta tables under `{catalog}.{schema}` — fully parameterized, no hardcoded paths.
- The Databricks App uses on-behalf-of-user (OBO) OAuth: the user's forwarded access token is used for all SQL queries and Genie API calls, ensuring Unity Catalog row/column permissions are respected per user.
- The app requests specific OAuth scopes: `sql`, `dashboards.genie`, `catalog.tables:read`, `catalog.schemas:read`, `catalog.catalogs:read`.

### Genie Space (AI/BI Genie)

- A Genie space is created manually over the Gold tables (not DAB-deployable).
- The Streamlit app embeds Genie via the Databricks REST API (`/api/2.0/genie/spaces/{space_id}/...`).
- Conversation management follows Databricks best practices: 5–10 second polling intervals, exponential backoff after 2 minutes, 10-minute timeout, GET polling requests excluded from throughput limits.
- The Genie space ID is injected at runtime via environment variable.

### AI/BI Dashboard (Lakeview)

- A Lakeview dashboard definition (`.lvdash.json`) is imported manually into the workspace.
- Dashboard pages include: segment distribution (pie), investment propensity by segment (bar), portfolio value vs. income scatter by segment, gender/demographic breakdown, product recommendation distribution, customer risk profile, lead funnel breakdown, and a top prospects table.
- Bound to a SQL Warehouse; dashboard ID injected into the app via environment variable for iframe embedding.

### Databricks App (Streamlit)

The activation app is deployed as a Databricks App with user authorization. It provides three navigation tabs:

| Tab | Content |
|---|---|
| **Customer Segment Analysis** | Embedded AI/BI dashboard (iframe) |
| **Customer Analysis and Upsell Opportunities** | SQL-backed table of scored customers with segment flags and recommended products |
| **Data Assistant** | Embedded Genie conversational interface for natural-language queries |

The app authenticates using the `X-Forwarded-Access-Token` header injected by Databricks Apps at runtime. In development mode, it falls back to a local CLI profile. No credentials are stored in the repository.

---

## Prerequisites

| Requirement | Details |
|---|---|
| **Databricks workspace** | Any workspace with Unity Catalog enabled |
| **Unity Catalog** | A catalog and schema (parameterized; defaults provided) with `CREATE` privileges |
| **SQL Warehouse** | Serverless recommended; warehouse ID set as environment variable |
| **Cluster / Serverless compute** | For running pipeline notebooks |
| **Genie space** | Created manually over Gold tables post-pipeline run; space ID set as environment variable |
| **Databricks Apps** | Enabled in the workspace for Streamlit app deployment |
| **Databricks CLI** | For Asset Bundle deployment (`databricks bundle deploy`) |
| **Python packages** | `faker`, `fuzzywuzzy`, `hdbscan`, `xgboost`, `scikit-learn`, `pyspark`, `mlflow`, `streamlit`, `databricks-sdk`, `plotly`, `pandas`, `requests` |

---

## Deployment

### Via Databricks Asset Bundle (recommended)

```bash
# Deploy infrastructure (job + app)
databricks bundle deploy -t dev

# Run the full data + model pipeline
databricks bundle run {pipeline_job_name} -t dev
```

Bundle variables `catalog`, `schema`, and `warehouse_id` can be overridden at deploy time:

```bash
databricks bundle deploy -t prod \
  --var catalog={your_catalog} \
  --var schema={your_schema} \
  --var warehouse_id={your_warehouse_id}
```

### Manual Steps (post-bundle)

1. **Genie space**: Create a Genie space over the Gold tables in the workspace UI; copy the space ID and set it as the `DATABRICKS_GENIE_SPACE_ID` environment variable on the app.
2. **AI/BI dashboard**: Import the dashboard definition file via **Dashboards → Create → Import**; bind to a SQL Warehouse; copy the dashboard ID and set `DATABRICKS_DASHBOARD_ID` and `DATABRICKS_WORKSPACE_ID` on the app.
3. **App environment variables**: Set `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_GENIE_SPACE_ID`, `DATABRICKS_DASHBOARD_ID`, and `DATABRICKS_WORKSPACE_ID` in the app configuration.

### Teardown

Run the teardown notebook (or the bundle teardown job) to drop the demo schema and all its tables. The catalog is preserved by default; set `drop_catalog=true` to remove it. Delete the Genie space and imported dashboard manually.

---

## Configuration Reference

All configuration is externalized — no workspace-specific values are hardcoded in the repository.

| Parameter | Mechanism | Purpose |
|---|---|---|
| `catalog` | Notebook widget / bundle variable | Target Unity Catalog catalog |
| `schema` | Notebook widget / bundle variable | Target Unity Catalog schema |
| `DATABRICKS_WAREHOUSE_ID` | App environment variable | SQL Warehouse for app queries and dashboard |
| `DATABRICKS_GENIE_SPACE_ID` | App environment variable | Genie space backing the Data Assistant tab |
| `DATABRICKS_DASHBOARD_ID` | App environment variable | AI/BI dashboard to embed in the app |
| `DATABRICKS_WORKSPACE_ID` | App environment variable | Numeric workspace ID for dashboard iframe embedding |
| `DATABRICKS_HOST` | Injected by Databricks Apps at runtime | Workspace URL for API calls |