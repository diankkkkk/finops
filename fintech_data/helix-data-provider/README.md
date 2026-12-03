# Helix — a data-provider business built on Databricks

Helix is a fictional financial data provider: market data, indexes, research and analytics sold to
asset managers, banks and fintechs. The demo shows what that business looks like when Databricks is
the whole stack: governed data products in Unity Catalog, metric views as the single definition of
each measure, Genie for natural-language access, Vector Search over research, AI/BI dashboards, and
a subscriber-facing app on Databricks Apps with an AI assistant built in.

**Who it's for:** FinTech / data-provider accounts (index, ratings, market-data and research
vendors) and the FINS SAs who sell to them. **The pain it speaks to:** a provider ships the same
data through many channels (feeds, files, portals, marketplaces, AI agents), each with its own copy,
its own definitions and its own entitlement logic. Helix shows one governed copy serving all of
them, with the same metric definition on every surface and an audit trail for both data reads and AI
answers.

## What's in the app

| Surface | Route | Shows |
|---|---|---|
| Data Explorer / Ontology / Metric views | `/data-explorer`, `/ontology` | UC tables with live row counts; business concepts mapped to certified metric views |
| Workbench | `/workbench` | SQL against the same metric views (`MEASURE()`) |
| Genie | `/genie` | 4 curated spaces (Bond Risk, Equity Markets, Stress Testing & Capital, Research) on the Conversation API, with the curation (instructions, trusted SQL, joins) visible |
| Embedded AI | `/companies`, `/markets`, `/assets` | Page agents (profiler, movers, factor and ESG lenses) and an AI screener that proposes filters |
| Index Builder | `/index-builder` | AI-assisted index methodology; the backtest and constituents shown are **illustrative** (static) |
| Catalog + products | `/products` | Data products with schema, ontology, embedded dashboard, query, semantic search and Genie tabs |
| Connect AI | `/connect-ai` | How a subscriber's own AI agent reaches the data through Databricks managed MCP (Genie, Vector Search) |
| Audit | `/audit` | Data reads plus live AI-assistant turns (from Lakebase) in one timeline |
| Ask Helix dock | everywhere | AI assistant answering from a Claude model on Databricks Model Serving |

Presenter controls: the gear menu (reskin the brand, Refresh All page agents) and the avatar menu
(**Switch persona**: e.g. Beacon Hill Pension Fund, Helios Capital Partners). The talk track is
`DEMO_SCRIPT.md`; slides are `SLIDES.md`.

## Architecture

```
Yahoo Finance + FRED (real) ──refresh-data.sh──┐
committed parquet snapshot (real + synthetic) ─┴─> Unity Catalog: <catalog>.<schema>
                                                     ├─ 17 tables + 6 metric views
                                                     ├─ Vector Search: research notes, unified search corpus
                                                     ├─ 4 Genie spaces, 4 AI/BI dashboards
                                                     └─ SQL warehouse
Databricks App (Next.js) ── app service principal ──> SQL / Genie / Vector Search / dashboards
                         └─ Claude via Model Serving (dock + page agents)
                         └─ Lakebase (Postgres): chat history + live audit of AI turns
```

All demo tables live in one schema. The app reaches everything as its own service principal; setup
grants it exactly what it needs. Nothing workspace-specific is in the repo: it all comes from
`helix.config.env` and the CLI profile.

## Prerequisites

- Databricks workspace with Unity Catalog, serverless SQL warehouse, Databricks Apps, Vector Search,
  Model Serving with a Claude endpoint (default `databricks-claude-sonnet-4-6`), and Lakebase
  (optional; without it the dock has no history and `/audit` shows no live AI turns).
- An existing catalog you can create a schema in (FINS demo workspace: `fintech_data`).
- Workspace admin, or an admin's help, for one setting: allowing the app's domain to embed dashboards.
- Laptop tools: Databricks CLI (logged in: `databricks auth login --profile <name>`), `uv`
  (`brew install uv`), Node 20 + `pnpm`.

## Install (empty workspace -> running demo)

```bash
cp helix.config.example.env helix.config.env   # fill in profile, warehouse, catalog, schema, app name
scripts/setup.sh      # ~10 min: schema, data, metric views, Genie, Vector Search, dashboards, app, Lakebase, grants
scripts/deploy.sh     # ~1 min: builds the app for this workspace and deploys it
scripts/smoke.sh      # ~30 s: 19 checks against the deployed app
```

Everything is idempotent: re-run `setup.sh` any time (it updates in place and reuses the Genie and
dashboard IDs it recorded in `helix.config.env`). Remove everything with `scripts/teardown.sh`.
Keep several installs side by side with `HELIX_CONFIG=helix.config.<name>.env scripts/...`.

The bundle (`databricks.yml`) owns the schema and its seed volume; `setup.sh` runs
`databricks bundle deploy` itself and adopts a schema that already exists (the FINS gateway creates
it). Details and troubleshooting: `docs/bundle/fresh-workspace.md`.

## Before every demo

```bash
scripts/refresh-data.sh   # ~2-3 min: real market data up to yesterday, dashboards + search refreshed
```

Then in the app: start a new dock conversation, and run **Refresh All** in the gear menu so the
page agents regenerate on the fresh data. Full pre-flight in `DEMO_SCRIPT.md`.

## Data

- **Real** (Yahoo Finance, FRED): daily prices for 503 S&P 500 stocks and 20 bond ETFs, dividends
  and splits, 29 FRED series, quarterly statements for 25 US banks, earnings for 40 large caps.
  `refresh-data.sh` tops these up with the real values for the missing days.
- **Synthetic**: 463 mid-cap fundamentals, news, analyst research notes, audit events, personas.
  Their dates move forward with each refresh. Generator: `bundle/seed/synthetic_data.py`.

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Known limits

- The Index Builder backtest, constituents and scorecard are illustrative, not computed.
- Research note text refers to spring 2026 events.
- A few tickers stopped trading on Yahoo after the snapshot (AVB, BK, EA, EQR, SATS); their prices end
  2026-05-19.

## Local dev

```bash
pnpm install
pnpm dev          # http://localhost:3000
```

Copy `.env.example` to `.env.local`. You need a workspace host, warehouse, catalog/schema, and
either a PAT or a service-principal client id/secret; Genie and dashboard IDs come from
`helix.config.env`.

## Stack

Next.js 15 (App Router, standalone output) · Tailwind v4 + shadcn/ui · Unity Catalog + metric views
· Genie Conversation API · Vector Search (delta-sync, hybrid + rerank) · AI/BI dashboards
(`/embed/dashboardsv3` iframe, viewer SSO) · Model Serving (Claude) · Lakebase · Databricks Apps.

## Contacts and provenance

Owner: Amit Vaswani (FINS FE). Co-maintainer: Lucas de Paula. Originally built by Henry Hai.
The Next.js + Tailwind + shadcn foundation started as a fork of
[databrickslabs/firefly](https://github.com/databrickslabs/firefly); the upstream auth, proxy,
pipeline and admin code has been removed.
