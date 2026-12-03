# Ironshore Portfolio Intelligence — App Roadmap

**Note:** We're a high velocity team and don't need to worry about how long it takes the average person. We should focus on making it the best it can be, not worrying about what we can do in the deadline window.
**Target Audience:** Ironshore Capital Partners (Ironshore) Private Equity, Operational Resources Group (ORG), and Quant teams.
**Live URL:** https://ironshore-portfolio-monitor-7474646409772402.aws.databricksapps.com

---

## Current State (as of 2026-04-21)

### App Architecture
- **Stack:** React + Vite + Tailwind (client) / FastAPI (server), deployed as Databricks App
- **Auth:** `data_service._token()` auto-refreshes via `databricks auth token --profile ironshore-capital`
- **Backend routers:** `portfolio.py`, `scoring.py`, `jobs.py`, `agent.py`
- **11 verified API endpoints:** health, scorecard, KPIs, kpi-trends, covenants, covenant-history, fund-performance, commentary, predictions, legacy fund-perf, legacy client-accounts

### Tab Inventory (8 tabs, 3 sidebar groups)

| # | Group | Sidebar Label | Panel File | Data Source | Status |
|---|-------|--------------|------------|-------------|--------|
| 1 | Analytics | Portfolio Companies | `DashboardPanel.tsx` | Live — scorecard, KPIs, kpi-trends, fund-performance, commentary | DONE |
| 2 | Analytics | Covenant Modeling | `CovenantsPanel.tsx` | Live — covenants, covenant-history, commentary | DONE |
| 3 | Analytics | Systematic Credit Risk | `CreditRiskPanel.tsx` | Live — predictions, scorecard, model serving, jobs API | DONE |
| 4 | Analytics | Factor Attribution | `QuantPanel.tsx` | Live — quant summary, predictions, exec summary | DONE |
| 5 | AI & Agents | Document Intelligence | `DocumentViewerPanel.tsx` | Static mockup — 3 hardcoded Titan Aerospace docs | MOCKUP |
| 6 | AI & Agents | AI Agent Chat | `AgentPanel.tsx` | Live — `/api/agent/chat` → ironshore-portfolio-supervisor | DONE |
| 7 | AI & Agents | Agent Orchestration | `SupervisorPanel.tsx` | Static mockup — hardcoded topology + 2 example traces | MOCKUP |
| 8 | Platform | R-to-Python Migration Hub | `PlatformPanel.tsx` | Live — platform links + federation (fund NAV, client accounts) | DONE |

---

## COMPLETED (Phases 0–3)

All items below are done and verified in the deployed app.

### Phase 0: Audience-Specific Demo Polish — DONE
- [x] **0.1** Renamed to "Ironshore Operational Resources Group" in sidebar header
- [x] **0.2** Sidebar uses quant-specific labels: Portfolio Companies, Covenant Modeling, Systematic Credit Risk, Factor Attribution, R-to-Python Migration Hub
- [x] **0.3** Mock data inconsistencies fixed — duplicate rows removed, Ntiva trends made realistic
- [x] **0.4** Resource badges on each tab indicate data sources (pipeline, SQL, model-serving, etc.)
- [x] **0.5** Gold table provenance shown via resource badges at top of each tab
- [x] **0.6** Management Commentary shows realistic PE operational themes with sentiment badges (from gold_mgmt_commentary_themes)

### Phase 1: Bug Fixes — DONE
- [x] **1.1** Leverage chart maps to company_name (DashboardPanel builds nameMap from scorecard)
- [x] **1.2** Status colors aligned — Red = Action Required/Breach, Amber = Watch/Waiver, Green = On Track/Pass (via `statusStyle()` in utils.ts)
- [x] **1.3** KPI card icons use Lucide components (AlertOctagon, AlertTriangle, ShieldCheck)
- [x] **1.4** Agent Chat renders markdown via react-markdown + remark-gfm with prose-invert styling
- [x] **1.5** Chat has "New Conversation" reset button + localStorage persistence
- [x] **1.6** Covenants panel has 4 summary cards: Breaches (red), Watch/Waiver (amber), Passing (green), Total Tested

### Phase 2: Missing Features in Existing Tabs — DONE
- [x] **2.1** Dashboard has expandable per-company trend drilldowns (EBITDA, leverage, margin line charts) via kpi-trends API
- [x] **2.2** Dashboard has Sector Allocation pie chart (grouped from scorecard sector field)
- [x] **2.3** Scorecard table rows are clickable — expand to show 3 inline trend charts (EBITDA $M, Leverage x, Margin %)
- [x] **2.4** Management Commentary table on Dashboard + flagged-company management context on Covenants tab (theme, sentiment, summary)

