# ACME AI Demo Suite — Build Plan

**Target environment:** a Databricks workspace with serverless compute
**Source PRD:** internal (link omitted from the public template).
**Audience for demos:** data/analytics leadership (CDO, VP Data), sales leadership, RMs

## Build decisions (locked)

| Decision | Choice |
|----------|--------|
| Sequencing | **Demo 1 (Market Research) first** as flagship, then Demo 2 (Cross-Sell), then Demo 3 (Churn). Shared data foundation built once up front. |
| Front-end | **Custom Databricks App** (React + FastAPI), Genie embedded for chat. |
| Agent fidelity | **Demo-grade, deterministic** — real Mosaic AI agents, but scripted demo-logic injections so the wow moments fire reliably in a live presentation. |

---

## 1. Strategy & guiding principles

- **One foundation, three demos.** All three lean on the same proprietary spine: ACME **client flow** execution flow (silver), a **client master**, and Unity Catalog governance. Build that once; each demo is a thin gold + agent + UI layer on top.
- **Serverless-native throughout.** The target workspace is serverless-first, so every component is chosen to run without classic clusters: serverless notebooks/jobs, serverless SQL warehouse, Lakeflow Declarative Pipelines (serverless), Vector Search, Model Serving, Foundation Model APIs, and Databricks Apps (serverless by default).
- **Deterministic wow moments.** Each demo has a pre-seeded "hero" record (a covenant breach, a cross-sell gap, a churning client) so the proactive alert is already waiting when the presenter opens the app. Agents are real but the trigger data is scripted.
- **Cite everything.** No unsourced LLM output. Every generated claim links back to a source paragraph (doc title + offset) — reinforces the governance story that already matters to ACME.

## 2. Target environment & naming

**Catalog / schema layout (Unity Catalog in the target workspace):**

```
Catalog:  research_demo
  Schemas:
    raw        -- landing: SEC filings, transcripts, credit agreements (Volumes)
    bronze     -- parsed/ingested unstructured + raw synthetic generators
    silver     -- client-flow executions (FIX-derived), cleaned client/product data
    gold       -- demo-facing tables (one set per demo) + alerts
    agent      -- registered models, agent configs, eval tables
  Volumes (under raw):
    filings    -- 10-K / 10-Q PDFs
    transcripts
    credit_agreements
    style_guides
```

**Compute:** one serverless SQL warehouse (`research_demo_wh`) for the app + Genie; serverless notebooks for build; serverless Lakeflow job for the proactive-alert cascade.

**App:** Databricks App `research-suite` (React + FastAPI), one route per demo.

> ⚠️ Pre-flight: confirm `databricks auth describe` resolves your workspace host and that your CLI profile points at the intended workspace before build day. Confirm FMAPI / Claude PT capacity in this workspace (see go/model-capacity-request; no Claude provisioned throughput, so size for PPT rate limits on the agent calls).

## 3. Reusable prior art (already on disk)

| Asset | Location | Reuse for |
|-------|----------|-----------|
| FIX parser + encoder | `02_Demos_and_POCs/FIXMessage/` (`spark-fix-encoder-1.0.jar`, `FIX-Parser-V2.ipynb`) | Generate realistic client flow execution records (the silver layer feeding all three demos). |
| MCP + Genie app | `02_Demos_and_POCs/mcp-udp-genie/` (`app.yaml`, `agent_server`) | App scaffold + Genie-over-app pattern. |
| ACMEAssistant | `02_Demos_and_POCs/ACMEAssistant/` | Prior assistant UX / instructions to mirror tone. |
| Vector Search examples | `02_Demos_and_POCs/VectorSearchExample.py`, `VectorSearchCalculator` | Document-intelligence retrieval (Demo 1). |
| client-flow screenshot | `client flow/` | Visual reference for realistic flow/RFQ semantics. |

---

## 4. Architecture (shared foundation → per-demo)

