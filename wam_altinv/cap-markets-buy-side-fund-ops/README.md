# Fund Operations Hub — Capital Markets Office of the CFO

A CFO-facing full-stack Databricks App for **NAV calculation, reconciliation, and performance attribution** at a fictional multi-strategy alternative asset manager, **Summit Harbor Capital** (~$85B AUM, 12 funds). It is the Fund Operations demo in the buy-side Office-of-the-CFO series.

It shows how, on Databricks, fund operations stops being a reconciliation function held together by custodian feeds, middle-office systems, and Excel — and becomes a governed, real-time integrity layer. One platform, one governance layer, no manual assembly.

## The four scenes

1. **Fund Operations Dashboard** — real-time NAV by fund with daily change, break counts, and reconciliation status. Click any fund row to trace every component (pricing, accruals, cash) to its source system and compare against the custodian's independent NAV.
2. **AI-Powered Break Detection & Resolution** — a break queue auto-classified by type and severity, with AI-proposed resolutions, one-click approval, straight-through auto-resolution, and a full audit trail.
3. **Performance Attribution with Full Lineage** — allocation/selection/interaction decomposition vs benchmark by fund, with sector **and security-level** drill-down, an AI narrative, and a Genie launch — all on the same governed dataset as NAV.
4. **Audit-Ready NAV Pack** — month-end packs with data-lineage summary, break-resolution log, four-eyes approval, and governed distribution to the fund administrator, auditor data room, and board.

The **NAV Calculation** tab supports **point-in-time reconstruction**: pick an "as of" business date and the build-up, components, and custodian comparison reflect the NAV as it stood on that reporting date. Because history is stored **as governed data** (not relied on via Delta file time-travel, which VACUUM prunes after ~7 days), the reconstruction is durable — the pattern that satisfies **SEC Rule 17a-4 / FINRA** recordkeeping. **LP Reports** generates an AI quarterly investor letter you can **edit in-app** and **download as a PDF on company letterhead**.

Plus an **Analytics** tab that renders the governed AI/BI analytics (NAV by fund, break trends, attribution) natively in-app, with "Open in Databricks" and "Ask Genie" link-outs.

The Fund Operations KPI cards are **clickable** — each opens a detail overlay with a scoped embedded assistant. A **Morning Brief** button on the Morning View opens a tight overlay with the most critical KPIs to action plus a streamed AI summary of what's happening and what to do. A global **Feedback** widget (👍/👎 + comment) writes to a Lakebase `feedback` table (`GET /api/feedback` exposes it for analysis). A **Take a tour** button in the top bar launches an in-app guided walkthrough (spotlight coach-marks, tab-by-tab) of the demo's key features.

The AI model selector offers Anthropic (Claude), OpenAI (GPT), and Google (Gemini) models plus **open-source Foundation Model API endpoints** (Llama 3.3 70B, Llama 4 Maverick, Qwen3-Next 80B, GPT-OSS 120B). Every AI feature streams through a single FMAPI choke point, so any model works everywhere; reasoning-model payloads (GPT-OSS) are parsed so only the answer streams.

The UI uses a **grouped left sidebar** (Fund Operations / Reporting / Governance) and a **light executive theme** (white surfaces on a light-gray canvas + violet/gold accents). The Morning View lays the NAV snapshot, open break queue, and NAV lineage together on one screen with a Live · Lakeflow status pill, matching the PRD mock. **Unity Catalog** (governed table/view browser with previews) and **Data Lineage** (interactive source→Delta→view→NAV DAG) render natively in-app under Governance.

## Tech stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18 + TypeScript + Tailwind + Recharts |
| Backend | FastAPI (Python), Lakebase (PostgreSQL) primary, SQL Warehouse fallback |
| AI | Databricks Foundation Model API (Claude/GPT/Gemini selectable), Genie space |
| Data | Delta tables in Unity Catalog, synced to Lakebase |
| Infra | Databricks Asset Bundles + `scripts/post_deploy.py` |

