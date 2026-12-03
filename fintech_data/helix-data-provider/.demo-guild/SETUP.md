# Helix — AI-Native Financial Data Provider on Databricks: Setup Guide

## Overview

Helix is a fictional financial data provider (think a global market-data, index, and analytics vendor) built end-to-end on Databricks. It demonstrates what a modern data publisher looks like when Databricks is the entire stack: governed data products in Unity Catalog, metric views as the single definition of each measure, Genie for natural-language access, Vector Search over research, AI/BI dashboards, and a subscriber-facing app on Databricks Apps with an AI assistant built in.

**Target audience:** FinTech / data-provider accounts (index, ratings, market-data, and research vendors) and the FINS SAs who sell to them.

**Core pain addressed:** A data provider ships the same data through many channels (feeds, files, portals, marketplaces, AI agents), each with its own copy, its own definitions, and its own entitlement logic. Helix shows one governed copy serving all of them, with the same metric definition on every surface and an audit trail for both data reads and AI answers.

---

## Databricks Products Demonstrated

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Governs all 17 tables, 6 metric views, and entitlements; single source of truth |
| **UC Metric Views** | Canonical governed measures (`MEASURE()` syntax) consumed identically by Genie, dashboards, SQL, and AI agents |
| **AI/BI Genie** | Four curated natural-language workspaces (Bond Risk, Equity Markets, Stress Testing & Capital, Research) via the Conversation API |
| **AI/BI Dashboards** | Four certified, publisher-credentialed dashboards embedded in the app via iframe |
| **Mosaic Vector Search** | Delta-sync hybrid + reranked index over analyst research notes; unified topbar search corpus |
| **Databricks Apps** | Hosts the subscriber-facing Next.js application |
| **Foundation Model APIs** | Claude model endpoint powers the "Ask Helix" dock and all inline page agents |
| **Lakebase** | Managed Postgres for AI chat history and live audit of AI turns |
| **Databricks Asset Bundles** | Manages the Unity Catalog schema and seed volume lifecycle |

---

## Prerequisites

Before starting, ensure the following are available:

1. **Databricks workspace** with:
   - Unity Catalog enabled
   - Serverless SQL warehouse
   - Databricks Apps enabled
   - Vector Search enabled
   - A Claude model serving endpoint (default: `databricks-claude-sonnet-4-6`; verify with `databricks serving-endpoints list --profile <profile>`)
   - Lakebase (optional; without it the AI dock has no history and the audit page shows no live AI turns)

2. **An existing catalog** in which you can create a schema. Use `{catalog}` as a placeholder throughout this guide.

3. **Workspace admin access** (or admin assistance) for one setting: allowing the app's domain to embed dashboards.

4. **Local tools:**
   - Databricks CLI, logged in: `databricks auth login --host https://<workspace-host> --profile <profile-name>`
   - `uv` (Python tool runner): `brew install uv`
   - Node.js 20 and `pnpm`

---

## Repository Structure

```
helix-data-provider-demo/
├── databricks.yml                  # Asset Bundle: schema + seed volume
├── resources/
│   ├── helix.schema.yml            # UC schema resource
│   └── helix_seed.volume.yml       # Seed/refresh staging volume
├── app.yaml.template               # Apps manifest template (rendered per workspace at deploy time)
├── helix.config.example.env        # Copy to helix.config.env; one file per workspace install
├── scripts/
│   ├── setup.sh                    # Full idempotent install (runs bundle deploy internally)
│   ├── deploy.sh                   # Build the Next.js app and deploy to Databricks Apps
│   ├── deploy-config.sh            # Fast path: app.yaml / env-only changes, no rebuild
│   ├── smoke.sh                    # 19 post-deploy checks against the live app
│   ├── refresh-data.sh             # Pre-demo data refresh (real market data + synthetic date shift)
│   ├── teardown.sh                 # Remove all demo resources
│   ├── helix_env.py                # Reads config + workspace facts; renders app.yaml
│   └── setup_workspace.py          # App creation, UC grants, Lakebase, dashboard embedding
├── bundle/
│   ├── seed/
│   │   ├── seed_data.py            # Loads committed parquet into UC tables
│   │   ├── synthetic_data.py       # Synthetic data generator (see Data section)
│   │   ├── backfill_enriched.sql   # Backfills enriched equity universe to 503 names
│   │   ├── genie_spaces.py         # Creates/updates 4 Genie spaces with full curation
│   │   ├── dashboards.py           # Creates/updates + publishes 4 AI/BI dashboards
│   │   ├── vector_search.py        # Provisions VS endpoint and research notes index
│   │   ├── search_corpus.py        # Builds unified search corpus + topbar search index
│   │   ├── run_sql.py              # Runs SQL files (metric views, backfill) against a warehouse
│   │   ├── data/                   # Committed parquet snapshots (~8 MB, 17 tables)
│   │   ├── genie/                  # Genie space templates (JSON, __CATALOG__/__SCHEMA__ placeholders)
│   │   └── dashboards/             # Dashboard templates (JSON, __CATALOG__/__SCHEMA__ placeholders)
│   └── refresh/
│       └── refresh_data.py         # Data refresh: Yahoo Finance + FRED top-up + synthetic date shift
├── docs/bundle/
│   ├── fresh-workspace.md          # First-time install + troubleshooting
│   ├── post-deploy.md              # Day-to-day operations
│   ├── metric-views.sql            # Metric view DDL (__CATALOG__/__SCHEMA__ placeholders)
│   ├── genie-knowledge.md          # Genie curation content reference
│   ├── HANDOFF.md                  # Owner handoff + architecture decisions
│   └── CONTEXT.md                  # Consolidated project knowledge
└── src/                            # Next.js application source
```