```
                 ┌─────────────────────────── Databricks App: research-suite ───────────────────────────┐
                 │  Research Workspace (D1)   │   Cross-Sell Console (D2)   │   Churn Cockpit (D3)        │
                 │     + embedded Genie chat  │     + embedded Genie chat   │    + embedded Genie chat    │
                 └───────┬───────────────────────────┬──────────────────────────────┬────────────────────┘
                         │ SQL (warehouse) + Agent endpoint calls + Genie API        │
        ┌────────────────▼───────────┐   ┌───────────▼────────────┐   ┌─────────────▼───────────┐
        │  Agents (Mosaic AI)         │   │  Agents (Mosaic AI)     │   │  Agents (Mosaic AI)     │
        │  DocIntel + Materiality +   │   │  FlowMon + Propensity + │   │  FlowMon + Churn +      │
        │  Draft + Alert              │   │  Outreach               │   │  Intervention           │
        └────────────────┬───────────┘   └───────────┬────────────┘   └─────────────┬───────────┘
                         │  ai_query / FMAPI (Claude), Vector Search, Model Serving   │
        ┌────────────────▼────────────────────────────▼──────────────────────────────▼───────────┐
        │  GOLD  — demo tables + `gold.alerts` (pre-computed proactive alerts per demo)            │
        ├──────────────────────────────────────────────────────────────────────────────────────-─┤
        │  SILVER — client_flow_executions (FIX-derived), client_master, product_activity            │
        ├─────────────────────────────────────────────────────────────────────────────────────-──┤
        │  BRONZE/RAW — SEC filings + transcripts + credit agreements (Volumes); synthetic gens    │
        └──────────────────────────────────────────── Unity Catalog governance ────────────────-──┘
```

---

## 5. Phase 0 — Shared foundation (build once)

**Goal:** the spine all three demos sit on. ~3–4 days.

### 0.1 Unity Catalog + Volumes
- Create `research_demo` catalog, schemas, and Volumes (section 2).
- Grants: a single demo principal; keep it tidy for the governance narrative.

### 0.2 Unstructured corpus (real public data → `raw`)
- Download from SEC EDGAR: **10-K + latest 10-Q** for 3 industrials — **Honeywell (HON), Emerson (EMR), Parker Hannifin (PH)** — as PDFs → `raw.filings`.
- 2 recent **earnings call transcripts** per company → `raw.transcripts` (public transcript sources / IR pages).
- 1–2 real **redacted credit agreements** with explicit covenant limits → `raw.credit_agreements` (EDGAR exhibit 10.x).
- 3–4 **published research-note examples** for house-tone mimicry → `raw.style_guides` (use generic sell-side note structure; no confidential ACME notes).

### 0.3 client-flow silver (the proprietary differentiator)
- Use the **FIX encoder/parser** to synthesize a realistic `silver.client_flow_executions` table: `exec_id, client_id, ticker/product, side, qty, notional_mm, exec_ts, venue, rfq_id`.
- Generate with **dbldatagen** on serverless for volume + realistic distributions; encode/decode a sample through the FIX parser so the lineage story ("this is real FIX flow") holds up.
- This single table feeds: Demo 1 `internal_flow_signal`, Demo 2 `product_activity`, Demo 3 `client_flow_history`.

### 0.4 Client master silver
- `silver.client_master` — `client_id, client_name, segment (Hedge Fund/Asset Manager/Corporate), primary_coverage_rep, relationship_start_date` (synthetic, ~150 clients, Faker).

### 0.5 Cross-cutting plumbing
- Serverless SQL warehouse `research_demo_wh`.
- One **Vector Search endpoint** + index over parsed filings/transcripts (chunked, with `doc_title` + `paragraph_idx` metadata for citations).
- Confirm an FMAPI/Claude endpoint is reachable for `ai_query` and agent calls.

**Phase 0 exit criteria:** catalog populated; filings searchable via Vector Search; `client_flow_executions` + `client_master` queryable; warehouse + Genie can read gold.

---

## 6. Phase 1 — Demo 1: Market Research Reports (FLAGSHIP)

**Goal:** the analyst opens the app and three notes are already drafted; a proactive alert on a covenant breach is waiting. ~5–7 days.

