# Business Value: fi-research — Fixed Income Research Intelligence Platform

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Customer Pain: Siloed Workflows on Quant Research Teams](#2-customer-pain-siloed-workflows-on-quant-research-teams)
3. [Target Persona & Audience](#3-target-persona--audience)
4. [Sub-Industry Fit: Wealth & Asset Management / Alternative Investments](#4-sub-industry-fit-wealth--asset-management--alternative-investments)
5. [Demo Narrative & Story Arc](#5-demo-narrative--story-arc)
6. [The Four Use-Case Screens](#6-the-four-use-case-screens)
7. [Data Foundation & What Makes It Real](#7-data-foundation--what-makes-it-real)
8. [Databricks Platform Capabilities Demonstrated](#8-databricks-platform-capabilities-demonstrated)
9. [Concrete Business Outcomes](#9-concrete-business-outcomes)
10. [Competitive Differentiation](#10-competitive-differentiation)
11. [What This Demo Does Not Claim](#11-what-this-demo-does-not-claim)

---

## 1. Executive Summary

**fi-research** is a Databricks App (`fi-research-intel`) built for fixed income quant research teams at large asset managers. It demonstrates how Databricks unifies siloed research workflows — credit spread analysis, SEC filing ingestion, factor model experimentation, portfolio construction, and continuous strategy surveillance — into a single governed, AI-augmented platform.

The demo models a fixed-income research engagement for a large institutional asset manager and runs live at `https://fi-research-intel-7474659550336318.aws.databricksapps.com` against the demo workspace. All 48 Delta tables, 105 story-check assertions, MLflow experiments, Knowledge Assistant, and MAS supervisor agent are real deployed assets — not mocks.

The headline value proposition: **compress the per-issuer research cycle from ~2 weeks to minutes** while catching credit deterioration earlier — the NLP-augmented factor model (champion Sharpe **0.978** vs. the signal-free baseline) flags Boeing's slide **~2 quarters before** the IG→HY downgrade, alpha the spread-only baseline misses — by eliminating the manual handoffs, re-work, and institutional knowledge loss that plague quant teams operating across disconnected tools.

---

## 2. Customer Pain: Siloed Workflows on Quant Research Teams

Fixed income quant research teams at large asset managers typically operate across a fragmented stack:

| Pain Point | Manifestation |
|---|---|
| **Data silos** | Credit spreads live in one system, company filings in another, internal model results in a third. Analysts spend significant time on data assembly rather than analysis. |
| **No institutional memory** | Research findings, experiment configurations, and model decisions are stored in personal notebooks, email threads, or shared drives. When a researcher leaves or context switches, that knowledge is lost. New work starts from zero. |
| **Manual signal extraction** | Extracting tradeable signals from unstructured sources (SEC 8-K/10-K filings, FOMC minutes) requires bespoke scripts per analyst, with no standardized pipeline or audit trail. |
| **Disconnected model governance** | Factor model experiments are run locally or in ad-hoc notebooks. There is no systematic way to compare configurations, certify a champion, or trace a live portfolio decision back to a specific experiment run. |
| **Reactive portfolio surveillance** | Strategy breaches (tracking error drift, constraint violations, credit deterioration) are discovered after the fact, often through manual review of end-of-day reports rather than continuous monitoring. |
| **Construction opacity** | Portfolio construction logic is embedded in analyst-specific code. Explaining a construction decision to a PM, risk committee, or client requires manual reconstruction of the reasoning chain. |

The repo's `NEXT_STEPS.md` explicitly names the pain: *"Siloed workflows on quant research teams"* with data spanning credit spreads, company filings, and internal model results.

---

## 3. Target Persona & Audience

The demo is designed for a multi-persona audience within a fixed income asset management firm. Each of the four screens (`screens.ts`) defines explicit role bullets:

### Primary Personas

**Quantitative Researcher**
- Runs parameter sweeps across signal universes, lookback windows, and objectives
- Needs reproducible experiment tracking and a queryable record of prior findings
- Pain: re-running experiments already done by a colleague; no way to know what configurations have been tried

**Credit Analyst**
- Monitors issuer fundamentals, spread trajectories, and filing sentiment
- Needs early warning when an issuer's credit profile deteriorates
- Pain: manually reading 8-K filings and cross-referencing spread data in separate tools

**Portfolio Manager**
- Makes allocation and construction decisions across Indexing, Active FI, Target Date, and ESG strategies
- Needs decision-ready summaries with constraint satisfaction evidence and performance attribution
- Pain: waiting for analysts to compile reports; no real-time view of strategy health

**Risk Manager**
- Monitors cross-strategy exposure to duration drift, liquidity shifts, and concentration breaches
- Needs continuous surveillance with audit trail
- Pain: end-of-day batch reports; no automated escalation routing

**Research Director / Operations / Compliance**
- Needs governance over model certification, constraint monitoring, and escalation workflows
- Pain: no systematic maker-checker workflow; model decisions not traceable to governed data

### Secondary Audience (Demo Room)

The demo is positioned for **a large institutional asset manager** and is designed to resonate with both technical buyers (quant infrastructure, data engineering) and business buyers (head of fixed income research, CIO office).

---

## 4. Sub-Industry Fit: Wealth & Asset Management / Alternative Investments

This demo is tagged `wam_altinv` (Wealth & Asset Management / Alternative Investments). Within that sub-industry, it targets the **fixed income active management** segment, which includes:

- **Active Fixed Income** strategies (duration management, credit selection)
- **Index Replication** (sparse replication of Bloomberg US Agg)
- **Target Date Funds** (liability-driven, duration-matched)
- **ESG/Climate Overlay** strategies (exclusion screens, ESG-weighted construction)

The demo's four screens map directly to the workflow stages that differentiate alpha-generating FI managers:

1. Signal discovery (Alternative Signal Engine)
2. Research systematization (Research Accelerator)
3. Continuous risk monitoring (Strategy Sentinel)
4. Governed construction (Portfolio Construction Agent)

This is not a generic fintech demo. The data pipeline (`data/sql/`) includes real FRED macro data, real SEC EDGAR filings for 28 issuers across 4 FI sectors, real FOMC minutes, and a synthetic-but-realistic Boeing fallen-angel arc that mirrors a real 2024–2026 credit event sequence.

---

## 5. Demo Narrative & Story Arc

The demo is anchored to a single coherent credit story that runs across all four screens. This is not four independent demos — it is one narrative told from four angles.

### The Boeing Fallen-Angel Arc

The story is built around **Boeing (BA)** as the deteriorating credit and **Microsoft (MSFT)** as the stable control:

| Phase | Date | Event |
|---|---|---|
| **Door-plug incident** | 2024-Q1 | Boeing 737 MAX door-plug blowout; first negative sentiment signal in 8-K filings |
| **CreditWatch negative** | 2025-Q3 | Rating agency places Boeing on CreditWatch Negative; spread widening accelerates |
| **IG → HY downgrade** | 2026-06-03 (`DEMO_AS_OF`) | Boeing crosses the investment-grade boundary; active duration strategy breaches IG-only constraint |

This arc is not invented — it is grounded in real historical events (door-plug 2024-Q1, fallen-angel mechanics) with a synthetic forward extension to the demo date. The `data/README.md` notes: *"the historical event windows (door-plug 2024-Q1, fallen-angel 2025-Q3) are fixed literals tied to real history."*

### How the Narrative Flows Through the Screens

**Screen 3 (Alternative Signal Engine)** — *Discovery*: The NLP pipeline extracts deteriorating sentiment from Boeing's 8-K filings months before the spread blowout. The factor model with NLP signals enabled catches the event; without NLP, it misses it. Sharpe 0.978 (NLP on) vs. lower baseline (NLP off). The analyst can ask the Knowledge Assistant: *"What did Boeing's 8-K say about leverage?"* and get a cited answer (e.g., "6.1x vs 6.0x covenant threshold, p2").

**Screen 1 (Research Accelerator)** — *Systematization*: The 72-run MLflow experiment sweep (`altsig_factor_sweep`, experiment ID `4330284198004323`) shows which configurations are robust. The champion model (`fi_altsig_factor_model @Champion`, Sharpe 0.978, IG_plus_HY · 90d · blended · NLP-on) is certified in Unity Catalog. Research memory persists across the team — the next analyst starts warm.

**Screen 2 (Strategy Sentinel)** — *Breach Detection*: The Boeing downgrade triggers an active duration strategy breach (IG-only constraint violated). The MAS supervisor agent (`mas-188bcafe-endpoint`) runs a cascade: detect → constraint check → root-cause → evidence → recommend. An escalation memo is generated and routed through a maker-checker workflow backed by Lakebase.

**Screen 4 (Portfolio Construction Agent)** — *Resolution*: The PM defines a new construction problem in natural language. The agent chains through Define → Constrain → Solve → Validate → Explain, pulling governed inputs from Unity Catalog, running the optimizer, and producing a client-ready one-pager. The ESG screen toggle demonstrates how tightening constraints (bottom decile → bottom 2 deciles) re-runs the agent chain and updates the solution.

---

## 6. The Four Use-Case Screens

All four screens are marked `status: 'live'` in `screens.ts` and have real page components built.

### Screen 1: Research Accelerator (`/research`)

**Subtitle**: *Agent-driven research with persistent memory*

**What it shows**: A quant researcher defines signal experiments in natural language. The agent generates scenario grids and orchestrates parallel backtests. Results are stored in a queryable research memory (Lakebase-backed) so the team's institutional knowledge accumulates rather than evaporates.

**Key UI elements** (from `ResearchAcceleratorPage.tsx`):
- Recommendation banner showing the certified champion configuration with Sharpe, NLP lift, turnover, and information ratio
- "Explain this recommendation" toggle that surfaces an agent-generated narrative
- Research memory sidebar with full-text search across prior experiments
- Experiment grid showing the 72-run sweep with color-coded Sharpe scores
- Model metrics, lift-by-sector, and factor attribution cards
- Save-to-memory workflow backed by Lakebase (`/api/saved-experiments`)

**Databricks assets**: MLflow experiment `4330284198004323`, UC model `fi_altsig_factor_model @Champion`, Genie space, SQL Warehouse

**Role value**:
- *Quant Researcher*: Natural language experiment definition; agent generates scenario grids
- *Research Director*: Queryable memory surfaces prior findings and robust configurations
- *Portfolio Manager*: Decision-ready summaries with alpha-vs-turnover trade-offs

---

### Screen 2: Strategy Sentinel (`/sentinel`)

**Subtitle**: *Continuous portfolio surveillance across FI strategy types*

**What it shows**: Agent-driven monitoring across Indexing, Active FI, Target Date, and ESG strategies. The Boeing downgrade triggers a live breach alert. The MAS supervisor agent diagnoses the breach and generates an escalation memo. A maker-checker approval workflow (Lakebase-backed) routes the escalation.

**Key UI elements** (from `StrategySentinelPage.tsx`):
- Strategy cards showing live health status across all four strategy types
- Breach detail panel for the active duration strategy (Boeing IG-only violation)
- Boeing exposure table (position-level: holding ID, weight, par, market value, effective rating)
- Supervisor chat (`SupervisorChat.tsx`) with pre-seeded prompts for breach diagnosis
- Escalation memo with maker-checker approval buttons (Lakebase state machine)
- Stress test results

**Databricks assets**: MAS supervisor endpoint `mas-188bcafe-endpoint`, Genie space, consolidated dashboard `01f15fbda78819d9a3b72b809bd1803f`, SQL Warehouse

**Role value**:
- *Portfolio Manager*: Real-time alerts with AI-generated diagnostic commentary
- *Risk Manager*: Cross-strategy surveillance covering duration drift, liquidity, concentration
- *Operations/Compliance*: Automated constraint monitoring with audit trail and escalation routing

---

### Screen 3: Alternative Signal Engine (`/altsig`)

**Subtitle**: *NLP-driven signal extraction from unstructured data sources*

**What it shows**: Real SEC EDGAR filings (8-K, 10-K) and FOMC minutes for 28 issuers across 4 FI sectors are processed through an NLP pipeline. Sentiment z-scores and cross-source agreement metrics are extracted and validated against real FRED credit spreads and Treasury yields. The factor model lift from NLP signals is quantified and visualized.

**Key UI elements** (from `AltSignalEnginePage.tsx`):
- Recommendation banner for the certified champion configuration
- Research memory sidebar with full-text search
- Experiment grid (72 runs, color-coded by Sharpe)
- Model metrics card (R², RMSE by variant: baseline vs. AltSig)
- Lift-by-sector card (R² lift concentrates in Industrials — where Boeing lives)
- Factor attribution card
- Save-to-memory workflow

**Databricks assets**: MLflow experiment `4330284198004323`, UC model `fi_altsig_factor_model @Champion`, Genie space `FI Credit Signal Explorer`, SQL Warehouse

**Role value**:
- *Credit Analyst*: Ask questions across signals and source documents; get cited answers
- *Quant Researcher*: NLP-derived z-scores and cross-source agreement ready for factor model integration
- *Portfolio Manager*: Signal trajectories, alert watchlist, factor model impact (with vs. without NLP)

---

### Screen 4: Portfolio Construction Agent (`/construction`)

**Subtitle**: *Problem defined in natural language → agent builds, tests, and explains*

**What it shows**: A PM types a construction problem in plain English ("Build a Sparse Index Replication strategy for the Bloomberg US Agg.