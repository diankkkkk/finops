# Helix — AI-Native Financial Data Provider on Databricks

## Business Value Reference

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Customer Pain & Business Context](#customer-pain--business-context)
3. [Target Persona & Audience](#target-persona--audience)
4. [Sub-Industry Fit: FinTech Data Providers](#sub-industry-fit-fintech-data-providers)
5. [The Demo Narrative](#the-demo-narrative)
6. [Databricks Products in Play](#databricks-products-in-play)
7. [Business Value & Concrete Outcomes](#business-value--concrete-outcomes)
8. [What Is Real vs. Illustrative](#what-is-real-vs-illustrative)
9. [Demo Surfaces at a Glance](#demo-surfaces-at-a-glance)
10. [Positioning Guidance for SAs](#positioning-guidance-for-sas)

---

## Executive Summary

**Helix** is a fictional financial data provider — modeled on global market-data, index, and analytics vendors — built end-to-end on Databricks. It demonstrates what a modern data publisher's platform looks like when Databricks is the entire stack: governed data products in Unity Catalog, metric views as the single canonical definition of every measure, AI/BI Genie for natural-language access, Vector Search over unstructured research, embedded AI/BI dashboards, and a subscriber-facing web application on Databricks Apps with an AI assistant built in.

The central thesis: **a data provider that ships the same data through many channels — feeds, files, portals, marketplaces, AI agents — no longer needs a separate copy, a separate definition, or a separate entitlement layer for each channel.** One governed copy serves all of them, with the same metric definition resolving identically across Genie, dashboards, SQL, and external AI tools, and a complete audit trail for both data reads and AI-generated answers.

---

## Customer Pain & Business Context

Financial data providers — index vendors, market-data distributors, ratings agencies, research publishers — face a structural scaling problem as AI becomes a first-class distribution channel:

### The Four Failure Modes (as articulated in the demo)

| Failure Mode | Root Cause | Databricks Layer That Fixes It |
|---|---|---|
| **Inconsistent business definitions** — "YTD return" means three different things across three surfaces | No single governed measure; each consumer surface computes its own | **UC Metric Views** — define once, resolve identically everywhere |
| **Fragmented knowledge** — indexes, analyst notes, factor methodologies live in silos that AI can't reach across | No unified catalog; unstructured and structured data are separate | **Unity Catalog + Vector Search** — structured and unstructured in one governed catalog |
| **Governance disconnected from AI workflows** — entitlements applied at the API don't carry through to AI tools customers actually use | Per-channel permission enforcement; no catalog-native access control for AI | **Unity Catalog grants + Managed MCP** — same grants all the way through to the AI |
| **No lineage on AI outputs** — a customer asks AI a question; no one can trace which dataset, model, or version answered | AI chat history is separate from data access logs | **Lakebase + Unity Catalog audit** — AI turns and data reads in one queryable timeline |

### The Underlying Business Pain

A publisher today ships the same dataset through a portal, a data feed, a marketplace listing, and increasingly through AI agents and chatbots. Each channel has historically required:

- Its own copy of the data (or a bespoke API layer)
- Its own definition of each metric (drift is inevitable)
- Its own entitlement enforcement (a new AI client = a new permissions surface to maintain)
- Its own audit mechanism (or none at all)

The result: launching a new AI-native product capability requires an engineering project per dataset, per metric, per channel. Product velocity stalls. The move to AI doesn't compound.

---

## Target Persona & Audience

### Primary: Data Publisher Business & Product Executives

- **Chief Product Officers / VPs of Product** at index vendors, market-data distributors, research publishers, ratings agencies
- **Chief Data Officers** responsible for data governance and distribution strategy
- **Head of AI / Digital Transformation** leads evaluating how to make existing data products AI-addressable

### Secondary: FINS Solutions Architects

- SAs selling to FinTech data-provider accounts who need a working reference implementation to anchor the platform conversation

### Persona Framing in the Demo

The demo ships with three switchable subscriber personas (illustrative examples):
- An enterprise asset manager (default)
- A pension fund (asset-owner / fiduciary framing)
- A cross-asset macro fund

These personas demonstrate how the same governed platform serves different subscriber types with different entitlements and different AI-grounded answers — without separate data copies.

---

## Sub-Industry Fit: FinTech Data Providers

Helix sits squarely in the **fintech_data** sub-industry segment. The reference architecture it demonstrates is directly applicable to:

| Company Type | What They Recognize in Helix |
|---|---|
| **Index providers** (smart-beta, factor, ESG indexes) | Index Builder workflow; catalog-to-license pipeline; constituent distribution via Delta Sharing |
| **Market-data vendors** (equity, fixed income, macro) | Governed OHLCV + FRED data; metric views for spreads and returns; Genie for subscriber NL queries |
| **Research publishers** (analyst notes, ratings) | Vector Search over unstructured research; semantic search joined to structured price data |
| **ESG / climate data providers** | Factor and ESG enrichment; carbon intensity; ontology-mapped concepts |
| **Bank data / stress-testing vendors** | DFAST-style scenario data; bank financials; Genie space for capital questions |

---

## The Demo Narrative

The demo is structured as five beats, each building on the last, with a single thread: **every new product on the catalog is AI-addressable on day one, without the engineering team building one-off integrations per dataset, per metric, per index.**

### Beat 1 — Foundation: Data Explorer → Ontology → Metric Views (3 min)

The demo opens with the data layer: governed Unity Catalog tables covering equity prices, bond ETFs, FRED macro series, bank financials, stress scenarios, and analyst research. Each dataset is a certified data product with schema, lineage, and entitlements.

The ontology layer maps business concepts — *Total Return*, *OAS*, *Treasury Constant Maturity*, *Net Income* — to their physical implementations as Unity Catalog Metric Views. Six metric views are deployed: IG/HY OAS spreads, the 2s10s Treasury curve, the Fed Funds policy rate path, sector YTD total return, TTM dividend yield, and bank net income quarter-over-quarter.

**The governance point:** when a subscriber's AI agent asks "what's the YTD return," it resolves to the same `MEASURE()` call the SQL workbench uses and the same object the AI/BI dashboard renders. There is no sync step. The metric view *is* the definition.

### Beat 2 — Genie: Ask the Same Data in English (2 min)

Four curated AI/BI Genie spaces — Bond Risk, Equity Markets, Stress Testing & Capital, Research & Insights — are grounded on the same Unity Catalog tables and metric views from Beat 1. When Genie answers a question about IG-HY OAS spread, it writes SQL that resolves to `MEASURE(hy_minus_ig_bp)` from the `ig_hy_oas_spread` metric view — the same number the workbench returns.

**The governance point:** Genie isn't writing its own aggregation. It resolves to the governed metric view. If the credit team changes the calculation, Genie picks it up on the next ask. No retraining, no second copy of the definition.

### Beat 3 — Embedded AI: Intent → Action → Human Applies (2.5 min)

The equities screener demonstrates the "intent to proposal to confirmation" arc. A subscriber describes an investment intent in natural language ("defensive names that should hold up in a selloff"). The AI — running on a Claude foundation model via Databricks Model Serving — returns a structured action proposal: typed filter values the page knows how to consume, waiting for human confirmation before anything executes.

**The governance point:** the AI proposes; the human applies. Nothing runs without a click. The proposal is a typed object, not chat output — the same shape as a form submission, with parameters authored from natural language.

### Beat 4 — Index Builder: Scale the Publisher's Move to AI (2.5 min — the climax)

The Index Builder demonstrates the publisher-side workflow. A researcher describes an index methodology in one sentence. The AI fills in the setup — universe, signals, weighting, rebalance frequency, risk limits, benchmarks — as a structured action proposal. The researcher applies, reviews, and submits to an index committee. The index lands in the catalog with status "Submitted, awaiting approval."

**The business value point:** a sentence to a listed product in minutes, not months. Each new index is AI-addressable from day one. The same pattern applies to custom data bundles and scenario sets.

The demo also describes (as architecture talk track, not clicked) how a **Clean Room** pattern would keep the index methodology private while allowing constituent delivery, and how **Delta Sharing** distributes the index to subscribers who aren't on Databricks.

### Beat 5 — Open Distribution + Audit: The Closer (2 min)

The Connect AI surface shows how every governed surface — datasets, metric views, Genie spaces, Vector Search over research — is also reachable as a tool by a subscriber's own AI agent via Databricks managed MCP servers. The same Unity Catalog permissions that gate SQL access gate MCP tool calls.

The Audit surface shows AI turns from the dock (stored in Lakebase, Databricks' managed Postgres) alongside data-read events in one queryable timeline. If compliance asks "what did this client read this quarter, and what did they ask the AI about it?" — that's a query, not a project.

---

## Databricks Products in Play

| Databricks Product | Role in Helix |
|---|---|
| **Unity Catalog** | Governs all 17 tables, 6 metric views, Vector Search indexes; enforces entitlements for SQL, Genie, and MCP tool calls |
| **UC Metric Views** | Single canonical definition for OAS spreads, yield curve, policy rate, sector returns, dividend yield, bank net income; consumed identically by Genie, dashboards, SQL workbench, and AI dock |
| **AI/BI Genie** | Four curated natural-language workspaces (Bond Risk, Equity Markets, Stress Testing & Capital, Research & Insights) on the Genie Conversation API; curation (instructions, trusted SQL, joins) is visible in the demo |
| **AI/BI Dashboards** | Four certified dashboards embedded in the subscriber-facing app via the `/embed/dashboardsv3` iframe with viewer workspace SSO |
| **Mosaic Vector Search** | Delta-sync index over analyst research notes (hybrid search + managed reranker); unified search corpus index over companies, products, models, and research |
| **Databricks Apps** | Hosts the subscriber-facing Next.js application; app service principal handles all data access; no token management in the app |
| **Foundation Model APIs / Model Serving** | Claude foundation model powers the Ask Helix dock, all inline page agents (profiler, movers, factor lens, ESG lens, screener, index methodology), and the AI screener |
| **Lakebase** | Managed Postgres stores AI conversation history (dock turns with persona, page, latency, error state, timestamp); surfaces on the Audit page alongside data-read events |
| **Databricks Asset Bundles** | Manages the Unity Catalog schema and seed volume; idempotent install and teardown |
| **Serverless SQL Warehouse** | Executes all app SQL (metric view queries, screener queries, Genie-generated SQL) |
| **Delta Sharing** | Referenced in the architecture talk track as the distribution mechanism for index constituents and data bundles to non-Databricks subscribers |
| **Managed MCP** | Referenced on the Connect AI surface as the protocol by which a subscriber's own AI agent (Claude, ChatGPT, Copilot) reaches governed Helix data |

---

## Business Value & Concrete Outcomes

### For the Data Publisher

| Outcome | How Helix Demonstrates It |
|---|---|
| **One governed copy serves every channel** | The same Unity Catalog tables and metric views power the SQL workbench, Genie, AI/BI dashboards, the AI dock, and (architecturally) MCP tool calls — no per-channel copy |
| **New datasets are AI-addressable on day one** | Adding a table to a Genie space and a Vector Search index is the only integration step; no per-dataset AI engineering |
| **Metric definitions don't drift** | UC Metric Views are the definition; Genie resolves to `MEASURE()`, dashboards render from the same object, the workbench queries it directly |
| **Index team ships new products in hours, not quarters** | Index Builder demonstrates AI-assisted methodology authoring → catalog listing → committee approval in a single workflow |
| **Subscriber entitlements carry through to AI** | Unity Catalog grants gate what Genie can query, what Vector Search returns, and what MCP tools can call — change a grant, the AI's answers change on the next call |
| **AI audit trail satisfies fiduciary requirements** | Every AI turn is logged in Lakebase with persona, page, latency, and error state; queryable alongside data-read events |
| **Re-skinnable for any publisher brand** | The demo's brand, wordmark, and AI responses switch via a gear-menu control — the platform is the product, not the wrapper |

### For the Subscriber

| Outcome | How Helix Demonstrates It |
|---|---|
| **Natural-language access to governed data** | Genie spaces answer questions in English; the SQL Genie writes resolves to the same metric views the publisher certified |
| **AI-assisted workflow without loss of control** | Screener and index methodology proposals require human confirmation before execution |
| **Consistent numbers across every surface** | The same OAS spread, the same YTD return, the same net income figure — whether queried in SQL, asked in Genie, or shown in a dashboard |
| **Semantic search over unstructured research** | Vector Search finds relevant analyst notes and joins them back to structured price data ("what did research say, and how did the call play out?") |

---

## What Is Real vs. Illustrative

The demo is explicit about this distinction. SAs should be equally explicit with audiences.

### Real (live on the platform)

- Market data: S&P 500 daily prices for 503 names, 20 bond ETFs, 29 FRED macro series, quarterly financials for 25 US banks, earnings for 40 curated large-cap names — sourced from Yahoo Finance and FRED, refreshed before each demo
- Unity Catalog tables (17), metric views (6), Genie spaces (4), AI/BI dashboards (4), Vector Search indexes (2)
- AI model responses (Claude via Databricks Model Serving)
- Lakebase chat history (dock turns with full metadata)
- Live AI turns on the Audit page

### Illustrative (mocked or synthetic)

- Mid-cap fundamentals (~463 names), news events, analyst research note text, audit event rows, persona portfolios — all synthetic and fictitious
- Index Builder backtest chart, scorecard, and constituents — same numbers regardless of methodology input
- Saved screeners, submitted indexes, licenses — stored in the browser, not in Unity Catalog
- Clean Room flow, Delta Sharing to non-Databricks platforms — architecture talk track only, not clicked in the demo

---

## Demo Surfaces at a Glance

| Surface | Databricks Products | Demo Beat |
|---|---|---|
| Data Explorer | Unity Catalog, Serverless SQL | Beat 1 |
| Ontology + Metric Views | UC Metric Views, Unity Catalog | Beat 1 |
| SQL Workbench | Serverless SQL, UC Metric Views | Beat 1 (optional) |
| Genie (4 spaces) | AI/BI Genie, UC Metric Views, Unity Catalog | Beat 2 |
| Equities Screener + AI Screener | Foundation Model APIs, Databricks Apps | Beat 3 |
| Index Builder | Foundation Model APIs, Databricks Apps | Beat 4 |
| Indexes Catalog | Unity Catalog, Databricks Apps | Beat 4 |
| Connect AI | Managed MCP, Vector Search, AI/BI Genie | Beat 5 |
| Audit | Lakebase, Unity Catalog | Beat 5 |
| Ask Helix Dock | Foundation Model APIs, Lakebase | All beats |
| Markets / Companies / Assets | AI/BI Dashboards, Foundation Model APIs, Vector Search | Supporting |
| Research | Vector Search, Databricks Apps | Supporting |
| Products / Data Catalog | Unity Catalog, AI/BI Dashboards, AI/BI Genie | Supporting |

---

## Positioning Guidance for SAs

### What Is Genuinely Databricks-Differentiated for a Data Publisher

- **UC Metric Views as governed, queryable measures in the catalog itself** — not a semantic-layer add-on, not a BI tool feature. The measure is a first-class catalog object with lineage, certification, and `MEASURE()` syntax.
- **Managed MCP servers over Genie and Vector Search** — the publisher doesn't write connector code per dataset; the same UC permissions gate MCP tool calls.
- **Open Delta Sharing + Iceberg REST** — reach non-Databricks subscribers without forcing them onto Databricks.
- **Lakebase for AI chat history under the same governance as the data** — AI audit trail is a query, not a project.

### Where Parity Exists

- Marketplace listings, per-recipient sharing, general SQL access — these exist on competing platforms. The decision factor is whether the product team ships AI-native capabilities at platform velocity, or hires an engineer per dataset.

### The Framing That Resonates with Publisher Executives

> "Helix isn't something the publisher ships. It's the proof that when the platform owns the AI infrastructure, the wrapper around it comes together in days, not quarters. Your own product surfaces would replace this UI; the data, the metrics, the AI tools all stay."

The demo is explicitly positioned as a **reference implementation**, not a competitor to the publisher's flagship product. The audience should leave thinking "that's what we could build on top of Databricks," not "that's better than what we have."

---

*Demo owner: Amit Vaswani (FINS FE). Co-maintainer: Lucas de Paula. Originally built by Henry Hai. For install instructions, see the repository's setup documentation. For the full talk track, see the demo script. For slide content, see the slides document.*