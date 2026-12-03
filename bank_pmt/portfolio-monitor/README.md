# PE Portfolio Monitor — Capital Markets Demo

A **Private Equity portfolio monitoring platform** on Databricks: medallion lakehouse,
governed analytics, ML credit-risk early warning, document intelligence over quarterly
reporting packages, and a multi-tool AI agent — all deployed from a single Asset Bundle.

> **Fictional-name disclaimer:** "Ironshore Capital" / "Ironshore Capital Partners" is a
> **fictional company name** used purely for demo purposes. It is not affiliated with,
> endorsed by, or intended to reference any real company of a similar name (including
> Ironshore Inc., the specialty insurer). All data in this demo is synthetic.

## The Business Problem

A mid-market PE credit firm monitors ~14 portfolio companies across 3 funds. Every
quarter, each company sends a reporting package — PDF financial statements, covenant
compliance certificates, and management letters. Today:

- **Covenant breaches are found weeks late.** Analysts manually re-key KPIs from PDFs
  into spreadsheets; a leverage covenant trending toward breach is invisible until the
  quarterly review meeting.
- **Position data disagrees across systems.** SEI (fund accounting), Charles River
  (order management), Bloomberg (market data), and Addepar (portfolio reporting) each
  hold their own copy of positions and prices — reconciliation is a standing weekly task.
- **Two legacy data warehouses** hold historical fund performance and client-account
  data that nobody has migrated, so LPs' historical questions require a DBA.

**The measurable outcome this demo shows:** quarterly-package KPI extraction drops from
~2 analyst-days per quarter to minutes (210 PDFs parsed automatically with `ai_parse_document`
+ extraction confidence scoring), covenant headroom is monitored **continuously** with
SQL alerts (breach + <0.5x headroom warnings fire within the hour data lands), and an
ML early-warning model flags companies with >75% deterioration probability a quarter
before covenant breach.

## What It Uses (Named Data)

Synthetic but realistically-shaped data from the systems a PE credit firm actually runs:

| Source (simulated) | Data | Lands in |
|---|---|---|
| SEI | Fund accounting: NAV, capital calls, distributions | `bronze.sei_fund_accounting` |
| Bloomberg | Security reference + daily pricing (500-security universe) | `bronze.bloomberg_reference` |
| Charles River | Positions, orders, compliance checks | `bronze.charles_river_*` |
| Addepar | Portfolio structures + returns | `bronze.addepar_portfolios` |
| GoldenSource | Security master | `bronze.goldensource_securities` |
| Salesforce | Deal pipeline | `bronze.salesforce_deals` |
| Quarterly packages | 210 PDFs: financials, covenant certs, management letters | UC Volume → `ai_parse_document` → `bronze.extracted_*` |
| 2 legacy DWs | Historical fund performance, client accounts | Lakebase PostgreSQL → Lakehouse Federation |

## Architecture

```
Sources (parquet drops + PDFs)          Databricks
┌─────────────────────────┐   ┌─────────────────────────────────────────────┐
│ SEI / Bloomberg / CRD /  │   │ Auto Loader → Bronze (14 streaming tables)  │
│ Addepar / GoldenSource / ├──▶│   → Silver (8 SCD2 tables, expectations)    │
│ Salesforce / Seismic     │   │   → Gold (7 MVs + ML features)              │
├─────────────────────────┤   │                                             │
│ Quarterly PDFs (210)     ├──▶│ ai_parse_document → extraction tables       │
├─────────────────────────┤   │ Credit-risk model (Feature Store + UC)      │
│ Legacy DWs (Lakebase PG) ├──▶│ Supervisor agent (Genie + doc search tools) │
└─────────────────────────┘   │ React/FastAPI App · SQL Alerts · Dashboards │
                              └─────────────────────────────────────────────┘
```

- **Lakeflow Declarative Pipeline** (`ironshore_lakehouse_pipeline.py`) — 14 bronze
  streaming tables, 8 silver SCD2 tables with quality expectations, 7 gold MVs + ML features
- **ML** (`notebooks/`) — credit-risk early-warning training (Feature Store), batch
  scoring, quant analytics (VaR, Monte Carlo, correlation)
