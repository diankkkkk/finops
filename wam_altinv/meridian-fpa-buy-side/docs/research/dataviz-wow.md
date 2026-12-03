I have comprehensive material across all four requested areas. Let me compile the brief.

---

# Best-in-Class FP&A / CFO Cockpit Design — Implementation Brief

A concrete, buildable playbook for a "wow" executive finance dashboard in **React + Recharts / D3 / ECharts**. Organized as: (1) signature chart types, (2) interaction patterns, (3) what makes it feel premium, (4) tool references + a build-stack recommendation.

---

## 0. Recommended build stack (decision first)

| Need | Library | Why |
|---|---|---|
| **Default for rich finance charts** (waterfall, sankey, treemap, heatmap, large/live data) | **Apache ECharts** via `echarts-for-react` | Built-in sankey/treemap/heatmap series, Canvas rendering (handles dense + real-time), free animated transitions, Apache-2.0. Configure via option objects. |
| **KPI cards, sparklines, simple lines/bars, combo actual-vs-plan** | **Recharts** | React-native JSX API, fast to build, SSR-friendly, MIT. Waterfall doable via stacked/transparent bars; no native sankey/heatmap. |
| **Bespoke / pixel-perfect signatures** (driver trees, custom bridges, animated bump charts) | **D3** (or D3 layout + **visx** for React rendering) | Ultimate control; `d3-sankey`, `d3-hierarchy`/`treemap` are canonical. Higher maintenance. |

**Practical rule:** ECharts for the "hero" analytical panels, Recharts for the KPI strip and tables, D3/visx only where you need a truly custom signature visual. Canvas (ECharts) over SVG (Recharts) anywhere you exceed ~10k DOM nodes or do live refresh.

---

## 1. Signature chart / visual types (WHEN + WHY it wows)

### 1.1 KPI cards with trend + context (the top strip)
- **What:** Big tabular-figure number + delta vs plan/prior (absolute AND %) + inline sparkline (trailing 12 mo) + tiny status glyph.
- **WHEN:** Always — top row. Revenue, Gross Margin %, EBITDA, Cash, Runway (months), OpEx vs Budget.
- **WHY it wows:** Instant pulse in <2 seconds. The context (vs plan, trend) is what separates a "product-grade" card from a generic number tile. **Never show a bare number** — always pair with a comparator and a direction.
- **Build:** Recharts `<Sparklines>`/mini `<LineChart>` inside a card component; `font-feature-settings: 'tnum'` for stable digit alignment.

### 1.2 Waterfall / P&L bridge
- **What:** Stepwise build: starting total → signed contributors → subtotals → ending total, with connector lines.
- **WHEN:** Explaining *movement* — Prior EBITDA → this period; cash bridge (open → operating → investing → financing → close); Budget → Actual.
- **WHY it wows:** Turns "the number changed" into "here's exactly why." The single most requested CFO visual. Sort drivers by magnitude, group the long tail into "Other," label absolute value on each bar + cumulative on totals.
- **Build:** ECharts stacked-bar with a transparent "base" series (documented pattern), or Recharts stacked `<Bar>` with an invisible offset. Increases / decreases / totals get 3 distinct semantic colors.

### 1.3 Variance bridge (driver decomposition)
- **What:** Like a waterfall but each bar is a *cause*: Volume / Price / Mix / FX / Timing / One-offs decomposing Actual vs Budget.
- **WHEN:** The "why did we miss/beat plan" conversation. Revenue variance, margin variance, headcount cost variance.
- **WHY it wows:** Answers the board's follow-up question *before it's asked*. Show absolute + % of budget; annotate one-offs separately; pair with a small side-table listing the source GL/calc so people trust the decomposition (this trust cue is a premium differentiator).

### 1.4 Bullet charts
- **What:** Compact horizontal bar = actual, tick marker = target, 2–3 muted background bands = poor/ok/good.
- **WHEN:** KPIs where a *target/threshold* matters and vertical space is scarce — Operating Margin %, DSO, Cash vs target, Headcount vs plan. A row of them replaces a cluttered gauge wall.
- **WHY it wows:** Dense, honest, no chart-junk (Stephen Few design). Reads faster than gauges and fits many KPIs in a small area. Invert band shading when lower-is-better (be explicit).
- **Build:** Recharts `ComposedChart` (horizontal Bar + ReferenceLine for target) or a tiny custom SVG/D3 component.

### 1.5 Small multiples
- **What:** A grid of identical mini-charts, one per entity (region, product, cost center), shared axes.
- **WHEN:** Comparing the same metric across many dimensions — regional revenue trends, per-product margin, cohort curves.
- **WHY it wows:** Pattern recognition at a glance; outliers pop. Signals analytical maturity vs one overloaded multi-series line. Shared scales are essential (comparison integrity).