## Setup & teardown

Idempotent and safe to re-run — a clean workspace can run **setup → teardown → setup**
and end in a working state with no manual steps or orphaned resources.

**One-command setup** (`scripts/setup.py` orchestrates the 4 steps below):

```bash
python3 scripts/setup.py --profile <profile> \
  --catalog <catalog> --warehouse-id <warehouse_id> \
  --lakebase-instance fund-ops-<initials>
```

**Teardown** (removes the Genie space, dashboard, bundle resources — app/job/schema —
and the Lakebase demo database + role; add `--delete-instance` to also drop the
Lakebase instance):

```bash
python3 scripts/teardown.py --profile <profile> --yes
```

<details><summary>Or run the 4 steps manually</summary>

```bash
# 1. Build frontend
cd app/frontend && npm install && npm run build && cd ../..

# 2. Deploy infrastructure
databricks bundle deploy -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"

# 3. Generate data
databricks bundle run generate_data -t dev --profile <profile> \
  --var="catalog_name=<catalog>" --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"

# 4. Post-deploy (Lakebase sync, dashboard, Genie, permissions, app.yml, redeploy)
export CATALOG_NAME="<catalog>" WAREHOUSE_ID="<warehouse_id>"
export LAKEBASE_INSTANCE_NAME="fund-ops-<initials>" LAKEBASE_DATABASE="fund_ops_app" APP_NAME="fund-ops-portal"
python3 scripts/post_deploy.py --profile <profile>
```

</details>

See [CLAUDE.md](./CLAUDE.md) for full detail.

### Scheduled refresh (optional)

The `generate_data` job is a two-task pipeline — **gen** (regenerate the trailing
window, anchored to the latest business day) → **sync** (refresh Lakebase, which the
app reads). It ships with a **daily 06:00 America/Toronto schedule, PAUSED**. Unpause
it in the Jobs UI (or set `pause_status: UNPAUSED` in `databricks.yml`) to keep the
demo current; each run advances the window so a new business day appears. The data
generator anchors to the last completed business day by default — set the
`LATEST_DATE` env var (`YYYY-MM-DD`) for a fixed/reproducible window.

## Data model

Bottom-up, seeded, idempotent (see `scripts/generate_all_data.py`):

- **Reference:** `funds`, `custodians`, `accounting_systems`, `pricing_sources`, `benchmarks`, `securities`
- **NAV (Scene 1):** `nav_daily` (internal vs custodian NAV), `nav_components` (lineage), `positions`
- **Reconciliation (Scene 2):** `recon_breaks` (type, severity, AI predicted_type + confidence, status, audit trail)
- **Attribution (Scene 3):** `performance_attribution` (sector effects), `security_attribution` (security-level selection), `fund_returns`; `funds.portfolio_manager` enables PM grouping
- **Audit pack (Scene 4):** `nav_pack`, `nav_pack_approvals`
- **LP Reports:** `lp_investors` (investor master), `lp_commitments` (per fund × LP capital accounts)
- **Views:** `vw_fund_ops_summary`, `vw_break_queue`, `vw_nav_lineage`, `vw_attribution_summary`, `vw_nav_trend`, `vw_lp_positions`

## Project structure

```
databricks.yml               DABs bundle (schema, lakebase, job, app)
app/
  app.py                     FastAPI entry + SPA serving
  server/routes/             fund_ops, breaks, attribution, nav_pack, ai, genie, config, admin
  frontend/src/components/    FundOpsDashboard, BreakQueue, Attribution, NavPack, Analytics, CockpitChatBar
scripts/
  generate_all_data.py       synthetic data (Delta tables + views)
  post_deploy.py             6-step master post-deploy
  sync_to_lakebase.py        UC → Lakebase sync (mirrors PG views)
  create_dashboard.py        Lakeview dashboard
  create_genie_space.py      Genie space
  setup_app_permissions.py   UC + Lakebase grants
demo_script.md               4-scene talk track (also shown in-app)
```

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
