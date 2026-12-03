# TripWise — Insurance Telematics Demo: Setup Guide

## Overview

**TripWise** is a usage-based (telematics) insurance demo on Databricks. It demonstrates how a carrier can score driver behavior from trip telemetry, surface **embedded per-trip insurance offers** at contextually relevant moments, predict fair premium discounts with a governed ML model, and let an agent act on all of it from a single portal — with natural-language analytics via Genie.

The entire demo deploys as a **Databricks Asset Bundle** (`databricks.yml`) and stands up in any workspace with `databricks bundle deploy`.

### Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Stores all demo tables, the ML feature table, and the registered XGBoost model |
| **Delta Lake** | Storage format for all fact, dimension, aggregate, and telemetry tables |
| **Databricks SQL / SQL Warehouse** | Powers all app queries and the Lakeview dashboard |
| **MLflow (UC-backed)** | Tracks training runs; registers and aliases the premium-forecast model |
| **Model Serving** | Hosts the scale-to-zero XGBoost endpoint for real-time discount prediction |
| **AI Gateway / Foundation Models** | LLM endpoint used for email generation and AI-assisted location extraction |
| **Genie** | Natural-language Q&A over TripWise tables, embedded in the app |
| **Lakeview Dashboards** | "Offer Performance & Driver Conversion" dashboard, embedded in the app |
| **Lakebase (Postgres)** | OLTP store for the real-time device-registration stream |
| **Databricks Apps** | Hosts the Flask agent portal (analytics, Genie, premium actions, offer targeting) |
| **Databricks Asset Bundles** | Orchestrates the full deploy: app, jobs, dashboard, variables |
| **Databricks Workflows** | Setup and teardown jobs that build data → aggregates → ML → endpoint |

---

## Architecture Summary

```
Synthetic Data Generation
        │
        ▼
Unity Catalog ({catalog}.{schema})
  dim_drivers / policies / trips
  fact_offers / fact_conversions
  agg_offer_performance / agg_driver_conversions / agg_location
  ml_premium_features
  brickwise_device_data / brickwise_device_data_history
        │
        ├──► Lakeview Dashboard (embedded in app)
        ├──► Genie Space (natural-language Q&A)
        ├──► XGBoost Model → UC Model Registry → Model Serving Endpoint
        └──► Flask App (Databricks App)
                  ├── Analytics (KPIs, funnel, Sankey, geo, scatter)
                  ├── Embedded Dashboard
                  ├── Genie AI Assistant
                  ├── Agent Actions (predict discount, adjust premium, generate email)
                  ├── Agent Offer Action (device → state → product recommendation)
                  └── Device Registrations (Lakebase live stream)

Lakebase (Postgres) ──► Device registration stream ──► App registrations view
```

---

## Prerequisites

Before deploying, ensure the following are in place:

1. **Databricks CLI ≥ 1.4** installed and authenticated to the target workspace:
   ```bash
   databricks auth login --host https://<your-workspace-host>
   ```

2. **A SQL Warehouse** in the target workspace. Note its warehouse ID (visible in the warehouse URL or settings page).

3. **Sufficient permissions** in the target workspace to:
   - Create Unity Catalog catalogs, schemas, volumes, and tables
   - Create and manage Model Serving endpoints
   - Deploy Databricks Apps
   - Create Databricks Workflows jobs