### 1.1 Data (gold)
- `gold.covered_universe` — `company_id, ticker, analyst_id, sector, last_report_date, recommendation` (synthetic; 3 hero names + ~20 filler).
- `gold.client_portfolio_exposure` — `client_id, company_id, position_size_mm, direction, entry_date`.
- `gold.internal_flow_signal` — aggregated from `silver.client_flow_executions`: `company_id, date, net_client_flow_mm, session_count`.
- `gold.materiality_flags` — `company_id, kpi_name, prior_quarter_value, current_value, pct_change, materiality_threshold`.
- **Demo-logic injection (hero = one industrial name):** covenant headroom compresses **0.8x → 0.5x** in the filing data, AND **3 consecutive net-sell sessions** in `internal_flow_signal`.

### 1.2 Document intelligence
- Parse filings with `ai_parse_document` → chunk → embed → Vector Search index (done in 0.5).
- `ai_query` (Claude/FMAPI) extractors, each citation-linked:
  - KPI deltas vs. prior quarter, covenant health/headroom, management tone shift, call flags.
- Store extractions in `gold.doc_intelligence` with source `doc_title` + `paragraph_idx`.

### 1.3 Agents (Mosaic AI Agent Framework, demo-grade)
- **DocIntel agent** — retrieves + answers grounded questions over a company's filings (RAG).
- **Materiality agent** — reads `materiality_flags`, decides what's material.
- **Draft agent** — produces a house-style research note (exec summary, financial highlights, risk flags, recommendation rationale, citations) using `style_guides` for tone.
- **Alert agent** — when materiality + adverse flow co-occur, drafts a proactive client alert.
- Orchestrate as a small LangGraph; register on Model Serving. Deterministic on the hero name.

### 1.4 Proactive alert pre-compute
- Serverless **Lakeflow job** runs the cascade nightly (and on-demand for the demo), writing the hero alert + 3 drafted notes into `gold.alerts` and `gold.draft_notes` — so they're "already there" at app open.

### 1.5 Genie space
- Genie space over `covered_universe`, `internal_flow_signal`, `materiality_flags`, `doc_intelligence`.
- Seed/curate the example: *"Which of my covered names had covenant headroom compress more than 20% this quarter?"*

### 1.6 App route: Research Workspace
- Grid of covered companies flagged by earnings/filing/flow signal.
- Company deep-dive: doc-intelligence panel (KPI deltas, covenant health, tone) with clickable citations; proprietary flow overlay (net-sell sessions).
- One-click draft note (pulls from `gold.draft_notes`), editable.
- Embedded Genie chat.
- Hero alert banner on load.

**Demo 1 exit criteria:** open app → covenant-breach alert + drafted note + client alert already present, fully cited; Genie answers the headroom question live.

---

## 7. Phase 2 — Demo 2: Cross-Sell

**Goal:** surface an FX client with zero fixed-income flow but visible competitor activity; propensity 87; outreach drafted. ~3–4 days (reuses foundation).

### 2.1 Data (gold)
- `gold.product_activity` — from `silver.client_flow_executions`: `client_id, product, last_trade_date, 90d_notional_mm, ytd_notional_mm`.
- `gold.cross_sell_scores` — `client_id, target_product, propensity_score, score_drivers, recommended_action`.
- `gold.wallet_share_estimates` — `client_id, product, firm_share_pct, estimated_total_wallet_mm`.
- `gold.trace_executions` — TRACE-style competitor flow; map competitor IDs to **JPM / MS / Citi**.
- **Demo-logic injection:** one client with FX activity, **zero FI flow**, visible **$200M IG credit TRACE activity** → propensity **87** → cross-sell alert fires.

### 2.2 Propensity model (demo-grade)
- Train a lightweight model (LightGBM/sklearn) on synthetic features in a serverless notebook; register in UC; serve via Model Serving. Force the hero client's score to 87 via the injected features.

### 2.3 Agents
- **Flow Monitor** (detects TRACE activity in a client name) → **Propensity** (scores cross-sell likelihood) → **Outreach Generator** (personalized talking point grounded in actual trading behavior).

### 2.4 Genie + App route
- Genie example: *"Which FX clients haven't traded fixed income with us in 60+ days but have TRACE-visible activity?"*
- App: ranked cross-sell dashboard (penetration ✓/✗, wallet share, next best product) + client deep dive + drafted outreach.

**Demo 2 exit criteria:** ranked list surfaces the hero client unprompted, score 87, outreach drafted and ready to send.

---

## 8. Phase 3 — Demo 3: Churn Prevention

