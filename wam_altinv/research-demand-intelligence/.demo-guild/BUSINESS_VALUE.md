# Investment Research & Demand Intelligence — Business Value

## Executive Summary

Investment research, coverage, and asset-management teams sit on a goldmine — their firm's own executed client trading flow — but rarely convert it into forward signal. Demand shifts go unnoticed, cross-sell whitespace is invisible, research notes take hours to produce, and the underlying data is too sensitive to expose broadly. This demo shows how Databricks turns that proprietary flow data, combined with public SEC filings, into a governed, AI-powered research cockpit — delivering demand intelligence, ranked cross-sell opportunities, and citation-grounded research notes in a single workspace, with Unity Catalog governance enforced throughout.

---

## The Customer Pain

| Pain | Why It Persists Today |
|---|---|
| **Demand shifts go unnoticed** | Nobody is watching the firm's executed flow by asset class in near-real time, so rotations (e.g., into Rates, out of Equities) are spotted late or not at all |
| **Cross-sell whitespace is invisible** | No one systematically compares a client against its peers to identify which products it *should* be trading but isn't |
| **Research notes take hours** | Turning a 10-K or 10-Q into a house-style, citation-grounded first draft is manual, slow, and inconsistent across analysts |
| **Sensitive data creates access paralysis** | Client identities and desk entitlements make it risky to expose underlying tables broadly, so most people get nothing — the data sits unused |

---

## Target Persona and Audience

- **Primary:** Research analysts, coverage reps, and portfolio managers on the trading desk who need to act on demand signals and client flow
- **Secondary:** Sales leadership and relationship managers who need ranked cross-sell opportunities and ready-to-send outreach
- **Governance stakeholder:** Chief Data Officers and data/analytics leadership who need to demonstrate that AI outputs are grounded, auditable, and access-controlled
- **Demo audience:** Data and analytics leadership (CDO, VP Data), sales leadership, relationship managers

---

## Sub-Industry Fit: Wealth & Asset Management / Alternative Investments

This demo targets the **research and coverage desk** within wealth management, asset management, and alternative investment firms. The core differentiator is the firm's **own proprietary executed client flow** — a UDP-style star schema of trades, positions, and revenue across asset classes — which no external research tool can see. Layering Databricks AI on top of that proprietary spine, alongside public SEC filings, creates a competitive moat: the intelligence is grounded in data the firm already owns and that competitors cannot replicate.

---

## The Demo Narrative

The presenter opens the app and the workspace is already populated — the "ready before you log in" moment. A priority alert is waiting: a covenant headroom compression on a covered industrial name, coinciding with three consecutive net-sell sessions in client flow, with a draft research note and client alert already prepared. From there, the demo walks through three connected capabilities:

1. **Where demand is and where it is going** — the firm's executed flow, sliced by asset class, with a forward forecast curve
2. **What to do about it** — ranked cross-sell whitespace, scored against peer penetration, with a model-drafted outreach note
3. **The external augmentation layer** — SEC filings turned into AI coverage scorecards and citation-grounded research notes in one click

Every generative surface routes through a swappable model, and every data access is governed by Unity Catalog — the same platform, no data movement.

---

## Concrete, Measurable Outcomes