### 1.6 Sankey / flow diagram (cost allocation, cash flow)
- **What:** Weighted flows: sources → categories → destinations.
- **WHEN:** Cash movement (Operating → Investing → Financing → accounts), cost allocation (department → vendor category), revenue channel-to-segment. Also great for **run-vs-grow** and **keep-lights-on-vs-AI** spend framing.
- **WHY it wows:** Genuinely impressive "where does the money go" visual executives rarely see. **Caveat:** noisy with dozens of tiny flows — cap at the top N, bucket the rest.
- **Build:** ECharts `sankey` series (built-in, hover-highlight lineage free); or `d3-sankey`.

### 1.7 Treemap (spend / revenue composition)
- **What:** Nested rectangles sized by value, colored by variance or category.
- **WHEN:** Composition with many categories — OpEx by category/department, vendor spend, product revenue share.
- **WHY it wows:** Shows magnitude *and* hierarchy in one dense view; color-encode variance so overspend rectangles glow. Use treemap for composition, bars when exact comparison matters.
- **Build:** ECharts `treemap` (breadcrumb + drill built-in) or Recharts `<Treemap>` for moderate depth.

### 1.8 Driver tree (value-driver tree)
- **What:** Node graph decomposing a KPI: Revenue = Users × Conversion × ARPU, each node showing value + % contribution + a mini impact bar; nodes editable.
- **WHEN:** Root-cause discussions and the *anchor* of a what-if planning canvas.
- **WHY it wows:** This is the "art of the possible" centerpiece — makes the model transparent and lets the exec *interrogate* the math. Editing a node and watching the top KPI recompute is the strongest single "wow" moment.
- **Build:** Custom D3 (represent as a DAG, recompute only affected nodes) or ECharts `tree`/`graph` series for display + custom inline editors. Show a formula inspector tooltip per node.

### 1.9 Cohort / heatmap grid
- **What:** Matrix (cohort-month × age, or category × time) with color intensity = value.
- **WHEN:** Retention / revenue retention by cohort; month × cost-center variance intensity; spend-by-department-over-time.
- **WHY it wows:** Retention decay and problem hotspots are instantly visible. Add sort controls (by cohort size, magnitude) and show absolute values on hover.
- **Build:** ECharts `heatmap` + `visualMap` color scale; or D3 rect grid.

### 1.10 Sparklines-in-tables (in-cell micro-viz)
- **What:** Data table where each row carries a mini trend line, in-cell variance bar, and conditional formatting.
- **WHEN:** Top-N driver tables, account-level detail, the drill-down destination.
- **WHY it wows:** Marries the precision of a table with the scannability of a chart — the hallmark of Bloomberg/finance-grade UIs. Add column pinning, sorting, per-column filter, row-level drill-through.

### 1.11 Tornado / sensitivity chart
- **What:** Horizontal bars ranking each driver's swing on the outcome.
- **WHEN:** Scenario sensitivity — "which assumption moves runway the most."
- **WHY it wows:** Prioritizes the conversation on the 2–3 levers that matter. Pair with a slider "sweep" playback for extra polish.

### 1.12 Forecast with confidence bands
- **What:** Line + shaded uncertainty band (not a single deterministic line).
- **WHEN:** Any forecast/projection (revenue, runway, `ai_forecast()` output).
- **WHY it wows:** Communicates honesty about uncertainty — reads as sophisticated and trustworthy rather than falsely precise.

---

## 2. Interaction patterns (WHEN + WHY)

### 2.1 Drill-down with spatial continuity
- **Pattern:** Click KPI/bar → the element **morphs** into a detail panel/full view; keep breadcrumbs + a parent mini-summary ("US — Revenue $X").
- **WHY:** The morph preserves context so users never feel lost. Support both drill-in (hierarchy) and drill-across (other metrics, same scope).
- **Build:** Framer Motion `layoutId` shared-element transition; ECharts click events routed to a central store.

### 2.2 Cross-filtering (brush & link)
- **Pattern:** Selecting in chart A instantly filters B/C. **Dim** non-selected series rather than hard-hiding. Active filters shown as removable chips.
- **WHY:** Turns a static report into an exploration surface — the single biggest "this is a product, not a PDF" signal.
- **Build:** Central filter state (Zustand/Redux) + event bus; charts emit selection, accept filter props (keep them decoupled). Instant for small data; debounce or "Apply" button for expensive server queries.

### 2.3 What-if sliders / scenario toggles
- **Pattern:** Sliders for continuous assumptions (growth %, ARPU, hiring rate), toggles for discrete (Base/Upside/Downside). Show **live delta vs baseline** in a sticky results panel; a mini histogram under the slider shows historical range. Baseline is immutable — compute deltas non-destructively. Support **Save scenario** + side-by-side compare.
- **WHY:** Lets the CFO *play* — the highest-engagement moment in any demo.
- **Build:** Client-side calc for light models; web worker / server for heavy. Debounce 150–250ms; spinner if compute >500ms.