---

## Data: Sources, Generation, and Refresh

### What's in the demo dataset

The demo uses a mix of real and synthetic data:

| Data | Source | Nature |
|---|---|---|
| S&P 500 daily prices (503 tickers) | Yahoo Finance | **Real** |
| Bond ETF prices (20 ETFs) | Yahoo Finance | **Real** |
| Dividends and splits | Yahoo Finance | **Real** |
| 29 FRED macro series (Treasury yields, spreads, Fed Funds, unemployment, GDP, etc.) | FRED (St. Louis Fed) | **Real** |
| Quarterly financials for 25 US banks | Yahoo Finance | **Real** |
| Earnings data for 40 large-cap names | Yahoo Finance | **Real** |
| 463 mid-cap fundamentals (factor scores, ESG, climate, holders) | Deterministic hash-based generator | **Synthetic** |
| 50 analyst research notes | Synthetic generator | **Synthetic** |
| News events, audit events | Synthetic generator | **Synthetic** |
| Persona portfolios and watchlists | Synthetic generator | **Synthetic** |

All 17 base tables are committed as Parquet files in `bundle/seed/data/` (~8 MB total), making the repo self-sufficient. A fresh install requires no external data dependency beyond what the setup scripts fetch.

### Committed parquet snapshot

The committed snapshot covers prices through approximately May 2026 (illustrative date). The synthetic tables have dates in a similar range; the data refresh script moves them forward to stay near the current date.

### How synthetic data is generated

The synthetic data generator produces deterministic output using a fixed random seed (`random.seed(42)`). Key tables generated:

- **Enriched equity universe** (463 mid-cap names): market cap ($2–80B, skewed to mid), Irwin-Hall-approximated factor z-scores (Quality, Momentum, Value, Low Vol), ESG ratings (AA→CCC distribution), climate scores, carbon intensity by sector, institutional holders. Generated via `bundle/seed/synthetic_data.py` and the SQL backfill script.
- **Analyst research notes**: 50 notes with titles, summaries, full markdown body, category, region, author, and publication date.
- **News events**: 3–5 synthetic news items per curated ticker, templated by category (Earnings, Strategy, Analyst, Regulatory, ESG, Product, Macro).
- **Earnings calendar**: last 4 quarters + next 2 quarters per curated ticker with EPS estimates and actuals.
- **Persona portfolios and watchlists**: per-persona holdings and watchlist entries.
- **Audit events**: synthetic data-read log entries.

To regenerate synthetic data (only needed if you change the generator logic):

```bash
cd bundle/seed
uv run synthetic_data.py   # writes bundle/seed/out/seed.sql
```

Then re-run `scripts/setup.sh` to reload the tables.

### Data refresh (before every demo)

The data refresh script runs on your laptop (Databricks serverless compute cannot reach Yahoo Finance or FRED):

```bash
scripts/refresh-data.sh
```

This script (~2–3 minutes):
1. Fetches real market data from Yahoo Finance for the missing days (equity prices, bond ETF prices, corporate actions, bank financials, earnings)
2. Fetches FRED series updates
3. Performs atomic `MERGE INTO` operations on each real table (rescaling historical prices for any splits or dividend adjustments)
4. Shifts synthetic table dates forward in whole weeks so they end near yesterday
5. Triggers a Vector Search re-sync on both indexes

The refresh is safe to re-run: real tables only fetch what's missing, and a second run the same day changes nothing. If Yahoo or FRED is unreachable, those tables are left unchanged and the script reports which ones were skipped.

---

## Step-by-Step Setup from Scratch

### Step 1: Clone and configure

```bash
git clone <repo-url>
cd helix-data-provider-demo
cp helix.config.example.env helix.config.env
```

Edit `helix.config.env` and fill in:

