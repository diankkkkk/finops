# Insurance TripWise

A usage-based (telematics) insurance demo on Databricks. It shows how a carrier can score driver
behavior from trip telemetry, surface **embedded per-trip insurance offers**, predict a fair
premium discount with a governed ML model, and let an agent act on it all from a single portal —
with natural-language analytics via Genie.

The whole demo deploys as a **Databricks Asset Bundle** (`databricks.yml`) and stands up in any
workspace with `databricks bundle deploy`.

---

## What it does

The **TripWise agent portal** (a Databricks App) provides:

- **Analytics** — KPI tiles, conversion funnel, offer-performance charts, and a US registration
  map, plus an embedded Lakeview dashboard (*Offer Performance & Driver Conversion*).
- **Genie assistant** — ask questions in natural language over the TripWise tables.
- **Premium actions** — for a selected driver, predict a discount from the served ML model,
  adjust premium/discount, and generate a personalized customer email via the LLM endpoint.
- **Live registrations & offers** — a device-registration stream (Lakebase) drives per-trip
  embedded-offer targeting.

## Business value

Usage-based insurance (UBI) turns driving behavior into pricing and product. This demo
illustrates the full loop a carrier cares about:

- **Risk & pricing** — behavior-based driving scores → a model-predicted premium discount.
- **Embedded distribution** — contextual per-trip offers (weather, zone, road-condition riders)
  shown at the moment of risk.
- **Conversion analytics** — funnel from offers shown → conversions, by trigger, product, and
  geography, so the business can see what actually converts.

## Architecture

```mermaid
flowchart LR
  subgraph UC["Unity Catalog: financial_services.insurance_trip_wise"]
    T[dim_drivers / policies / trips<br/>fact_offers / fact_conversions]
    A[agg_* tables]
    F[ml_premium_features]
    M[(premium_forecast_model<br/>UC model)]
  end
  LB[(Lakebase / Postgres<br/>devices stream)]
  T --> A --> F --> M
  M --> EP[Model Serving:<br/>premium_forecast_tripwise]
  LLM[AI Gateway LLM endpoint]
  DASH[Lakeview dashboard]
  GEN[Genie space]
  APP[[TripWise App — Flask]]
  T --> DASH
  T --> GEN
  T --> APP
  EP --> APP
  LLM --> APP
  LB --> APP
```

- **Data & ML** (notebooks, run by the `tripwise_setup` job): synthetic UC data →
  aggregates → ML feature table → XGBoost premium-forecast model registered in UC and deployed to
  a scale-to-zero serving endpoint.
- **Serving/AI**: the model serving endpoint and a foundation-model (LLM) endpoint via the
  AI Gateway.
- **OLTP**: an autoscaling **Lakebase** instance holds the real-time device-registration stream.
- **App**: a Flask Databricks App that reads UC (SQL warehouse), queries the two endpoints,
  connects to Lakebase, and embeds the dashboard + Genie space.

## Repository layout

| Path | Purpose |
|------|---------|
| `databricks.yml` | Asset Bundle: app, setup job, teardown job, dashboard, variables |
| `tripwise/` | The Flask app (`app.py`, `genie_embedding.py`, `dashboard_embedding.py`, templates, static) |
| `notebooks/` | Data generation, aggregates, feature table, model train + endpoint deploy, streaming |
| `scripts/00_setup_uc.py` | Idempotent catalog/schema/volume creation |
| `scripts/teardown.py` | Idempotent teardown of everything the setup job creates |
| `*.lvdash.json` | Lakeview dashboard definition |
| `MANUAL_DEPLOY.md` | Components that must be created by hand (Genie, Lakebase, secrets, grants) |

## Prerequisites

- Databricks CLI ≥ 1.4 authenticated to the target workspace (`databricks auth login`).
- A SQL warehouse id, and the manual components in **[`MANUAL_DEPLOY.md`](./MANUAL_DEPLOY.md)**
  (Genie space, autoscaling Lakebase instance + service-principal role, and — only for the
  optional live ingest — the `zerobus` secret scope).

## Setup & run

1. **Configure the target.** Edit `targets.dev.variables` in `databricks.yml` (or pass `--var`):
   set `warehouse_id`, `genie_space_id`, and the `lakebase_*` values for your workspace.

2. **Validate & deploy:**
   ```bash
   databricks bundle validate -t dev
   databricks bundle deploy   -t dev
   ```

   > The bundle has two targets: **`dev`** (default, `mode: development`) and **`prod`**
   > (`mode: production`, for the published demo). Swap `-t dev` for `-t prod` to deploy to
   > production; configure `targets.prod.variables` the same way.

3. **Build the data, model, and endpoint** (idempotent — safe to re-run):
   ```bash
   databricks bundle run tripwise_setup -t dev
   ```

4. **Grant the app service principal** the access listed in `MANUAL_DEPLOY.md` (§4), then open
   the deployed **tripwise-dev** app from the workspace Apps page.

All workspace-specific configuration lives in bundle variables — no host, warehouse id, endpoint,
or Lakebase value is hardcoded in the app or notebook code.

## Teardown

```bash
databricks bundle run tripwise_teardown -t dev   # drops endpoint, model, volume, tables
databricks bundle destroy -t dev                 # removes app, jobs, dashboard
```

Pass `--var drop_schema=true` style overrides only if you also want the schema removed (it may be
shared with other demos). `setup → teardown → setup` always returns to a clean, working state.

## License

Apache 2.0 — see [`LICENSE`](./LICENSE).

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
