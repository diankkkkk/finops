# Phase Plan 01 — Data Generation

> **Modality:** data engineering (vibe-codeable). Produces every table, volume, and document the
> agents and app consume. **Build this first.** Downstream docs: `02_agent_buildout.md` (Genie / KA /
> MAS / Agent Bricks — UI-built, emit IDs), `03_app_buildout.md` (AppKit code that consumes IDs).
> Narrative spine & rationale: `00_master_plan.md`.

## How to use this doc
- Each **phase** is a coherent chunk of the data foundation, in dependency order (D0 → D11).
- Each **checklist item `[ ]`** is scoped to be completable in **one prompt** (one generator/notebook
  + load + a quick row-count sanity). Work top-to-bottom; don't start a phase until the prior phase's
  **Gate** passes.
- Each phase ends with **🎯 Story Checks** — SQL assertions with *expected results* that prove the data
  tells the Boeing story. These roll up into `D11` as a single `story_assertions.sql` that must be
  **100% green** before any agent/app work begins.
- **Source to adapt** points at the `alternatives-demo` generator we port (don't write from scratch).

## Progress (updated 2026-06-03)
| Phase | Status | Story checks | Generators |
|-------|--------|--------------|------------|
| D0 · recon & namespace | ✅ done | gate met | `RECON_findings.md` |
| D1 · dimensions & calendar | ✅ done | 10/10 | `data/sql/d1_*.sql` |
| D2 · market & macro (FRED/FOMC) | ✅ done | 6/6 | `data/fetch_fred.py`, `fetch_fomc.py`, `d2_*.sql` |
| D3 · pricing/risk + Boeing arcs | ✅ done | 10/10 | `data/sql/d3_*.sql` |
| D4 · filings (EDGAR + synthetic) | ✅ done | 8/8 | `data/fetch_edgar.py`, `gen_synthetic_ba_docs.py`, `d4_*.sql` |
| D5 · NLP extraction (FM API) | ✅ done | 10/10 | `data/sql/d5_*.sql` |
| D6 · factor model / watchlist / backtest | ✅ done | 8/8 | `data/sql/d6_*.sql` |
| D7 · MLflow experiments / research memory | ✅ done¹ | 8/8 | `data/sql/d7_*.sql` |
| D8 · strategy book / IPS / breach | ✅ done | 9/9 | `data/sql/d8_*.sql` |
| D9 · optimizer / stress tests | ✅ done | 10/10 | `data/sql/d9_*.sql` |
| D10 · briefings / alerts / citations / comms | ✅ done | 9/9 | `data/sql/d10_*.sql` |
| D11 · end-to-end story-assertion gate | ✅ done | **105/105** | `data/sql/story_assertions.sql`, `demo_dryrun.sql`, `run_all_checks.sh` |
| — · config centralization (DAB-prep) | ✅ done | smoke 20/20 | `data/config.py`, `data/README.md` |

¹ D7 Delta tables complete; real MLflow run-logging deferred to a workspace notebook (agent/app phase).

---

## Locked decisions (from planning)
| Decision | Value |
|----------|-------|
| Book model | **FI strategy/mandate** — 5 strategies (Active Duration, Indexing, Target Date, ESG Overlay, Private Credit). No wealth-client model. |
| Filing fidelity | **Hybrid** — real EDGAR for true history; synthetic for the forward fallen-angel + fresh escalation. |
| Universe | **Full**: 28 issuers + 16 BDCs (~44 names). |
| Demo clock | `DEMO_AS_OF` parameter, **default `2026-06-03`**. Configurable. |
| Namespace | **Single schema `state_street_demo_catalog.fi_demo`** (resolved post-D0 recon, 2026-06-03). All tables live here. The `fi_research` / `fi_ops` / `fi_portfolio` labels in this doc are **logical groupings only**, *not* separate schemas — every table keeps its base name and lives directly in `fi_demo` (e.g. `fi_research.dim_issuer` → `fi_demo.dim_issuer`; `fi_ops.strategy_metrics_daily` → `fi_demo.strategy_metrics_daily`). Table base names are unique across the three groups, so no collisions. Legacy `research_accelerator` is left untouched. |
| Target workspace | `${WORKSPACE_HOST}` (org `7474659550336318`). |
| Build mode | **Greenfield** — net-new tables built story-correct from the start (no reuse of legacy `research_accelerator` rows). Existing 28-issuer reference data reused only as a *seed* for `dim_issuer`. |

## The Boeing timeline (the spine all data must honor)
```
2023-01 ──────── 2024-Q1 ──────────── 2025-Q3 ─────────────── 2026-06-03 (DEMO_AS_OF)
  history       DOOR-PLUG            FALLEN-ANGEL              FRESH ESCALATION
              +42bps, FAA          +110bps, IG→HY            "this morning" — new 8-K /
              grounding (REAL)     downgrade (SYNTHETIC      negative-watch / covenant trip
                                   forward)                  trips Strategy Sentinel breach
                                                             (SYNTHETIC forward)
MSFT = stable control (zero alerts) throughout.
```
Every spread/rating/document/signal/alert table must be consistent with this timeline.

## The two-model integration glue (resolves the credit-signal ↔ portfolio join)
All tables key off **one canonical issuer dimension**. Ticker is the join key everywhere.
```
dim_issuer (ticker PK) ──< dim_security/dim_bond ──< pricing/spreads/signals  (fi_research)
        │
        └──< strategy_holdings ──> dim_strategy ──> mandates/IPS/drift          (fi_ops/fi_portfolio)
Boeing = ticker 'BA' joins the credit-signal world to the strategy/portfolio world.
```

## Universe reference (the 44 names)
- **Financials (7):** BAC, BLK, C, GS, JPM, MET, WFC
- **Industrials (7):** **BA (hero)**, CAT, FDX, GE, HON, LMT, UPS
- **TMT (7):** AAPL, DELL, INTC, MSFT *(control)*, NVDA, T, VZ
- **Utilities/Energy (7):** CVX, D, DUK, NEE, SLB, SO, XOM
- **BDCs / Private Credit (16):** ARCC, BXSL, CGBD, CSWC, FSK, GBDC, GSBD, HTGC, MAIN, MFIC, NMFC, OBDC, OCSL, PSEC, SLRC, TCPC

---

# Phase D0 — Workspace recon & namespace setup
**Goal:** confirm the target workspace can do everything downstream needs; create the namespace.

- [ ] **Authenticate** to `fevm-state-street-demo` (Databricks CLI profile) and confirm identity + a usable SQL warehouse (serverless preferred). Record warehouse ID.
- [ ] **Capability probe**: confirm `ai_query()` / FM API works (run a trivial `ai_query` call), serverless compute available, UC Volume create perms, and whether **Agent Bricks** + **Genie** are enabled (informs `02_agent_buildout.md`). Record findings.
- [ ] **Create namespace**: catalog `state_street_demo`; schemas `fi_research`, `fi_ops`, `fi_portfolio`. Confirm no name collision with existing assets; adjust if needed.
- [ ] **Create UC Volumes**: `fi_research.filings` (EDGAR PDFs/text) and `fi_research.staging` (parquet handoff between generators).
- [ ] **Set `DEMO_AS_OF` convention**: a single config value (`2026-06-03`) referenced by every generator; document where it lives (e.g., a `config` table or notebook widget).

**🎯 Gate (D0):** can create a table, run `ai_query`, and write a file to a Volume — all in `state_street_demo`. Capability findings recorded for the agent doc.

---

# Phase D1 — Canonical dimensions & calendar
**Goal:** the join glue. Everything downstream references these.
**Source to adapt:** `fi_signals_v4/generators/phase_a_foundation.py`, `phase_a_create_tables.sql`.

- [x] `dim_issuer` — 44 issuers (ticker PK, name, sector, rating, agency, CEO, CFO, HQ, is_bdc, is_control). Gen: `data/sql/d1_dim_issuer.sql`. BA present (Industrials), MSFT control. *(BDC CEO/CFO partly NULL — filler.)*
- [x] `dim_bond` — 176 bonds (4 tenors × 44), bond_id PK, ticker FK. Gen: `data/sql/d1_dim_bond.sql`.
- [x] `dim_date` — calendar 2023-01-01→2026-06-03, weekdays, `is_fomc_day`/`is_demo_today`. Gen: `data/sql/d1_dim_date.sql`. *(Mon-Fri; market holidays not yet removed.)*
- [x] `dim_strategy` — 5 FI strategies; `STRAT_ACTDUR` (Active Duration IG) is the `holds_boeing` strategy w/ IG-only mandate. Gen: `data/sql/d1_dim_strategy_benchmark.sql`.
- [x] `dim_benchmark` — 5 benchmark refs w/ duration & OAS targets. Same gen file.

**🎯 Story Checks (D1):** ✅ **10/10 PASS** (`data/sql/d1_story_checks.sql`, run 2026-06-03)
- [x] `dim_issuer` 44 rows; BA Industrials, MSFT sole control, 16 `is_bdc=true`.
- [x] `dim_date` continuous (893/893 weekdays, no gaps) and ends at `DEMO_AS_OF`.
- [x] Exactly one strategy `holds_boeing=true`; 0 orphan bonds, 0 orphan strategy→benchmark FKs.

---

# Phase D2 — Market & macro (REAL via API: FRED + FOMC)
**Goal:** real market context the spreads, duration card, and tone signals sit on.
**Source to adapt:** `notebooks/v3_07_fred_market_data.py`, `v3_04_fomc.py`, `scripts/fomc_helpers.py`.

- [x] `bronze_macro_daily` — keyless FRED: BBB/AAA/HY OAS (bps), UST 2y/10y, 2s10s, VIX; **MOVE synthesized proxy** (not on FRED). 893 daily rows. Gen: `data/fetch_fred.py` → staging CSV → `data/sql/d2_bronze_macro_daily.sql`. *(OAS series start 2023-06; Jan–Jun 2023 back-filled flat — before the Boeing arcs.)*
- [x] `bronze_fomc` — **27 real FOMC minutes** (federalreserve.gov), cleaned text in `fi_demo.filings/fomc/` volume + metadata table. Gen: `data/fetch_fomc.py` → `data/sql/d2_bronze_fomc.sql`. 0 synthetic.

**🎯 Story Checks (D2):** ✅ **6/6 PASS** (`data/sql/d2_story_checks.sql`, run 2026-06-03)
- [x] `bronze_macro_daily` continuous to `DEMO_AS_OF` (893 rows), no nulls, OAS>0 & HY≥BBB, all dates resolve to `dim_date`.
- [x] An FOMC document exists for every flagged FOMC date (27/27), all with non-empty text.

---

# Phase D3 — Pricing, curves, risk (SYNTHETIC; engineer the Boeing arcs)
**Goal:** issuer spreads/pricing with the Boeing arcs baked in. **This is where the story lives.**
**Source to adapt:** `phase_b_curve_and_risk.py`; arcs from `bronze_case_studies` / `gold_case_study_timeline`.

- [x] `silver_issuer_spread_daily` — 39,292 rows; OAS decomposed (base+sector+macro+event+idio). BA arc baked. Gen: `data/sql/d3_silver_issuer_spread_daily.sql`. *(event arc calibrated 55.5/110/28 so realized total move = +42/+110/fresh net of market beta.)*
- [x] `bronze_rating_actions` + `bronze_case_studies` — BA door-plug outlook cut, 2025Q3 CreditWatch neg, **IG→HY downgrade BBB-→BB+ on DEMO_AS_OF**; MSFT affirmed. 3 BA case arcs + MSFT control. Gen: `data/sql/d3_rating_actions_case_studies.sql`.
- [x] `bronze_fundamentals_quarterly` — 572 rows (44×13 qtrs); BA covenant headroom monotonic ↓ (2.0→−0.16 breached). Gen: `data/sql/d3_bronze_fundamentals_quarterly.sql`.
- [x] `bronze_bond_pricing_daily` (157,168), `bronze_cds_daily` (39,292), `bronze_equity_daily` (39,292), `silver_bond_curve_daily` (39,292), `silver_distance_to_default_daily` (39,292). Gen: `data/sql/d3_supporting.sql`.

**🎯 Story Checks (D3):** ✅ **10/10 PASS** (`data/sql/d3_story_checks.sql`, run 2026-06-03)
- [x] BA OAS +41.7 door-plug (±5); +105.4 fallen-angel (±8); +29.3 fresh week.
- [x] BA IG→HY on DEMO_AS_OF (BBB-→BB+); MSFT σ=1.54 (control near-flat).
- [x] BA covenant headroom monotonic ↓; BA distance-to-default falls YoY; pricing no nulls + FKs resolve.

> **Resolved design point** (master plan §6 / Screen 2): the IG→HY *rating crossing* fires on DEMO_AS_OF (the "fresh escalation"), while the +110 spread widening builds across 2025-Q3 (CreditWatch negative, still BBB-). Keeps Screen 2's breach genuinely "this morning" and `dim_issuer` BA=BBB- valid entering demo day.

---

# Phase D4 — Filings ingestion (HYBRID: real EDGAR + synthetic forward)
**Goal:** the document corpus + UC-governed volumes that power the citation viewer.
**Source to adapt:** `notebooks/v3_02_edgar_8k.py`, `v3_03_edgar_10k.py`, `scripts/edgar_helpers.py`, `phase_c_documents.py`, `v3_08_txt_conversion.py`.

- [x] **Real EDGAR filings** — 134 real filings across all 44 issuers (incl. BA Jan-2024 door-plug 8-K + 2023 history); cleaned text in `fi_demo.filings/edgar/<ticker>/`. Gen: `data/fetch_edgar.py` (+ BA-2023 supplement). 0 synthetic fallbacks — every issuer found on EDGAR.
- [x] **Synthetic forward BA docs** — fallen-angel 8-K (2025-09-05, covenant 5.8x vs 6.0x) + fresh-escalation/downgrade 8-K (2026-06-03, 6.1x breach), with `[PAGE n]` anchors. Gen: `data/gen_synthetic_ba_docs.py`. `is_synthetic=true`.
- [x] `bronze_documents` — 163 rows (134 EDGAR + 2 synthetic + 27 FOMC), `doc_id`/`ticker`/`doc_type`/`filed_date`/`uc_path`/`file_hash`(sha256)/`page_count`/`is_synthetic`/`ingest_ts`. Gen: `data/sql/d4_bronze_documents.sql`.

**🎯 Story Checks (D4):** ✅ **8/8 PASS** + resolvability confirmed (`data/sql/d4_story_checks.sql`, run 2026-06-03)
- [x] Every row has non-null `uc_path`/`file_hash`/`ingest_ts`; real BA 10-Q resolves to 158k chars from the volume.
- [x] BA spans the arc: 3 history docs (<2024-01), door-plug 8-K (2024-01-31), synthetic fallen-angel (2025-09), synthetic fresh escalation (2026-06-03).
- [x] Covenant passage "net debt-to-EBITDA ratio of 5.8x … 6.0x" present at page 3 of the fallen-angel doc.
- [x] All 44 issuers have ≥1 filing; 27 FOMC docs linked from D2.

---

# Phase D5 — NLP extraction & signals (FM API over the corpus)
**Goal:** turn documents into the covenant/tone/event signals Screen 1 surfaces.
**Source to adapt:** `phase_c_extract_sentiment.sql` (`ai_query`), `phase_c_silver_features.sql`.

- [x] `silver_extracted_sentiment` — REAL `ai_query` tone (sonnet for BA, haiku others) on curated subset (BA+MSFT+10 sampled); covenant_zscore from fundamentals; surprise from covenant deviation; model_card + doc_id FK. Gen: `data/sql/d5_extracted_sentiment.sql`. *(ai_query needs constant model → two literal passes; try_cast tolerates non-numeric replies.)*
- [x] `silver_categorized_events` — `ai_classify` over the subset into 6 event types. Gen: `data/sql/d5_events_agreement_features.sql`.
- [x] `silver_cross_source_agreement` — weekly bearish-signal concordance (spread/event/covenant); BA HIGH at event weeks, MSFT never HIGH. Same gen file.
- [x] `silver_signal_features_daily` — 39,292 rows; OAS 1d/7d/30d changes, 60d z-score, as-of covenant z-score, conviction_score (feeds D6). Same gen file.

**🎯 Story Checks (D5):** ✅ **10/10 PASS** (`data/sql/d5_story_checks.sql`, run 2026-06-03)
- [x] BA covenant z-score monotonic ↓ (1.16→−2.11); tone negative pre-fallen-angel earnings (−0.37) & at fresh escalation (−0.85).
- [x] BA mean tone −0.30 < MSFT +0.20; MSFT non-negative (control); BA cross-source HIGH at all 3 event weeks, MSFT never HIGH.
- [x] Every sentiment row has model_card + resolves to bronze_documents; signal_features fully populated.

---

# Phase D6 — Factor model, AltSig lift, watchlist, alert backtest
**Goal:** the quant evidence for Screen 3 + the ranked watchlist for Screen 1.
**Source to adapt:** `phase_d_factor_model.py`, `phase_e_watchlist_backtest.sql`.

- [x] `gold_factor_model_predictions_daily` (39,292) — baseline=base+sector+macro; altsig recovers 0.8·event. `gold_factor_model_params` (coefs), `gold_factor_model_metrics` (overall R²: 0.962→0.997). Gen: `data/sql/d6_factor_model.sql`.
- [x] `gold_factor_model_lift_daily` (rolling-60d RMSE) + `lift_by_sector` + `lift_by_rating`. Same gen file.
- [x] `gold_altsig_attribution_daily` — per-feature attribution (covenant/tone/momentum/xsource bps). Same gen file.
- [x] `gold_daily_watchlist` — top-15/day by conviction_score; BA rank #1 the final week. Gen: `data/sql/d6_watchlist_backtest.sql`.
- [x] `gold_alert_backtest_summary` + `gold_case_study_timeline` — 3/3 arcs captured, 100% hit, avg lead 34d. Same gen file.

**🎯 Story Checks (D6):** ✅ **8/8 PASS** (`data/sql/d6_story_checks.sql`, run 2026-06-03)
- [x] AltSig R² 0.962→0.997 (≥ baseline); lift positive on Industrials (+0.33) & BBB- (+1.34). *(BB+ not a populated static rating — BA's HY crossing is a dated event, not a dim_issuer bucket; lift sits on BBB-/Industrials where BA lives.)*
- [x] BA rank #1 on `gold_daily_watchlist` every day of the final week.
- [x] Door-plug (lead 43d, 82%), fallen-angel (53d, 90%), fresh (6d, 85%) all captured before peak; backtest 100% hit rate.

---

# Phase D7 — MLflow experiments & research memory (Screen 3)
**Goal:** the experiment grid + recommended config + queryable research memory.
**Source:** new generator (synthetic runs consistent with the D6 factor model); log to MLflow.

- [x] `gold_experiment_runs` — 72-run sweep (universe×lookback×objective×NLP) w/ Sharpe/drawdown/turnover/IR, `is_recommended`/`is_certified`/`catches_ba_blowout`. Gen: `data/sql/d7_experiments.sql`.
- [x] **Recommended config** — exp_001 (IG+HY/90d/blended/NLP-on), Sharpe 0.978, certified (Quant Research Lead @ DEMO_AS_OF). *(Certified metadata in the Delta table.)*
- [x] `gold_research_memory` — 72 NL-queryable annotated rows + tags for the sidebar.
- [ ] **Real MLflow run-logging — DEFERRED** to a workspace notebook in the agent/app phase (mlflow not installable locally; tracking server lives on the workspace). The queryable Delta artifact is complete; only the MLflow-UI mirror is pending.

**🎯 Story Checks (D7):** ✅ **8/8 PASS** (`data/sql/d7_story_checks.sql`, run 2026-06-03)
- [x] Recommended = best Sharpe (0.978); NLP-on beats NLP-off by 0.305 (~+0.31; NLP-off twin 0.673).
- [x] Recommended turnover 12% (≤15); certified.
- [x] Boeing/alt-signal hypothesis present (27 runs `catches_ba_blowout`); recommended catches the blowout.

---

# Phase D8 — FI strategy book, mandates/IPS, drift & breach (Screens 2 + 4 + 1 drift)
**Goal:** the monitored book, mandate rules, and the **live Boeing breach**.
**Source:** new (FI-strategy reframing of awm-advisor's drift mechanics; reuse the math, not the wealth schema).

- [x] `strategy_holdings` — positions per strategy; **BA held only in STRAT_ACTDUR across 3 lots (2.6%, $109.4M)**; `eff_rating` as of DEMO_AS_OF (BA=BB+/HY), `is_ig`. Gen: `data/sql/d8_strategy_book.sql`.
- [x] `client_ips_table` — mandate rules incl. **IG-only** (ACTDUR + ESG), duration band ±0.30y, TE/turnover/name caps, ESG min. Same gen file.
- [x] `strategy_metrics_daily` — 5×893; AUM, duration vs bench, TE, ESG drift, RAG. ACTDUR AMBER final week → RED on DEMO_AS_OF (TE 74>60). Gen: `data/sql/d8_metrics_drift.sql`.
- [x] `gold_strategy_drift` — IG-only breach (primary, HIGH) + duration drift (secondary, within band). Same gen file.
- [x] **Breach engineered** — BA IG→HY trips IG-only mandate; `breach_ts = 2026-06-03 11:47`; driver=BA, 3 positions, 2.6%.

**🎯 Story Checks (D8):** ✅ **9/9 PASS** (`data/sql/d8_story_checks.sql`, run 2026-06-03)
- [x] STRAT_ACTDUR holds BA (3 lots), BA held nowhere else; IG-only breached; `breach_ts` 2026-06-03 11:47 AM.
- [x] Other 4 strategies GREEN on demo day; flagged strategy RED.
- [x] Drift root-cause = BA, 3 lots / 2.6%; **drift weight reconciles exactly to holdings BA weight** (cross-table consistency).

---

# Phase D9 — Optimizer outputs & stress tests (Screen 4)
**Goal:** the construction solution, re-optimization variant, and stress evidence.
**Source:** new optimizer (synthetic but internally consistent); ESG + holdings inputs.

- [x] `esg_scores_v3` (certified, E/S/G + composite; BA gov-depressed) + `live_holdings` (88-bond input book, certified + lineage). Gen: `data/sql/d9_inputs.sql`.
- [x] `opt_solution` — 78 bonds, TE 22bps; **BA managed down to 0.10% (active −1.18%)**, per-name duration contribution. Gen: `data/sql/d9_optimizer.sql`.
- [x] `opt_solution_variant` — tightened-ESG re-run: 76 names, TE 24bps. Same gen file.
- [x] `opt_summary` (per-variant TE/names/ESG/turnover/constraints) + `opt_stress_tests` (2020 COVID −1.4%, 2022 rate shock −2.1% worst, 2024 compression +0.9%). Same gen file.

**🎯 Story Checks (D9):** ✅ **10/10 PASS** (`data/sql/d9_story_checks.sql`, run 2026-06-03)
- [x] Base TE 22bps (≤25), 78 names (≤cap), all constraints OK; BA active weight −1.18% (managed down).
- [x] Variant 76 names (< base), TE 24bps (≤25). *(Our universe is 44 issuers/176 bonds, so "shrink" is 78→76 bonds, not the doc's ~189; ESG tilt applied.)*
- [x] All stress within ±15% of bench (max 2.1%); worst case = 2022 rate shock (−2.1%).
- [x] ESG inputs certified, holdings carry lineage, IPS rules present (11).

---

# Phase D10 — Briefings, alerts, citations, escalations, client comms
**Goal:** the human-readable narrative surfaces (Screens 1 + 2).
**Source to adapt:** awm-advisor `app_morning_briefings`, `gold_app_alerts`, `*_citations`, `app_client_communications`.

- [x] `app_morning_briefings` — 6 sections, **Boeing the lead section**, dated DEMO_AS_OF. Gen: `data/sql/d10_narrative.sql`.
- [x] `gold_app_alerts` + `alert_citations` — BA downgrade/breach/covenant/tone alerts; citations resolve to real `bronze_documents` doc_id + page. Gen: `data/sql/d10_alerts_citations.sql`.
- [x] `escalation_memos` — BA memo: IG_ONLY breach, trim/reallocate action, recipients, lineage → `gold_strategy_drift`. In `d10_narrative.sql`.
- [x] `app_client_communications` — maker-checker draft referencing the BA trim (PENDING_APPROVAL). Same gen file.

**🎯 Story Checks (D10):** ✅ **9/9 PASS** (`data/sql/d10_story_checks.sql`, run 2026-06-03)
- [x] Briefing top section leads with Boeing; `generated_at = DEMO_AS_OF`.
- [x] 0 orphan citations (4 citations resolve to doc + page); **cited covenant snippet verbatim in the volume doc**.
- [x] Escalation memo names BA, cites IG_ONLY breach + trim/reallocate action, lineage resolves to drift.

---

# Phase D11 — End-to-end story-assertion suite & demo-readiness gate
**Goal:** one command proves the data tells the story. **No agent/app work starts until this is green.**

- [x] `story_assertions.sql` — 17 headline cross-cutting assertions (one+ per phase) + freshness/recon sweep. **17/17 PASS.**
- [x] `demo_dryrun.sql` — walks S1→S4 hero rows; reads as a coherent Boeing story (BA #1 watchlist → IG-only breach + escalation → factor lift + 53d lead → BA managed down + stress).
- [x] **Freshness + completeness** — daily tables end at DEMO_AS_OF; 44 issuers everywhere; BA exposure reconciles (holdings = drift). In `story_assertions.sql`.
- [x] **Sign-off** — `data/run_all_checks.sh` → **105/105 PASS, ✅ DEMO-READY.**

**🎯 Gate (D11): ✅ MET** — `bash data/run_all_checks.sh` = 105 PASS / 0 FAIL across D1–D10 + consolidated assertions; `demo_dryrun.sql` coherent. Data foundation complete; agent/app work (02/03) unblocked.

---

## Cross-cutting requirements (apply to every phase)
- **Agent-readiness:** tables and columns get **clear comments/descriptions** (Genie + KA depend on good metadata); documents land in Volumes **with metadata** (KA depends on it). Author data with the agent doc's needs in mind.
- **Lineage/governance:** keep UC lineage intact (Volumes → bronze → silver → gold) so the "show me the data behind this" moments work.
- **Idempotency:** generators are re-runnable (truncate+reload or merge) so we can re-anchor `DEMO_AS_OF` and rebuild cleanly.
- **Cost control:** full universe is heavy — parameterize universe size and date range so we can run a thin pass during dev and the full pass for the demo.

## Open items to confirm during D0
- [ ] Final catalog name (pending workspace inventory).
- [ ] FM API model choice for extraction (Claude vs dbrx) based on what's enabled in the workspace.
- [ ] Whether to port any awm-advisor BDC/PC filler tables (cross-workspace) vs. regenerate them here.
