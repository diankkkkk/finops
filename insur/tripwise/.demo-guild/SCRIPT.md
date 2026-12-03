# TripWise: Usage-Based Insurance Demo — Talk Track

## Demo Overview

**TripWise** is a usage-based insurance (UBI) demo that shows how a carrier can close the full loop from telematics data to embedded product distribution to ML-driven pricing — all on a single Databricks platform. The demo runs as a **Databricks App** (Flask) backed by **Unity Catalog**, **Model Serving**, **Genie**, **Lakeview Dashboards**, and **Lakebase**.

**Audience:** Insurance carriers, digital distribution teams, actuarial/pricing leaders, and their technology partners.

**Core value proposition:** Driving behavior is risk signal. TripWise turns that signal into contextual embedded offers at the moment of risk, fair ML-predicted premium discounts, and the analytics to know what actually converts — all governed, auditable, and deployable from a single Asset Bundle.

---

## ~5-Minute Talk Track

### Step 1 — Set the Scene (30 seconds)

> "Traditional auto insurance prices risk once a year at renewal. But driving behavior changes trip by trip. TripWise shows how a carrier can use Databricks to score every trip in real time, surface a contextual embedded offer at the exact moment of risk — leaving a home zone, hitting rough roads, driving in bad weather — and then use a governed ML model to recommend a fair premium discount. Everything you're about to see runs as a single Databricks App, backed by Unity Catalog data, a Model Serving endpoint, and Genie for natural-language analytics."

**What to show:** The app's sidebar navigation — Analytics Dashboard, Performance Insights, AI Assistant, Agent Actions, Agent Offer Action, Device Registrations.

---

### Step 2 — Analytics: The Business Picture (60 seconds)

Navigate to **Analytics Dashboard** (the embedded Lakeview view).

> "Let's start with the business view. This is a Lakeview dashboard embedded directly inside the app — no separate tool, no context switch. The underwriting team sees offer performance and driver conversion side by side."

Point out key panels:

- **Conversion funnel** — offers shown → clicked → signed up. Emphasize the funnel drop-off rate metric: *"This tells the product team exactly where they're losing customers."*
- **Offer trigger breakdown** — leaving home zone, rough road conditions, bad neighborhood, inclement weather. *"Each trigger maps to a specific embedded product — Extended Zone Protection, Roadside On-Demand, Adverse Weather Cover, High-Risk Zone Shield."*
- **Revenue KPIs** — total revenue from embedded products, year-over-year trend, trip premium ratio vs. annual premium.
- **Driver score heatmap** — driving score vs. total miles, colored by risk tier. *"Low-risk drivers with high mileage are your best embedded upsell targets."*

**Value to emphasize:** *"All of this is live Delta data in Unity Catalog, governed and auditable. The dashboard definition ships as part of the Asset Bundle — one deploy command and it's live in any workspace."*

Navigate to **Performance Insights** for the custom analytics view.

> "This second analytics view is built directly in the app using the same Unity Catalog tables — KPI tiles, a Sankey diagram showing trigger → trip phase → product conversion paths, a geographic conversion map, and a driver risk distribution donut. The Sankey is particularly powerful for product managers: it shows that 'leaving home zone' triggers convert most often in the early trip phase, which tells you exactly when to surface the offer."

---

### Step 3 — Genie: Natural-Language Analytics (60 seconds)

Navigate to **AI Assistant**.

> "Now let's say an analyst wants to go deeper without writing SQL. This is Databricks Genie, embedded directly in the portal. The agent or analyst types a question in plain English and Genie queries the Unity Catalog tables — drivers, trips, offers, conversions — and returns either a narrative answer or a formatted data table."

Ask one of the pre-loaded sample questions, for example:

- *"What are the top converting offer triggers?"*
- *"Which trip phase has the best conversion rate?"*

> "Genie is backed by the same governed tables the dashboard uses. There's no separate data copy, no shadow analytics environment. And because it's embedded in the app via the Genie API, the agent never leaves their workflow."

**Value to emphasize:** *"This is AI-powered self-service analytics with Unity Catalog governance — the business gets answers in seconds, the data team doesn't get ad-hoc query requests."*

---

### Step 4 — Agent Actions: ML-Driven Premium Adjustment (90 seconds)

Navigate to **Agent Actions**.

> "Now let's look at what an agent actually does with all this insight. The agent selects a driver from the active policy list."

Select any driver from the table.

> "The portal pulls the driver's profile — driving score, risk tier, vehicle, current premium and discount — directly from Unity Catalog via a SQL Warehouse. Now watch what happens when I click **AI Forecast**."

Click **AI Forecast**.

> "This calls a Model Serving endpoint backed by an XGBoost model trained on the ML feature table in Unity Catalog. The model was trained on aggregated trip behavior — average trip score, rapid acceleration count, sharp turn count, night driving percentage, high-risk area exposure — and predicts the recommended discount percentage for this driver. The model is registered in Unity Catalog with a `champion` alias, so when we retrain, we just promote the new version and the endpoint picks it up automatically."

Point out the AI recommendation panel:

- Risk assessment badge (low / medium / high)
- Behavior summary: avg trip score, total incidents, night driving %, high-risk area %
- Auto-populated new premium and discount fields

> "The agent can accept the AI recommendation or override it. Either way, they click **Save Changes to Policy** and the policy table in Unity Catalog is updated. Then they click **Generate Email** — this calls a foundation model endpoint via the AI Gateway — and gets a personalized retention email drafted in seconds, ready to copy or send."