| Variable | Description | Example value |
|---|---|---|
| `HELIX_PROFILE` | Databricks CLI profile name | `my-workspace` |
| `HELIX_WAREHOUSE_ID` | Serverless SQL warehouse ID | `{warehouse-id}` |
| `HELIX_CATALOG` | Existing catalog to install into | `{catalog}` |
| `HELIX_SCHEMA` | Schema name to create (or adopt) | `{schema}` |
| `HELIX_APP_NAME` | Databricks App name | `{app-name}` |
| `HELIX_FM_ENDPOINT` | Claude model serving endpoint name | `databricks-claude-sonnet-4-6` |
| `HELIX_LAKEBASE_INSTANCE` | Lakebase instance name (optional) | `{lakebase-instance}` or leave empty |

> **Multiple installs:** Use `HELIX_CONFIG=helix.config.<name>.env scripts/<script>.sh` to manage separate installs in the same workspace or across workspaces without overwriting each other's config.

### Step 2: Install Node dependencies

```bash
pnpm install
```

### Step 3: Full setup (~10–40 minutes)

```bash
scripts/setup.sh
```

The setup script is fully idempotent — re-running it updates existing resources in place. It performs these steps in order:

1. Validates the target catalog exists
2. Runs `databricks bundle deploy` to create the schema and seed volume (or binds to an existing schema if the FINS gateway pre-created it)
3. Creates the Databricks App if it doesn't exist; attaches the SQL warehouse
4. Grants the app service principal the necessary UC permissions: `USE CATALOG`, `USE SCHEMA`, `SELECT` on all tables, `CAN_USE` on the warehouse
5. Loads all 17 tables from committed Parquet files via `bundle/seed/seed_data.py`
6. Creates the 6 UC metric views from `docs/bundle/metric-views.sql`
7. Creates or updates the 4 Genie spaces with full curation (instructions, trusted SQL, joins, sample questions) via `bundle/seed/genie_spaces.py`; grants the app SP `CAN_EDIT`
8. Provisions the Vector Search endpoint (a new endpoint can take 15–30 minutes to come online) and creates the research notes index via `bundle/seed/vector_search.py`
9. Builds the unified search corpus and its index via `bundle/seed/search_corpus.py`; waits for both indexes to finish their first sync
10. Creates or updates and publishes the 4 AI/BI dashboards via `bundle/seed/dashboards.py`; grants the app SP `CAN_READ`
11. Provisions Lakebase (if configured), creates the `helix_chat` tables, attaches the database resource to the app, and approves the app's domain for dashboard embedding
12. Runs `scripts/refresh-data.sh` to bring real market data up to yesterday

Genie space IDs and dashboard IDs are written back to `helix.config.env` automatically. Subsequent runs of `setup.sh` use those IDs to update the existing objects rather than creating new ones.

### Step 4: Build and deploy the app (~1 minute)

```bash
scripts/deploy.sh
```

This script:
1. Reads `helix.config.env` and resolves workspace facts (host, workspace ID, app service principal) via `scripts/helix_env.py`
2. Exports all `NEXT_PUBLIC_*` environment variables (these are baked into the browser bundle at build time — they cannot be set at runtime)
3. Renders `app.yaml` from `app.yaml.template` with workspace-specific values
4. Runs `pnpm run build` (Next.js standalone output to `app-server/`)
5. Packages and uploads the build artifact to the workspace
6. Deploys to Databricks Apps
7. Prints the app URL

> **Important:** `NEXT_PUBLIC_*` variables (workspace host, catalog, schema, Genie space IDs, dashboard IDs) are inlined into the JavaScript bundle at build time. Any change to these values requires a full rebuild via `scripts/deploy.sh`, not just `scripts/deploy-config.sh`.

For environment-variable-only changes (no code changes, no `NEXT_PUBLIC_*` changes):

```bash
scripts/deploy-config.sh   # ~90 seconds; re-renders and uploads app.yaml only
```

### Step 5: Verify the deployment (~30 seconds)

```bash
scripts/smoke.sh
```

Runs 19 automated checks against the deployed app:
- Running configuration and fresh data validation
- Beat 1 metric-view query (tests `MEASURE()` syntax against a metric view)
- Topbar search and Vector Search
- Each of the 4 Genie spaces
- AI model reachability
- Lakebase connectivity (if configured)
- All 4 dashboards published and embeddable

After smoke tests pass, open the app URL and complete the manual pre-flight in `DEMO_SCRIPT.md`.

---

## Bundle Deploy Commands

The Databricks Asset Bundle manages only the UC schema and seed volume. The setup script runs these commands for you, but they can also be run manually:

