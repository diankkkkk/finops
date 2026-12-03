# FI Demo — Realism & Storytelling Audit → 3.0

> **Purpose.** The 2.0 demo is *feature-complete* (the Boeing story spans all four screens) but it
> **tells rather than shows**: almost every surface is a static table or a CSS-`div` bar, "agent"
> outputs are pre-rendered text with no run feel, most elements aren't clickable and carry no
> talk-track, and the genuine wow beats (the fallen-angel arc, the alt-signal lead, the optimizer
> re-solve) are presented as numbers, not as moments. This audit inventories that gap screen-by-screen
> and proposes the 3.0 enhancements that would make it **DAIS-presentable** — what a real
> credit PM / quant / risk officer would actually want to look at and click through.
>
> Method: code-level inventory of all four pages + the data layer + the agent plumbing, grounded by
> two capability checks (below). The next step is to turn these insights into `00_master_plan_3.0.md`.

---

## 0. Grounding — two capabilities we already have (no new deps)

1. **Native charts.** `@databricks/appkit-ui/react` exports `LineChart, AreaChart, BarChart,
   ScatterChart, PieChart, DonutChart, RadarChart, HeatmapChart, ChartContainer, ChartTooltip`.
   We are currently using **none** of them — every "chart" in the app is hand-rolled `div` width-%
   bars. This single fact unlocks most of the realism uplift.
2. **Agent run + cache.** `server/routes/mas-chat.ts` already implements an in-memory answer cache
   keyed by the normalized prompt, with `X-Cache: HIT/MISS` and SSE replay of cached answers as a
   Responses-API event. The "spin → structured output, cached, runs on our agent" pattern is
   half-built; 3.0 generalizes it into a reusable agent surface.

---

## 1. Cross-cutting findings (the systemic issues)

| # | Finding | Evidence | Why it hurts the demo |
|---|---------|----------|------------------------|
| **F1** | **Zero real charts.** Trajectories, distributions, frontiers, attributions are all tables or CSS bars. | S3 `LiftBySectorCard`/`AttributionCard` = `div` bars; S4 sector allocation = bars; no `LineChart`/`ScatterChart` anywhere. | A quant lives in time-series + scatter + waterfall. Point-in-time tables read as a spreadsheet, not a research desk. **Biggest single gap.** |
| **F2** | **Static / non-clickable surfaces + dead buttons.** | Green strategy cards (S2) inert; KPI rows (S1) don't drill; tone bars don't open the passage; FM-transparency strip inert; "Download PDF", "Send to CRM", "Download for compliance", "Export PDF" all no-ops. | The user's exact note: "so many items are static, you can't click into it, there's no talk track — they're just fluff." Dead buttons read as a mock. |
| **F3** | **"Agent" outputs are pre-rendered text, no run feel.** | S3 "Explain this recommendation" toggles a static `<p>` block; S1 "Draft research note" / "Draft Comms" open a templated dialog instantly; S4 Explain step is static text. | The product *is* agents. Instant static text undersells it. We want **spin → structured output**, ideally produced by our real agents (MAS/KA/Genie), cached at the app layer for the scripted prompts. |
| **F4** | **No in-context talk track.** Guided mode was removed; nothing replaced the "what am I looking at / why it matters" layer. | Panels have terse titles, no analyst-voice caption, no drill that reveals the story. | Without narration the screens are inert dashboards. Each panel needs a one-line analyst caption + a drill that tells the Boeing story. |
| **F5** | **Wow beats shown as numbers, not reveals.** | The +110bps fallen-angel arc, the ~46-day alt-signal lead, the optimizer re-solve, the duration breach — all rendered as static figures/tables. | The drama is in the *trajectory and the moment*. A spread chart spiking at the door-plug, the alt signal firing 46d before the spike, the re-solve animating — those are the screenshots that sell DAIS. |
| **F6** | **Only one genuinely-live agent moment.** | S2 "Ask the supervisor" MAS chat is live; everything else is static. | We have MAS + KA + Genie built. We should route more moments through them (cached for reliability/speed) so "agentic" isn't all theater. |

