# 03 · App Buildout — AppKit "FI Research Intelligence Platform"

> **Modality:** App code (AppKit / Node + React). The last of the three build docs.
> **Consumes:** the data foundation (`01`, 48 tables in `state_street_demo_catalog.fi_demo`) and the
> agent IDs (`02`: Genie, Knowledge Assistant, MAS supervisor, dashboard) + the S3 MLflow model.
> **Builds:** a 4-panel home + four screens, `config/queries/*.sql`, an SSE chat proxy to the MAS,
> embedded Genie/dashboard, neutral FI Research Intelligence branding, and a DAB deploy to the workspace.
> **Status:** PLAN (not yet built). Last updated 2026-06-05.

---

## 0. Sources of truth for this doc

| Source | What it gives us |
|--------|------------------|
| **Google Doc** `FI Analytics Demo` (tabs *Screens/Blurbs* + *Appendix*) | Canonical per-screen PRD: layout, capability pillars, wow moment, talking points. We **loosely match** these where they fit our data. |
| **Landing-page reference** (screenshot, alternatives-demo "v2.0 · Reskin" branch) | The home page look: light sidebar + 2×2 use-case card grid + status badges + tech chips + dark-mode toggle + DEMO badge. |
| **`awm-advisor`** (source template repo) | The **AppKit architecture template** — `createApp` plugins, `config/queries/*.sql` + `useAnalyticsQuery`, the MAS SSE proxy + answer cache, react-router Layout/Sidebar, DAB + `app.yaml`. We mirror this verbatim and recast to FI. |
| **`ASSETS.md`** | The live ID registry (warehouse, Genie, KA, MAS, dashboard, MLflow experiment + UC model). |

**S2 storyline — DECISION LOCKED (Option A, 2026-06-05):** our data tells the **Boeing fallen-angel
IG→HY credit-breach** story, not the doc's duration-drift / Treasury-rolloff version. We keep the
doc's S2 *layout* (5 strategy cards → agent cascade → audit drawer → compliance-view toggle) but
**re-anchor the breach to the Boeing credit event**. The duration mechanic is dropped. (Doc PRD to be
updated separately.)

---

## 1. Stack & architecture (mirror awm-advisor)

- **Server:** Express via `@databricks/appkit` `createApp({ plugins: [...] })`; built with `tsdown`.
- **Client:** React 19 + rolldown-vite + Tailwind 4 + `@databricks/appkit-ui/react` (shadcn) +
  React Router 7 + Zustand (chat store).
- **Plugins:** `server`, `analytics` (SQL warehouse), `files` (UC Volumes — EDGAR PDFs/citations),
  `genie` (embedded NL→SQL), `lakebase` (Postgres — escalation approvals, saved experiments, audit
  trail). MAS + KA are reached through **custom server routes** (serving-endpoint proxy), not plugins.
- **Deploy:** DAB (`databricks.yml`) → Databricks Apps; `app.yaml` wires env from plugin resources.

### Repo layout (target — new `app/` at repo root)
```
dais-pm-workflow/
├── app/
│   ├── package.json  app.yaml  databricks.yml  appkit.plugins.json  tsconfig*.json
│   ├── config/queries/*.sql          ← one file per useAnalyticsQuery() name
│   ├── server/
│   │   ├── server.ts                 ← createApp({plugins}) + route setup
│   │   ├── routes/mas-chat.ts        ← SSE proxy → MAS endpoint + answer cache (from portfolio-chat.ts)
│   │   ├── routes/ka-ask.ts          ← (optional) direct KA query for the doc-intel citation panel
│   │   └── cache/answerCache.ts      ← Delta write-through answer cache (from awm-advisor)
│   └── client/src/
│       ├── App.tsx                   ← Router + Layout + light Sidebar (Home + 4 use cases)
│       ├── pages/home/HomePage.tsx               ← 2×2 use-case grid (the screenshot)
│       ├── pages/research/ResearchAcceleratorPage.tsx   ← S1
│       ├── pages/sentinel/StrategySentinelPage.tsx      ← S2
│       ├── pages/altsig/AltSignalEnginePage.tsx         ← S3
│       ├── pages/construction/PortfolioConstructionPage.tsx ← S4
│       ├── components/   (ArchitectureBar, ChatPanel, CitationViewer, AgentCascade, Stepper…)
│       ├── components/chat/  (AdvisorChat, ChatHistory, useMasChat — recast from awm-advisor)
│       └── index.css     ← FI-Research theme tokens (light), dark-mode variant
```