**Goal:** churn alert fires 6 weeks early on a "stable" client; intervention drafted. ~3–4 days.

### 3.1 Data (gold)
- `gold.client_flow_history` — from `silver.client_flow_executions`: `client_id, date, product, daily_notional_mm, rfq_count`.
- `gold.churn_risk_scores` — `client_id, churn_probability_pct, score_date, top_signal_1/2/3, days_to_predicted_churn`.
- `gold.historical_churn_signatures` — pre-aggregated pre-churn behavioral patterns (training + explanation).
- `gold.crm_interaction_log` — `client_id, interaction_date, type, rep_id`.
- `gold.intervention_templates` — past successful outreach for tone-matching.
- **Demo-logic injection:** hero client = **40% flow decline / 30 days**, **RFQ down 50%**, **no CRM contact in 35 days** → churn model **82%**.

### 3.2 Churn model (demo-grade)
- Train on `historical_churn_signatures` + flow features; register/serve; force hero to 82%. Emphasize "trained on ACME's own client flow history, not a generic SaaS model."

### 3.3 Agents
- **Flow Monitor** (declining-activity pattern) → **Churn Model** (probability vs. historical signatures) → **Intervention Generator** (personalized outreach with a real reason to reach out — product insight / event invite).

### 3.4 Genie + App route
- Genie example: *"Show me clients whose FX flow dropped more than 30% month-over-month with no recent outreach logged."*
- App: churn dashboard (probability, signals, days since interaction, recommended action) + behavioral drill-down with **30/60/90-day trend lines** (not snapshots) + drafted intervention.

**Demo 3 exit criteria:** open Churn Cockpit → hero client flagged at 82% with trend charts + drafted intervention already waiting.

---

## 9. Phase 4 — App polish, integration & dry run

~2–3 days.

- Unify the three routes under one app shell + nav; consistent ACME-styled theme.
- Wire Genie embeds, agent endpoint calls, and warehouse queries behind FastAPI.
- Auth: app service principal with least-privilege grants (governance story).
- Deploy `research-suite` to the target workspace; smoke-test all three hero flows.
- **Scripted run-of-show** doc + a reset script (`reset_demo.sql`) that re-seeds hero records so the demo is repeatable.
- Full dry run end-to-end; capture screenshots/recording as a fallback.

---

## 10. Effort & sequencing summary

| Phase | Scope | Est. |
|-------|-------|------|
| 0 | Shared foundation (UC, corpus, client-flow silver, VS, warehouse) | 3–4 d |
| 1 | Demo 1 Market Research (flagship) | 5–7 d |
| 2 | Demo 2 Cross-Sell | 3–4 d |
| 3 | Demo 3 Churn | 3–4 d |
| 4 | App polish + integration + dry run | 2–3 d |
| | **Total** | **~16–22 working days** |

Demo 1 is demoable at end of Phase 1 (~8–11 days in) without waiting on 2 & 3.

## 11. Cross-cutting concerns

- **Governance / citations:** every generated artifact stores source lineage; ties into the customer's data-governance workstream (RBAC/ABAC, masking) — a natural talking point with the data-governance stakeholders.
- **FMAPI capacity:** agents make multiple Claude calls per interaction; pre-computing alerts in a batch job (not live) keeps live-demo latency low and avoids PPT rate-limit risk. Confirm tier/limits ahead of time.
- **Determinism:** keep all "demo logic" injections in one idempotent `seed_demo.sql` + the `reset_demo.sql` so a re-run always reproduces the hero moments.
- **Data realism vs. confidentiality:** competitor flow shown only as TRACE-visible / generic IDs (JPM/MS/Citi); no real ACME client or research content.

## 12. Open items / confirm before build day

1. Network/auth to the target workspace + confirm it's the intended workspace.
2. FMAPI/Claude availability + rate-limit tier in that workspace.
3. Final hero company for Demo 1 (Honeywell / Emerson / Parker Hannifin) and 3 hero client names reused across 2 & 3.
4. Whether to reuse the FIX parser jar as-is or regenerate synthetic FIX flow fresh.
5. App theming assets (ACME branding) — or keep neutral Databricks-styled.

---
*Build plan drafted from the ACME Demo PRD. Working document — update as phases complete.*