---

## 2. The 3.0 agent-output architecture (the `AgentRun` pattern)

Generalize the existing MAS cache into one reusable surface so **every** "the agent is producing
output" moment feels the same and is reliable on stage:

- **`/api/agent` endpoint** (extends `mas-chat.ts`): takes `{task, prompt, cacheKey}`; resolves in
  priority order: (1) **app-layer cache** of authored/curated structured outputs for the scripted
  demo prompts (instant, polished — *we decide what's produced*); (2) a **real call to the matching
  agent** — MAS supervisor (reasoning/cascade), Knowledge Assistant (doc Q&A/memos), Genie (NL→SQL
  over the tables) — on a cache miss; (3) a curated fallback. Cache store: a `gold_agent_cache`
  Delta table (or Lakebase) pre-warmed at build time + in-memory.
- **`<AgentRun>` client component/hook**: always shows a **~1–1.5s "thinking" animation with the
  agent's step labels** (even on a cache hit, so it reads as live), then renders **structured
  output** — headed sections, metric chips, citations, small tables/charts — never a raw text blob.
- **What becomes an `AgentRun`:** S1 Draft Comms + the NL wow-screen; S3 "Explain this
  recommendation" + the research-memory NL query; S2 the 4-node cascade (nodes stream from MAS,
  cached) + the compliance PDF; S4 the Define parse + the Explain/client-memo.
- **Liveness ledger 3.0 (honesty):** MAS chat = live; cascade + explains + memos = *our-agent-
  generated, cached* (label "generated by MAS/KA · cached"); Genie NL = live-or-cached. No overclaim.

---

## 3. Per-screen audit

### Screen 1 · Research Accelerator (Document Delta)
**What a credit analyst actually wants:** the issuer's *trajectory* (spread, covenant, tone over
time), the *actual document* with the cited passage highlighted, and peer context — not just
point-in-time deltas.

| Component (today) | Verdict | 3.0 action | Data backing (exists) |
|---|---|---|---|
| KPI prior/current/Δ table | Static; no drill | Click a row → expand its **quarterly trajectory** `LineChart`; keep the Δ as the headline | `bronze_fundamentals_quarterly` (13 quarters) |
| Management-Tone stacked bars | Good, but inert | Add a **tone-across-calls `LineChart`** (deteriorating slope); click a section → open the cited passage | `silver_extracted_sentiment` (tone by filed_date) |
| (missing) spread trajectory | **Absent** | **Add the hero chart:** issuer **OAS path** with event markers (door-plug 2024-01, CreditWatch 2025-09, downgrade 2026-06) vs sector median | `silver_issuer_spread_daily`, `silver_signal_features_daily`, `bronze_rating_actions` |
| Source Citations (snippets) | Good, but can't open source | **Document viewer**: open the filing text with the cited passage **highlighted** (UC Volume) | `bronze_documents` (text in `filings` volume) + `alert_citations` |
| Alert card "Draft Comms" | Instant templated dialog | **`AgentRun`** → spin → KA-generated memo w/ embedded citations (cached) | KA endpoint `ka-7b4bb194` |
| Smart-screen "Run screen" | Deterministic, instant, 1 result | **`AgentRun`** → spin → structured multi-criteria screen result (cited) | Genie / MAS |
| FM transparency strip | Static chips | Make each stage clickable → the lineage / model card | `model_transparency` |
| (missing) peer compare | Absent | **Grouped `BarChart`**: BA vs LMT/GE/HON on leverage/coverage/FCF | `bronze_fundamentals_quarterly`, `dim_issuer` |

### Screen 2 · Strategy Sentinel
**What a PM/risk/compliance wants:** the *drift trajectory* into the breach, the driver's path, and
a real audit artifact — plus the ability to peek any strategy.