| Capability | What the Demo Delivers |
|---|---|
| **Demand Intelligence** | A rolling 90-day executed-flow window becomes per-asset-class traded notional, trade count, and trend vs. the prior window — "where demand is" |
| **Forward Demand Forecast** | `ai_forecast` (a Databricks AI Function called in governed SQL) produces a per-asset-class forward curve with lo/hi confidence bands — "where demand is going" |
| **Flow Concentration** | Breakdown by venue/region (`{catalog}.{schema}.DimExchange`) and client segment (`{catalog}.{schema}.DimAccount`) — who is driving demand and where it clears |
| **Cross-Sell Opportunities** | Every client is scored against peers: whitespace products, a propensity score, peer penetration %, and an estimated annual dollar opportunity — ranked and ready to act on |
| **Model-Drafted Outreach** | One click produces a model-written outreach note for the top cross-sell pick, grounded in the client's actual trading behavior |
| **Coverage Scorecard** | Real SEC 10-K/10-Q text becomes an AI coverage scorecard (management tone, guidance direction, top risk, investment thesis, leverage concern, filing sentiment) via `ai_query` and `ai_analyze_sentiment` — run as governed SQL across the full covered universe |
| **Citation-Grounded Findings** | Vector Search over filing chunks (indexed with `databricks-gte-large-en` embeddings) grounds every finding to an exact source paragraph (`doc_title ¶n`) — no unsourced LLM output |
| **One-Click Research Note** | A first-draft research note drops in seconds, not hours — grounded on cited findings, client flow, materiality flags, and the house style guide |
| **Brief Studio** | Generate a demand brief live and persist it as a governed artifact: markdown written to a Unity Catalog Volume and catalogued in a `brief_library` table — a managed, auditable library of desk intelligence |
| **Research Agent (Genie)** | Ask the flow star schema anything in plain English; get the answer, the generated SQL, and a result preview — no SQL skills required |
| **Governance** | Side-by-side entitled vs. business-side views: a full account table is row-filtered and PII-masked for un-entitled users — enforced by real Unity Catalog column-mask and row-filter functions, not application code |
| **Model-Agnostic Generation** | Every generative surface routes through any Model Serving endpoint (Claude Opus, Claude Sonnet, Claude Haiku, GPT-5, Llama 4, GPT-OSS) via AI Gateway; the selector lists only endpoints that are live and ready in the workspace |

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Unity Catalog** | Unified governance layer: medallion schema architecture, column masking, row-level filters, lineage, and audit across all data and AI assets |
| **Delta Lake** | The proprietary spine — executed client flow curated through a medallion architecture into a UDP-style star schema (fact and dimension tables) |
| **AI Functions** (`ai_query`, `ai_analyze_sentiment`, `ai_forecast`) | Batch AI at scale, called in governed SQL: coverage scorecards, cross-sell propensity scoring, and forward demand forecasting — no separate modeling pipeline |
| **Vector Search** | Semantic index over SEC filing chunks, enabling citation-grounded retrieval for research notes and company deep-dives |
| **Foundation Model APIs / Model Serving** | Live, model-routed generation for research notes, demand briefs, and outreach drafts — one governed interface for multiple model providers |
| **AI Gateway** | Unified auth, rate limits, and usage tracking across all model providers; the model is a swappable component without changing the application |
| **AI/BI Genie** | Natural-language analytics over the flow star schema — translates plain-English questions into governed SQL and returns answers with the exact query run |
| **Lakeflow Jobs (Serverless)** | Daily scheduled refresh that recomputes the client-flow signal, re-pins the hero alert, and pre-generates the "ready before you log in" artifacts — keeping the demo fresh without manual intervention |
| **Databricks Apps** | The research workspace itself — a React (Vite) + FastAPI application hosted on the Databricks platform, SSO-gated to workspace users, with dual Terminal and Intelligence views |
| **Databricks Asset Bundles** | Reproducible, environment-portable deployment: every environment-specific value is a bundle variable; moving workspaces is a configuration change, not a code change |
| **UC Volumes** | Governed artifact storage for Brief Studio — demand briefs are written as markdown files to a Unity Catalog Volume and catalogued in a `brief_library` table |

---

## Architecture Overview

```
Databricks Asset Bundle (reproducible deploy)
│
├── Unity Catalog (medallion, one catalog)
│     {catalog}.research_raw      volumes: filings, transcripts, style guides
│     {catalog}.research_bronze   parsed filing chunks + Vector Search index
│     {catalog}.research_silver   client-flow executions, client master
│     {catalog}.research_gold     covered universe, doc-intelligence, scorecards, alerts, notes
│     {catalog}.research_udp      flow star schema (FactTrades + dims), demand forecast,
│                                  cross-sell scorecard, brief library
│
├── Vector Search        delta-sync index over filing chunks (gte-large-en embeddings)
├── AI Functions         ai_query · ai_analyze_sentiment · ai_forecast (batch, in SQL)
├── Model Serving / AI Gateway   allowlisted chat endpoints, live-probed for READY
├── AI/BI Genie          natural-language space over the flow star schema
├── Databricks App       React (Vite) + FastAPI — dual Terminal | Intelligence views
└── Lakeflow Jobs        daily refresh + on-demand full reset (serverless)
```

The data is fully synthetic (no real client data); real SEC 10-K/10-Q filings are downloaded live from EDGAR and indexed in Vector Search. The app is white-label ready: the brand name, catalog, warehouse, and Genie space are all bundle variables — rebranding for a specific customer requires no code changes.

---

## Why This Matters to the Business

**The proprietary moat argument:** The firm's executed client flow is data that no external research vendor, no Bloomberg terminal, and no SaaS analytics tool can see. Databricks is the only platform that can govern, process, and apply AI to that data without moving it — keeping it inside the firm's security perimeter while making it actionable for the front office.

**The speed argument:** A first-draft research note that previously took hours now takes seconds. A demand brief that required a data team request is generated live, on demand, and saved as a governed artifact. The "ready before you log in" alert means the analyst walks in to a pre-populated workspace, not a blank screen.

**The governance argument:** The same Unity Catalog layer that governs the data also governs the AI outputs — every generated claim links back to a source paragraph, every model call routes through AI Gateway with unified auth and usage tracking, and every data access is auditable. This is the answer to the CDO's question: "How do we let the front office use AI without losing control of the data?"

**The platform consolidation argument:** Research notes, demand forecasting, cross-sell scoring, natural-language analytics, and governed data access all run on one platform, on the same data, without data movement. The alternative is a fragmented stack of point solutions, each with its own governance gap.

---

## Setup and Reusability

The demo is deployed via a **Databricks Asset Bundle** and is fully idempotent — safe to set up, tear down, and reset between dry runs. A daily serverless job keeps the "hero" alert and flow signal fresh so the demo is always presentation-ready. The white-label brand name, catalog, warehouse, and Genie space are all bundle variables, making the demo portable to any customer workspace with a configuration change.

**Contact:** Ray Rosalez (`ray.rosalez@databricks.com`), Databricks Field Engineering.