### Phase 3: New Tabs — DONE
- [x] **3.1** Factor Attribution tab: SHAP feature importance, exec summary, macro stress test (3 scenarios), concentration scatter, QoQ PD shift table
- [x] **3.2** Document Intelligence tab: UC Volume browser, mock PDF viewer with AI extraction overlays, confidence scores, metadata panel
- [x] **3.3** (Bonus) Systematic Credit Risk tab: live model scorer (real-time inference), batch scoring + quant analytics job runners
- [x] **3.4** (Bonus) Agent Orchestration tab: topology diagram (Supervisor → KA + Genie), example MLflow traces with spans

### Phase 0.5: Data Generation Fixes — DONE
- [x] Data regenerated — duplicates removed, trends made realistic and volatile

---

## REMAINING WORK

### R1. Document Intelligence — Backend Integration (MOCKUP → LIVE)
- **Current state:** Static mockup with 3 hardcoded Titan Aerospace docs in `DocumentViewerPanel.tsx`
- **Needed:**
  - Build Databricks pipeline to parse PDFs from UC Volumes using AI functions (`ai_extract`).
  - Backend API to list/serve files from UC Volumes (`/Volumes/ironshore_capital_catalog/gold/quarterly_packages/`).
  - Backend API to fetch extraction results from bronze/silver extraction tables (with confidence scores, page citations).
  - Wire frontend to call these APIs instead of using MOCK_DATA.
- **Priority:** **P0 - CRITICAL FOR DEMO (Fixing Narrative Drift).** Act 4 of the Demo Plan hinges on this being real. We cannot rely on a static mockup for the primary "Wow Moment".

### R2. Agent Orchestration — Live MLflow Traces (MOCKUP → LIVE)
- **Current state:** Static mockup with 2 hardcoded example traces in `SupervisorPanel.tsx`
- **Needed:**
  - Backend API to fetch recent traces from MLflow (e.g., `/api/mlflow/traces?experiment_id=...`)
  - Parse trace spans to show tool routing, latency, token usage per step
  - Wire topology diagram to highlight active tools during trace playback
- **Priority:** Nice-to-have — the static traces are realistic and the Agent Chat tab provides the live agent demo

### R3. Platform Tab — System Tables / Operations Dashboard
- **Current state:** Platform links + federation data only
- **Roadmap originally called for:** System tables dashboard (cost, compute, query perf, audit), pipeline health monitoring, data freshness
- **Needed:** Backend queries to `system.billing.usage`, `system.compute.clusters`, etc. + dashboard tiles
- **Priority:** Low — this is Act 5 content (7 min) and can be demoed directly in the Databricks workspace

### R4. Databricks SQL Alerts — Real Alerting Infrastructure (NEW → BUILD)
- **Current state:** Alerts are narrative-only in the demo plan. No actual Databricks SQL Alerts exist.
- **The demo plan references alerts in three places:**
  1. Act 4 "Wow Moment 1" — Covenant breach detection (Titan Aerospace Interest Coverage drops below 2.5x threshold)
  2. Act 5 Lakeflow Jobs — Pipeline failure / covenant breach alerts (email/Slack notification)
  3. Act 4 Covenant Monitoring Agent — Automated headroom compression alerts after quarterly ingestion
- **Needed:**
  - **Alert 1: Covenant Breach Alert** — SQL Alert on `gold.covenant_compliance` that fires when any `compliance_status = 'Breach'` appears in the latest quarter. Notification: email + Slack webhook. This is the alert that "brought the Titan Aerospace breach to the analyst" in the demo narrative.
  - **Alert 2: Covenant Headroom Warning** — SQL Alert that fires when `headroom < 0.5` for any maintenance covenant. Early warning before breach. Notification: email.
  - **Alert 3: Extraction Confidence Alert** — SQL Alert on `gold.document_ingestion_log` (or bronze extraction tables) that fires when `extraction_confidence < 0.85` on any extracted KPI. Routes low-confidence extractions for human review.
  - **Alert 4: Pipeline Health Alert** — SQL Alert on `system.lakeflow.events` (or job run status) that fires on pipeline failure. Notification: email + Slack.
  - **Alert 5: High Risk Score Alert** — SQL Alert on `ml.credit_risk_predictions` that fires when any company scores above 0.75 risk probability after batch scoring. Notification: email.
  - Wire alerts to a Slack channel and/or email distribution list for the demo.
  - Show the alert history in the workspace during Act 5 (alert fired → notification sent → analyst triaged).
- **Priority:** **P1 — HIGH.** These alerts make the "proactive platform" narrative real. Without them, we're claiming the platform brought the breach to the analyst, but actually it's just a red row in a table. Real alerts = real proof point. Can be built entirely with SQL Alerts + `databricks.yml` bundle config.

---

## Not In Scope (Post-Demo)

- Skeleton loading states (shimmer placeholders)
- Data export (CSV/PDF)
- Remove `/api/debug` endpoint
- CORS lockdown (currently allows all origins)