| Component (today) | Verdict | 3.0 action | Data backing |
|---|---|---|---|
| Agent cascade (timed reveal) | Good pattern; static text | Nodes **stream from the real MAS** (cached), with the `AgentRun` spinner per node | MAS endpoint |
| Duration / TE numbers on the breach | Static point values | **`LineChart` of duration vs benchmark over time with the ±band shaded**, crossing into breach; TE rising | `strategy_metrics_daily` (needs history rows for `STRAT_DUR` — currently only as_of) |
| BA credit breach driver | Exposure table only | Add the **BA spread path** (+110bps fallen-angel arc) with rating-action markers | `silver_issuer_spread_daily` (BA), `bronze_rating_actions` |
| Treasury rolloff (duration card) | Table | Add a **timeline** of the 3 rolloffs → the gap opening | `gold_duration_breach_positions` |
| Green strategy cards | **Inert** | Clickable → compact "within-policy" panel (mini metrics, "no action") | `strategy_metrics_daily`, `client_ips_table` |
| "Download for compliance" / "Export PDF" | Dead buttons | **Generate a real audit PDF** (markdown-to-pdf), or `AgentRun` → produce | `escalation_memos`, audit log |
| Maker-checker approve (Lakebase) | **Real — keep** | — | `app.escalation_approvals` |

### Screen 3 · Alternative Signal Engine — *the biggest quant-credibility gap*
**What a quant wants:** equity curves, a Sharpe/turnover frontier, the signal-lead overlay, and
model fit — the experiment grid is fine as a *table* but the *charts* are entirely missing.

| Component (today) | Verdict | 3.0 action | Data backing |
|---|---|---|---|
| (missing) backtest equity curve | **Absent** | **Cumulative-return `LineChart`** — recommended vs NLP-only vs baseline, event markers | derive from `gold_factor_model_predictions_daily`; or add `gold_backtest_equity_curve` |
| (missing) signal-lead overlay | **Absent** | **The P3 wow chart:** blended alt-signal `LineChart` + BA spread, showing the signal firing **~46d before** each blowout | `gold_altdata_signal_daily` + `silver_issuer_spread_daily` |
| 72-run grid (table) | Fine as table | Add a **Sharpe-vs-turnover `ScatterChart`** (the frontier) with the 15% turnover constraint line + recommended point; click a point → its curve | `gold_experiment_runs` |
| Model fit (R²/RMSE numbers) | Static | **Actual vs predicted OAS `LineChart`** (baseline vs +AltSig); residual visibly shrinks | `gold_factor_model_predictions_daily` |
| R²-lift-by-sector / attribution (CSS bars) | Functional, not "real" | Real horizontal `BarChart` + an **attribution waterfall** | `gold_factor_model_lift_by_sector`, `gold_altsig_attribution_daily` |
| "Explain this recommendation" | Static text toggle | **`AgentRun`** → spin → structured explanation (MAS-generated, cached) | MAS |
| Research-memory NL query | Client-side text filter | **`AgentRun`** → real Genie NL→SQL over the runs (cached) | Genie + `gold_research_memory` |
| Boeing alt-data forward flag | Good (P3) | Add a sparkline of the blended-z into the as_of | `gold_altdata_signal_daily` |

### Screen 4 · Portfolio Construction Agent
**What a PM wants:** to *see* the optimization and the stress, and to compare the 3 options in one
view — not click them one at a time.

| Component (today) | Verdict | 3.0 action | Data backing |
|---|---|---|---|
| 5-step stepper (timed reveal) | Good pattern; static outputs | Define = `AgentRun` (parse NL → objective/constraints); Explain = `AgentRun` client memo (cached) | MAS |
| Solve weights table + sector CSS bars | Static | **Diverging active-weight `BarChart`** (vs benchmark) + duration-contribution chart | `optimizer_weights`, `sector_allocation` |
| Stress table | Table | **Stress tornado `BarChart`** (per-scenario relative return, worst-case flagged) | `opt_stress_tests`, `gold_rebalance_stress` |
| 3 rebalancing options (sequential cards) | Good; but compare-one-at-a-time | **One-view comparison**: `RadarChart` or grouped `BarChart` across VaR↓ / rating / concentration / TE | `gold_rebalance_options` |
| Peer basket (table) | Good | Add a sector/factor-match mini-viz | `gold_rebalance_peer_basket` |
| "Download PDF" / "Send to CRM" | Dead | Generate a real client one-pager PDF; CRM = honest "demo" tooltip | `construction_summary` |

