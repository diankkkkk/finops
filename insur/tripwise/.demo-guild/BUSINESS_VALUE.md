# TripWise: Usage-Based Insurance on Databricks

## Executive Summary

TripWise is a fully deployable, end-to-end **usage-based insurance (UBI)** demonstration built natively on Databricks. It shows how a personal lines carrier can close the loop between raw telematics, behavior-based pricing, contextual embedded-insurance distribution, and agent-facing analytics — all governed through Unity Catalog and deployed as a single Databricks Asset Bundle.

---

## Business Context & Customer Pain

### The Problem

Personal lines carriers face a structural tension between three competing pressures:

1. **Pricing accuracy vs. customer fairness.** Traditional actuarial models price on static demographics and historical loss data. Safe drivers subsidize risky ones, creating adverse selection and churn among the best customers.
2. **Distribution cost and timing.** Standard policy sales happen at renewal — once a year, in a low-context moment. The actual moment of risk (a storm, an unfamiliar neighborhood, a rough road) passes without a product being offered.
3. **Conversion opacity.** Marketing teams know how many offers were sent; they rarely know *which contextual trigger, at which point in a trip, for which driver segment* actually converts — making optimization guesswork.

### The Opportunity

Telematics data from connected devices creates a continuous, high-resolution signal of driver behavior. Carriers that can act on that signal in real time can:

- **Price more accurately** by replacing demographic proxies with observed behavior.
- **Distribute at the moment of need** by surfacing a per-trip add-on product exactly when a risk event is detected.
- **Optimize the offer funnel** by measuring conversion from trigger → click → sign-up at the trip-phase level.

TripWise demonstrates all three capabilities on a single platform.

---

## Target Persona & Audience

| Persona | What They See in TripWise |
|---|---|
| **Chief Actuary / Pricing Leader** | Behavior-based ML model predicting discount percentage; feature importance tied to real driving signals (hard braking, night driving, high-risk area exposure) |
| **Head of Embedded / Affinity Distribution** | Contextual offer engine surfacing per-trip products at the moment a risk trigger fires; conversion funnel from trigger → product → revenue |
| **Insurance Agent / Underwriter** | Agent portal to review a driver's behavioral profile, run an AI-predicted discount, adjust premium, and generate a personalized retention email |
| **Analytics / BI Leader** | Lakeview dashboard and natural-language Genie assistant over the full data estate — no SQL required |
| **Platform / Data Engineering Leader** | Single Asset Bundle deployment; Unity Catalog governance; Lakebase for real-time OLTP; scale-to-zero Model Serving |

---

## Demo Narrative

The demo tells a coherent story across four acts:

