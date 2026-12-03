# NEXT STEPS — FI Research Intelligence demo (resume-from-here)

> Temporary handoff note. If you've cleared context, read this + `ASSETS.md` + `plans/01`–`02` and you're caught up.
> Last updated: 2026-06-05.

## Where we are
- **Data foundation (`plans/01_data_generation.md`, D0–D11): DONE.** 48 Delta tables in
  `state_street_demo_catalog.fi_demo`, **105/105 story-checks green** (`bash data/run_all_checks.sh`).
- **Agent layer (`plans/02_agent_buildout.md`): DONE + acceptance-passed.** Genie space, Knowledge
  Assistant, MAS supervisor, consolidated dashboard. IDs/links in `ASSETS.md`.
- **Repo pushed:** branch `feat/data-foundation` → github.com/MikeHarrington15/dais-pm-workflow.
- **Story:** one Boeing fallen-angel arc across 4 screens (door-plug 2024 → CreditWatch 2025 →
  IG→HY downgrade on DEMO_AS_OF 2026-06-03). MSFT = stable control.
- All assets + links: see `ASSETS.md`. Config/namespace: `data/config.py`.

## What's left to do (priority order)

### 1. DECISION — Screen 2 storyline ✅ RESOLVED (2026-06-05): Option A
Kept the **Boeing IG-only credit-breach** version the data already tells; the duration-drift /
Treasury-rolloff mechanic is **dropped** (not retained as a secondary card). Internal docs updated
(`00_master_plan.md` note locked). **Remaining action:** update the Google doc's S2 Appendix PRD to
match the credit-breach version (needs doc link — no new data work).

### 2. BUILD — Real MLflow artifacts for Screen 3 ✅ DONE (2026-06-05)
`notebooks/s3_mlflow_altsig.py` (run on serverless via Jobs API):
- 72-run sweep logged to MLflow experiment `/Shared/fi_demo/altsig_factor_sweep` (id `4330284198004323`)
  — Sharpe/drawdown/turnover/IR + tags.
- exp_001 registered as UC model `state_street_demo_catalog.fi_demo.fi_altsig_factor_model` v1 with
  `@Champion` alias + certification tags; verified by loading `@Champion` and scoring.
Delta tables remain the app's query layer. IDs/links in `ASSETS.md`.

### 3. BUILD — The app (`plans/03_app_buildout.md` — ✅ PLAN + TRACKED CHECKLIST 2026-06-05; build pending)
AppKit "FI Research Intelligence Platform". **Tracker = §8 build checklist** in the plan (A0–A6, one-
prompt-sized `[ ]` items, verified against live workspace). Build order: scaffold → home/branding →
**S3 (AltSig, build first — data+MLflow done)** → S1 → S2 → S4 → DAB deploy.
**Decisions locked (2026-06-05):** fresh AppKit CLI scaffold (latest, not a fork — port SSE proxy/
cache/chat from the `awm-advisor` source template); neutral "FI Research Intelligence" branding; live MAS +
cache + prefab fallback; reuse existing Lakebase `stt-demo-lakebase-prj/production`. S2 = Boeing credit
breach (Option A). One open: Genie iframe vs native chat (decide at A3).
**Verified live:** all screen tables/cols exist; S4 78/TE22→76/TE24; S2 Active Duration IG=RED, BA
IG_ONLY breach; endpoints `mas-188bcafe`/`ka-7b4bb194` up. S1 needs an enrichment join (tone/cross-
source/spread live outside `gold_daily_watchlist`) — first item in A3.

### 4. POLISH (minor, non-blocking)
- S1: denormalized `gold_research_briefing` view (ranked cols in one table) + 2 more deteriorating
  issuers (only Boeing is strongly engineered; doc's wow query expects 3).
- S4: finer stress factor decomposition + per-position stress attribution; reconcile turnover (12% vs doc 6.2%).
- Deferred infra: **DABs packaging** (`databricks.yml` + Lakeflow job; config already centralized) for
  one-command portability. Also delete the 4 superseded API-built dashboards (`01f15fbc…`).

## Key IDs (also in ASSETS.md)
- Genie: `01f15fb7655a1699b6e2350fdb5f4f07`
- KA: `ka-7b4bb194-endpoint` · MAS: `mas-188bcafe-endpoint`
- Dashboard: `01f15fbda78819d9a3b72b809bd1803f`
- Warehouse: `747ac11320499d14` · Profile: `state-street-demo`

## Suggested sequence
S2 decision → S3 MLflow model → write/build `03` app → polish + DABs.