---

## 4. Visualization catalog (the concrete chart set — all data already exists)

Hero charts, in rough priority for wow:
1. **Alt-signal lead overlay** (S3) — signal vs spread, fires ~46d early. *The* forward-risk moment.
2. **Issuer OAS spread path with event markers** (S1, reusable S2) — the fallen-angel arc made visible.
3. **Sharpe-vs-turnover frontier scatter** (S3) — instantly reads "quant."
4. **Backtest equity curve, recommended vs baseline** (S3).
5. **Duration-vs-band drift line** (S2) — the breach opening over time.
6. **3-option rebalance radar** (S4) — the decision in one view.
7. **Factor-fit actual-vs-predicted** (S3); **stress tornado** (S4); **attribution waterfall** (S3);
   **covenant + tone trajectories** (S1); **peer KPI grouped bars** (S1).

Shared work: a small `charts/` module wrapping the AppKit chart primitives with the demo theme
(navy/blue palette, event-marker annotations, consistent tooltips, dark-mode).

---

## 5. Storytelling layer (kill the "fluff")

- **Per-panel analyst caption** — one line in analyst voice ("Boeing's OAS gapped +42bps at the
  door-plug; the alt signal had already flagged it 46 days earlier"). Not the removed guided overlay
  — just context that makes each panel *mean* something.
- **Everything drills.** KPI row → trajectory; tone section → cited passage; grid run → equity curve;
  green card → within-policy; spread spike → the 8-K. No inert tiles.
- **No dead buttons.** Every CTA either produces (PDF/memo via `AgentRun`) or shows an honest
  "available in production" tooltip.
- **DAIS run-of-show** — a scripted ~6–8 min path hitting the wow beats in order (drift → why →
  forward → decision), documented so any SA can present it.

---

## 6. Proposed 3.0 phasing (to formalize into `00_master_plan_3.0.md`)

- **V0 · Foundation** — `charts/` module over AppKit charts (themed, event-markers); the `<AgentRun>`
  component + `/api/agent` cache (pre-warmed `gold_agent_cache`); backing series where missing
  (`STRAT_DUR` metrics history, S3 equity curve). *Unblocks every screen.*
- **V1 · S3 quant viz** *(highest wow)* — lead overlay, frontier scatter, equity curve, factor fit,
  run drill-down, Explain + NL-memory as `AgentRun`.
- **V2 · S1 Document Delta depth** — spread/covenant/tone charts, document viewer w/ highlighted
  passage, Draft-Comms `AgentRun`, peer compare.
- **V3 · S2 Sentinel** — drift/TE/spread charts, MAS-backed streaming cascade, green-card drill,
  real compliance PDF.
- **V4 · S4 Construction** — stress tornado, 3-option radar, active-weight charts, Define/Explain
  `AgentRun` + client PDF.
- **V5 · Storytelling + polish** — per-panel captions, drill-ins everywhere, dead-button cleanup,
  DAIS run-of-show, realism-bar re-audit + redeploy.

## 7. Effort / risk / sequencing
- **V0 is the gate** — charts module + `AgentRun` are reused by every later phase; build first.
- Biggest payoff-per-effort: **V1 (S3)** — it's the most quant-credible screen and the data for every
  chart already exists.
- Risk: don't regress the **live MAS chat** or the **Lakebase maker-checker** (both real, keep intact).
- Honesty: keep the Liveness ledger current as more moments route through cached agent outputs.
- This is a large body of work — sequence V0→V1 first, demo, then proceed; each V is independently shippable.