4. **Manual components** created before deploying (see [Manual Setup Steps](#manual-setup-steps) below):
   - A Genie space
   - An autoscaling Lakebase instance with service-principal role federation
   - (Optional) A `zerobus` secret scope for live telemetry ingest

---

## Manual Setup Steps

These components cannot be expressed in the bundle and must be created once per workspace. Complete steps 1–3 **before** running `databricks bundle deploy`, and step 4 **after** the setup job has run.

### Step 1 — Create a Genie Space → provides `genie_space_id`

Genie spaces are not a bundle resource and must be created manually.

1. In the workspace, navigate to **Genie → New space**, backed by the SQL warehouse you identified in prerequisites.
2. Add the following tables from `{catalog}.{schema}`:
   - `dim_drivers`
   - `policies`
   - `trips`
   - `fact_offers`
   - `fact_conversions`
   - `agg_driver_conversions`
   - `agg_location`
3. Copy the space ID from the URL: `/genie/rooms/<space_id>`.
4. Record this value — you will set it as `genie_space_id` in the bundle variables.

### Step 2 — Create an Autoscaling Lakebase Instance → provides `lakebase_*` variables

The app and the device-registration streaming notebook read from a **Lakebase** (autoscaling Postgres) instance.

1. Create or confirm an autoscaling Lakebase instance in the workspace.
2. Note the following values and set them in `databricks.yml` under `targets.<target>.variables`:

   | Variable | Description |
   |---|---|
   | `lakebase_host` | Lakebase endpoint host (e.g., `ep-<name>.database.<region>.cloud.databricks.com`) |
   | `lakebase_instance_name` | Lakebase database instance name |
   | `lakebase_endpoint` | Autoscaling endpoint path: `projects/<instance>/branches/<branch>/endpoints/<ep>` |
   | `lakebase_user` | The app service principal's application ID (used as the Postgres role) |
   | `lakebase_schema` | Postgres schema for the device-registration stream (e.g., `tripwise_demo`) |

3. The `{lakebase_schema}.devices` table must exist with columns:
   `device_id`, `driver_name`, `registered_at`, `last_active`, `timestamp`, `registration_latitude`, `registration_longitude`.
   This table is populated by running the device-registration streaming notebook (see [Optional: Live Streaming Ingest](#optional-live-streaming-ingest)).

4. **Federate the app service principal as a Postgres role** on the autoscaling instance using the Databricks CLI. Do **not** use raw `CREATE ROLE` for autoscaling instances:
   ```bash
   databricks postgres create-role \
     --instance-name {lakebase_instance_name} \
     --principal {app-service-principal-application-id}
   ```
   Then grant that role `USAGE`, `SELECT`, and `INSERT` on the `{lakebase_schema}` schema as needed.

### Step 3 — (Optional) Create the `zerobus` Secret Scope

This is only required for the optional live telemetry ingest showcase. The core demo does not need it — the sample data generation notebook already lands the telemetry history table.

```bash
databricks secrets create-scope zerobus
databricks secrets put-secret zerobus ingest_url
databricks secrets put-secret zerobus workspace_url
databricks secrets put-secret zerobus client_id
databricks secrets put-secret zerobus client_secret
```

### Step 4 — Grant the App Service Principal (post-deploy)

After the first deploy and setup job run, grant the app's service principal:

- `CAN_USE` on the SQL warehouse (`{warehouse_id}`)
- `CAN_QUERY` on the model serving endpoint (created by the setup job)
- `SELECT` on all tables in `{catalog}.{schema}`
- `CAN_USE` / query access on the Genie space from Step 1
- The Lakebase Postgres role from Step 2

---

## Bundle Configuration

All workspace-specific values are bundle variables — nothing is hardcoded in the app or notebook code.

### Key Variables

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog catalog for all demo objects | `financial_services` |
| `schema` | Schema within the catalog | `insurance_trip_wise` |
| `warehouse_id` | SQL warehouse ID (**must be set per workspace**) | _(empty)_ |
| `llm_endpoint` | Foundation model endpoint for email/AI generation | `databricks-meta-llama-3-3-70b-instruct` |
| `serving_endpoint_name` | Model serving endpoint name for the premium-forecast model | `premium_forecast_tripwise` |
| `genie_space_id` | Genie space ID from Step 1 (**must be set per workspace**) | _(empty)_ |
| `lakebase_host` | Lakebase endpoint host | _(empty)_ |
| `lakebase_instance_name` | Lakebase instance name | _(empty)_ |
| `lakebase_endpoint` | Autoscaling Lakebase endpoint path | _(empty)_ |
| `lakebase_user` | Postgres role (app SP application ID) | _(empty)_ |
| `lakebase_schema` | Lakebase Postgres schema | `tripwise_demo` |

### Configuring Variables

Edit `targets.dev.variables` (or `targets.prod.variables`) in `databricks.yml`, or pass overrides on the command line:

```bash
# Via environment variable
export BUNDLE_VAR_warehouse_id=<your-warehouse-id>

# Or via --var flag at deploy time
databricks bundle deploy -t dev --var="warehouse_id=<id>" --var="genie_space_id=<id>"
```

### Targets

The bundle defines two targets:

| Target | Mode | Use |
|---|---|---|
| `dev` | `development` (default) | Development/testing; name-mangling and schedule pausing enabled |
| `prod` | `production` | Published FINS demo; deploy explicitly with `-t prod` |

---

## Step-by-Step Deployment

### 1. Clone the Repository and Configure

```bash
git clone <repo-url>
cd <repo-directory>
```

Edit `databricks.yml` — set the required variables under `targets.dev.variables` (or pass them via `--var`):

```yaml
targets:
  dev:
    variables:
      warehouse_id: "<your-sql-warehouse-id>"
      genie_space_id: "<your-genie-space-id>"
      lakebase_host: "<your-lakebase-host>"
      lakebase_instance_name: "<your-instance-name>"
      lakebase_endpoint: "<projects/.../endpoints/primary>"
      lakebase_user: "<app-service-principal-application-id>"
      lakebase_schema: "tripwise_demo"
```

### 2. Validate the Bundle

```bash
databricks bundle validate -t dev
```

Resolve any validation errors before proceeding.

### 3. Deploy the Bundle

```bash
databricks bundle deploy -t dev
```

This deploys:
- The **TripWise Flask app** (`tripwise-dev`) as a Databricks App
- The **`[dev] tripwise-setup`** workflow job
- The **`[dev] tripwise-teardown`** workflow job
- The **"TripWise - Offer Performance & Driver Conversion [dev]"** Lakeview dashboard

### 4. Build Data, Model, and Endpoint

Run the setup job (idempotent — safe to re-run):

```bash
databricks bundle run tripwise_setup -t dev
```

This executes the following tasks in sequence:

| Task | What It Does |
|---|---|
| `setup_uc` | Idempotently creates the UC catalog, schema, and MLflow-artifact volume |
| `load_sample_data` | Generates synthetic data: 1,500 drivers, ~10,000 trips, offers, conversions, policies across 2022–2026 |
| `load_agg_tables` | Builds aggregate tables: offer performance, driver conversions, location (uses LLM for geo-extraction) |
| `create_feature_table` | Joins drivers + trips + policies into the ML feature table |
| `train_premium_model` | Trains an XGBoost regressor, logs to MLflow, registers in UC, promotes to `@champion` alias |
| `deploy_endpoint` | Creates or updates the scale-to-zero Model Serving endpoint pointing to `@champion` |

The setup job takes approximately 15–25 minutes end-to-end (most time is the endpoint reaching `READY` state).

### 5. Grant App Service Principal Access

Complete [Step 4 of Manual Setup](#step-4--grant-the-app-service-principal-post-deploy) above.

### 6. Open the App

Navigate to **Apps** in the workspace sidebar and open the deployed **`tripwise-dev`** app. The app starts automatically via Flask on port 8000.

---

## Data: How It Is Sourced and Generated

All demo data is **fully synthetic** — no real customer data is used. The data generation pipeline is entirely contained in the setup job notebooks.

### Data Generation Approach

The primary data generation notebook creates a realistic, multi-year telematics insurance dataset:

- **1,500 synthetic drivers** with staggered onboarding across 2022–2026, unique names, vehicles, and US addresses drawn from 14 metropolitan regions
- **~10,000 trips** distributed non-uniformly across drivers (3–20 trips each), spanning January 2022 through March 2026
- **Driver lifecycle**: drivers are assigned an onboarding year and remain active for all subsequent years; full-term policies are created per driver per active year
- **Driving behavior**: each trip includes speed metrics, event counts (hard braking, rapid acceleration, sharp turns, speeding), and contextual risk percentages (night driving, high-risk area, inclement weather)
- **Embedded offers**: contextual per-trip offers are generated based on four trigger types — `leaving_home_zone`, `bad_neighborhood`, `inclement_weather`, `rough_road_conditions` — with region-specific trigger weights and per-trigger sign-up rates calibrated to realistic conversion distributions
- **Conversion targets**: per-year conversion rates increase from ~42% (2022) to ~68% (2026), reflecting product maturity
- **Premium calibration**: full-term premiums use state-level multipliers; embedded revenue is calibrated to 7–15% of full-term revenue
- **Geographic realism**: driver locations, trip coordinates, and offer triggers are drawn from US-wide region pools (NYC, Chicago, Dallas, LA, SF, Miami, etc.) with region-appropriate weights

### Tables Created

| Table | Type | Description |
|---|---|---|
| `dim_drivers` | Dimension | 1,500 drivers with scores, risk tiers, addresses, vehicle info |
| `policies` | Fact | Full-term and embedded-trip policies per driver per year |
| `trips` | Fact | ~10,000 trip summaries with driving metrics and offer outcomes |
| `fact_offers` | Fact | Per-trip embedded insurance offers with click/sign-up flags |
| `fact_conversions` | Fact | Conversion events with trigger, product, and driver context |
| `agg_offer_performance` | Aggregate | Daily offer metrics by trigger, trip phase, and product |
| `agg_driver_conversions` | Aggregate | Per-driver conversion journey metrics |
| `agg_location` | Aggregate | Top converting trigger by state (LLM-extracted from GPS coordinates) |
| `ml_premium_features` | ML Feature | Joined driver + trip + policy features for model training/inference |
| `brickwise_device_data` | Telemetry | Live telematics records (populated by optional streaming ingest) |
| `brickwise_device_data_history` | Telemetry | Historical telematics archive |

### Regenerating Synthetic Data

The setup job is **idempotent** — re-running it drops and recreates all tables:

```bash
databricks bundle run tripwise_setup -t dev
```

To regenerate only specific stages, run individual tasks via the Databricks Workflows UI or by re-running the corresponding notebook directly with the appropriate `catalog` and `schema` parameters.

---

## Optional: Live Streaming Ingest

Two optional notebooks extend the demo with live data:

### Device Registration Stream

The device-registration streaming notebook inserts synthetic device records into the Lakebase `{lakebase_schema}.devices` table at variable rates (normal: 1–10/sec, burst: 8–15/sec, dip: 0–2/sec), simulating real-time registrations across US regions.

Run it from the Databricks Workflows UI or directly as a notebook, passing the Lakebase connection parameters as widgets. The app's **Device Registrations** page shows a live chart of registrations per second and allows triggering this job from the UI.

### Telemetry Ingest via Zerobus

The telemetry ingest notebook streams simulated GPS/accelerometer records into the `brickwise_device_data` Delta table via the Zerobus streaming ingest SDK. This requires the `zerobus` secret scope (see [Step 3](#step-3--optional-create-the-zerobus-secret-scope)).

Parameters:
- `num_records` (default: 5,000) — total telemetry records to ingest
- `num_devices` (default: 10) — number of distinct devices
- `num_days` (default: 10) — days to spread trips across

---

## Running the App

After deployment and setup, the app is accessible from the workspace **Apps** page. It provides six views:

| View | Description |
|---|---|
| **Analytics Dashboard** | Embedded Lakeview dashboard (Offer Performance & Driver Conversion) |
| **Performance Insights** | Custom KPI tiles, growth charts, geo bar chart, Sankey diagram, driver scatter |
| **AI Assistant** | Genie-powered natural-language Q&A over TripWise tables |
| **Agent Actions** | Select a driver → run AI forecast → adjust premium/discount → generate personalized email via LLM |
| **Agent Offer Action** | Select a Lakebase-registered device → derive state → look up top trigger → recommend embedded product → generate offer email |
| **Device Registrations** | Live Lakebase registration chart, truncate/trigger controls |

All environment variables (warehouse ID, catalog/schema, endpoint names, Lakebase connection, Genie space ID, dashboard ID) are injected by the bundle at deploy time — no workspace-specific values are hardcoded in the app.

---

## Teardown

### Remove Data and Endpoint (keep app/jobs/dashboard)

```bash
databricks bundle run tripwise_teardown -t dev
```

This drops (in reverse dependency order): the model serving endpoint, the UC registered model, all demo tables, and the MLflow-artifact volume. The schema itself is preserved by default (it may be shared with other demos).

To also drop the schema:
```bash
# Pass the parameter via the Workflows job UI, or run the teardown notebook directly
# with drop_schema=true
```

### Remove App, Jobs, and Dashboard

```bash
databricks bundle destroy -t dev
```

### Full Reset

```bash
databricks bundle run tripwise_teardown -t dev   # drops endpoint, model, tables, volume
databricks bundle destroy -t dev                 # removes app, jobs, dashboard
```

Running `setup → teardown → setup` always returns to a clean, working state.

---

## Deploying to Production

```bash
# Configure targets.prod.variables in databricks.yml with prod workspace values, then:
databricks bundle validate -t prod
databricks bundle deploy   -t prod
databricks bundle run tripwise_setup -t prod
```

The `prod` target uses `mode: production`, which disables dev-mode name mangling and schedule pausing. Configure `targets.prod.variables` with the production workspace's warehouse ID, Genie space ID, and Lakebase values.

---

## Troubleshooting

| Issue | Resolution |
|---|---|
| `warehouse_id` is empty | Set it in `targets.<target>.variables` in `databricks.yml` or via `--var="warehouse_id=<id>"` |
| Endpoint never reaches `READY` | Check the Model Serving UI; a new endpoint can take 10–15 minutes on first deploy |
| App cannot query tables | Ensure the app service principal has `SELECT` on `{catalog}.{schema}` and `CAN_USE` on the warehouse |
| Genie returns no results | Confirm the Genie space ID is correct and the app SP has query access to the space |
| Lakebase connection fails | Verify the `lakebase_endpoint` path is correct and the SP role federation was completed |
| `agg_location` is empty | The LLM-based geo-extraction in the aggregates notebook requires a valid `llm_endpoint`; confirm the endpoint name is accessible |