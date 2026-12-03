# FI Research Intelligence Demo · Master Plan

> **This is the spine document.** The four phase markdowns (`01`–`04`, one per screen) are
> derived from the sections below. Phase 0 (shared foundation) lives here because every screen
> depends on it. Read this top-to-bottom before opening any phase doc.

---

## 1. What we are building

A single Databricks App for a **fixed-income research** story at a large institutional asset manager, presented as an
"art of the possible" workspace for a fixed income research team. It opens on a **four-panel
home screen** (mimicking the `alternatives-demo` look & feel) and drills into four self-contained
demo screens, each showcasing a **distinct Databricks capability pillar**:

| # | Screen | Capability pillar | Persona |
|---|--------|-------------------|---------|
| 1 | **Research Accelerator** | Unstructured + structured fusion, FM APIs, UC Volumes, Agent Bricks | Credit Analyst |
| 2 | **Strategy Sentinel** | Real-time multi-agent orchestration, governance, role-based views | Portfolio Manager / Compliance |
| 3 | **Alternative Signal Engine** | MLflow experiment tracking, UC lineage, agent-orchestrated backtests | Quant Researcher |
| 4 | **Portfolio Construction Agent** | Full-stack agentic construction (Define→Constrain→Solve→Validate→Explain) | Portfolio Manager |

Source of truth for screen intent: the **FI Analytics Demo** Google Doc
(`Screens/Blurbs` + `Appendix` tabs). The Appendix PRDs are the canonical spec for each screen's
layout, "wow moment," and talking points.

### Reference inputs

| Input | Role in this build |
|-------|--------------------|
| **Gold-standard doc** (`FI Analytics Demo`) | Business outcome + per-screen PRD. Canonical narrative. |
| **`alternatives-demo`** (github.com/MikeHarrington15/alternatives-demo) | **Look & feel** + the 4-panel home + the **FI data foundation** (`fi_signals_v4`: 28 issuers incl. Boeing, EDGAR/FOMC/FRED ingestion, factor model, case-study arcs). |
| **`awm-advisor`** (github.com/Andrew-Tolbert/awm-advisor) | **AppKit architecture** + the **Research Accelerator workflow** (morning briefing → ranked alerts → document intel w/ citations → agent cascade → drafted comms). Built for a prior wealth-management engagement on a private-credit story. |

---

## 2. The narrative spine — Boeing carries the story

**Decision (locked):** **Boeing (BA)** is the protagonist credit across **all four screens** so the
demo reads as one continuous story rather than four disconnected vignettes. The **Research
Accelerator reuses awm-advisor's KKR/Private-Credit script and workflow verbatim** — same UX, same
agent cascade, same citation mechanics — but re-cast with **Boeing as the subject** instead of the
BDC/private-credit names. KKR, the BDCs (TCPC, FSK, …), and the broader 28-issuer watchlist remain
in the app as **realistic filler** so the workspace feels populated and production-grade.

### Why Boeing works as the through-line
Airlines finance large 737/787 orders; Boeing's own credit quality is the risk that **compounds**
down the chain. `alternatives-demo` already ships two engineered Boeing arcs we build the happy
path on:

- **`BA_DOOR_PLUG_2024Q1`** — Alaska Airlines door-plug blowout → FAA grounding. Spread +42 bps.
- **`BA_FALLEN_ANGEL_2025Q3`** — escalating credit pressure → fallen-angel downgrade. Spread +110 bps.

### One story, four lenses (the happy path)

| Screen | Boeing happy-path moment | Borrows from |
|--------|--------------------------|--------------|
| **1 · Research Accelerator** | Analyst opens the morning briefing; **Boeing is the top-ranked name**: covenant headroom compressed, management tone deteriorated across the last two earnings calls, FRED spread widened. Every insight **citation-linked** to the exact paragraph in BA's 10-Q / 10-K / door-plug 8-K. Answers "the portfolio is drifting — *why?* → Boeing." | awm-advisor workflow, recast to Boeing |
| **2 · Strategy Sentinel** | The **flagged strategy holds Boeing**. BA's fallen-angel downgrade trips an **IG-only mandate breach** + spread-duration jump. Four agents cascade: detect downgrade → constraint check (IPS breached) → root cause (BA fallen angel, exposure across N accounts) → **pre-drafted escalation memo** ("trim BA, reallocate"). Compliance-view re-render. | alternatives-demo case arc + awm-advisor agent cascade |
| **3 · Alternative Signal Engine** | Quant tests: *"Does an aircraft-delivery / supplier-credit / FOMC-sentiment alt signal improve prediction of Boeing (and industrial) spread widening?"* Parameter sweep + parallel backtests + MLflow runs. Recommended config **catches the BA blowout ahead of the door-plug/fallen-angel events**. | alternatives-demo factor model + AltSig lift + MLflow |
| **4 · Portfolio Construction Agent** | PM builds an Agg-replication / IG-credit portfolio under ESG + turnover + name-cap constraints; the agent must **manage down Boeing's active risk** (limit/exclude given fallen-angel risk). Stress tests (2020 COVID, 2022 rate shock, 2024 compression) surface Boeing's contribution. Client-ready one-pager. | alternatives-demo data + doc PRD |