### Data hook contract (confirmed in awm-advisor)
`useAnalyticsQuery('<name>', params?, opts?)` reads `config/queries/<name>.sql`, substitutes named
params, runs it on the warehouse, returns `{ data, loading, error }`. **Every screen's structured
data flows through `config/queries/*.sql` — no inline SQL in components.** UI primitives (`Card`,
`Skeleton`, `HeatmapChart`, charts, table) come from `@databricks/appkit-ui/react`.

---

## 2. Branding / look & feel (the landing-page screenshot)

A **light reskin** (not awm-advisor's dark navy sidebar). Match the screenshot:

- **Left sidebar (light, ~250px, collapsible):** top brand block = a small mark + **"FI Research"** /
  "Intelligence Platform". Nav: **Home**, then a `USE CASES` group header, then the 4 screens each
  with a lucide icon + a **status dot** (green = Live, grey = Coming Soon). A collapse chevron.
- **Top bar:** left = current section label ("FI Research"); right = **dark-mode toggle** + a **DEMO**
  pill.
- **Home main:** an "✦ AI-powered platform" pill, H1 **"Fixed Income Research Intelligence"**, a
  one-line subtitle, then the **2×2 card grid** (see §3.1).
- **Footer:** small muted `v2.0 · <branch>` line.
- **Palette / type:** keep the brand tokens available (`brand-navy #000C66`, `brand-blue #001AFF`,
  `brand-light #f0f2ff`) but the reskin home leans neutral/light with Inter; accent the active-nav and
  CTAs in `brand-blue`. Tech-chip colors: amber (Lakeflow), blue (MLflow/DBSQL), purple (Unity Catalog),
  green (Agent Bricks / Databricks Apps), per the screenshot.
- **Per-screen chrome:** a header + an **"architecture bar"** — chips that deep-link to the *live*
  Databricks assets backing that screen (Genie space, KA, MAS, MLflow experiment, UC model,
  dashboard, warehouse). This is the "it's real, not a mock" proof and reuses the `ASSETS.md` links.

---

## 3. Screens

Each screen section gives: **PRD intent** (from the doc), **our data anchor** (what backs it), the
**`config/queries/*.sql`** it needs, the **agent/asset wiring**, and the **wow moment**. Boeing is the
through-line on all four; MSFT is the stable control.

### 3.1 Home — 4-panel use-case grid
- **Looks like:** the screenshot. Four cards in a 2×2 grid, each: icon, **status badge**
  (Live / Coming Soon), title, italic one-liner, a short paragraph, **3 role bullets**
  (bold role — what they get), **tech chips**, and a `→` into the screen.
- **Card copy** (from the doc's Screens/Blurbs + card subtitles):
  | Card | One-liner | Roles | Tech chips |
  |------|-----------|-------|-----------|
  | **Research Accelerator** | Agent-driven research with persistent memory | Quant Researcher · Research Director · Portfolio Manager | Lakeflow · MLflow · Unity Catalog · Agent Bricks |
  | **Strategy Sentinel** | Continuous portfolio surveillance across FI strategy types | Portfolio Manager · Risk Manager · Ops/Compliance | Lakeflow · DBSQL/Lakeflow · Agent Bricks · Databricks Apps |
  | **Alternative Signal Engine** | NLP-driven signal extraction from unstructured sources | Credit Analyst · Quant Researcher · Portfolio Manager | Lakeflow · Foundation Model APIs · Agent Bricks · DBSQL |
  | **Portfolio Construction Agent** | Problem defined in plain English → agent builds, tests, explains | Portfolio Manager · Quant Researcher · Client PM | Agent Bricks · MLflow · DBSQL/Lakeflow · Databricks Apps |
- **Status policy:** mark screens **Live** as each is accepted; others **Coming Soon**. (Build order
  in §6 — S3 first since its MLflow layer is done, then S1, S2, S4.)

### 3.2 Screen 1 — Research Accelerator (capability pillar: unstructured + structured fusion + FM API + UC Volumes + Agent Bricks)
- **PRD intent:** credit analyst's workstation; "new research starts warm." Left = live document
  intelligence (10-Q viewer, color-coded highlights, extracted-value popouts, citation badges).
  Right = ranked 28-issuer briefing (sortable by covenant z, tone delta, spread move, cross-source
  agreement); top row flagged red = **Boeing**. Bottom = FM model-transparency bar. Wow = NL query
  "deteriorating covenant **AND** widening spread **AND** negative tone" → 3 cited issuers.
- **Our data anchor:** `gold_daily_watchlist` (ranked, Boeing #1), `silver_extracted_sentiment` /
  `silver_categorized_events` / `silver_cross_source_agreement` / `silver_signal_features_daily`,
  `bronze_documents` + `fi_demo.filings` volume (EDGAR PDFs), `alert_citations`, `app_morning_briefings`.
- **Queries:** `watchlist_ranked.sql`, `issuer_signal_detail.sql`, `document_citations.sql`,
  `model_transparency.sql` (FM-stage strip), `morning_briefing.sql`.
- **Wiring:** document viewer + citations from the **`files`** plugin (UC Volume) + KA (`ka-…`) for
  doc Q&A; the NL "wow" query routes to the **Genie** space (`01f15fb7…`) or MAS. Citation badges
  link into `fi_demo.filings`.
- **Wow:** ask the bundled question → Genie/MAS returns Boeing + 2 others with page-level citations.

### 3.3 Screen 2 — Strategy Sentinel (capability pillar: real-time multi-agent orchestration + governance/role views)
- **PRD intent (layout kept, breach re-anchored):** PM surveillance dashboard. **Top strip = 5
  strategy cards** (AUM, duration vs bench, tracking error, ESG drift, RAG); four green, one amber.
  **Centre = agent-cascade waterfall** (Detect → Constraint-check → Root-cause → Escalation-draft).
  **Right drawer = audit trail** with cited data-source versions + "Download for compliance". **Wow =
  "Switch to Compliance View"** re-renders the same data as a maker-checker escalation workflow.
- **Our breach (Option A):** the flagged strategy **holds Boeing**; BA's **fallen-angel IG→HY
  downgrade on `DEMO_AS_OF` (2026-06-03)** trips an **IG-only mandate breach** (+ spread-duration
  jump). The 4 agents = the **MAS supervisor cascade** (already acceptance-passed: detect → constraint
  → root-cause → evidence → recommend "trim BA, reallocate"). *No duration-drift / UST-rolloff.*
- **Our data anchor:** `dim_strategy`, `strategy_metrics_daily`, `gold_strategy_drift`,
  `client_ips_table` (IG-only mandate), `strategy_holdings` (Boeing exposure across N accounts),
  `gold_app_alerts` + `alert_citations`, `escalation_memos`.
- **Queries:** `strategy_cards.sql`, `breach_detail.sql`, `ips_constraints.sql`,
  `boeing_exposure_by_account.sql`, `escalation_memo.sql`, `audit_trail.sql`.
- **Wiring:** the cascade panel streams from the **MAS** via `/api/mas-chat` (SSE). Escalation
  approve/route + maker-checker state persists in **Lakebase**. Compliance-view is a client-side
  re-render of the same queries with approval controls shown.
- **Wow:** amber Boeing card → cascade auto-runs → pre-drafted escalation memo → "Approve" (Lakebase)
  → "Switch to Compliance View".

### 3.4 Screen 3 — Alternative Signal Engine (capability pillar: MLflow tracking + UC lineage) — **BUILD FIRST (data + model done)**
- **PRD intent:** quant's experiment workspace. Left = **Research Memory** sidebar (NL-queryable prior
  runs). Centre = **experiment grid** (rows = universe × lookback × objective × NLP on/off; cols =
  Sharpe / drawdown / turnover / IR; cells RAG-colored; recommended row highlighted). Right = **UC
  lineage viewer** with a "Certified" badge. Wow = **"Explain this recommendation"** → 4-sentence
  NL summary (NLP adds +0.31 Sharpe; removing it drops to 0.67).
- **Our data anchor (all real):** `gold_experiment_runs` (72 runs), `gold_research_memory`,
  `gold_factor_model_metrics` / `…_lift_by_sector` / `…_lift_by_rating` / `…_lift_daily`,
  `gold_altsig_attribution_daily`. **Plus the real MLflow artifacts** (S3 done):
  experiment `/Shared/fi_demo/altsig_factor_sweep` (`4330284198004323`) + UC model
  `state_street_demo_catalog.fi_demo.fi_altsig_factor_model@Champion`.
- **Queries:** `experiment_grid.sql`, `research_memory.sql` (NL filter via Genie or LIKE),
  `altsig_lift.sql`, `factor_attribution.sql`.
- **Wiring:** experiment grid from Delta (query layer) with an **architecture-bar chip linking to the
  live MLflow experiment + the `@Champion` model**; lineage viewer links to UC. "Explain" routes to
  MAS/Genie and is answerable from `gold_research_memory`.
- **Wow:** "Explain this recommendation" → cites exp_001 (IG_plus_HY · 90d · blended · NLP on,
  Sharpe 0.978, turnover 12%, catches the BA blowout).

### 3.5 Screen 4 — Portfolio Construction Agent (capability pillar: full-stack agentic construction)
- **PRD intent:** PM defines a problem in plain English; a visible **5-step stepper**
  Define → Constrain → Solve → Validate → Explain. Solve = 78-name weights table + sector bar vs
  benchmark + a mini MLflow runs table. Validate = 3 stress scenarios (2020 COVID, 2022 rate shock,
  2024 compression) with attribution. Right = client-ready one-pager (constraint checklist all green,
  Download PDF / Send to CRM greyed). Wow = tighten the ESG screen → agent re-runs Solve→Explain in
  ~20s with a new solution. Drill-downs: **Solve** (position-level weights), **Validate** (stress detail).
- **Our data anchor:** `live_holdings`, `opt_solution` / `opt_solution_variant` / `opt_summary`,
  `opt_stress_tests`, `esg_scores_v3` (certified), `client_ips_table`. The agent must **manage down
  Boeing's active risk** (limit/exclude given fallen-angel risk) — Boeing's contribution surfaces in
  the stress decomposition.
- **Queries:** `construction_summary.sql`, `optimizer_weights.sql`, `sector_allocation.sql`,
  `stress_tests.sql`, `constraint_checklist.sql`.
- **Wiring:** the "re-run" toggles between `opt_solution` and `opt_solution_variant` (pre-computed
  baseline vs tightened-ESG) for the live re-optimization feel; Explain routes to MAS. Client one-pager
  rendered to PDF client-side.
- **Wow:** bump ESG screen → swap to `opt_solution_variant` (fewer names, TE 22→24bps) → Explain updates.

---

## 4. Agent / asset wiring (the ID registry this app consumes)

From `ASSETS.md` — surfaced via `app.yaml` `valueFrom` resources + custom routes:

| Asset | ID | App use |
|-------|----|---------| 
| SQL Warehouse | `747ac11320499d14` | `analytics` plugin — all `config/queries/*.sql` |
| Genie space | `01f15fb7655a1699b6e2350fdb5f4f07` | `genie` plugin — embedded NL→SQL (S1, S3) |
| Knowledge Assistant | `ka-7b4bb194-endpoint` | `/api/ka-ask` route — doc-intel citations (S1) |
| MAS supervisor | `mas-188bcafe-endpoint` | `/api/mas-chat` SSE proxy — cascade (S2), Explain (S3/S4), chat |
| Consolidated dashboard | `01f15fbda78819d9a3b72b809bd1803f` | embed/deep-link from architecture bar |
| MLflow experiment | `4330284198004323` | architecture-bar deep link (S3) |
| UC model | `…fi_altsig_factor_model@Champion` | architecture-bar deep link (S3) |
| UC Volume | `fi_demo.filings` | `files` plugin — EDGAR PDFs + citations (S1) |

> **MAS proxy note (from awm-advisor):** the MAS endpoint streams the Responses API; reuse
> `portfolio-chat.ts`'s event parser (`final_response` item extraction) + the Delta write-through
> answer cache. MAS end-to-end runs >60s, so streaming + cache are required; the architecture-bar and
> prefab-prompt cache keep the demo snappy. Rename route `/api/mas-chat`, `ENDPOINT_NAME =
> 'mas-188bcafe-endpoint'`.

---

## 5. Lakebase (Postgres) — app state
Provision a Lakebase project/branch/database (per `databricks.yml` vars). Tables:
`escalations` (S2 maker-checker: status, approver, timestamps), `saved_experiments` (S3 "Start from
this config"), `audit_log` (agent-step + approval lineage for the compliance view). Use awm-advisor's
`todo-routes.ts` as the CRUD template.

---

## 6. Phasing & acceptance gates

Each phase = one-prompt-sized items + a **story check** (verifies the Boeing arc, not just "it renders").

- **A0 · Scaffold.** Fresh AppKit app in `app/` via `databricks apps init` (latest AppKit) with
  plugins server/analytics/files/genie/lakebase; `npm install`; `appkit plugin sync` + `generate-types`;
  point `.env` at the demo workspace + warehouse `747ac11320499d14`; `npm run dev` boots.
  **Check:** dev server serves an empty themed shell.
- **A1 · Home + branding.** Light sidebar (Home + 4 use cases + status dots), top bar (dark-mode +
  DEMO), 2×2 card grid per the screenshot, architecture-bar component. **Check:** home matches the
  reference; each card routes; chips deep-link to live assets.
- **A2 · Screen 3 (AltSig).** Build first — data + MLflow done. Experiment grid + research memory +
  lift charts + lineage/MLflow chips + "Explain". **Check:** grid shows 72 runs, exp_001 highlighted;
  Explain cites Sharpe 0.978 / NLP +0.31; MLflow + `@Champion` chips open the live assets.
- **A3 · Screen 1 (Research Accelerator).** Doc-intel viewer + citations (files/KA) + ranked
  watchlist + FM transparency bar + NL wow query. **Check:** Boeing ranks #1; the AND-query returns 3
  cited issuers; a citation opens the exact EDGAR page.
- **A4 · Screen 2 (Strategy Sentinel).** 5 strategy cards + MAS cascade (SSE) + audit drawer +
  escalation approve (Lakebase) + compliance-view toggle. **Check:** Boeing card amber → cascade runs
  detect→…→memo; approve persists; compliance view re-renders with maker-checker.
- **A5 · Screen 4 (Portfolio Construction).** 5-step stepper + weights/sector/stress + client one-pager
  + ESG re-run (variant swap). **Check:** Solve shows 78 names; tighten ESG → variant (TE 22→24bps);
  Boeing risk managed down; stress decomposition surfaces BA.
- **A6 · Deploy.** Finalize `databricks.yml` + `app.yaml` (warehouse, volume, genie, lakebase
  resources); `databricks bundle deploy` → Databricks Apps; smoke-test the deployed URL. **Check:**
  deployed app loads all 4 screens against live assets; MAS/Genie respond; `ASSETS.md` updated with
  the app URL.

**Build order:** A0 → A1 → **A2 (S3)** → A3 (S1) → A4 (S2) → A5 (S4) → A6. Flip each card's status to
**Live** as its acceptance check passes.

---

## 7. Decisions (locked 2026-06-05) + remaining

- [x] **Scaffold** — **fresh AppKit app via the CLI (`databricks apps init`, latest AppKit ~0.39),** not
  a fork of awm-advisor. We **port** the proven pieces from awm-advisor by hand: the MAS SSE proxy
  (`portfolio-chat.ts` → `mas-chat.ts`), the Delta write-through answer cache, and the chat components
  (`useMasChat`, `AdvisorChat`, `ChatHistory`). Use the `databricks-apps` skill for the current scaffold flow.
- [x] **Branding** — **neutral "FI Research Intelligence"** per the reference screenshot (light theme,
  no client logo). `ss-*` tokens kept available but not the primary identity.
- [x] **Agent liveness** — **live MAS streaming + Delta write-through cache + prefab-prompt fallback**
  for the scripted demo questions (handles the >60s MAS latency without losing authenticity).
- [x] **Lakebase** — **use the existing project** `projects/stt-demo-lakebase-prj` / branch
  `production` (pg17, already provisioned). No greenfield project needed; create app tables in a schema.
- [ ] **Genie embed** — iframe the space vs native chat via proxy. Default: native MAS chat for the
  agentic screens; iframe the consolidated dashboard where a full BI surface helps. *(Decide at A3.)*

---

## 8. Build checklist (tracked)

> Each `[ ]` is a one-prompt-sized unit of work. Verified against the live workspace 2026-06-05:
> all tables/columns, the S2/S4 wow numbers, both endpoints, and the Lakebase project exist.
> Build order: **A0 → A1 → A2 (S3) → A3 (S1) → A4 (S2) → A5 (S4) → A6.** Flip each home card to
> **Live** as its story-check passes.

### A0 · Scaffold & wiring ✅ DONE (2026-06-05, commit 9b9dbda)
- [x] Scaffold a fresh AppKit app into `app/` via `databricks apps init` (AppKit **0.24.0**) — plugins
  `analytics, files, genie, lakebase` (+ `server`, auto-included). App name `fi-research-intel`.
- [x] Deps installed by init; `appkit plugin sync` + `generate-types` run on `predev`; `.env` wired →
  profile `state-street-demo`, warehouse `747ac11320499d14`, genie `01f15fb7655a1699b6e2350fdb5f4f07`,
  volume `/Volumes/state_street_demo_catalog/fi_demo/filings`, Lakebase `stt-demo-lakebase-prj/production`
  (PGHOST/endpoint auto-resolved). `.env` + `node_modules` gitignored.
- [x] `npm run dev` boots on `:8000` (HTTP 200); all 5 plugin route groups registered; typegen
  describes both template queries against the warehouse (cache HIT). **Story-check:** PASS — themed
  shell serves (`<title>fi-research-intel</title>`), no boot errors.
  *(Note: default `tests/smoke.spec.ts` selectors still reference the template — update before A6 validate.)*

### A1 · Home + branding + shared chrome ✅ DONE (2026-06-05)
- [x] FI-Research blue-accent theme in `index.css` (+ `.dark` via next-themes ThemeProvider); Inter font;
  tech-chip color map (`data/screens.ts`).
- [x] `Layout` + collapsible **light Sidebar** (`components/Sidebar.tsx`): brand block, Home, `USE CASES`
  group with the 4 screens (icon + status dot); `TopBar` with dark-mode toggle + DEMO pill.
- [x] `HomePage` 2×2 use-case grid matching the screenshot (icon, status badge, title, italic one-liner,
  3 role bullets, colored tech chips, `→`) from the §3.1 copy (`data/screens.ts`).
- [x] `ArchitectureBar` component + `lib/assets.ts` (mirrors `ASSETS.md`): per-screen chips deep-linking
  to Genie / KA / MAS / MLflow exp / `@Champion` model / dashboard / warehouse.
- [x] Routes `/`, `/research`, `/sentinel`, `/altsig`, `/construction` (screens use `ScreenPlaceholder`
  until A2–A5). **Story-check:** PASS — web-devloop-tester verified home matches reference, dark mode,
  routing, collapse, architecture-bar chips; no console errors.

### A2 · Screen 3 — Alternative Signal Engine ✅ DONE (2026-06-05)
- [x] `experiment_grid.sql` (`gold_experiment_runs`) → grid: 72 runs, cols sharpe/max_drawdown/
  turnover/IR, RAG dots by Sharpe, NLP on/off filter, `is_recommended` (exp_001) highlighted.
- [x] `research_memory.sql` (`gold_research_memory`) → left sidebar with client-side text filter +
  "Start from this config" (selects + highlights the grid row).
- [x] `altsig_lift_by_sector.sql` + `altsig_metrics.sql` + `factor_attribution.sql` → Model-fit card
  (baseline vs +AltSig R²/RMSE), R²-lift-by-sector bars (Industrials leads), BA attribution bars.
- [x] Architecture-bar chips deep-link the **live MLflow experiment** + **`@Champion` model**; Certified badge.
- [x] "Explain this recommendation" → data-driven 4-sentence agent explanation from
  `recommendation_explain.sql` (Sharpe 0.978, +0.305 vs best NLP-off 0.673, caught BA blowout).
  *(Live MAS wiring deferred to A4 when the SSE proxy lands.)* **Story-check:** PASS —
  web-devloop-tester verified 72 runs, exp_001 highlighted, Explain numbers, filters, charts, dark mode.
  AltSig card flipped to **Live**. Gotcha: `ARRAY<STRING>` results arrive as comma-joined strings →
  `asTags()` helper.

### A3 · Screen 1 — Research Accelerator ✅ DONE (2026-06-05)
- [x] **Enrichment:** `research_briefing.sql` joins `gold_daily_watchlist` + `silver_signal_features_daily`
  (spread move) + `silver_cross_source_agreement` (agreement) + `silver_extracted_sentiment` (tone)
  into one ranked row per issuer.
- [x] Right-panel ranked briefing table (covenant z / tone / spread Δ7d / cross-source), **Boeing #1
  flagged red** with "Start memo" → templated draft note dialog (with citations).
- [x] Left **Document Intelligence**: `issuer_documents.sql` + `issuer_citations.sql` → source-doc list
  with a **UC-lineage governance popover** (uc_path, file hash, pages, ingest ts, EDGAR/synthetic) +
  page-level citation snippets (8-K downgrade p1, 6.1x covenant p2, 10-Q tone).
- [x] `model_transparency.sql` → bottom **FM pipeline strip** (claude-sonnet-4-5 / haiku-4-5 / ai_classify + call counts).
- [x] NL **wow query** implemented as a deterministic screen over the briefing (AND of covenant<0,
  spread>0, tone<0) → "Agent answer": **Boeing is the single name confirmed on all three signals**
  with cross-source HIGH, auto-selects BA + its citations. **Decision:** deterministic for now; native
  Genie/MAS chat deferred to A4. **Story-check:** PASS (web-devloop-tester) — Boeing #1, screen returns
  the confirmed name w/ citations, governance popover, memo dialog, FM strip, dark mode; no console errors.
  Research card flipped to **Live**.
  *(Note: watchlist has 44 issuers, not the doc's "28"; the 2-more-deteriorating-issuers data polish
  (NEXT_STEPS #4) would let the AND-query return 3 — current honest result is 1.)*

### A4 · Screen 2 — Strategy Sentinel ✅ DONE (2026-06-08, core) · live-MAS chat deferred
- [x] `strategy_cards.sql` → top strip of 5 cards (AUM, dur vs bench, TE, ESG drift, RAG);
  **Active Duration IG = RED** (pulsing dot + IG-only-breach label + TE shown red 74.4>60), 4 green.
- [x] `breach_detail.sql` (IG_ONLY breach, driver BA, HIGH + DURATION_BAND within-band) +
  `boeing_exposure.sql` (3 BA lots, $109.4M, BB+) + `ips_constraints.sql` (computed actual vs limit) →
  drill-down: IPS checklist (IG_ONLY + TE_MAX breached, DURATION_BAND ok) + Boeing exposure table.
- [x] **Agent-cascade panel** — 4-node waterfall (Drift Monitor → Constraint Checker → Root Cause →
  Escalation Drafter), animated, each node populated from the real tables. *(Built **data-driven** for
  demo reliability/speed rather than parsing the >60s MAS stream into 4 nodes — the live MAS "Ask the
  supervisor" chat + `/api/mas-chat` SSE proxy is the A4 follow-on.)*
- [x] Right **audit-trail** card (timestamped agent steps + cited source tables/versions + Download-for-compliance).
- [x] `escalation_memo.sql` (`body_md`) pre-drafted memo + **Approve persisting to Lakebase**
  (`app.escalation_approvals`, maker-checker) + **"Compliance View"** re-render (maker/checker buttons,
  breach categorisation, regulatory ref). **Story-check:** PASS (web-devloop-tester) — RED card,
  cascade runs end-to-end, IPS/exposure correct, approve persisted DRAFT→PENDING_CHECKER→APPROVED via
  Lakebase, compliance view maker-checker; no console errors / API failures. Sentinel flipped to **Live**.
- [x] **Live MAS "Ask the supervisor" chat ✅ DONE (2026-06-08):** `server/routes/mas-chat.ts` SSE
  proxy (`mas-188bcafe-endpoint`, Responses-API parse + in-memory answer cache) + `lib/masChat.ts`
  streaming hook + `SupervisorChat` panel on S2. Verified live (real streamed answer ~15-20s citing the
  Boeing 8-K, 200 SSE, no console errors). **App SP gotcha:** needs `CAN_QUERY` on the MAS (+ KA)
  serving endpoints (by endpoint ID, not name) — granted, else prod 403s.

### A5 · Screen 4 — Portfolio Construction Agent ✅ DONE (2026-06-08)
- [x] Problem-statement card + **5-step stepper** (Define → Constrain → Solve → Validate → Explain),
  animated on "Run agent".
- [x] `optimizer_weights.sql` + `sector_allocation.sql` + `construction_summary.sql` → Solve step:
  metrics (78 names / TE 22.0bps / turnover 12%), diverging sector active-weight bars, position weights
  table with **Boeing highlighted, active −1.18% (underweighted)**.
- [x] `stress_tests.sql` → Validate step: 3 scenarios, **2022 rate shock worst-case −2.1%** highlighted,
  note that Boeing's underweight limits spread-driven drawdown.
- [x] `construction_inputs.sql` → Constrain step citing `esg_scores_v3` (Certified) / `client_ips_table`
  / `live_holdings` with UC-lineage badges. Explain step = data-driven NL summary (MAS deferred w/ A4).
- [x] **ESG re-run wow:** toggle (bottom decile → bottom 2 deciles) swaps `OPT_BASE`→`OPT_ESG_VARIANT`,
  re-animates Solve→Explain → **76 names / TE 24bps / Boeing fully excluded**; client one-pager
  (metrics + all-green constraint checklist + Download PDF / Send-to-CRM greyed). **Story-check:** PASS
  (web-devloop-tester, all 10 checks incl. the re-run wow; no console errors). Construction card → **Live**.
  **🎉 All 4 screens Live.**

### A6 · Deploy
- [x] **App SP UC grants (required, done A2):** the app service principal
  (`0df07b7f-fb7f-4947-8e7c-4e5c059e64be`, "app-5jvj50 fi-research-intel") needs `USE CATALOG` +
  `USE SCHEMA` + `SELECT ON SCHEMA state_street_demo_catalog.fi_demo`. Without it the **cloud build
  fails** (build runs `npm run typegen` → DESCRIBE QUERY as the SP) and runtime queries 403. Granted.
- [x] Lakebase app tables on `stt-demo-lakebase-prj/production`: `escalation_approvals`,
  `saved_experiments`, `audit_log` (`server/routes/escalations.ts`). S3 save-config + S2 maker-checker
  approve persist. **GOTCHA:** the `app` schema was created by the dev user, so the **app SP's Postgres
  role** (`0df07b7f-…`) needs `GRANT USAGE,CREATE ON SCHEMA app` + `ALL ON ALL TABLES/SEQUENCES` +
  `ALTER DEFAULT PRIVILEGES` — else prod returns `permission denied for schema app`. Granted via `pg`
  using `getLakebasePgConfig` (psql unavailable).
- [x] Finalize `databricks.yml` + `app.yaml` resources; deploy via `databricks apps deploy` (builds +
  bundle + run). Deploys green.
- [x] Smoke-test the **deployed URL**: unauth → 302 to Databricks OAuth (correct); with a workspace
  bearer token → 200 serving the app; deployed `/api/saved-experiments` + `/api/escalations` return
  real Lakebase rows. All 4 cards **Live**; app URL in `ASSETS.md`.
