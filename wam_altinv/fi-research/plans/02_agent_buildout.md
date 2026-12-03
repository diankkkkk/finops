# Phase Plan 02 — Agent Buildout

> **Modality:** mixed. Some artifacts are **vibe-codeable** (Genie spaces, Lakeview dashboards —
> authorable via REST/SDK); the rest are **UI-built click-ops** (Knowledge Assistant, MAS supervisor,
> Agent Bricks) that cannot be scripted and exist only to **emit an ID** the app consumes.
> **Prereq:** `01_data_generation.md` gate is green (✅ 105/105). Downstream: `03_app_buildout.md`
> consumes the IDs registered here. Narrative spine: `00_master_plan.md`.

## How to use this doc
- Each agent has: **purpose · screen · data it reads · the ID it emits · build steps · 🎯 acceptance check**.
- `[vibe]` = I can build it via API/SDK. `[UI]` = built by a human in the workspace UI; this doc says exactly what to click and what ID to copy back into the **ID registry** (bottom).
- Build order follows data dependencies; the **ID registry must be complete before `03` starts**.

## Namespace & reuse context (from D0 recon)
- All data lives in `state_street_demo_catalog.fi_demo` (105/105 story-checked).
- The workspace already has **legacy** agent assets pointing at the *old* `research_accelerator` schema:
  Genie spaces (`01f15c7d…`, `01f14a2a…`), KA endpoints (`ka-55858e1b`, `ka-c671db7e`), ~10 `mas-*-endpoint`.
