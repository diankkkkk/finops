# TripWise: Usage-Based Insurance Demo on Databricks

## Table of Contents

1. [Demo Overview](#demo-overview)
2. [Architecture](#architecture)
3. [Databricks Products Used](#databricks-products-used)
4. [Data Model & Medallion Layers](#data-model--medallion-layers)
5. [Component Deep-Dives](#component-deep-dives)
6. [Data Flow](#data-flow)
7. [Deployment Model](#deployment-model)
8. [Prerequisites](#prerequisites)
9. [Known Limitations & Manual Steps](#known-limitations--manual-steps)

---

## Demo Overview

**TripWise** is a usage-based insurance (UBI) / telematics demo that illustrates the full lifecycle a P&C carrier cares about:

| Business Capability | What the Demo Shows |
|---|---|
| **Risk & Pricing** | Driving behavior scores derived from trip telemetry → XGBoost model predicts a fair premium discount |
| **Embedded Distribution** | Contextual per-trip insurance offers (weather, zone, road-condition riders) surfaced at the moment of risk |
| **Conversion Analytics** | Full funnel from offers shown → click → sign-up, sliced by trigger, product, trip phase, and geography |
| **Agent Productivity** | A single portal for an insurance agent to review drivers, adjust premiums, and generate personalized outreach via an LLM |
| **Natural-Language Analytics** | Genie lets business users ask questions over the demo tables in plain English |

The demo deploys end-to-end as a **Databricks Asset Bundle** (`databricks.yml`). All workspace-specific values (SQL warehouse, Genie space, Lakebase connection, serving endpoint names) are bundle variables — nothing is hardcoded.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         DATA INGESTION & STORAGE                            │
│                                                                             │
│  ┌──────────────────┐   ┌──────────────────────────────────────────────┐   │
│  │  Synthetic Data  │   │  Lakebase (Autoscaling Postgres)             │   │
│  │  Generation      │   │  ┌─────────────────────────────────────┐    │   │
│  │  (setup job)     │   │  │  devices table (real-time stream)   │    │   │
│  └────────┬─────────┘   │  └─────────────────────────────────────┘    │   │
│           │             └──────────────────────┬───────────────────────┘   │
│           │                                    │                           │
│           ▼                                    │                           │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                  Unity Catalog  {catalog}.{schema}                  │   │
│  │                                                                     │   │
│  │  BRONZE (raw)          SILVER (cleaned)       GOLD (analytics)      │   │
│  │  ─────────────         ────────────────       ───────────────────   │   │
│  │  device_telemetry      device_telemetry        dim_drivers           │   │
│  │  trips (raw)           trips (enriched)        policies              │   │
│  │  policies (raw)        offers (enriched)       trips (fact)          │   │
│  │  CDC tables                                    fact_offers           │   │
│  │                                                fact_conversions      │   │
│  │                                                agg_offer_performance │   │
│  │                                                agg_driver_conversions│   │
│  │                                                agg_location          │   │
│  │                                                ml_premium_features   │   │
│  │                                                                     │   │
│  │  UC Volume (MLflow artifacts)                                       │   │
│  │  UC Registered Model: premium_forecast_model @champion              │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                    │                          │
                    ▼                          ▼
┌───────────────────────────┐   ┌─────────────────────────────────────────┐
│   ML / SERVING LAYER      │   │   ANALYTICS & AI LAYER                  │
│                           │   │                                         │
│  MLflow Tracking          │   │  Lakeview Dashboard                     │
│  (experiment + runs)      │   │  (Offer Performance & Driver            │
│                           │   │   Conversion)                           │
│  Model Serving Endpoint   │   │                                         │
│  (XGBoost premium         │   │  Genie Space                            │
│   forecast, scale-to-zero)│   │  (NL queries over Gold tables)          │
│                           │   │                                         │
│  AI Gateway / Foundation  │   │  SQL Warehouse                          │
│  Model Endpoint (LLM)     │   │  (query engine for app + dashboard)     │
└───────────┬───────────────┘   └──────────────────┬──────────────────────┘
            │                                      │
            └──────────────────┬───────────────────┘
                               ▼
              ┌────────────────────────────────────┐
              │   TripWise App (Databricks Apps)   │
              │   Flask / Python                   │
              │                                    │
              │  /analytics   — embedded Lakeview  │
              │  /insights    — custom Plotly KPIs │
              │  /genie       — Genie chat UI       │
              │  /agent       — premium actions +  │
              │                 LLM email gen       │
              │  /offer       — device offer target │
              │  /registrations — Lakebase stream  │
              └────────────────────────────────────┘
```

---

## Databricks Products Used

### Lakeflow / Databricks Jobs (Setup Pipeline)

The `tripwise_setup` job orchestrates a six-task sequential pipeline that builds all demo data and ML artifacts:

| Task | Function |
|---|---|
| **UC Scaffolding** | Idempotently creates the catalog, schema, and UC Volume for MLflow artifacts |
| **Sample Data Generation** | Generates synthetic data for 1,500 drivers, ~10,000 trips, offers, conversions, and policies across a multi-year lifecycle (2022–2026) with realistic geographic and behavioral distributions |
| **Aggregate Table Build** | Computes `agg_offer_performance`, `agg_driver_conversions`, and `agg_location` (the last using `AI_QUERY` + `AI_EXTRACT` against the LLM endpoint to reverse-geocode GPS coordinates to US states) |
| **Feature Table Creation** | Joins `dim_drivers`, `trips`, and `policies` into a single `ml_premium_features` table used for both training and inference |
| **Model Training** | Trains an XGBoost regressor (via scikit-learn Pipeline with `StandardScaler` + `OrdinalEncoder`) to predict `discount_pct`; logs to MLflow and registers the model in Unity Catalog with a `@champion` alias |
| **Endpoint Deployment** | Creates or updates a Model Serving endpoint pointing to the `@champion` model version |

A companion `tripwise_teardown` job reverses all of the above in dependency order (endpoint → model → tables → volume → optional schema drop).

### Unity Catalog

Unity Catalog is the governance backbone for the entire demo:

- **Catalog & Schema**: all Delta tables, the ML feature table, and the registered model live under a single `{catalog}.{schema}` namespace, configurable via bundle variables
- **UC Volume**: stores MLflow experiment artifacts (model binaries, feature manifests) so they are governed and portable
- **UC Model Registry**: the XGBoost model is registered as `{catalog}.{schema}.premium_forecast_model` with a `@champion` alias; the serving endpoint always loads `@champion`, enabling zero-downtime retraining
- **Governance**: the app service principal is granted `SELECT` on tables, `CAN_QUERY` on the serving endpoint, and `CAN_USE` on the SQL warehouse — all documented in the manual deploy guide

### Databricks Model Serving

- A **scale-to-zero** Model Serving endpoint wraps the UC-registered XGBoost model
- The endpoint accepts a driver feature vector (driving score, trip behavior aggregates, risk tier, state, coverage level) and returns a `predicted_discount_pct`
- The Flask app calls this endpoint from the **Agent Actions** page; the adjusted premium is derived client-side as `base_premium × (1 − predicted_discount / 100)`
- The endpoint is deployed programmatically via the Databricks SDK (`serving_endpoints.create` / `update_config`) and waits for `READY` state before the setup job completes

### Genie (AI/BI)

- A **Genie space** is created manually (it cannot be expressed as a bundle resource) and pointed at the Gold-layer tables
- The Flask app embeds Genie via the REST API (`/api/2.0/genie/spaces/{space_id}/start-conversation` and `…/messages`), using service-principal OAuth tokens
- The app polls Genie's message state machine (`SUBMITTED → ASKING_AI → EXECUTING_QUERY → COMPLETED`) and renders either text responses or tabular query results
- Sample questions are pre-wired in the UI (top converting triggers, best trip phase, active policy count, etc.)

### Lakeview Dashboard (AI/BI)

- The **"Offer Performance & Driver Conversion"** dashboard is defined as a `.lvdash.json` file and deployed as a bundle resource (`resources.dashboards`)
- It is embedded in the app's `/analytics` route via an `<iframe>` using a dashboard-scoped OAuth token (separate from the Genie token, requiring `dashboards.lakeview-embedded:read` scope)
- Dashboard datasets query the Gold tables directly via the SQL warehouse; computed columns (Risk Level, Trip Score Band, Engagement Rate, etc.) are defined in the dashboard JSON

### MLflow

- MLflow tracking is used during model training: parameters, metrics (`mae_discount_pct`, `r2_discount_pct`), a feature manifest JSON artifact, and the model itself are all logged to an experiment
- The experiment artifact location is a UC Volume path, keeping artifacts governed
- `mlflow.sklearn.log_model` registers the model directly to Unity Catalog via `registry_uri="databricks-uc"`
- At inference time, the serving endpoint loads the model from the UC registry using the `@champion` alias

### Databricks Apps

- The entire agent portal is a **Flask application** deployed as a Databricks App (`tripwise-{target}`)
- The app runs as its own service principal (Databricks Apps default identity)
- All configuration (host, warehouse ID, dashboard ID, Genie space ID, LLM endpoint, serving endpoint, Lakebase connection) is injected as environment variables by the bundle at deploy time — no workspace-specific values are hardcoded
- The app uses the **Databricks SDK for Python** (`WorkspaceClient`) for SQL warehouse queries, serving endpoint calls, and Lakebase OAuth token minting

### Lakebase (Postgres-Compatible OLTP)

- An **autoscaling Lakebase** instance holds the real-time device-registration stream
- The app authenticates by calling `/api/2.0/postgres/credentials` with the endpoint path to mint a short-lived OAuth token, then connects via `psycopg2`
- The **Device Registrations** page polls Lakebase directly and renders a live registrations-per-second chart
- The **Agent Offer Action** page reads device location from Lakebase, reverse-maps it to a US state, and looks up the top converting trigger for that state from the Gold `agg_location` table to recommend an embedded product
- A streaming notebook (optional) inserts devices at variable rates (normal / burst / dip pattern) to simulate real-time activity

### SQL Warehouse

- A single SQL warehouse (ID supplied as a bundle variable) serves all analytical queries from the app and the Lakeview dashboard
- The app executes SQL via `WorkspaceClient` (`sql.execute` / `StatementState` polling)
- The warehouse ID is also wired into the dashboard bundle resource

### AI Gateway / Foundation Model Endpoint

- A foundation model endpoint (LLM) is used in two places:
  1. **Aggregate table build**: `AI_QUERY` + `AI_EXTRACT` SQL functions call the LLM to reverse-geocode GPS coordinates to US state names during the `agg_location` ETL
  2. **Agent Actions**: the app calls the LLM endpoint via the Databricks SDK (`serving_endpoints.query` with `ChatMessage` objects) to generate personalized retention and acquisition emails for selected drivers
- The endpoint name is a bundle variable (defaulting to a Databricks-hosted Meta Llama model, as an illustrative example)

---

## Data Model & Medallion Layers

The schema definition notebook documents the full intended medallion architecture. The setup job populates the Gold layer directly with synthetic data (Bronze and Silver layers are defined in the schema but are populated by the optional streaming ingest path).

### Bronze Layer (Raw Ingest)

| Table | Source | Content |
|---|---|---|
| `device_telemetry` | Zerobus streaming ingest (optional) | Raw GPS + accelerometer events, one row per telemetry point |
| `trips` (bronze) | Bronze ingest | Raw trip events with start/end markers |
| `policies` (bronze) | CDC from Lakebase | Raw policy events from offer conversions |
| `devices_cdc` | CDC from Lakebase | Device registration changes |
| `offers_cdc` | CDC from Lakebase | Offer events |
| `offer_responses_cdc` | CDC from Lakebase | User responses to offers |
| `brickwise_device_data` | Zerobus streaming | Live telematics (current window) |
| `brickwise_device_data_history` | Zerobus streaming | Historical telematics archive |

### Silver Layer (Cleaned & Enriched)

| Table | Transformations |
|---|---|
| `device_telemetry` (silver) | Timestamp parsing, acceleration magnitude calculation, date partitioning |
| `trips` (silver) | Start/end event joining, speed metric calculation, risk context percentages, trip score |
| `offers` (silver) | Join with products and responses, trip phase classification, score banding |

### Gold Layer (Analytics-Ready, Unity Catalog)

| Table | Role |
|---|---|
| `dim_drivers` | Driver dimension: score, risk tier, address, embedded policy flag |
| `policies` | Policy fact: full-term and embedded trip policies, premium, discount, coverage level |
| `trips` | Trip fact: aggregated behavior metrics, offer metrics, conversion flag |
| `fact_offers` | Offer grain: trigger, phase, click/sign-up flags, driver score at offer time |
| `fact_conversions` | Conversion grain: converting trigger, product, trip phase, days/trips to convert |
| `agg_offer_performance` | Daily aggregate: click rate, conversion rate, revenue by trigger/phase/product |
| `agg_driver_conversions` | Driver-level conversion summary: days to convert, offers seen before conversion |
| `agg_location` | State-level top converting trigger (LLM-derived from GPS coordinates) |
| `ml_premium_features` | ML feature table: one row per active driver, joined from drivers + trips + policies |
| `products` | Product catalog: base and embedded per-trip products with pricing |

### Key Relationships

```
dim_drivers ──< trips ──< fact_offers ──< fact_conversions
     │                                          │
     └──< policies ──────────────────────────────┘
                                    │
                              ml_premium_features
```

---

## Component Deep-Dives

### Sample Data Generation

The primary data generation notebook creates a realistic multi-year dataset:

- **1,500 drivers** with staggered onboarding (2022–2026), assigned to 14 US metro regions with weighted geographic distributions
- **~10,000 trips** distributed non-uniformly (3–20 trips per driver), only in years the driver is active
- **Per-region trigger weights**: different metros have different dominant risk triggers (e.g., dense urban areas skew toward `leaving_home_zone`; desert/suburban areas skew toward `rough_road_conditions`; weather-heavy metros skew toward `inclement_weather`)
- **Per-year conversion targets** that increase from ~42% (2022) to ~68% (2026), reflecting product maturity
- **Driver score** inversely correlated with incident counts and miles driven
- **State-level premium multipliers** applied to full-term policy premiums
- **Referential integrity** enforced: all offer `trip_id` references exist in the trips table; embedded policy `trip_id` and `offer_id` references are consistent

### ML Pipeline

```
ml_premium_features
        │
        ▼
ColumnTransformer
  ├── StandardScaler (14 numeric features)
  └── OrdinalEncoder (4 categorical features: risk_tier, state, coverage_level, policy_type)
        │
        ▼
XGBRegressor (n_estimators=300, max_depth=6, learning_rate=0.05)
        │
        ▼
Predict: discount_pct
        │
        ▼
Caller derives: adjusted_premium = base_premium × (1 − discount_pct / 100)
```

The model is logged to MLflow, registered in Unity Catalog, and the latest version is promoted to the `@champion` alias. The serving endpoint always loads `@champion`, so retraining + re-running the deploy notebook rolls the endpoint to the new version without changing any configuration.

### Flask App Routes

| Route | Function |
|---|---|
| `/analytics` | Embeds the Lakeview dashboard in an iframe with a dashboard-scoped OAuth token |
| `/insights` | Custom analytics page: KPI tiles, policy growth charts, geo bar chart, product revenue, Sankey diagram (trigger → phase → product), driver tier donut, score scatter — all powered by Plotly and backend API endpoints |
| `/genie` | Genie chat interface with sample questions and conversation continuity |
| `/agent` | Driver selector → policy details → AI Forecast (calls serving endpoint) → premium/discount adjustment → LLM email generation |
| `/offer` | Device selector (from Lakebase) → state derivation → `agg_location` lookup → embedded product recommendation → LLM offer email generation |
| `/registrations` | Live Lakebase device registration stream: registrations-per-second chart, table truncate, job trigger |

### Streaming Device Registration

An optional notebook streams device registrations into Lakebase at variable rates:

- **Normal mode**: 1–10 devices/second
- **Burst mode** (~3–5 seconds every ~15–20 seconds): 8–15 devices/second  
- **Dip mode** (~3–5 seconds after burst): 0–2 devices/second

This simulates realistic OLTP write patterns and makes the `/registrations` page visually interesting. The notebook is parameterized and can be triggered from the app UI.

---

## Data Flow

```
1. SETUP JOB (one-time, idempotent)
   ┌─────────────────────────────────────────────────────────────────┐
   │  UC Scaffold → Sample Data → Aggregates → Features → Train → Deploy
   └─────────────────────────────────────────────────────────────────┘

2. OPTIONAL STREAMING (continuous)
   Zerobus → brickwise_device_data (Delta, live window)
   Streaming notebook → Lakebase devices table

3. APP REQUEST FLOWS
   
   Analytics Dashboard:
   Browser → App (/analytics) → OAuth token → Lakeview iframe
   
   Performance Insights:
   Browser → App (/insights) → SQL Warehouse → Gold tables → Plotly charts
   
   Genie:
   Browser → App (/genie) → Genie REST API → SQL Warehouse → Gold tables
   
   Agent Actions (Premium Forecast):
   Browser → App (/agent) → SQL Warehouse (driver + policy data)
                          → Model Serving Endpoint (predict discount_pct)
                          → LLM Endpoint (generate email)
   
   Agent Offer Action:
   Browser → App (/offer) → Lakebase (device location)
                          → SQL Warehouse (agg_location lookup)
                          → LLM Endpoint (generate offer email)
   
   Device Registrations:
   Browser → App (/registrations) → Lakebase (direct Postgres query)
```

---

## Deployment Model

The demo uses a **Databricks Asset Bundle** with two targets:

| Target | Mode | Purpose |
|---|---|---|
| `dev` | `development` | Default; name-mangled resources, paused schedules |
| `prod` | `production` | Published FINS demo; no name mangling |

### Bundle Resources

| Resource Type | Resource | Notes |
|---|---|---|
| App | TripWise Flask app | Deployed to Databricks Apps; env vars injected at deploy |
| Job | `tripwise_setup` | 6-task sequential pipeline; idempotent |
| Job | `tripwise_teardown` | Reverse teardown; `drop_schema` flag optional |
| Dashboard | Offer Performance & Driver Conversion | Deployed from `.lvdash.json`; wired to SQL warehouse |

### Bundle Variables

All workspace-specific configuration is expressed as bundle variables:

| Variable | Description |
|---|---|
| `catalog` | UC catalog name |
| `schema` | UC schema name |
| `warehouse_id` | SQL warehouse ID |
| `llm_endpoint` | Foundation model endpoint name |
| `serving_endpoint_name` | Premium forecast model serving endpoint name |
| `genie_space_id` | Genie space ID (set after manual creation) |
| `lakebase_host` | Lakebase Postgres endpoint host |
| `lakebase_instance_name` | Lakebase instance name |
| `lakebase_endpoint` | Autoscaling Lakebase endpoint path |
| `lakebase_user` | App service principal application ID (Postgres role) |
| `lakebase_schema` | Lakebase Postgres schema |

---

## Prerequisites

### Workspace Requirements

- Databricks workspace with:
  - Unity Catalog enabled
  - Databricks Apps enabled
  - Model Serving enabled
  - Genie (AI/BI) enabled
  - A running SQL warehouse
  - Access to a foundation model endpoint (via AI Gateway or Databricks-hosted models)

### CLI & Tooling

- Databricks CLI ≥ 1.4, authenticated to the target workspace (`databricks auth login`)
- Python 3.9+ (for local development; the app runtime is managed by Databricks Apps)

### Manual Pre-Deploy Steps

Three components cannot be expressed as bundle resources and must be created once per workspace before or alongside bundle deployment:

1. **Genie Space** — create manually in the workspace UI, add the Gold-layer tables, copy the space ID into the bundle variable `genie_space_id`

2. **Autoscaling Lakebase Instance** — create the instance, create the `{lakebase_schema}.devices` table with the required columns (`device_id`, `driver_name`, `registered_at`, `last_active`, `timestamp`, `registration_latitude`, `registration_longitude`), and federate the app service principal as a Postgres role:
   ```bash
   databricks postgres create-role \
     --instance-name {instance_name} \
     --principal {app_service_principal_application_id}
   ```

3. **`zerobus` Secret Scope** (optional, only for live telemetry streaming) — create a secret scope named `zerobus` with keys `ingest_url`, `workspace_url`, `client_id`, `client_secret`

### Post-Deploy Grants

After the first `databricks bundle run tripwise_setup`, grant the app service principal:

- `CAN_USE` on the SQL warehouse
- `CAN_QUERY` on the premium forecast serving endpoint
- `SELECT` on `{catalog}.{schema}` tables
- `CAN_USE` / query on the Genie space
- The Lakebase Postgres role (USAGE + SELECT + INSERT on the demo schema)

---

## Known Limitations & Manual Steps

| Limitation | Detail |
|---|---|
| **Genie space not bundle-deployable** | Must be created manually; space ID must be pasted into bundle variables |
| **Lakebase instance not bundle-deployable** | Must be created manually; service-principal role federation requires the CLI command above |
| **App SP grants not automated** | The bundle does not auto-grant the app service principal; grants must be applied manually after the first deploy |
| **Bronze/Silver layers are schema-only** | The setup job populates Gold directly with synthetic data; Bronze and Silver are defined in the schema notebook but are only populated by the optional Zerobus streaming path |
| **`agg_location` uses LLM reverse-geocoding** | The `load_agg_tables` notebook calls `AI_QUERY` + `AI_EXTRACT` to derive US states from GPS coordinates; this requires the LLM endpoint to be available and the SQL warehouse to support AI functions |
| **Dashboard OAuth requires SP credentials** | The Lakeview dashboard embedding uses a separate OAuth token with dashboard-specific scopes; `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` must be available to the app at runtime (not injected by the bundle — requires a separate secrets mechanism or manual configuration) |
| **Vector Search not used** | This demo does not use Databricks Vector Search; semantic similarity search over driver or policy data is not implemented |