### 2.4 Hover lineage
- **Pattern:** Hovering a sankey link / driver node highlights the full upstream+downstream path and shows a formatted tooltip (currency, % change, source).
- **WHY:** Makes flow diagrams legible and reinforces the "glass box" trust story.

### 2.5 Animated transitions (meaningful only)
- **Pattern:** Animate to reveal cause→effect (bar grows to show delta; waterfall builds left-to-right). Timings: **150–300ms** micro (hover/select), **300–600ms** context shifts. Ease-out for exits, ease-in-out for moves. Honor `prefers-reduced-motion`. Use `transform`/`opacity` only (GPU) — never animate layout props.
- **WHY:** Motion that *explains* feels premium; decorative motion feels cheap and slows people down.

---

## 3. What makes it feel premium / product-grade (vs generic)

**Typography**
- Neutral high-quality sans (Inter / SF Pro / GT). Base 16px, modular scale ~1.25.
- **Tabular figures (`font-feature-settings:'tnum'`)** for every column of numbers — the #1 tell of a finance-grade UI. Misaligned digits scream "generic."
- Big KPI numbers (weight 600), muted secondary microcopy. Tighten heading letter-spacing slightly.

**Color discipline**
- Two-layer token system: **neutrals drive structure** (surfaces, borders, muted text), saturated brand color reserved *only* for primary action + key highlight.
- 2–3 semantic colors max (positive / negative / target) + grays. Name tokens by **role** (`surface-01`, `text-primary`, `accent-success`), not by hue.
- **Colorblind-safe** (Okabe-Ito): positive `#0072B2` blue, negative `#D55E00` orange, neutral `#BDBDBD`. Never rely on red/green alone — add +/− signs, icons, or shape. Consider blue-positive/orange-negative for cultural neutrality.
- Chart palette is a *separate*, tested token set from UI palette. Remap (don't invert) neutrals for dark mode.

**Density & layout**
- 8px baseline grid. Progressive disclosure: aggregate up top, detail on drill/hover.
- Hierarchy: primary KPI top-left/center; filters top-right; hero analytical panel center; drillable table/heatmap below; insight/detail rail on the right.
- Generous whitespace in summary areas ("luxury = restraint"), denser in tables. Card radii/elevation tokenized and consistent.

**Motion & polish cues**
- Centralized motion tokens (`duration-fast 120ms`, `-medium 200ms`, `-slow 360ms`). Skeleton shimmer loaders (not spinners) for panels. Crisp hover/pressed states, a small check animation on confirm. Consistent monoline iconography.

**Storytelling flow** (the real premium differentiator)
- Lay the dashboard out as a **narrative**: pulse (KPI strip) → *what changed* (bridge/waterfall) → *why* (variance decomposition + driver tree) → *what if* (scenario sliders) → *detail/proof* (drillable table with source lineage).
- **Trust cues:** "last updated" timestamp on critical numbers, source-GL notes next to decompositions, forecast confidence bands, audit trail / export to CSV+PDF. Auditability is what makes a CFO *believe* the pretty chart.

---

## 4. Tools known for beautiful finance UIs (reference points)

- **Causal / Runway** — runway & scenario simulators: transparent driver-based models, instant recalculation, scenario sliders, driver trees. Study their what-if UX.
- **Ramp / Mercury** — spend & banking: restrained neutral palettes, tabular-figure tables with inline micro-viz, treemaps for vendor/spend composition, crisp micro-interactions, masked-sensitive-data trust cues.
- **Pigment / Anaplan** — enterprise driver-based planning: multi-entity driver trees, allocation logic, plan-vs-actual small multiples.
- **Cube** — FP&A consolidation dashboards, MRR/ARR cohort work, Excel-adjacent workflows.
- **Bloomberg Terminal** — the archetype for information-dense, sparkline-in-table, tabular-figure finance UI.

---

## 5. Concrete "wow" build shortlist (highest impact first)

1. **Interactive driver tree** (D3/visx) where editing a node live-recomputes the top-line KPI + animates a variance bridge — the single strongest demo moment.
2. **P&L / cash waterfall** (ECharts) that builds left-to-right on load, with drill-to-account on bar click.
3. **Cash-flow or run-vs-grow / AI-vs-keep-lights-on Sankey** (ECharts) with hover lineage.
4. **What-if scenario rail** (sliders + sticky delta panel + save/compare) driving a forecast line with confidence bands.
5. **KPI strip** (Recharts) with tabular figures, sparklines, and vs-plan deltas.
6. **Variance-decomposition bridge** with a source-lineage side-table (trust cue).
7. **Cohort heatmap** (ECharts) + **sparkline-in-table** drill destination with column pinning and cross-filter chips.

Relevant existing project artifacts to align this against: your `DESIGN_SYSTEM.md` (Phase 0), the AI variance narratives (Phase 5), and the pending redesign tasks #12–#15 (time-frame context, run-vs-grow framing, Dana write-back flow, signature visualizations) — items 1, 3, and 4 above map directly onto tasks #15, #13, and #12/#14.