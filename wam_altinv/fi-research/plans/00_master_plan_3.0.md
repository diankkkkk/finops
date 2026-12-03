# FI Research Intelligence Demo · Master Plan 3.0 — Realism & Storytelling

> **What this is.** 2.0 made the demo *feature-complete* — the Boeing story spans all four screens
> (drift → why → forward → decision). 3.0 makes it **real and presentable for DAIS**: it replaces
> static tables/CSS-bars with the **charts a quant actually reads**, turns every "agent" moment into
> **spin → structured output** (served cache-first from our own agents), makes inert tiles **drill and
> tell a story**, and kills the dead-button "fluff."
>
> Rationale + the full per-screen inventory live in **`AUDIT_3.0.md`** — read it for the "why."
> This plan is the build: phases **V0–V5**, one-prompt-sized checkboxes, story-checks, each chart/
> agent-moment mapped to data that already exists.

---

## 1. Thesis & locked decisions (2026-06-10)

The demo should **show, not tell.** Three capabilities make that cheap:
1. **Native charts, zero new deps** — `@databricks/appkit-ui/react` exports `LineChart, AreaChart,
   BarChart, ScatterChart, PieChart, DonutChart, RadarChart, HeatmapChart, ChartContainer,
   ChartTooltip`. We currently use none.
2. **Agent + cache plumbing exists** — `server/routes/mas-chat.ts` already caches by normalized
   prompt with SSE replay. We generalize it.