**Value to emphasize:** *"This is the full loop: telematics data → ML-predicted fair price → agent action → customer communication. All governed, all auditable, all on one platform. The model endpoint scales to zero when not in use, so there's no idle compute cost."*

---

### Step 5 — Embedded Offers & Live Registrations (60 seconds)

Navigate to **Agent Offer Action**.

> "The embedded distribution story is here. This view reads from **Lakebase** — Databricks' managed Postgres — which holds the real-time device registration stream. The agent selects a newly registered device, and the app reverse-geocodes the registration coordinates using the AI Gateway to derive the driver's state. It then looks up the top-converting offer trigger for that state from the aggregated location table in Unity Catalog, and recommends the matching embedded product — with price and product ID — right here."

Click **Generate Offer Email**.

> "One click generates a targeted offer email for that specific product, personalized to the driver's name and location context. This is embedded insurance distribution at the moment of onboarding."

Navigate to **Device Registrations**.

> "Finally, this view shows the live Lakebase stream — devices registering per second, with burst and dip patterns visible in real time. The agent can truncate the table for a fresh demo run or trigger the registration job directly from the portal. This is Lakebase as an OLTP layer inside Databricks — no external database, no separate operational system."

**Value to emphasize:** *"Lakebase closes the last gap: real-time transactional writes from the mobile app, queryable alongside the Delta analytical tables in Unity Catalog. One platform, one governance model, operational and analytical data together."*

---

### Step 6 — Architecture & Deployment Close (30 seconds)

> "Everything you just saw deploys with a single command: `databricks bundle deploy`. The Asset Bundle defines the app, the setup job that builds the Unity Catalog data and trains the model, the teardown job, and the Lakeview dashboard — all as code, all version-controlled. The only manual steps are creating the Genie space and the Lakebase instance, which are documented. For a carrier evaluating Databricks, this means a proof of concept goes from zero to running in one afternoon, and the same bundle promotes to production."

**Final value statement:**

> "TripWise demonstrates three things carriers care about most: **risk-based pricing** — behavior scores drive a governed ML model that recommends fair discounts; **embedded distribution** — contextual per-trip offers shown at the moment of risk, not at renewal; and **conversion analytics** — a full funnel from offer shown to premium collected, with natural-language drill-down. All of it on Databricks, all governed by Unity Catalog, all deployable as code."

---

## Key Databricks Products Referenced

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Single governance layer for all tables (`{catalog}.{schema}`), ML model registry, and volume for MLflow artifacts |
| **Delta Lake** | Storage format for all analytical tables — drivers, trips, offers, conversions, aggregates, feature table |
| **Databricks Apps** | Hosts the Flask agent portal; runtime config injected by Asset Bundle at deploy |
| **Model Serving** | Scale-to-zero endpoint serving the XGBoost premium-forecast model; queried live by the agent portal |
| **AI Gateway / Foundation Models** | LLM endpoint used for email generation, offer email drafting, and AI-assisted geocoding |
| **Genie** | Natural-language analytics over Unity Catalog tables, embedded in the portal via API |
| **Lakeview Dashboards** | Offer Performance & Driver Conversion dashboard, embedded in the portal and deployed via Asset Bundle |
| **Lakebase** | Managed Postgres for real-time device registration stream; queried directly by the app via OAuth token |
| **Databricks Asset Bundles** | Full infrastructure-as-code deployment: app, jobs, dashboard, variables — one `bundle deploy` command |
| **MLflow + Unity Catalog Model Registry** | XGBoost model trained, tracked, registered, and promoted to `champion` alias; endpoint auto-resolves champion version |
| **SQL Warehouse** | Powers all Unity Catalog queries from the app and the Lakeview dashboard |
| **Workflows / Jobs** | `tripwise_setup` job (idempotent data build → feature table → model train → endpoint deploy) and `tripwise_teardown` job |

---

## Anticipated Questions & Answers

**"Is the driving score computed in real time?"**
The demo uses synthetic telemetry data loaded via a data generation notebook. The architecture supports real-time scoring via the Lakebase stream and a streaming ingest notebook (optional, requires a separate secret scope); the core demo uses pre-generated trip history for reliability in a presentation setting.

**"How is the ML model governed?"**
The XGBoost model is registered in Unity Catalog with a `champion` alias. The serving endpoint always loads `@champion`. Retraining promotes a new version to `champion` and the endpoint rolls forward — no endpoint config change required. MLflow tracks all runs, parameters, and metrics.

**"What happens if the model endpoint is cold?"**
The endpoint is configured scale-to-zero. The first call after a cold period takes longer (noted in the setup notebook as 5–10 minutes for a new endpoint). For a live demo, run a warm-up call before presenting.

**"Can this connect to a real telematics feed?"**
Yes — the optional streaming ingest notebook connects to a Zerobus streaming endpoint and writes to the Delta telemetry table. The core demo does not require it; the sample data generation notebook produces a statistically realistic multi-year dataset (1,500 drivers, 10,000 trips, 2022–2026).

**"How long does setup take?"**
`databricks bundle deploy` followed by `databricks bundle run tripwise_setup` — the setup job runs the full pipeline (data generation → aggregates → feature table → model training → endpoint deployment). Endpoint creation takes 5–10 minutes on first deploy. Total: approximately 20–30 minutes for a fresh workspace.