```bash
# Validate the bundle configuration
databricks bundle validate --strict -t dev \
  --profile {profile} \
  --var catalog={catalog} \
  --var schema={schema} \
  --var app_name={app-name}

# Deploy (create or update schema + volume)
databricks bundle deploy -t dev \
  --profile {profile} \
  --var catalog={catalog} \
  --var schema={schema} \
  --var app_name={app-name}

# Destroy (removes schema + volume; run teardown.sh first for app/Genie/VS/Lakebase)
databricks bundle destroy -t dev \
  --profile {profile} \
  --var catalog={catalog} \
  --var schema={schema} \
  --var app_name={app-name} \
  --auto-approve
```

> **Bundle scope:** The bundle owns only the schema and seed volume. Everything else (the app, tables, metric views, Genie spaces, Vector Search, dashboards, Lakebase) is created by `scripts/setup.sh` and removed by `scripts/teardown.sh`. This split allows the bundle to safely adopt a schema that already exists (as the FINS gateway pre-creates it) without conflicting with other resources.

The bundle state path is keyed by `app_name`, so two installs in the same workspace never share bundle state.

---

## Running the App

### Deployed app

After `scripts/deploy.sh` completes, the app URL is printed to the console. It can also be retrieved with:

```bash
databricks apps get {app-name} --profile {profile}
```

The app is protected by Databricks workspace SSO. Users must be authenticated to the workspace to access it.

### Local development

```bash
cp .env.example .env.local
# Edit .env.local: set DATABRICKS_HOST, DATABRICKS_WAREHOUSE_ID, DATABRICKS_DEFAULT_CATALOG,
# DATABRICKS_DEFAULT_SCHEMA, HELIX_FM_ENDPOINT, and auth credentials
# For local dev, set DATABRICKS_TOKEN to a PAT (leave DATABRICKS_M2M_CLIENT_ID/_SECRET blank)
# Also set NEXT_PUBLIC_* mirrors of the above

pnpm dev   # http://localhost:3000
```

> **Note:** Next.js does not hot-reload `.env` files. Restart `pnpm dev` after editing `.env.local`.

For build validation (does not produce a deployable artifact):

```bash
pnpm run testBuild   # writes to .next-test/; use this to verify changes before deploying
```

---

## Before Every Demo

```bash
scripts/refresh-data.sh   # ~2–3 minutes; run on your laptop, not in the workspace
```

Then in the app:
1. Open the gear menu (Demo Setup) → **Refresh All** — pre-generates all inline AI tiles (~5 minutes; run *after* the data refresh)
2. Start a new "Ask Helix" dock conversation
3. Warm up Genie: ask one question in the Bond Risk Insights space to wake the warehouse

---

## Tear Down

```bash
scripts/teardown.sh
```

Removes (in order): the Databricks App, Genie spaces, dashboards, Vector Search indexes (endpoint only if nothing else uses it), Lakebase instance, all tables and views in the schema, the dashboard embedding domain approval, then runs `databricks bundle destroy` to remove the schema and volume. Clears the recorded IDs from `helix.config.env`.

The script prompts you to type the app name to confirm; pass `--yes` to skip the prompt.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Dashboard tab shows "Embedding dashboards is not available" | A workspace admin must enable approved-domain embedding and add the app's domain. `setup.sh` prints the exact domain if it couldn't add it automatically. |
| `deploy lock acquired by …` on bundle deploy | A previous run was interrupted. Run `databricks bundle deploy --force-lock -t dev --profile {profile} --var ...` once, then re-run `setup.sh`. |
| Setup stops at "Postgres role for app SP never appeared" | Lakebase was slow to provision the app's role. Re-run `scripts/setup.sh`. |
| `bundle.tar.gz is over the 10 MB Apps per-file limit` | The build grew too large. Trim `public/` assets or dependencies, then redeploy. |
| Smoke "AI model answers" FAIL with `x-helix-source=local` | `HELIX_FM_ENDPOINT` does not exist in this workspace or the app SP lacks permission to query it. Verify with `databricks serving-endpoints list --profile {profile}`. |
| Smoke "data fresh" FAIL | Run `scripts/refresh-data.sh`. If Yahoo/FRED were unreachable, the script reports which tables were skipped and leaves real data unchanged. |
| Page agents show stale numbers after a refresh | Saved AI tiles are automatically invalidated when the latest price date changes. Reload the page. To pre-generate them: gear menu → Refresh All. |
| Vector Search index not ready | The first sync after endpoint creation can take 15–30 minutes. Re-run `scripts/setup.sh` once the endpoint shows `ONLINE`. |

---

## Known Limitations

- The Index Builder backtest chart, scorecard, and constituents are illustrative (static values regardless of methodology inputs).
- Research note text references events from spring 2026 (illustrative dates).
- A small number of tickers stopped trading on Yahoo Finance after the committed snapshot; their price history ends at the snapshot date.
- The `/audit` page's data-read rows are seeded (synthetic); only the AI-turn rows are live (from Lakebase).
- Saved screeners, submitted indexes, and licenses are stored in the browser (`localStorage`), not in Unity Catalog.