3. **The data already backs every proposed visual** (see each phase's "data" column).

| # | Decision | Choice |
|---|----------|--------|
| E1 | **Scope** | **Full plan V0→V5** — foundation, all four screens, storytelling polish. |
| E2 | **Agent outputs** | **Cache-first, live fallback.** Pre-warm authored structured outputs for the scripted prompts (instant, on-stage-safe, *we decide what's produced*); fall back to a real MAS/KA/Genie call on a miss. **Always** show a ~1.2–1.8s "thinking" animation, even on a cache hit. |
| E3 | **Visualization depth** | **Full quant set** — time-series w/ event markers, Sharpe/turnover frontier scatter, equity curves, factor-fit actual-vs-predicted, attribution waterfall, drift bands, stress tornado, option radar. |
| E4 | **Don't regress** | The **live MAS chat** (S2) and the **Lakebase maker-checker** stay intact. Keep the Liveness ledger honest as more moments route through cached agent outputs. |
| E5 | **Theme** | Charts/agent UI inherit the existing navy/blue palette + dark-mode; neutral branding. |
| E6 | **No in-app script/guide** | The app carries **no talk-track, walkthrough, guided mode, or narration**. It reads as a real FI product. The story lives in the **presenter + the external `DAIS_RUNOFSHOW.md`**, never in the UI. Screens stand on their own via self-evident data, charts, and drill-ins. *(Done 2026-06-10: removed `InboundContextRibbon`, `flow.ts`, `handoff.ts` — the last guided-journey artifacts.)* |

---

## 2. Foundation architecture (built in V0, reused everywhere)

### 2a. Charts module — `client/src/charts/`
A thin demo-themed wrapper over the AppKit chart primitives so every screen is consistent:
- `TimeSeries` (line/area, multi-series, **event-marker annotations** for door-plug 2024-01 /
  CreditWatch 2025-09 / downgrade 2026-06, band shading for thresholds), `Scatter` (frontier +
  constraint line + highlighted point), `DivergingBars` (active weights), `Waterfall` (attribution),
  `Radar` (option comparison), `Tornado` (stress). Shared palette, tooltip, axis formatters
  (bps / % / x / date), dark-mode, loading skeleton.
- **V0 task 1 is a spike**: confirm the exact AppKit `LineChart`/`ScatterChart` prop API (`docs.md` /
  `dist/react/ui/chart.d.ts`) before building the wrappers.

### 2b. `AgentRun` — `client/src/components/AgentRun.tsx` + `server/routes/agent.ts`
- **Client `useAgentRun({task, prompt, cacheKey})`** → state machine `idle → thinking(steps[]) →
  done`; minimum ~1.2–1.8s thinking even on cache hit (reads as live). Renders a **structured-output
  contract**, never a raw blob:
  `{ headline, sections:[{title, body, bullets?}], metrics:[{label, value, delta?, accent?}],
  citations:[{doc, page, snippet}], chartRef? }`.
- **Server `/api/agent`** (generalizes `mas-chat.ts`): resolve order — (1) **`gold_agent_cache`**
  (Delta) + in-memory by `(task, cache_key)`; (2) **real agent** by task → MAS (reasoning/cascade/
  explain), KA (doc memos/Draft-Comms), Genie (NL→SQL memory query); (3) curated fallback. Records
  `source` ('cached'|'mas'|'ka'|'genie') for the Liveness ledger.
- **Pre-warm**: `gold_agent_cache` seeded at build with authored structured outputs for the scripted
  demo prompts (Explain, Draft Comms, Define-parse, NL-memory, cascade nodes).

### 2c. Backing data added in V0
- `STRAT_DUR` **metrics history** (~60 trading days of duration-vs-bench trending into the breach +
  TE rising) so S2 can chart the drift, not just the as_of point.
- `gold_backtest_equity_curve` — daily cumulative return for **recommended / NLP-only / baseline**,
  consistent with exp_001 (Sharpe 0.978) + the alt-data ablation, with the BA event dates.
- `gold_agent_cache` — the agent output cache table.

---

## 3. Phases & checklist

> Convention: each `[ ]` ≈ one prompt; each phase ends with a **story-check** verifying the *quant
> realism + the moment*, not just "it rendered." **V0 is the gate** (charts + AgentRun unblock all).
> Then **V1 (S3) first** for wow, V2–V4 per screen, V5 polish. Each V ships independently.

### V0 · Foundation (charts module + AgentRun + backing data) ✅ DONE (2026-06-10)
- [x] **Charts spike** — confirmed: AppKit's chart module is the **shadcn + recharts 3.7** pattern (`ChartContainer`/`ChartTooltip`/`ChartTooltipContent`/`ChartConfig` + recharts primitives, incl. `ReferenceLine`/`ReferenceArea` for markers/bands). recharts is importable from the app (zero new deps).
- [x] `charts/` wrappers — `TimeSeries` (multi-series + event markers + threshold band, numeric time axis), `ScatterPlot` (+ constraint line + highlighted "recommended" star), `DivergingBars`, `Waterfall`; themed (`SERIES_COLORS`, formatters, `BA_EVENTS`), dark-mode. *(Radar / GroupedBars / Tornado deferred to their consuming phases V2/V4 to avoid building blind.)*
- [x] `server/routes/agent.ts` `/api/agent` — cache-first: **app-layer authored catalog** (`server/agentCatalog.ts`) + in-memory → live MAS fallback; returns the structured-output contract; sets `source`. *(Chose an app-layer catalog over a `gold_agent_cache` Delta table — simpler, instant, more stage-reliable; "cache in the app layer" per the directive.)*
- [x] `AgentRun.tsx` + `useAgentRun` — thinking animation (4 step labels, ~1.4s min even on cache hit) → structured-output renderer (headline / metric chips / sections / citations / provenance badge / re-run).
- [x] Data: `STRAT_DUR` metrics history (85d, drift −0.05→−0.41) + `gold_backtest_equity_curve` (weekly, recommended>NLP>baseline, event drawdowns) via `data/sql/v0_backing.sql`; queries `backtest_equity_curve`, `duration_drift_series` + generate-types.
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) on `/dev/charts` — TimeSeries w/ 3 event markers, frontier scatter w/ 15%-cap line + recommended star, diverging bars, waterfall all render; AgentRun spins → structured w/ "MAS · cached" badge; only the harmless recharts first-paint width warning. **No-in-app-script (E6):** removed `InboundContextRibbon`/`flow.ts`/`handoff.ts`.

### V1 · Screen 3 — Alt Signal Engine (quant viz) ✅ DONE (2026-06-10) *(highest wow)*
- [x] **Alt-signal lead overlay** `TimeSeries` (dual-axis): blended alt-signal z (left) + BA OAS (right), event markers — signal rises ~46d before each blowout. Query `altdata_lead_overlay`.
- [x] **Sharpe-vs-turnover frontier** `ScatterPlot`: 72 runs, 15% turnover constraint line, recommended star; selecting a run in the grid shows its metrics readout. *(`experiment_grid`)*
- [x] **Backtest equity curve** `TimeSeries`: recommended vs NLP-only vs baseline (ends 139>134>121), event markers. *(`backtest_equity_curve`)*
- [x] **Factor-fit** `TimeSeries`: actual vs predicted OAS (baseline dashed vs +AltSig); +AltSig tracks the event move. Query `factor_fit_series`.
- [x] CSS bars replaced: R²-lift `DivergingBars` (Industrials emphasized); AltSig attribution `Waterfall`.
- [x] **"Explain this recommendation"** → `AgentRun` (`explain_recommendation:altsig`, MAS·cached) — headline + metrics + "Why it wins" + "What the alt signal contributes".
- [x] **Research-memory NL query** → `AgentRun` (`research_memory:ig_momentum`, Genie·cached) — 3-of-72 matches; filterable list preserved.
- [x] **Story-check:** PASS (web-devloop-tester, 2026-06-10) — lead overlay fires before the spike; frontier reads quant w/ 15% line + star; equity curve + factor fit render w/ event markers; Explain + NL query spin → structured; experiment grid no regression; only benign recharts first-paint warning.

### V2 · Screen 1 — Research Accelerator (Document Delta depth)
- [ ] **OAS spread path** `TimeSeries` (issuer vs sector median, event markers) — the fallen-angel arc. *(`silver_issuer_spread_daily`, `bronze_rating_actions`)*
- [ ] **Covenant headroom** + **tone-across-calls** `TimeSeries` (deteriorating slopes). *(`bronze_fundamentals_quarterly`, `silver_extracted_sentiment`)*
- [ ] KPI row → click expands its **quarterly trajectory**; tone section → opens the cited passage.
- [ ] **Document viewer**: open the filing text with the cited passage **highlighted** (UC Volume). *(`bronze_documents` + `alert_citations`)*
- [ ] **Peer KPI compare** grouped `BarChart` (BA vs LMT/GE/HON). *(`bronze_fundamentals_quarterly`)*
- [ ] **Draft Comms** → `AgentRun` (KA, cached) — structured memo w/ embedded citations; the NL wow-screen → `AgentRun` (cited multi-criteria result).
- [ ] FM-transparency strip → clickable to lineage/model card.
- [ ] **Story-check:** arriving from Sentinel lands on Boeing; the spread chart spikes at the door-plug; a citation opens the highlighted passage; Draft Comms spins → cited memo.

### V3 · Screen 2 — Strategy Sentinel
- [ ] **Duration-vs-band drift** `TimeSeries` (±0.30 band shaded, crossing into breach) + TE rising. *(`strategy_metrics_daily` history from V0)* - You should be able to click on the different strategies and have the options for each once they are clicked into, prior to clicking into them it should be some breakdown of each I imagine (question me on this one so I know we are aligned)
- [ ] **BA credit-breach driver**: the +110bps fallen-angel `TimeSeries` w/ rating-action markers; Treasury-rolloff timeline for the duration card. *(`silver_issuer_spread_daily`, `gold_duration_breach_positions`)*
- [ ] **Cascade nodes stream from the real MAS** (cached via `/api/agent`), `AgentRun` spinner per node — both breaches.
- [ ] **Green cards clickable** → compact within-policy panel (mini metrics, "no action").
- [ ] **"Download for compliance" → real audit PDF** (markdown-to-pdf or `AgentRun`-produced); kill the dead button.
- [ ] **Story-check:** duration card shows the band-crossing chart + streamed cascade + $42M fix → approve persists (Lakebase intact); Boeing card MAS chat still live; green card peeks; PDF downloads.

### V4 · Screen 4 — Portfolio Construction Agent
- [ ] **Stress tornado** `BarChart` (per-scenario relative return, worst-case flagged) — both the index solve and the rebalance. *(`opt_stress_tests`, `gold_rebalance_stress`)*
- [ ] **3-option comparison** `Radar` (or grouped bars) across VaR↓ / rating / concentration / TE — the decision in one view. *(`gold_rebalance_options`)*
- [ ] **Active-weight** `DivergingBars` + sector-vs-benchmark chart for the Solve step. *(`optimizer_weights`, `sector_allocation`)*
- [ ] Stepper: **Define** → `AgentRun` (parse NL → objective/constraints); **Explain** → `AgentRun` client memo (cached).
- [ ] **"Download PDF" → real client one-pager**; "Send to CRM" → honest "available in production" tooltip.
- [ ] **Story-check:** the 3 options compare in one radar; the re-solve animates with the agent; stress reads as a tornado; the client one-pager PDF generates.

### V5 · Storytelling + polish + gate
> **No in-app script/guide (E6).** Storytelling comes from *self-evident* visuals + drill-ins, NOT
> from narration baked into the UI. Panels may carry **terse, factual product labels** (axis titles,
> "vs benchmark", units) — never demo talk-track. The walkthrough lives in `DAIS_RUNOFSHOW.md`.
- [ ] **Drill-in sweep** — audit every screen for an inert tile; make it drill or remove it. **Dead-button sweep** — every CTA produces or shows an honest tooltip.
- [ ] **Self-evidence pass** — where a chart needs context, convey it through the *visual* (event markers, threshold bands, reference lines, legends), not a sentence of script.
- [ ] **Liveness ledger 3.0** — table of every agent moment + its `source` (live/cached-MAS/cached-KA/Genie); honest provenance labels in-UI.
- [ ] **DAIS run-of-show** — `plans/DAIS_RUNOFSHOW.md`: the scripted ~6–8 min path (drift→why→forward→decision) with the wow beats + the live-vs-cached callouts.
- [ ] **Realism-bar re-audit** (§3c of 2.0) + re-run `data/run_all_checks.sh` + add 3.0 story-assertions; rebuild + redeploy; update `ASSETS.md` / `NEXT_STEPS.md`.
- [ ] **Acceptance gate (3.0):** full quant-viz set live, every agent moment spins → structured, no inert tiles / dead buttons, end-to-end talk track clean on the deployed app.

---

## 4. Visualization catalog (priority by wow)
1. Alt-signal **lead overlay** (S3) — fires ~46d early.
2. Issuer **OAS spread path** w/ event markers (S1, reused S2).
3. **Sharpe-vs-turnover frontier** scatter (S3).
4. **Backtest equity curve** (S3).
5. **Duration-vs-band drift** line (S2).
6. **3-option rebalance radar** (S4).
7. Factor-fit (S3) · stress tornado (S4) · attribution waterfall (S3) · covenant/tone trajectories (S1) · peer KPI bars (S1).

All backed by existing tables (+ `gold_backtest_equity_curve` and `STRAT_DUR` history added in V0).

## 5. Liveness ledger 3.0 (provenance, kept honest)
| Moment | Source (target) |
|--------|-----------------|
| S2 "Ask the supervisor" chat | ● Live MAS |
| S2 cascade nodes | ◐ MAS-generated, cached |
| S3 Explain / S4 Explain / S1 Draft Comms | ◐ MAS/KA-generated, cached |
| S3 research-memory NL / S1 wow-screen | ◐ Genie NL→SQL, cached or live |
| S4 Define parse | ◐ MAS, cached |
| All charts | ○ Real Delta data (UC) |
Rule: cache-first for stage reliability; label provenance; the MAS chat stays the live anchor.

## 6. Sequencing / risk
- **V0 gates everything** (charts + AgentRun reused by V1–V5). Build first; spike the chart API before the wrappers.
- **V1 (S3)** is the biggest payoff-per-effort — most quant-credible screen, all data exists.
- Don't regress the **live MAS chat** or **Lakebase maker-checker** (E4).
- Large body of work — V0→V1, demo, then proceed; keep each V independently shippable + deployed.