**Act 1 — The Data Foundation.** A synthetic but realistic population of drivers (illustratively, ~1,500 drivers across major US metro areas, with staggered onboarding from 2022 through 2026) generates trip telemetry, policy records, and offer/conversion events. Data is ingested into Unity Catalog through a governed pipeline: raw telemetry → aggregated trip summaries → ML feature table. A separate real-time stream of device registrations flows through **Lakebase** (Databricks' managed PostgreSQL), simulating the OLTP workload of a live telematics platform.

**Act 2 — Behavior-Based Pricing.** An XGBoost model trained on the feature table predicts the recommended premium discount for each driver based on observed behavior: driving score, trip count, average speed, rapid acceleration frequency, night driving exposure, high-risk area percentage, and embedded-offer conversion history. The model is registered in Unity Catalog with a `@champion` alias and deployed to a **scale-to-zero Model Serving endpoint**. An agent can select any driver, click "AI Forecast," and receive a model-predicted discount with a behavioral explanation — then save the adjusted premium directly to the policy record.

**Act 3 — Embedded Distribution at the Moment of Risk.** When a driver leaves their home zone, enters a high-crime area, encounters inclement weather, or hits rough road conditions, the platform fires a contextual offer for the matching per-trip product (e.g., Extended Zone Protection, Adverse Weather Cover, Roadside On-Demand). The offer page in the agent portal pulls live device registrations from Lakebase, derives the driver's state from GPS coordinates using an LLM call, looks up the top-converting trigger for that state from the aggregated location table, and recommends the matching embedded product — then generates a personalized outreach email via the **AI Gateway LLM endpoint**.

**Act 4 — Conversion Analytics & Natural Language Exploration.** The **Lakeview dashboard** (*Offer Performance & Driver Conversion*) surfaces the full funnel: offers shown → clicked → converted, broken down by trigger, trip phase, product, and geography. A Sankey chart traces the path from trigger type through trip phase to product purchased. The **Genie AI assistant** lets any business user ask questions in plain English — "Which trip phase has the best conversion rate?" or "Show me drivers with the highest driving scores" — and receive SQL-backed answers without writing a query.

---

## Databricks Products Used

### Data & Storage
- **Unity Catalog** — single governance layer for all tables, the ML feature table, the registered model, and the MLflow artifact volume. All catalog/schema references are parameterized; no paths are hardcoded.
- **Delta Lake** — all analytical tables (drivers, trips, policies, offers, conversions, aggregates) stored as Delta with partition pruning on date columns.
- **Lakebase (managed PostgreSQL)** — real-time OLTP store for device registrations and the live offer stream. The app authenticates via OAuth token minted from the Databricks SDK; no static credentials.

### Data Engineering & Pipelines
- **Databricks Jobs (via Asset Bundle)** — a multi-task setup job orchestrates: UC scaffolding → sample data generation → aggregate table build → ML feature table creation → model training → endpoint deployment. An idempotent teardown job reverses every step.
- **Databricks Asset Bundles** — the entire demo (app, jobs, dashboard, variables) deploys with `databricks bundle deploy`. All workspace-specific values (warehouse ID, Lakebase connection, endpoint names) are bundle variables — nothing is hardcoded.

### AI & Machine Learning
- **MLflow (UC-integrated)** — experiment tracking, model logging, and UC model registry with `@champion` alias promotion. Artifacts stored in a UC Volume.
- **Model Serving (scale-to-zero)** — the XGBoost premium-forecast model is deployed to a scale-to-zero endpoint. The agent portal calls it in real time to predict discount percentage for a selected driver.
- **AI Gateway / Foundation Model endpoint** — used in two places: (1) the aggregate pipeline calls `ai_query()` + `ai_extract()` in SQL to reverse-geocode GPS coordinates to US states at scale; (2) the agent portal calls the LLM endpoint to generate personalized retention and offer emails.
- **Genie (AI/BI)** — a Genie space backed by the demo tables enables natural-language analytics for business users. Embedded directly in the agent portal via the Genie Spaces API.

### Analytics & Visualization
- **Lakeview Dashboards (AI/BI)** — the *Offer Performance & Driver Conversion* dashboard is defined as a JSON artifact in the bundle and deployed automatically. It covers revenue KPIs, conversion funnel, offer performance by trigger and trip phase, driver score distribution, and policy lifecycle metrics.
- **Databricks SQL (SQL Warehouse)** — all app queries and dashboard queries run against a shared SQL warehouse; the warehouse ID is a bundle variable.

### Application Platform
- **Databricks Apps** — the TripWise agent portal is a Flask application deployed as a Databricks App. It reads Unity Catalog via the SQL warehouse, calls the two serving endpoints, connects to Lakebase, and embeds the Lakeview dashboard and Genie space. The app's service principal is the only identity that needs access grants; no user credentials are passed through.

---

## Architecture Overview

```
Telematics / Device Stream
        │
        ▼
  Lakebase (PostgreSQL)          ← real-time device registrations
        │
        ▼
Unity Catalog  ─────────────────────────────────────────────────────┐
  {catalog}.{schema}                                                 │
  ├── dim_drivers / policies / trips                                 │
  ├── fact_offers / fact_conversions                                 │
  ├── agg_offer_performance / agg_driver_conversions / agg_location  │
  ├── ml_premium_features  (feature table)                           │
  └── premium_forecast_model  (UC-registered, @champion)            │
        │                                                            │
        ├──► Model Serving endpoint  (scale-to-zero XGBoost)        │
        ├──► AI Gateway LLM endpoint  (geocoding + email gen)       │
        ├──► Lakeview Dashboard  (offer performance & conversion)    │
        └──► Genie Space  (natural-language analytics)              │
                                                                     │
                    TripWise Agent Portal (Databricks App / Flask) ◄─┘
                    ├── Analytics (embedded Lakeview dashboard)
                    ├── Performance Insights (custom Plotly charts)
                    ├── AI Assistant (embedded Genie)
                    ├── Agent Actions (premium adjustment + email)
                    ├── Agent Offer Action (Lakebase → LLM → offer email)
                    └── Device Registrations (live Lakebase stream)
```

---

## Business Value & Concrete Outcomes

### 1. Risk & Pricing Accuracy
A behavior-based discount model replaces static rating factors with observed driving signals. The model predicts a recommended discount percentage from features including driving score, trip count, average speed, hard-braking frequency, night driving exposure, and high-risk area percentage. Agents can apply model predictions in one click, with the adjusted premium computed automatically from the undiscounted base.

**Outcome:** Carriers can reward safe drivers with demonstrably fair discounts, reducing adverse selection and improving retention among low-risk policyholders.

### 2. Embedded Distribution Revenue
Per-trip products are offered at the exact moment a contextual risk trigger fires — not at renewal, not in a generic email campaign. The platform maps four trigger types (leaving home zone, high-risk neighborhood, inclement weather, rough road conditions) to four matching products, with regional conversion rates tracked at the state level.

**Outcome:** A new embedded revenue stream that is additive to the full-term policy book. The demo tracks the ratio of embedded-to-full-term premium revenue year-over-year, illustrating the growth trajectory of contextual distribution.

### 3. Funnel Optimization
The conversion funnel — offers shown → clicked → signed up — is measured at the granularity of trigger type, trip phase (early/mid/late), and product. The Sankey visualization in the agent portal makes it immediately visible which triggers convert at which point in a trip, enabling product and marketing teams to tune offer timing and targeting.

**Outcome:** Data-driven offer optimization. Teams can identify, for example, that "leaving home zone" triggers convert at a higher rate in the early trip phase, and concentrate offer spend accordingly.

### 4. Agent Productivity
The agent portal consolidates driver behavioral profile, policy details, AI-predicted discount, and personalized email generation into a single interface. An agent can move from "select driver" to "send retention email" in under a minute, without switching tools or writing SQL.

**Outcome:** Reduced handle time for retention and upsell workflows; consistent, data-backed customer communications.

### 5. Self-Service Analytics
The Genie AI assistant gives non-technical business users — product managers, regional sales leads, actuarial analysts — direct access to the data estate in natural language. No SQL, no ticket to the data team.

**Outcome:** Faster time-to-insight for business questions; reduced load on the data engineering team for ad-hoc reporting.

---

## Sub-Industry Fit

TripWise addresses the **personal lines / auto insurance** segment of the insurance sub-industry, specifically the intersection of:

- **Usage-Based Insurance (UBI) / Pay-How-You-Drive (PHYD)** — behavior-based pricing and discount programs.
- **Embedded Insurance** — contextual, event-triggered product distribution through a digital channel (the telematics app).
- **InsurTech / Digital Distribution** — real-time data pipelines, ML-driven pricing, and agent-facing AI tools as competitive differentiators.

The architecture patterns — telematics ingestion, behavioral feature engineering, real-time ML scoring, contextual offer delivery, and conversion analytics — are directly applicable to commercial fleet insurance, motorcycle/recreational vehicle UBI programs, and any carrier building a connected-device distribution channel.

---

## Deployment

The demo deploys entirely from the Databricks CLI using a Databricks Asset Bundle:

```bash
# 1. Configure workspace-specific variables in databricks.yml
#    (warehouse_id, genie_space_id, lakebase_* — see MANUAL_DEPLOY.md for
#     the handful of components that must be created once per workspace)

# 2. Deploy all resources (app, jobs, dashboard)
databricks bundle deploy -t dev

# 3. Build data, train model, deploy serving endpoint (idempotent)
databricks bundle run tripwise_setup -t dev

# 4. Grant the app service principal access (see MANUAL_DEPLOY.md §4)
#    then open the app from the workspace Apps page
```

Teardown is equally clean:

```bash
databricks bundle run tripwise_teardown -t dev   # drops endpoint, model, tables, volume
databricks bundle destroy -t dev                 # removes app, jobs, dashboard
```

The bundle supports both a `dev` target (development mode, safe for iteration) and a `prod` target (production mode, for the published FINS demo). All workspace-specific values are bundle variables; no host, endpoint name, or connection string is hardcoded in application or notebook code.