> **Note on Screen 2 vs. the doc — DECISION LOCKED (2026-06-05):** the Appendix PRD originally
> described the breach as a *duration* drift (Treasuries rolling off). We **keep the Boeing
> fallen-angel IG-only credit-breach version** that the generated data tells (Option A), and the
> doc's S2 Appendix PRD is being **updated to match** — the duration-drift mechanic is dropped, not
> retained as a secondary card. This preserves the agent-cascade + escalation-memo + compliance-view
> structure exactly, with Boeing central across all four screens.

---

## 3. Application architecture

### Stack — **AppKit** (per the build directive)
We build on **AppKit** (the `awm-advisor` stack), not the Python/FastAPI stack of `alternatives-demo`.
We borrow `alternatives-demo` purely for **visual design + the 4-panel home**.

- **Server:** Express (Node 22+) via `@databricks/appkit` `createApp({ plugins: [...] })`; bundled with `tsdown`.
- **Client:** React 19 + Vite (rolldown-vite) + Tailwind 4 + `@databricks/appkit-ui` (shadcn) + React Router 7 + Zustand.
- **Deploy:** Databricks Asset Bundle (`databricks.yml`) → Databricks Apps; `app.yaml` wires env from plugin resources.

### AppKit plugins (from `awm-advisor`, extended)
| Plugin | Use |
|--------|-----|
| `analytics` | SQL warehouse queries — every screen's data via `config/queries/*.sql` + `useAnalyticsQuery()` |
| `files` | UC Volumes — EDGAR PDFs/filings for the document viewer + citations |
| `genie` | NL→SQL Genie space (Credit Signal Explorer) embedded per screen |
| `lakebase` | Postgres — app state, audit trail, escalation/approval workflow, saved experiments |
| `server` | Express host + Vite dev mode |
| *(custom routes)* | Serving-endpoint proxy → **MAS supervisor**, **Knowledge Assistant** (doc RAG), Agent Bricks pipelines; SSE streaming + answer cache (in-memory + Delta write-through), mirrored from awm-advisor |

### Branding / look & feel (from `alternatives-demo`)
- **Home:** 2×2 card grid; cards = the four screens. (alternatives-demo already lists these exact four titles.)
- **Palette:** navy `#000C66`, blue `#001AFF`, light `#f0f2ff`, text `#1a1a2e`; neutral FI Research Intelligence wordmark, Inter font.
- **Per-screen chrome:** header w/ neutral FI Research Intelligence branding + an "architecture bar" of chips linking to the live Databricks assets (Job, Pipeline, Dashboard, Genie, KA, Supervisor Agent) — proves it's real, not a mock.

### Target workspace & namespace
- **Workspace:** `${WORKSPACE_HOST}` (org `7474659550336318`).
- **Namespace (resolved post-D0 recon, 2026-06-03):** a **single new schema `state_street_demo_catalog.fi_demo`** inside the existing catalog. All greenfield tables live here; the legacy `research_accelerator` schema (and the unrelated SSIM/SDP effort) are left untouched. The `fi_research / fi_ops / fi_portfolio` labels below are retained only as **logical groupings**:

| Logical group | Holds (all in `fi_demo`) |
|---------------|--------------------------|
| `fi_research.*` | filings, extracted signals, sentiment, factor model, experiments, watchlist, citations (the "research" layer) |
| `fi_ops.*` | strategy book, IPS rules, escalations, audit trail, client comms |
| `fi_portfolio.*` | holdings, accounts, clients, advisors, drift, optimizer outputs |

