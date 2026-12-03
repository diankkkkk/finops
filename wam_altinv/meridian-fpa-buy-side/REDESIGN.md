# REDESIGN.md — Meridian FP&A "blow-them-off-their-socks" v2

Synthesized from 5 research streams (see `docs/research/`). Directly fixes the feedback:
timeframe context, flat/dead charts, dead approve button, missing granularity
(potential spend, business unit, AI-vs-other, run-vs-grow / revenue-generating vs KTLO),
and overall "generic demo" feel.

## Sharpened positioning
> "Every FP&A tool shows you a variance. Only Databricks lets an agent **explain it, quantify
> the fix in basis points, simulate the alternative, draft the board note, and route it for a
> real human signature — on the one governed copy of your data your auditors already trust.**"
Meridian sits **~54 bps expense ratio vs a ~30 bps peer median** — deliberately *above* benchmark:
that gap is *why the board is squeezing*, and the demo shows Dana closing it. (Benchmark bands
everywhere make this legible.)

## Build-stack upgrade
- **Apache ECharts** (`echarts-for-react`) for hero analytical panels: waterfall, **sankey**,
  **treemap**, **heatmap**, bullet, **AI-value quadrant** — Canvas, free animated transitions.
- **Recharts** stays for KPI strip, sparklines, simple combos.
- Premium polish: tabular figures (`font-feature-settings:'tnum'`), 8px grid, skeleton loaders,
  meaningful 150–300ms motion, `prefers-reduced-motion`, time-range selector on every time chart.

## New data (Phase 1b — extend the generator, keep tie-outs)
- `dim_cost_center.business_unit` (Investment Mgmt / Distribution / Operations / Technology / Corporate).
- `fact_tech_initiative` — the marquee new dataset: initiative × period with
  `business_capability`, `vendor`, **`spend_class` (Run/Grow/Transform)**, **`ai_flag`**,
  **`revenue_generating` (bool)**, `capex_opex`, `committed_usd`, `forecast_usd`,
  `potential_savings_usd`, and (for grow) `revenue_enabled_usd`. Reconciles to the Technology &
  Cloud + Research GL totals.
- `fact_agent_action` — agent proposals + **write-back**: `action_id`, `title`, `driver`,
  `bps_impact`, `annual_savings_usd`, `status` (proposed/approved/rejected), `reviewer`,
  `rationale`, `decided_at`, `evidence_sql`. Approve/Reject in the app INSERTs/UPDATEs here
  (governed Delta record; Lakebase-style write-back via the warehouse SP).
- Benchmark constants table `dim_benchmark` (OpEx/AUM ~30bps, CIR ~66%, comp 45–55%, tech 4–6%
  of rev, Run/Grow/Transform 70/20/10, forecast MAPE bands).

## View plan
**Upgraded:**
1. **Expense Ratio Cockpit** — add time-range selector; **peer benchmark band** on the ratio
   (Meridian vs ~30bps median); trend becomes history→forecast **continuous** line w/ widening CI
   (kills the "flat line"); waterfall animates build; KPI cards get sparkline + vs-plan + vs-peer.
2. **Unit Economics** — add **break-even AUM** per fund, cost-to-serve **bps**, a
   revenue→direct→indirect→contribution **waterfall**, and **allocation-method toggle**
   (AUM vs AUM×complexity) that visibly changes the answer (research's killer insight).
3. **Variance Intelligence** — variance **bridge** (Volume/Price/Mix/Timing/One-off) + source
   side-table (trust cue); keep AI narrative + glass box.
4. **Continuous Reforecast** — history+forecast continuous, confidence band, **what-if scenario
   rail** (AUM flow %, comp ramp, compute right-size) with live delta vs baseline + save/compare;
   rolling-forecast framing.

**New (the wow):**
5. **Technology Value Lens** (replaces/absorbs TCO) — the differentiator:
   - **Run/Grow/Transform 100% stacked-bar over time** vs 70/20/10 target.
   - **AI-value quadrant** (revenue-generating ↔ KTLO × capex ↔ opex, bubble=spend).
   - **Sankey**: GL → Run/Grow/Transform → Business Capability → Vendor.
   - **Treemap** of spend by capability→vendor, colored by variance.
   - **Committed → Forecast → Potential** waterfall + vendor-consolidation pipeline
     (score, savings, payback) + contract-cliff table.
   - KPIs: tech % of revenue (vs 4–6%), **% innovation spend**, cost-per-AUM, % AI spend.
6. **Autonomous Finance (real agent)** — Level-4/5, backed by **real UC Function tools**:
   monitor drift → propose actions w/ **bps impact** → auto-simulate scenario → draft board
   commentary → **REAL approve/reject write-back** to `fact_agent_action` (reviewer + rationale +
   timestamp, re-queried live); at least one rejection in the script; glass-box the agent's SQL.
7. **Ask Meridian (Genie)** — keep; add the new tables to the space.

## Top wow moments (ranked)
1. Agent proposes "consolidate 3 data vendors → +4 bps" → Dana **approves** → row persists →
   reforecast/scenario updates → **reject another with a reason** (human-in-loop is load-bearing).
2. **AI-value quadrant** — "is our tech spend growing the business or keeping lights on?"
3. **Run/Grow/Transform** trend vs benchmark — the CFO framing no generic demo has.
4. **What-if scenario rail** live-driving the forecast band.
5. **Sankey** money-flow GL→R/G/T→capability→vendor with hover lineage.
6. **Allocation-method toggle** flipping which strategies look profitable.
7. Continuous history→forecast line w/ widening CI + peer benchmark bands (fixes flat/no-timeframe).
