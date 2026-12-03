# Office of the CFO — Beacon Data Group Edition

A Databricks-native "art of the possible" demo built for the Beacon Data Group CFO team, for the **data-provider / data-licensing CFO archetype** — where revenue is licensing, cost is content acquisition, and the "balance sheet" is the product catalog and entitlement graph.

## What this demo shows

Four scenes built around the data-provider CFO storyboard from the product strategy team's brief:

1. **Product P&L Command Center** — real-time product-level margin across the Beacon Data Group catalog (RatingsView, EntityBase, RatingsStream, ESGView, VerifyKYC, DefaultGauge, CreditScorer, etc.). Live ingestion of API gateway logs + CLM contracts + content vendor costs + GL into a governed product economics store.

2. **Usage Monitoring & Revenue Leakage Detection** — entitlement vs. observed usage with ML-flagged overage and under-utilization. Maker-checker overage credit workflow round-trips through Lakebase Postgres and federated-joins back to UC.

3. **Content Vendor Cost Intelligence & Margin Modeling** — scenario modeling on content vendor re-pricing (exchange feeds, ESG providers, alt-data vendors) with margin impact attribution by product family. Time-series forecast registered in MLflow.

4. **Client Profitability & Pricing Approval** — fully-loaded margin per client, churn/upsell propensity from a registered UC model, deterministic Genie-orchestrated renewal recommendations, and a pricing approval workflow over Lakebase.

## Data model & bring your own data

The raw/bronze layer mirrors the real source systems a data-provider CFO org ingests via **Lakeflow
Connect** (Salesforce, NetSuite, ServiceNow, Workday HCM) and cloud-billing file exports (AWS/Azure/GCP),
so the demo can be re-pointed at a customer's own data by editing only the conform notebooks.

![Ingestion overview: source → bronze → conform → canonical → silver](docs/byod_pipeline_overview.png)

- **`docs/BRING_YOUR_OWN_DATA.md`** — the input contract: which connections to create, which tables to
  select, what each conform notebook maps, and the required columns per canonical table.
- **[Data Model & Bring-Your-Own-Data Guide (Google Doc)](https://docs.google.com/document/d/1GFgvFbSAXp0PYw45X3AiLXGxrzbE5ajs1BCqQYPszVs/edit)** — the same guide, published.
- **`docs/SOURCES.md`** — exact native-field → canonical-column mapping.
- **`docs/DATA_FLOW.md`** — full flow: silver → gold → Lakebase serving → app.

## Non-vaporware rules

- Every numeric metric on screen reads from UC or Lakebase via the Flask backend. No mock JSON.
- Every ML claim ties to an MLflow run ID and a UC-registered model.
- Every Genie sample question is pre-tested with the expected answer captured in `genie/sample_questions.md`.
- No dead buttons. If a control is in the UI, it does what it claims.

## Stack

- **Data:** UC Delta (bronze/silver/gold under the `fintech_data` catalog, `office_of_cfo_data_providers` schema) + Lakebase Autoscaling Postgres for transactional workflow
- **Compute:** Declarative Pipeline (DLT) for transforms, SQL Warehouse for serving
- **ML:** MLflow + UC Model Registry — overage anomaly detection, vendor cost forecast, client propensity
- **AI:** 3 Genie spaces with metric views + deterministic Python orchestrator (replaces AgentBricks)
- **Viz:** AI/BI Lakeview dashboard
- **App:** Databricks App — Flask backend, vanilla HTML + Tailwind frontend, deployed as `office-of-cfo-data-providers`

## Deploy

```bash
databricks bundle deploy --profile <your-workspace-profile>
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>  # deploys the app (creates its SP)
databricks bundle run beacon_data_setup   --profile <your-workspace-profile>   # generates data, trains models, seeds Lakebase, grants the app SP
```

> **Order matters:** deploy the app *before* the setup job. The `grant_app_sp` task grants
> the app's service principal both UC table access and a Lakebase Postgres role, so the app
> must already exist. Requires Databricks CLI >= 1.3.0 (the `genie_space` resource + direct
> deployment engine). See `MANUAL_DEPLOY.md` for the Lakebase Autoscaling prerequisite.

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Repo layout

```
.
├── databricks.yml              # DAB bundle root
├── resources/                  # DAB resource definitions (jobs, pipelines, app, dashboard)
├── notebooks/                  # Data generation, ML training, setup notebooks
├── pipelines/                  # DLT pipeline source
├── dashboards/                 # Lakeview dashboard JSON
├── src/                        # Genie space definitions (*.geniespace.json, deployed as DABs genie_space resources)
├── lakebase/                   # Postgres DDL + seed data
├── app/                        # Flask backend + HTML scenes
└── docs/                       # Data flow, source/data-model docs, bring-your-own-data guide, lineage
```

## Status

See `docs/STATUS.md` for build progress.