> Why one schema, not a new catalog: the legacy catalog is `state_street_demo_catalog`; a second
> catalog named `state_street_demo` would differ only by suffix — a footgun for queries/Genie/app
> config. One descriptive schema (`fi_demo`) inside the existing catalog avoids that.

---

## 4. Data foundation — what's real vs. generated

The user ask: **identify datasets to pull via API** and **datasets to authentically generate**.
Boeing/KKR happy-path rows are *engineered*; everything else is *filler for realism*.

### 4a. Real, pulled via API (public sources)
| Dataset | Source / API | Screens | Notes |
|---------|--------------|---------|-------|
| **Boeing filings** — 10-K, 10-Q, 8-K (incl. Jan-2024 door-plug 8-K, FAA grounding, risk factors) | **SEC EDGAR** | 1, 2, 3 | Hero documents. Stored as **UC Volumes**; drive the citation viewer. `alternatives-demo` ships `v3_02_edgar_8k.py`, `v3_03_edgar_10k.py`, `scripts/edgar_helpers.py`. |
| **Watchlist filings** — 10-K/10-Q/8-K for the ~28 IG/HY issuers | SEC EDGAR | 1 | Realism filler for the 28-name ranked table. |
| **Private-credit / BDC filings** — 10-Qs for TCPC, FSK, et al. | SEC EDGAR | 1 | KKR/PC filler (the awm-advisor names), demoted from hero to background. |
| **Credit spreads & rates** — BBB/AAA/HY OAS, UST 2y/10y/2s10s, VIX, MOVE | **FRED** | 1, 2, 3 | `v3_07_fred_market_data.py`. Drives spread context, the duration card, macro overlay. |
| **FOMC minutes** | **Federal Reserve (public)** | 1, 2, 3 | `v3_04_fomc.py`. Macro/rates sentiment; tone-shift signal input. |