- **AI agents** (`agents/`) — LangGraph supervisor with two tools: Genie (NL→SQL over
  gold tables) and document search; served on Model Serving
- **App** (`App/`) — React + FastAPI portfolio monitor; runs as a Databricks App under
  its own service principal
- **Governance** — Unity Catalog lineage, column masking (`SET MASK`), SQL alerts for
  covenant breach/headroom/extraction-confidence/high-risk-score

## Prerequisites

- Databricks workspace on AWS with serverless compute, a SQL warehouse, and Unity Catalog
- Permissions to create catalogs, run serverless jobs/pipelines, deploy Apps and Model
  Serving endpoints
- [Databricks CLI](https://docs.databricks.com/dev-tools/cli/) ≥ 0.281 authenticated:
  `databricks auth login --host https://<your-workspace> --profile ironshore-capital`
  (or set `DATABRICKS_PROFILE` to your own profile name)
- Python 3.10+ locally (data generation uses `pandas`, `pyarrow`, `reportlab`)

## Deploy

```bash
git clone https://github.com/databricks-field-eng/portfoliomonitordemo.git
cd portfoliomonitordemo

# One-shot idempotent setup: catalog/schemas/volumes → synthetic data + PDFs →
# volume upload → bundle deploy (pipeline, jobs, alerts, endpoints, app) →
# pipeline + training run → column masking → app SP grants → Genie space
./setup/setup.sh

# Start the app
databricks bundle run ironshore_portfolio_monitor
```

Environment overrides: `DATABRICKS_PROFILE`, `WAREHOUSE_ID`, `CATALOG`, `BUNDLE_TARGET`.
Teardown mirrors setup exactly: `./setup/teardown.sh` (see `setup/README.md`).
Components not expressible in DABs (the Genie space) are still fully scripted — see
`MANUAL_DEPLOY.md` for the complete inventory.

The app's data/compute access is self-contained: the bundle grants its service
principal warehouse, serving-endpoint, and job permissions via app `resources:`
(consumed with `valueFrom` in `App/app.yaml`), and `setup.sh` applies the UC grants.
A fresh deployer needs no per-user grants.

## Demo Flow (60 min)

1. **Lakehouse foundation** — Auto Loader ingest, SCD2 silver, gold MVs; legacy-DW
   federation query joining live + historical fund performance
2. **Governance** — lineage graph, column masking toggle on client accounts (live `SET MASK`)
3. **Document intelligence** — 210 quarterly PDFs → extracted KPIs/covenants/commentary
   with confidence scores; low-confidence alert triggers human review
4. **Covenant monitoring** — headroom scorecard; SQL alert fires on a staged breach
5. **ML early warning** — credit-risk scores in the app; batch scoring job triggered live
6. **AI agent** — supervisor answers "Which companies are trending toward covenant
   breach and what does management say about it?" combining Genie SQL + document search

Full script: `Demo_Plan.md` · App walkthroughs: `App/DEMO_FLOWS.md`

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Repo Map

| Path | What |
|---|---|
| `databricks.yml` | The bundle — pipelines, jobs, alerts, serving endpoints, app |
| `setup/` | Idempotent setup/teardown + Genie space lifecycle scripts |
| `ironshore_lakehouse_pipeline.py` | Declarative pipeline (bronze→silver→gold) |
| `pipeline/` | SQL pipeline definitions (bronze/silver/gold layers) |
| `notebooks/` | ML training, batch scoring, quant analytics, pricing refresh |
| `agents/` | Supervisor + financial-expert agent code and model logging |
| `App/` | React + FastAPI Databricks App |
| `generate_data.py`, `generate_pdfs.py` | Synthetic data + PDF generators |
| `MANUAL_DEPLOY.md` | Non-DAB component inventory (all scripted) |
| `docs/REFACTOR_PLAN.md` | Generalization roadmap toward Demo Hub submission |

## Ownership

- **Owner:** George Theodosopoulos (`george.theodosopoulos@databricks.com`), Field Engineering
- **Repo:** https://github.com/databricks-field-eng/portfoliomonitordemo
- **Issues / questions:** open a GitHub issue or reach out on Slack (`@George Theodosopoulos`)