- **Decision:** stand up **fresh** agents over `fi_demo` (don't repoint legacy — keeps the running legacy app intact). Evaluate reusing existing MAS/KA endpoints only if their grounding can be swapped to `fi_demo` cleanly.

---

## A0 — Agent-readiness audit & endpoint inventory
**Goal:** confirm the data is groundable and catalog what already exists.
- [ ] Confirm table/column comments are Genie-quality on the curated NL→SQL set (below); add table-level `COMMENT` where thin.
- [ ] Inventory existing Genie/KA/MAS endpoints; record which (if any) are reusable vs legacy-bound.
- [ ] Confirm serverless SQL warehouse + FM endpoints available to agents (done in D0).

**🎯 Acceptance:** the curated table set has descriptions sufficient for NL→SQL; reuse decisions recorded.

---

## A1 — Genie space "Credit Signal Explorer" `[vibe]`
**Purpose:** NL→SQL over the credit-signal layer; embedded per screen. **Screens:** 1, 2, 3.
**Reads (curated set):** `dim_issuer`, `silver_issuer_spread_daily`, `silver_signal_features_daily`,
`gold_daily_watchlist`, `bronze_rating_actions`, `silver_extracted_sentiment`,
`strategy_metrics_daily`, `gold_strategy_drift`, `bronze_macro_daily`, `gold_experiment_runs`.
**Emits:** `GENIE_SPACE_ID`.
- [x] Created space over the 10 curated tables (API/SDK) with instructions + 2 example SQL. `GENIE_SPACE_ID = 01f15fb7655a1699b6e2350fdb5f4f07`. Builder: `/tmp/build_genie.py` (genie-rooms skill).
- [ ] (optional) Add benchmarks — skipped on create (API rejected the helper's `TEXT` answer-format enum); add via UI or with the correct enum later.

**🎯 Acceptance:** ✅ **PASS** — asked *"which issuer is the biggest credit risk approaching today, 2026-06-03, and why?"* → Genie auto-joined watchlist→rating_actions→sentiment and answered **Boeing (BA)**: conviction 6.5, OAS 368bps, BBB-→BB+ downgrade, covenant z −2.11, tone −0.85. **Data is agent-ready (column metadata sufficient for unaided NL→SQL).**

---

## A2 — Knowledge Assistant (doc RAG over filings) `[UI]`
**Purpose:** RAG over the EDGAR/FOMC/synthetic corpus for the citation viewer. **Screen:** 1.
**Reads:** `fi_demo.filings` volume (134 EDGAR + 2 synthetic BA + 27 FOMC) + `bronze_documents` metadata.
**Emits:** `KA_ENDPOINT`.
- [ ] **(UI)** Create a Knowledge Assistant; point it at the `filings` volume; index.
- [ ] Verify it grounds on the synthetic BA fallen-angel / fresh-escalation 8-Ks (covenant passages).

**🎯 Acceptance:** "What did Boeing's latest 8-K say about its leverage covenant?" returns the **6.1x vs 6.0x** passage with a citation resolving to the doc + page (matches `alert_citations`).
> Status: endpoint `ka-7b4bb194-endpoint` READY but the vector index was still **syncing** at first query (returned "no search results"). Re-run this acceptance once indexing completes.

---

## A3 — MAS supervisor: the 4-agent cascade `[UI / Agent Bricks]`
**Purpose:** the Strategy Sentinel cascade. **Screen:** 2.
**Cascade:** detect downgrade → constraint check (IPS) → root-cause (BA exposure across accounts) → pre-drafted escalation memo.
**Reads:** `bronze_rating_actions`, `client_ips_table`, `strategy_holdings`, `gold_strategy_drift`, `escalation_memos`.
**Emits:** `MAS_SUPERVISOR_ENDPOINT` (+ sub-agent endpoints if separate).
- [ ] **(UI)** Build the Supervisor with **2 sub-agents**: the **Genie space** `01f15fb7…` (now 14 tables — detect/constraint/root-cause/recommended-action) + the **Knowledge Assistant** (document evidence/citations). Remove default `python_exec`. UC functions/MCP not needed for v1.
- [ ] Paste the cascade Instructions + Description (see chat / below). Name `fi-strategy-sentinel-mas`.
- [ ] Evaluate reusing an existing `mas-*-endpoint` vs new.

> **Note:** the Genie space was broadened (A1) to include `client_ips_table`, `strategy_holdings`, `dim_strategy`, `escalation_memos` so it powers the full breach cascade for the MAS, not just signals.

**🎯 Acceptance:** given "BA downgraded today," the cascade returns: breach = IG_ONLY on STRAT_ACTDUR, root cause = BA 2.6%/3 lots, and drafts the trim/reallocate memo (matches `escalation_memos`).

---

## A4 — Lakeview dashboards (architecture bar / per screen) `[vibe]`
**Purpose:** the "proof it's real" dashboards linked from each screen's architecture bar.
**Emits:** `DASHBOARD_ID` per screen (S1 watchlist/signals, S2 strategy RAG/breach, S3 factor lift/backtest, S4 optimizer/stress).
- [x] Built + published 1 Lakeview dashboard per screen via API. Builder: `/tmp/build_dashboards.py` (databricks-lakeview-dashboard skill). All 9 dataset queries tested before build. IDs in the registry below.

**🎯 Acceptance:** ✅ created/published — S1 watchlist+OAS, S2 strategy RAG/TE+drift, S3 R²/lift+lead-time, S4 stress+solution. (Visual spot-check in the UI recommended.)

---

## A5 — ID registry & handoff to `03`
**Goal:** one place the app reads every agent ID.

| Asset | Variable | ID | Status |
|-------|----------|----|--------|
| Genie · Credit Signal Explorer | `GENIE_SPACE_ID` | `01f15fb7655a1699b6e2350fdb5f4f07` | ✅ A1 |
| Knowledge Assistant | `KA_ENDPOINT` | `ka-7b4bb194-endpoint` | ✅ A2 — acceptance PASSED |
| MAS supervisor | `MAS_SUPERVISOR_ENDPOINT` | `mas-188bcafe-endpoint` | ✅ A3 — cascade PASSED |
| Lakeview (consolidated, 4 screens) | `DASHBOARD_ID` | `01f15fbda78819d9a3b72b809bd1803f` | ✅ A4 (Genie Code) |
| Warehouse | `WAREHOUSE_ID` | `747ac11320499d14` | ✅ |

**🎯 Gate (02): ✅ MET** — all IDs filled and **all acceptance checks PASS**: Genie ✅, KA ✅ (cites BA 8-K p2), MAS ✅ (full cascade), dashboard ✅. `03_app_buildout.md` can begin against the registry. *(Note: MAS end-to-end runs >60s — test via UI/Playground or a long-timeout client, not the CLI `api post` which times out.)*

---

## Open decisions
- [ ] Reuse existing MAS/KA endpoints (repoint grounding to `fi_demo`) vs build fresh. Lean: fresh for KA (volume swap is clean); evaluate MAS reuse in A3.
- [ ] Which cascade steps are a real serving endpoint vs scripted in-app (latency/reliability) — carried from master plan §6.
- [ ] Real MLflow run-logging (deferred from D7) — do as a workspace notebook here, surfaced on S3's architecture bar.