### 4b. Authentically generated (synthetic, engineered to the story)
| Dataset | Layer | Screens | Source generator |
|---------|-------|---------|------------------|
| **Issuer reference + bonds** (28 issuers incl. BA; reference bonds per tenor) | `fi_research` | all | alternatives-demo `phase_a_foundation.py` |
| **Bond pricing / CDS / equity daily** (yield, OAS, z-spread, duration, dv01) | `fi_research` | 1,2,3 | `phase_b_curve_and_risk.py` |
| **Boeing case-study arcs** (door-plug +42bps, fallen-angel +110bps spread timelines) | `fi_research` | 1,2,3 | `bronze_case_studies` / `gold_case_study_timeline` — **engineered happy path** |
| **Extracted sentiment / covenant z-scores / tone deltas** (from real filings via **FM API**) | `fi_research` | 1 | `phase_c_extract_sentiment.sql` (`ai_query`, Claude/dbrx) — real docs → synthetic signals |
| **Factor model + AltSig lift + alert backtest** (R²/RMSE lift, hit rates, attribution) | `fi_research` | 3 | `phase_d_factor_model.py`, `phase_e_watchlist_backtest.sql` |
| **MLflow experiment runs / parameter sweeps** (Sharpe, drawdown, turnover, IR) | `fi_research` | 3 | new — synthetic runs consistent w/ factor model |
| **Strategy book** (5 FI strategies: AUM, dur vs bench, TE, ESG drift, RAG) | `fi_ops` | 2 | new — **Boeing-driven breach engineered** |
| **IPS rules / constraint sets** (incl. IG-only mandate BA breaches; ESG, turnover, name-cap) | `fi_ops` | 2,4 | new (doc's `fi_ops.client_ips_table`) |
| **Escalation memos / audit trail / approvals** | `fi_ops`/Lakebase | 2 | new + awm-advisor `app_client_communications` |
| **Clients / accounts / advisors / holdings / drift** (Boeing exposure baked into specific accounts) | `fi_portfolio` | 1,2,4 | awm-advisor `ahtsa.awm` gold tables (`gold_account_ips_drift`, `gold_app_*`) |
| **Optimizer outputs** (78-name weights, TE, sector allocation, stress-scenario results) | `fi_portfolio` | 4 | new — synthetic optimizer + stress tests |
| **Morning briefings / alerts / citations / client comms** (markdown, Boeing-centric) | `fi_ops` | 1,2 | awm-advisor `app_morning_briefings`, `gold_app_alerts`, `*_citations` |
| **ESG scores** (`esg_scores_v3`, certified) | `fi_research` | 4 | new (doc reference) |

### 4c. Per-screen data dependency map
| Dataset group | S1 | S2 | S3 | S4 |
|---------------|:--:|:--:|:--:|:--:|
| Boeing filings (EDGAR) + citations | ● | ● | ○ | |
| FRED spreads / rates / FOMC | ● | ● | ● | ○ |
| Extracted sentiment / covenant / tone | ● | ○ | ○ | |
| Issuer/bond/pricing/CDS | ● | ● | ● | ● |
| Boeing case-study arcs | ● | ● | ● | ○ |
| Strategy book + IPS rules | | ● | | ● |
| Factor model / backtest / MLflow | | | ● | ○ |
| Clients/accounts/holdings/drift | ● | ● | | ● |
| Optimizer + stress tests | | | | ● |
| Morning briefings/alerts/comms | ● | ● | | |

`● = primary` · `○ = secondary/filler`

---

## 5. Phasing — by build modality

We decompose execution by **build modality**, not by screen, because each modality is a different
tool with a strict dependency order. The four screens are woven through all three docs.

```
DATA  ──►  AGENTS (UI-built, emit IDs)  ──►  APP (consumes IDs)
```

| Doc | Modality | Owns | Vibe-codeable? |
|-----|----------|------|----------------|
| `01_data_generation.md` | Data engineering | All tables, UC Volumes, documents, factor model, MLflow runs, optimizer outputs, briefings/alerts. Phased D0–D11 with one-prompt checklist items + **story-assertion checks** per phase. | ✅ Yes |
| `02_agent_buildout.md` | Click-ops / UI | Genie space, Knowledge Assistant (doc RAG over Volumes), MAS supervisor, Agent Bricks pipelines, Lakeview dashboards. **These cannot be vibe-coded** — built through the UI; each **emits an ID** the app consumes. | ❌ Built in UI |
| `03_app_buildout.md` | App code (AppKit) | The 4-panel home + four screens; `config/queries/*.sql`; SSE chat proxy + answer cache; embeds/links the agent IDs; neutral FI Research branding; DAB deploy. | ✅ Yes |

**Data/agent boundary (proposed):** the *data doc* owns everything produced by code/jobs (incl.
MLflow runs, factor model, backtests). The *agent doc* owns the UI-built, ID-emitting artifacts
(Genie, KA, MAS, Agent Bricks, Lakeview).

**Build order:** finish `01` (gate D11 = 100% green story assertions) → build `02` (collect IDs) →
build `03` (consume IDs, deploy). Each doc's phases carry a checklist of one-prompt-sized items and
**checks that verify the Boeing story**, not just "it loaded."

---

## 6. Open decisions
- [x] **Catalog/namespace** — single schema `state_street_demo_catalog.fi_demo` (config-centralized; see `01` + `data/config.py`).
- [x] **Screen 2 breach re-anchoring** — IG→HY rating crossing fires on `DEMO_AS_OF` (the fresh escalation); +110 spread widening builds across 2025-Q3 (CreditWatch negative, still BBB-). Implemented in D3/D8. **(2026-06-05) Option A locked:** the duration-drift mechanic is dropped entirely (not retained as a secondary card); doc S2 PRD to be updated to the credit-breach version. See §2 note.
- [x] **Regenerate-vs-port** — greenfield regenerate into `fi_demo` (legacy `research_accelerator` untouched).
- [ ] Which agents are real serving endpoints vs. scripted for the demo (latency/reliability trade-off). → `02_agent_buildout.md`.
- [ ] Keep copy/branding neutral — no named customer; present as a generic large institutional asset manager. → app copy.

> Data foundation (D1–D9) complete & story-checked; D10 in progress, D11 (gate) pending. See `01_data_generation.md` §Progress.

---

## 7. Repository layout (target)
```
dais-pm-workflow/
├── plans/
│   ├── 00_master_plan.md            ← this file (narrative + architecture spine)
│   ├── 01_data_generation.md        ← ✅ written (D0–D11, story-assertion gated)
│   ├── 02_agent_buildout.md         ← ✅ written + acceptance-passed (Genie / KA / MAS / Lakeview)
│   └── 03_app_buildout.md           ← ✅ written (AppKit 4-panel app, consumes agent IDs)
├── app/            (AppKit: client/ + server/ + config/queries/)
├── data/           (generators + EDGAR/FOMC/FRED notebooks, adapted)
├── databricks.yml  (Asset Bundle → demo workspace)
└── app.yaml
```
