"use client";

import { useCallback, useEffect, useState } from "react";
import Image from "next/image";
import { X } from "lucide-react";
import { BrandedText } from "@/components/helix/branded-text";

/**
 * "Why Databricks" badge + modal — adapted from the cre-demo `AiBadge`
 * pattern. Place a `<WhyDatabricks sectionId="..." />` near the top of a
 * page or section. Clicking opens a modal explaining what Databricks tech
 * powers the surface and why it matters to the subscriber/publisher.
 *
 * Add a new explainer by appending to `EXPLAINERS` below and referencing
 * its key as `sectionId`.
 */

type Explainer = {
  title: string;
  /** 1-sentence value statement displayed in the BUSINESS VALUE block. */
  value: string;
  /** 2-3 sentence explanation of what's happening under the hood. */
  what: string;
  /** Bullet list of Databricks components powering this surface. */
  databricks: { component: string; description: string }[];
};

const EXPLAINERS: Record<string, Explainer> = {
  "home": {
    title: "A subscriber's home, generated for each subscriber",
    value:
      "Every Helix subscriber's landing page is a personalized, real-time signal inbox — not a marketing brochure. Today's research drops, factor shifts, ESG flags, watchlist moves — all pre-prioritized for the person logged in. Helix doesn't build per-customer UIs; the platform composes them per request.",
    what:
      "The active persona is read from the topbar; the same JSON the dock sends to the MAS also drives this page. KPIs, signals, watchlist, 'worth your time' tiles, and the AI-curated tag are all derived from (a) the persona's entitlements + focus areas in Unity Catalog, (b) the data products they subscribe to, and (c) the active rules + workflow templates a publisher (Helix) registers. Switch personas via the gear and the entire page recomposes.",
    databricks: [
      { component: "Unity Catalog",              description: "Persona entitlements are stored as governance grants; the page filters every section through them per render." },
      { component: "Foundation Models API",       description: "Claude Sonnet generates the 'what's worth your time' synthesis per persona, on demand." },
      { component: "Multi-Agent Supervisor",      description: "The Helix AI dock on the right shares persona context with this page — same brain, two surfaces." },
      { component: "Streaming Tables / Lakeflow", description: "Today's signals feed (earnings, spreads, factor moves) is the surface form of a streaming table per data product, materialized as alerts." },
      { component: "Per-recipient billing + audit", description: "Every signal click is logged in system.access.audit — both subscriber engagement (for Helix) and a defensible audit trail (for the subscriber)." },
    ],
  },
  "companies-catalog": {
    title: "Helix data + Helix AI, in the same surface the customer's analyst already uses",
    value:
      "The 'app side' of Helix isn't a third-party dashboard. The same governed products are consumed inside the customer's app, with embedded AI agents that pre-synthesize the view. No per-customer build; Helix ships the agent panel once and it adapts per persona.",
    what:
      "This page reads `equity_universe_enriched` via the Statement Execution API; the AI agent cards at the top (Profiler, Movers, Next Steps) call the helix-ai-supervisor MAS for the active subscriber's view of the catalog. Persona context, page payload, and grounding all flow through the same proxy as the dock.",
    databricks: [
      { component: "Statement Execution API",       description: "Powers the company table — same SQL warehouse the analyst uses, no separate data path." },
      { component: "Multi-Agent Supervisor (MAS)",    description: "Each AI agent card is a named specialist call against helix-ai-supervisor; persona + page context are passed in the system prompt." },
      { component: "Unity Catalog tags + lineage",   description: "Every column displayed traces back to a governed UC table; same grants as raw SQL access." },
      { component: "Foundation Models API",          description: "Claude Sonnet underneath each agent — streamed responses, no custom model hosting on the publisher side." },
    ],
  },
  "company-detail": {
    title: "A team of specialist agents working alongside the analyst",
    value:
      "Profiler, Factor Lens, ESG Lens, Research Link, Peer Comp, Holdings, Next Steps — each card is a named AI specialist that runs on the data the subscriber already has access to. Same brain (MAS), different jobs. Each one is one prompt away from being added by a publisher; no model engineering required.",
    what:
      "This page renders static company facts from `equity_universe_enriched` + corporate actions + news_events + earnings_calendar + report_ticker_mentions. Each agent card calls the helix-ai-supervisor MAS with: (a) the active subscriber's persona context, (b) the company's payload, and (c) the agent's specific task instruction. Streaming output renders inline. The dock on the right is the same brain — switching there continues the conversation across the same context.",
    databricks: [
      { component: "MAS over 4 Genie + 1 KA",         description: "Each agent card is one MAS call; specialist routing happens inside the supervisor if the question is data-values vs synthesis vs cross-reference." },
      { component: "Foundation Models API",            description: "Claude Sonnet generates each agent's output. Streamed via OpenAI-compatible Responses API on Databricks Model Serving." },
      { component: "OBO authentication",              description: "Every tool call (Genie SQL, KA retrieval) enforces the subscriber's Unity Catalog grants — agents physically cannot answer about data the user can't see." },
      { component: "report_ticker_mentions table",    description: "Many-to-many UC table joins the 50 analyst notes to the equity universe — the Research Link agent reads it once + writes a cited synthesis." },
      { component: "news_events + earnings_calendar", description: "Synthetic real-time signal tables surface inside the Movers agent's tile — same pattern would apply with a real streaming feed in production." },
    ],
  },
  "products-catalog": {
    title: "Maximum reach, minimum engineering",
    value:
      "Helix publishes data once and reaches customers on every major data platform — Databricks, Snowflake, BigQuery, AWS, on-prem. Every consumption surface (SQL, dashboards, AI agents, semantic search) is platform-native, so the engineering org focuses on data quality, not on building integrations.",
    what:
      "Each product on this page maps to a Unity Catalog table stored in open table format (Delta with UniForm metadata, also readable as Iceberg). The same table is queryable via the Statement Execution API, askable via a Genie space, searchable via Vector Search, callable from agents via the managed MCP servers, and listable on cross-cloud marketplaces via open sharing protocols.",
    databricks: [
      { component: "Unity Catalog",       description: "Governs every product with row/column policy, lineage, and per-grant audit — one governance model spans every consumption surface." },
      { component: "Open Table Format (Delta + UniForm / Iceberg)", description: "UniForm writes Iceberg-compatible metadata alongside Delta, so the same files are readable by Iceberg engines without copy or conversion." },
      { component: "Cross-cloud marketplaces", description: "Listable on Databricks Marketplace, Snowflake Marketplace, AWS Data Exchange, and GCP Analytics Hub from one open-format source — no per-marketplace data pipeline." },
      { component: "Open sharing protocols", description: "Delta Sharing + Iceberg REST catalog let customers on Snowflake, BigQuery, or on-prem read the same dataset with no Databricks account." },
      { component: "Genie · Vector Search · UC Functions", description: "Vector Search + UC Functions expose every product as MCP-callable agent tools. Genie spaces are NL→SQL surfaces (consumed via Conversation API or in-app UI — not MCP for built-on)." },
    ],
  },
  "product-detail": {
    title: "One product, six consumption surfaces — no per-surface build",
    value:
      "Helix writes the data once. Customers consume it the way that fits their workflow: technical teams via SQL, analysts via dashboards or natural-language Genie, AI engineers via MCP tools and semantic search, ETL pipelines via open sharing. Every surface ships with the platform — Helix doesn't build (or maintain) any of them.",
    what:
      "This product is a governed open-format (Delta with UniForm / Iceberg) table in Unity Catalog. The tabs above are not custom builds — Schema/Ontology document it, Dashboard embeds a published AI/BI dashboard via a plain /embed iframe (viewer SSO), Query runs ad-hoc SQL via the Statement Execution API, Semantic search hits a Vector Search index, Ask opens the Genie space, and Related products are joined via declared keys for the Data Bundle Builder.",
    databricks: [
      { component: "Statement Execution API",  description: "Sub-second SQL with autocomplete fed straight from UC schemas." },
      { component: "AI/BI Dashboards",          description: "Drag-and-drop authored in Databricks, published once and embedded here via a plain /embed iframe authenticated by the viewer's workspace SSO." },
      { component: "Genie Spaces",              description: "Natural-language Q&A grounded on this product and its joinable siblings." },
      { component: "Vector Search",             description: "Semantic retrieval over unstructured text products — managed index, no embedding pipeline to maintain." },
      { component: "Unity Catalog Functions",   description: "SQL UDFs wrapping the VS index become callable as MCP tools — same governance as SQL access." },
    ],
  },
  "portfolios": {
    title: "Run the publisher's models on your own portfolio — when you choose to share it",
    value:
      "Subscribers can bring their own holdings into the platform and run the publisher's analytics against them — factor exposures, ESG / climate, and the proprietary risk models from the catalog. It's a standard, governed capability, not a bespoke integration: the subscriber decides whether to share their portfolio at all, and exactly which columns. Nothing is copied or uploaded behind their back — the publisher only ever sees what the subscriber chooses to share, and the book stays governed under the subscriber's own Unity Catalog.",
    what:
      "When a subscriber opts to share, their portfolio table is made available to the analysis through a governed share; the publisher's metric-view enrichment and analytical models run against it on the same serverless warehouse, and results land back in the subscriber's catalog. The factor / ESG / climate definitions are the same governed objects that power Genie, the screener, and the daily index calc, so the numbers on their book match the publisher's published values. If they don't share, the page just shows a sample book.",
    databricks: [
      { component: "Unity Catalog",              description: "Governs the shared data and who can see what — the subscriber controls the grant and can revoke it, and every access is audited. Their holdings stay under their own UC." },
      { component: "Delta Sharing",              description: "The open, opt-in mechanism for bringing a portfolio into the analysis (or returning results) without copying it — works whether the subscriber is on Databricks, Snowflake, BigQuery, or Spark." },
      { component: "Model Serving",              description: "The publisher's analytical models (risk, factor, ESG / climate) applied to the shared holdings via a governed endpoint — the same models offered in the catalog, now run against the subscriber's book." },
      { component: "Unity Catalog metric views", description: "Consistent factor / ESG / climate definitions, so the enrichment on the subscriber's book matches every other Helix surface. No drift." },
    ],
  },
  "index-builder-intent": {
    title: "Natural-language intent → structured index methodology",
    value:
      "A PM types one sentence; the app returns a fully-specified index methodology (universe, factors, weights, constraints, rebalance) that's ready to score. The factor library + parsing is shared across every customer using the tool — Helix builds it once, every customer benefits.",
    what:
      "The typed prompt is sent to a Databricks-hosted LLM endpoint (Foundation Models or a fine-tuned model on Mosaic AI). The model receives the factor library schema as context and returns structured JSON: factors, weights, universe, constraints. The page consumes that JSON and pre-populates the Methodology card.",
    databricks: [
      { component: "Mosaic AI Model Serving",   description: "Hosts the LLM that parses NL intent. Pay-per-token, serverless — no infra to run." },
      { component: "Foundation Model APIs",      description: "Out-of-the-box access to Claude / Llama / DBRX without managing model weights or GPUs." },
      { component: "Unity Catalog Functions",    description: "Each factor in the library is a registered UC function with parameters + return type — the LLM gets a typed contract, not free-text." },
      { component: "AI Gateway",                 description: "Per-customer rate limits + audit on the LLM endpoint; the same endpoint serves every tenant safely." },
    ],
  },
  "index-builder-methodology": {
    title: "Factor weights backed by a governed catalog of signals",
    value:
      "Every factor (Quality, Low Vol, Momentum, Value, etc.) is a single source-of-truth definition in Unity Catalog. The PM picks weights; the system reads from the same factor tables that drive Helix's commercial indices. No copy-paste of methodologies between teams.",
    what:
      "Factors are stored as Unity Catalog metric views with formal definitions (e.g., Quality = composite z-score of ROE + Debt/Equity + Earnings Variability). The Methodology screen reads these definitions live so the on-screen text matches what will actually be computed in Step 3.",
    databricks: [
      { component: "Unity Catalog metric views", description: "Factor formulas as governed objects. Every metric has a single canonical SQL definition that all downstream consumers (Genie, dashboards, this app) read from." },
      { component: "Delta Lake",                 description: "Factor input tables (fundamentals, prices) are Delta tables with time-travel — backtest reproducibility is baked in." },
      { component: "Unity Catalog tags",          description: "Factor tables tagged with provenance, refresh cadence, methodology owner. The PM can see who built what without leaving the page." },
    ],
  },
  "index-builder-constituents": {
    title: "Score 503 constituents × 3 factors in seconds, governed",
    value:
      "Photon compute hits 1,500 (constituents × factors) cells of computation on serverless SQL warehouses in under 2 seconds. Same warehouse, same data, same governance the publisher's quant team uses internally — no separate compute environment for the customer-facing tool.",
    what:
      "When the PM confirms the methodology, the app submits a parameterized SQL query to a serverless warehouse via the Statement Execution API. Photon executes vectorized scoring across the chosen universe's constituents and returns ranked rows. Row-level annotations (e.g., the amber outlier tooltip) are written back to a session-scoped Delta table.",
    databricks: [
      { component: "Photon",                      description: "Vectorized C++ engine — 5-10x faster than open-source Spark on the same SQL. Constituent scoring runs in 1-2s instead of 15-20s." },
      { component: "Serverless SQL warehouses",   description: "Auto-scale to handle 100 PMs scoring 100 indices simultaneously. No idle cost; pay per query." },
      { component: "Statement Execution API",     description: "REST endpoint the Databricks App calls — SQL in, JSON rows out. The same API any external system can hit." },
      { component: "Unity Catalog row filters",   description: "If a customer-side variant is being scored, row-level policy ensures only entitled constituents are visible." },
    ],
  },
  "index-builder-backtest": {
    title: "Clean Rooms — both sides keep their IP",
    value:
      "The customer brings their existing book; Helix brings the factor data. Neither side ever sees the other's raw inputs — only the join output (tracking error, sector overlap, add/remove lists) flows back. Without Clean Rooms, you'd have to expose factor scores (Helix loses the moat) OR refuse the comparison (the self-serve premise dies).",
    what:
      "When the customer clicks 'Connect your holdings via Clean Room,' a managed Delta-Sharing-backed Clean Room is established between the customer's workspace and the publisher's workspace. Both sides contribute tables (holdings + factor scores); pre-approved aggregation queries run; only the aggregated outputs leave. The compute happens in a sealed environment neither party can SELECT from.",
    databricks: [
      { component: "Databricks Clean Rooms",     description: "Multi-cloud, multi-party data collaboration with cryptographic guarantees. No copy of either party's raw data is created." },
      { component: "Delta Sharing",              description: "The Clean Room is initialized with one Delta share per participant. Open protocol — the customer doesn't need to be on Databricks." },
      { component: "Approved queries",           description: "Both parties review and approve which aggregation queries can run BEFORE any data joins. Audit trail per query." },
      { component: "Photon + serverless",        description: "Backtest math (15 years × 4 indices × daily returns) runs in seconds inside the Clean Room without either side renting a cluster." },
    ],
  },
  "index-builder-factor-lab": {
    title: "Side-by-side variant comparison — minutes, not weeks",
    value:
      "A PM can stage 4 variants of an index (add Momentum, swap Low Vol for Value, add a Dividend Growth screen) and compare them side-by-side in seconds. Without serverless + cached metric views this would be a week of quant work per variant; here it's a click. That's the difference between exploring 4 hypotheses per quarter and exploring 40.",
    what:
      "Each variant is a parameterized re-run of the same methodology pipeline — different factor weights, different constraint values. Cached intermediate Delta tables (constituent factor scores, returns) mean each variant only re-runs the optimization + backtest steps, not the full feature engineering.",
    databricks: [
      { component: "Delta Lake caching",          description: "Intermediate factor scores cached as Delta tables. The 4 variants share the same scored constituents — only the weighting + optimization rerun." },
      { component: "Serverless SQL",              description: "Spin-up cost = 0; the 4 variant backtests run in parallel as 4 separate queries on the same warehouse." },
      { component: "Unity Catalog metric views",   description: "Variants reuse the same factor definitions — there's no risk that Variant A and Base accidentally use different Quality formulas." },
      { component: "MLflow (optional)",            description: "If the customer wants to track variant runs as experiments, each can be logged with its parameters + results — same MLflow that the quant team uses internally." },
    ],
  },
  "assets-screener": {
    title: "Sub-second factor screening — serverless SQL read path, UC for saved artifacts",
    value:
      "Filter changes hit a low-latency Databricks SQL Serverless warehouse reading directly from the same Delta table that Genie, daily index calc, and AI/BI dashboards already read. No data duplication, no per-surface drift. Saved screens themselves live in UC because they're shareable artifacts — MCP-callable, Delta-shareable, audited. The screener is a thin UI over the same governed factor scores everything else uses. (Clean Rooms aren't required here — filter criteria aren't sensitive IP; the heavy IP boundary kicks in on Index Builder + Portfolios.)",
    what:
      "Each filter change is a small analytical query against equity_universe_enriched — high concurrency, low-latency target. Serverless SQL + Photon serve that read path. When a user saves a screen, the configuration writes to a UC table (small Delta) so other consumers (Genie, MCP tools, downstream agents) can read it as a governed object.",
    databricks: [
      { component: "Databricks SQL Serverless",     description: "Low-latency, high-concurrency analytical queries on Delta tables — built for exactly this: many users filtering many times per second against a governed read-only feed, with no warehouse to keep warm." },
      { component: "Photon",                        description: "Vectorized C++ execution underneath the warehouse. Filter 500 stocks × ~15 columns in well under a second; scales to a far larger global universe on the same plane." },
      { component: "Unity Catalog metric views",    description: "Quality / Momentum / Value / Low Vol formulas live as governed metric views. Screener, Genie, daily index calc all read the same definition; no drift." },
      { component: "Unity Catalog (saved screens)", description: "Saved screens live as UC objects, not Lakebase rows. That's because a screen IS a shareable artifact — Delta-shareable to a colleague, MCP-callable from in-workspace agents, audited in system.access.audit." },
      { component: "Managed MCP",                   description: "Each saved screen is callable as an MCP tool by in-workspace agents (notebook agents, the Helix dock). External MCP clients land as the platform's OAuth surface supports them." },
    ],
  },
  "indexes-catalog": {
    title: "Custom indexes are just datasets — with AUM-based licensing",
    value:
      "Once an index is approved, distribution is free. The same Delta Sharing + Iceberg REST pipes that ship datasets to every cloud also ship the index. No per-customer ETL, no per-recipient pipeline, no licensing engineering. The recurring revenue comes from AUM tracking the index, not from operating the feed.",
    what:
      "A published index is a Delta table with daily-computed constituents + weights + level, plus a methodology document in a UC volume. Subscribers consume it like any other Helix dataset — same SQL warehouse, same Genie space pattern, same MCP exposure. The Clean Room governs which factor data the index is allowed to reference; the index publisher controls who has the license to compute it daily.",
    databricks: [
      { component: "Delta Lake + UniForm",          description: "Daily-rebalanced index lives as a Delta table with Iceberg metadata — readable by every consumption surface (SQL, Genie, MCP, marketplace listings)." },
      { component: "Delta Sharing",                 description: "Each licensee gets a per-recipient share targeting their catalog. License terms (AUM-based fees) tracked separately; the data plane is identical." },
      { component: "Unity Catalog tags",            description: "Indexes tagged with methodology version + approval date + AUM tier — same governance objects that drive dataset entitlements." },
      { component: "Clean Rooms",                   description: "The factor data the index references stays on the publisher's side. Without an ongoing license to the factor feed, the index cannot be calculated daily — that's the structural lock-in." },
    ],
  },
  "bundle-builder": {
    title: "Tailored products + tailored pricing — at scale",
    value:
      "Every customer gets exactly the slice they need (columns, universe, refresh cadence) at a price calibrated to their usage. Helix builds custom bundles as configuration, not engineering — so the 1,000th bundle takes the same effort as the 1st.",
    what:
      "When a customer assembles a bundle, Helix creates one SQL view per product slice on the publisher's workspace and serves those views via an open sharing protocol targeting the customer's catalog. The customer sees the new share within minutes — no per-customer pipeline, no data duplication, no storage cost — and they can be on any catalog (Databricks, Snowflake, BigQuery, on-prem).",
    databricks: [
      { component: "Open sharing protocols", description: "Per-recipient share targets the customer's catalog. Delta Sharing + Iceberg REST mean non-Databricks customers (Snowflake, BigQuery, Polars, Spark) read natively without a Databricks account." },
      { component: "SQL Views over open tables", description: "Column/row projections over Iceberg-compatible tables materialize on read — zero storage, zero refresh job. Source tables drive freshness." },
      { component: "Unity Catalog",     description: "Permissions inherited from the share. Customer never sees products outside their bundle." },
      { component: "Per-recipient billing", description: "Each share is its own metered surface — usage tracks back to the customer for invoicing, supporting flexible pricing per contract." },
    ],
  },
  "connect-ai": {
    title: "Every dataset is agent-ready, with zero per-tool engineering",
    value:
      "Helix's data lands in every workspace AI workflow — the Helix dock, Databricks notebook agents, LangChain/LangGraph runtimes — without shipping a single connector. Add a new dataset, get a new MCP tool automatically. External MCP clients (Claude Desktop, Cursor) become reachable as Databricks Apps' OAuth surface adopts Dynamic Client Registration; the tools are already there.",
    what:
      "The Databricks workspace serves Vector Search indexes and registered Unity Catalog functions as managed MCP endpoints. In-workspace agents (Databricks notebook agents, the Helix dock, LangChain/LangGraph runtimes) call these tools today; every call is enforced by the same UC grants as SQL access. Genie spaces are NOT managed MCP endpoints for Built-on Databricks — they're consumed through the publisher's own UI (the /genie page in this app) via the Genie Conversation API.",
    databricks: [
      { component: "Vector Search MCP Server",  description: "One managed endpoint per VS index — semantic retrieval over unstructured products available as an agent tool." },
      { component: "UC Functions MCP Server",   description: "Exposes every governed SQL function automatically — wrap a UDF over a view or model, get an MCP tool with no extra deployment." },
      { component: "Genie Conversation API",    description: "Genie spaces aren't a managed MCP surface for built-on — they're consumed through the publisher's own UI via the REST Conversation API (see /genie page)." },
      { component: "Unity Catalog grants",      description: "The same row/column policy that governs SQL access also gates MCP tool calls. No separate access-control surface to maintain." },
      { component: "OAuth (OBO / M2M)",         description: "Per-user OBO when consumed in a Databricks App; Service Principal credentials for headless agents. No PATs in agent config." },
    ],
  },
  "ontology": {
    title: "Definitions + governed computations — one source of truth",
    value:
      "Data providers normally ship a PDF data dictionary plus their own internal SQL for every metric. Two problems collapse into one: the dictionary drifts from the table, and every subscriber team re-derives \"YTD return\" or \"Tier 1 ratio\" in their own SQL flavor. Helix ships both layers as governed Unity Catalog objects — concepts with FIBO/GICS/ISO mappings *and* UC Metric Views that operationalize them — so the same definition powers Genie answers, AI/BI tiles, and a subscriber's own SQL.",
    what:
      "Three co-governed layers. (1) A Delta table (`ontology_concepts`) holds the concept graph: IDs, definitions, broader/narrower relations, standard mappings, synonyms. (2) Unity Catalog tags on the data columns point to those concept IDs (`helix.concept_id=GICS_SECTOR`). (3) UC Metric Views declare measures + dimensions on top of the raw tables and are UC-tagged to the concept they implement, so Genie, AI/BI, and SQL all resolve to the same canonical computation.",
    databricks: [
      { component: "Delta table (`ontology_concepts`)", description: "The concept graph — IDs, definitions, broader/narrower relations, standard references — as a governed UC table. Queryable, versioned, lineage-tracked like any other Helix product." },
      { component: "Unity Catalog Metric Views", description: "Declarative YAML measures + dimensions over the raw tables. Genie spaces and AI/BI dashboards consume them directly, so \"YTD return\" computes the same way everywhere. UC-tagged to the ontology concept they implement." },
      { component: "Unity Catalog tags",       description: "Concept IDs attached to columns and to metric views — same governance plane links definitions, data, and computations." },
      { component: "Catalog comments",         description: "Column-level definitions and synonyms surface in the Schema and Ontology tabs without a separate documentation system." },
      { component: "Lineage",                  description: "Auto-computed across concept → metric view → raw tables → downstream answer. Subscribers can trace any number back to its definition." },
      { component: "Tag policies + audit",     description: "Governance over who can apply or remove tags; every read flows into `system.access.audit` — same plane as the data." },
    ],
  },
  "models-catalog": {
    title: "Monetize methodology without giving it away",
    value:
      "Helix's proprietary models (Climate VaR, factor risk, ESG scoring) are the core IP. Listing them as data on a marketplace would hand the weights to every subscriber. Listing them as a *service* with per-invocation billing preserves the IP, scales revenue with usage, and reaches subscribers whose portfolio data is too sensitive to ship to Helix in the first place.",
    what:
      "For low-stakes runs, subscribers POST a small JSON payload to the Helix model API. For production scale, Helix provisions a private compute environment per subscriber — the subscriber shares their portfolio table in via open sharing protocols, the model runs against it, and the output rows are released back per the SLA. Neither side bulk-exfiltrates the other's data.",
    databricks: [
      { component: "Model Serving",         description: "Hosts the model behind a low-latency endpoint for the try-with-JSON flow." },
      { component: "Clean Rooms",           description: "Private joint compute for production runs. Same platform pattern Mastercard uses publicly for transaction-insights products." },
      { component: "Open sharing protocols", description: "Subscriber's portfolio reaches the room as a share, not a copy. No egress, no duplication. Works whether the subscriber is on Databricks, Snowflake, BigQuery, or storing their data on-prem." },
      { component: "Unity Catalog",         description: "Output rows land in the subscriber's UC; the SLA governs which columns can cross back." },
      { component: "Per-invocation audit",  description: "Every call logged: inputs row count, outputs row count, latency, billing record." },
    ],
  },
  "tab-schema": {
    title: "Schema documented at the catalog layer",
    value:
      "Subscribers see the product's structure exactly as it lives in production — column names, types, descriptions, PII flags. Helix doesn't maintain a separate data dictionary that drifts from the table; the catalog is the dictionary.",
    what:
      "Unity Catalog stores comments, tags, and column-level metadata directly on the table. The Schema tab reads this metadata at render time, so any change in the catalog propagates to the docs immediately.",
    databricks: [
      { component: "Unity Catalog",       description: "Column-level metadata (descriptions, tags, sensitivity classifications) stored alongside the table itself." },
      { component: "Lineage",             description: "Upstream/downstream lineage auto-computed across SQL views, dashboards, and Genie queries — visible per column." },
      { component: "Tagging & masking",   description: "PII-tagged columns can be auto-masked per role; Schema documentation surfaces the tag so subscribers know what's restricted." },
    ],
  },
  "tab-ontology": {
    title: "Standards-mapped concepts plus the metrics that compute them",
    value:
      "Two things subscribers normally have to rebuild themselves: aligning every column to their internal data model, and re-deriving the provider's metrics in their own SQL. Helix ships each concept tagged to FIBO, GICS, ISO, SEC *and* surfaces the UC Metric Views that operationalize them — so a subscriber's pipeline auto-aligns and gets the same numbers Helix's Genie answers with.",
    what:
      "Each concept carries a standardRef linking to an authoritative body (FIBO class URI, GICS code, ISO 8601, etc.) stored as Unity Catalog tags on the underlying columns. When a concept has a certified computation, a UC Metric View — declarative measures + dimensions — implements it and is UC-tagged back to the concept. Genie, AI/BI, and SQL clients all resolve to the same metric view, so \"YTD return\" computes the same way everywhere.",
    databricks: [
      { component: "Unity Catalog tags",        description: "Standard mappings (FIBO, GICS, ISO, SEC) live as tags on UC columns — same source as the Schema tab; metadata never drifts from the table." },
      { component: "Unity Catalog Metric Views", description: "Governed measure + dimension definitions on top of the raw tables, UC-tagged to the concept they implement. Single source for any number that appears in Genie or a dashboard tile." },
      { component: "Catalog comments",          description: "Definitions and synonyms stored on the column itself; surface here without a separate documentation system." },
      { component: "Lineage",                   description: "Auto-computed across concept → metric view → raw columns, so subscribers can trace any value back to its definition." },
    ],
  },
  "tab-dashboard": {
    title: "Embedded dashboard authored once in Databricks",
    value:
      "Helix's analysts build the dashboard once in Databricks AI/BI. The same published artifact embeds here, in the subscriber's portal, in mobile apps, in Slack — every surface the subscriber wants. Helix doesn't maintain a separate visualization tier.",
    what:
      "This iframe is the official Databricks AI/BI dashboard for the use-case family, embedded via a plain /embed/dashboardsv3 iframe authenticated by the viewer's workspace SSO. Cross-chart filters, drill-downs, and refresh all use native Databricks plumbing.",
    databricks: [
      { component: "AI/BI Dashboards",      description: "Drag-and-drop authored, published once. Same artifact powers every embed everywhere." },
      { component: "/embed iframe (viewer SSO)", description: "The published dashboard is embedded with a plain /embed/dashboardsv3 iframe — the viewer's workspace SSO authorizes it; no SDK or scoped token to manage." },
      { component: "Service Principal OAuth", description: "Per-dashboard scoped JWT minted server-side. No PATs in the browser." },
      { component: "Unity Catalog",         description: "Dashboard queries inherit the SP's UC grants — embedded dashboards never expose data the publisher hasn't authorized." },
    ],
  },
  "tab-query": {
    title: "Live SQL on the same governed table",
    value:
      "Technical subscribers can write ad-hoc SQL directly against the product — no extracts, no API wrappers. Helix doesn't run a separate query gateway; the platform's serverless SQL is the query gateway.",
    what:
      "Each Run executes against a Databricks Serverless SQL Warehouse via the Statement Execution API. Autocomplete is fed from the Unity Catalog schema. Results stream back to the browser via the same REST endpoint a customer app would use.",
    databricks: [
      { component: "Statement Execution API", description: "Sub-second cold-start, HTTP-callable, returns JSON. Any client (browser, ETL, agent) calls the same endpoint." },
      { component: "Serverless SQL Warehouses", description: "Auto-scaling compute. No cluster management; cost scales with usage." },
      { component: "Unity Catalog",         description: "Schema and grants drive autocomplete; row/column policies enforced at query time." },
      { component: "Photon",                description: "Vectorized query engine optimized for analytical workloads — sub-second on most product queries." },
    ],
  },
  "tab-semantic": {
    title: "Semantic retrieval over unstructured products",
    value:
      "Subscribers find the right research note, regulatory filing, or contract by meaning, not by keyword. Helix doesn't build (or maintain) an embedding pipeline — the platform syncs and serves the index.",
    what:
      "This tab queries a Databricks Vector Search index built on top of the product's text columns. The index is a managed Delta Sync index: when the source table changes, embeddings refresh automatically with `databricks-gte-large-en`. The agent-callable version is exposed via the Vector Search MCP server.",
    databricks: [
      { component: "Vector Search",         description: "Managed index with Delta-source auto-sync. No separate vector DB to provision." },
      { component: "Foundation Models API", description: "Embeddings produced by `databricks-gte-large-en` (or any served embedding model) — no API key juggling." },
      { component: "Hybrid search",         description: "Optional BM25-blend for keyword-strict queries alongside semantic similarity." },
      { component: "Vector Search MCP Server", description: "Same index exposed as an MCP tool so agents can retrieve by meaning, not just keyword." },
    ],
  },
  "tab-ask": {
    title: "Natural-language Q&A grounded on the product",
    value:
      "Non-technical subscribers can ask the data questions in plain English. Helix doesn't build a custom chatbot; the platform's Genie ships the experience. Quality is governed by curated sample questions, tagged columns, and certified SQL functions.",
    what:
      "This iframe loads the Genie space configured for the use-case family. Subscriber types a question; Genie generates SQL against the curated tables (and registered functions like `search_notes`), executes on a serverless warehouse, and explains the result. The same space is consumable from publisher-built UIs via the Genie Conversation API.",
    databricks: [
      { component: "Genie Spaces",          description: "Curated NL-to-SQL experience with publisher-defined instructions, sample questions, and certified functions." },
      { component: "Certified Functions",   description: "Publisher-registered SQL UDFs (e.g. semantic search wrappers) that Genie can call as tools — controlled, repeatable, audited." },
      { component: "Genie Conversation API", description: "Genie spaces aren't a managed MCP surface — they're consumed via REST. The /genie page in this app is a publisher-built UI on the Conversation API." },
      { component: "Unity Catalog",         description: "Every Genie-generated SQL query honors row/column policy — the agent sees only what the caller is granted." },
    ],
  },
  "tab-related": {
    title: "Declared joins — safe combination, on demand",
    value:
      "Subscribers can combine multiple Helix products into a custom slice (via the Data Bundle Builder), confident the combination is technically valid. The publisher decides which products should combine and how; subscribers can't construct nonsense joins.",
    what:
      "Each product declares its joinable siblings and the columns to join on. The Data Bundle Builder reads those declarations to constrain the UI — only validated multi-product slices are offered. The result is a SQL view over the joined open-format tables, served via open sharing protocols.",
    databricks: [
      { component: "Unity Catalog metadata", description: "Join declarations stored as catalog tags / extended descriptions — visible to UI and to UC Federation tooling alike." },
      { component: "SQL Views",              description: "Each multi-product bundle materializes as a view at request time — no storage cost, source freshness inherited." },
      { component: "Open sharing protocols", description: "Bundle output flows to the subscriber's catalog via the same protocols that ship individual products (Delta Sharing + Iceberg REST)." },
    ],
  },
  "cross-cloud": {
    title: "One source, every cloud — no per-target pipeline",
    value:
      "Data providers normally pay an engineering tax per consuming cloud: a Snowflake share, an AWS Data Exchange listing, a GCP Analytics Hub listing, plus the batch sync for each. Helix avoids that by publishing once as open-format files governed by Unity Catalog. Every marketplace consumes the same physical tables via open protocols — no copies, no per-target ETL.",
    what:
      "Each Helix data product is a Delta table with UniForm enabled, so the underlying Parquet files are simultaneously readable as Delta and as Apache Iceberg. Delta Sharing handles Databricks-side consumption; the Iceberg REST catalog handles Snowflake, BigQuery, Athena, Trino, and any other Iceberg reader. UC policies (tags, masking, row-level filters, audit) apply to every read regardless of the reader.",
    databricks: [
      { component: "Unity Catalog",            description: "One governance plane for the bytes; the marketplace surface is a distribution channel, not a copy." },
      { component: "Delta + UniForm",          description: "Storage layout is Delta on disk; UniForm makes the same files Iceberg-readable. One file, two protocols, zero conversion." },
      { component: "Delta Sharing",            description: "Open REST protocol for share consumption from any client (Databricks, Spark, Trino, DuckDB, Pandas)." },
      { component: "Iceberg REST Catalog",     description: "Any Iceberg-compatible engine connects directly — no Databricks SDK required on the subscriber side." },
      { component: "Cross-cloud marketplace listings", description: "Same dataset surfaces on Databricks Marketplace, Snowflake Marketplace, AWS Data Exchange, GCP Analytics Hub via the open protocols above." },
    ],
  },
  "ai-dock": {
    title: "Helix AI — a Databricks Multi-Agent Supervisor in your pocket",
    value:
      "Every Helix subscriber gets an ambient AI companion that already knows the catalog, the ontology, every Genie space, every governed metric, and the analyst-report corpus. It costs Helix nothing to build because the agent, its tools, its governance, AND its conversation history all ship with the platform.",
    what:
      "The dock is a thin client over a Databricks Multi-Agent Supervisor (MAS). A Claude Sonnet brain (Foundation Models API) dispatches to specialist agents: a Knowledge Assistant grounded on analyst_reports + methodology PDFs for unstructured Q&A, the four Helix Genie spaces for structured natural-language SQL, and a UC Function tool for catalog metadata. Every tool call is enforced by the same Unity Catalog grants that gate raw SQL access. Every chat turn — user message, supervisor route, latency, citations — persists to Lakebase (Databricks-managed Postgres) so the governance officer can query the full AI audit trail in standard SQL.",
    databricks: [
      { component: "Foundation Models API",       description: "Claude Sonnet (databricks-claude-sonnet) hosts the supervisor brain — no third-party model endpoint, no external data egress." },
      { component: "Multi-Agent Supervisor (MAS)", description: "Managed Databricks agent orchestrating Genie + KA + UC Function tools per turn. Helix doesn't write orchestration code — it ships as a Databricks resource." },
      { component: "Knowledge Assistant (KA)",    description: "Grounded on analyst_reports text + methodology PDFs in a UC volume. Returns cited synthesis for 'what does the research say about X'." },
      { component: "Genie Spaces (x4)",           description: "Bond Risk, Equity Markets, Stress Testing, Research. The supervisor picks the right space; Genie writes the SQL; charts come back inline." },
      { component: "UC Functions tool",           description: "SQL UDFs expose catalog metadata (products, columns, joins, concepts) as a callable tool — same governance as data access." },
      { component: "OBO authentication",          description: "Each request carries the user's identity via X-Forwarded-Access-Token. Tool calls enforce per-user UC grants — the agent literally cannot answer about data the user can't see." },
      { component: "Lakebase (managed Postgres)", description: "Every dock turn writes to `helix_chat.messages` — durable conversation history, persona attribution, latency per turn, MAS route taken. Standard Postgres protocol; the governance team queries it like any UC table." },
      { component: "Streaming (SSE)",              description: "Tool-call deltas surface in the UI ('…using Genie', '…using Knowledge Assistant') so the user sees the supervisor work, not just the final answer." },
    ],
  },
  "markets-snapshot": {
    title: "Cross-asset glance — one query plane, every surface",
    value:
      "A market snapshot needs to feel real-time without becoming infrastructure. Helix renders rates, spreads, and sector returns from the same governed UC tables the analyst would query themselves — no separate aggregation pipeline, no caching layer the publisher has to keep alive.",
    what:
      "The page reads `fred_series` and `equity_universe_enriched` through the Statement Execution API. SP-minted SQL-scope tokens authenticate the warehouse call; UC grants gate what each persona sees. Subscriber-pasted `Run query` links open the same SQL in the Workbench so the analyst can verify the number end-to-end.",
    databricks: [
      { component: "Statement Execution API",  description: "Powers every panel — sub-second warehouse calls returning JSON, no pre-aggregation layer." },
      { component: "Unity Catalog grants",     description: "Same governance plane that gates raw SQL access also gates the page render — no separate ACL system to maintain." },
      { component: "Service Principal OAuth",  description: "Apps SP mints sql-scoped tokens on demand; no PATs in app config." },
      { component: "Multi-Agent Supervisor",   description: "The dock on the right knows it's looking at the Markets snapshot and can answer cross-asset questions inline." },
    ],
  },
  "markets-fixed-income": {
    title: "Stress scenarios + a watchlist, computed live from FRED + ETF prices",
    value:
      "Fixed-income workspaces typically live in a separate trading-desk tool. Helix puts the curve, the spreads, and the watchlist P&L under four hand-crafted stress scenarios on one page — and every number traces back to a UC table the subscriber already has access to.",
    what:
      "The page hits one server endpoint that runs three parallel SQL calls against `fred_series` and `bond_etf_*`, computes 5y percentiles + 252-day ETF returns, and returns a page-shaped payload. Stress P&L is a client-side duration × Δyield approximation per ETF. The Apps server caches the payload tag-by-tag so each render is one query per window.",
    databricks: [
      { component: "Statement Execution API",   description: "Three parallel SQL hits (~5y FRED history + 1y ETF prices + universe lookup) build the payload." },
      { component: "Unity Catalog (bond_risk)", description: "All series live in one schema with one governance model. Friendly-name → series_id mapping happens at the supervisor layer." },
      { component: "Databricks Apps runtime",  description: "Page is server-rendered inside Databricks Apps. Persona, SP credentials, and the workspace warehouse are all auto-injected; no per-page deploy plumbing." },
      { component: "Foundation Models API",    description: "Click any ETF, ask the dock about its duration or spread sensitivity — Claude grounded in the page's payload." },
    ],
  },
  "markets-equity": {
    title: "Sector × style heatmap from a single enriched UC table",
    value:
      "Sector + factor analysis used to mean a heavy SDK install and a quant's local notebook. Helix exposes the same view as a governed UC table — sector returns, factor scores (Quality / Momentum / Value / Low Vol), ESG, climate — and renders the heatmap directly from it.",
    what:
      "The page hits `/api/dashboards/sector-lens` which runs a `GROUP BY sector` plus per-name holdings query over `equity_universe_enriched`. Heatmap cells use a muted diverging palette so the page reads as analyst-grade rather than trading-desk bright. Click a sector → top-5 / bottom-5 YTD names rail. Names link to `/companies/[ticker]` for the full deep dive.",
    databricks: [
      { component: "equity_universe_enriched",  description: "Single governed UC table joining S&P 500 universe, factor scores, ESG, climate, top holders, and live signal columns. One join, full picture." },
      { component: "Statement Execution API",   description: "Two SQL queries (sector aggregates + per-name holdings) shape the entire page." },
      { component: "Genie (equity_markets)",    description: "The dock can answer 'which Quality leader trailed the sector this month?' over the same table the heatmap renders from." },
      { component: "Unity Catalog tags",        description: "Each factor column carries an ontology tag (`factor.quality`, etc.) so the same definition is reusable in Genie + Metric Views." },
    ],
  },
  "markets-banks": {
    title: "8-quarter capital + earnings trajectory + DFAST overlay",
    value:
      "Bank-stress tooling is one of the most expensive third-party platforms a buy-side firm pays for. Helix delivers the top-25 US banks, eight quarters of capital + earnings, with the Fed's DFAST macro scenarios overlaid — built on UC tables, callable in SQL.",
    what:
      "The page reads `bank_financials_quarterly` (long-format ticker × period × line_item) plus `bank_universe` and `macro_scenarios` (Baseline / Adverse / Severely Adverse). Server pivots the long format into per-bank quarterly series and computes ROE = NI×4/CSE and leverage = CSE/Assets. The scenario picker drives the 10Y Treasury overlay in the same view.",
    databricks: [
      { component: "stress_test schema",         description: "Bank financials in long format, governed in UC; macro_scenarios holds the published DFAST inputs as rows." },
      { component: "Statement Execution API",    description: "Server runs a tight OR-of-INs filter over (statement, line_item) tuples to pull only the 5 metrics the page needs." },
      { component: "Stress Testing Genie",       description: "The dock can answer 'which GSIB ROE worsened most under Severely Adverse?' — same Genie space, same governance." },
      { component: "Unity Catalog grants",       description: "Bank financials are governed as a separate entitlement; only personas with the right UC grants see the data, and the page surfaces upgrade gestures for the rest." },
    ],
  },
  "markets-macro": {
    title: "A regime classifier you can actually inspect",
    value:
      "Regime calls usually live behind a research note. Helix computes the classification live from five governed FRED series, shows which signals agree and which disagree, and tailors the next-move recommendation to the active persona — all on top of UC.",
    what:
      "The page reads `fred_series` for GDP / CPI / UNRATE / DRTSCILM / BAMLC0A0CM. Server computes YoY for level series, classifies each signal into a high/mid/low bucket via thresholds, and scores fingerprints against four regime archetypes (Expansion / Late Cycle / Recession / Recovery). Click any signal → a 5y line chart with threshold bands + 'time in each bucket' distribution. Persona-tailored next-move is a static `regime × persona → text` lookup, swap-controlled.",
    databricks: [
      { component: "fred_series",                description: "Single UC table holding decades of FRED inputs. The classifier reads the same table that drives the Pulse desk's percentile gauges." },
      { component: "Statement Execution API",    description: "One SQL pull (~5y history for five series) feeds the full classification + drill-down chart." },
      { component: "Bond Risk Genie",            description: "The dock can answer 'what would flip the regime?' against the same table, via natural-language SQL." },
      { component: "Persona context (MAS)",      description: "The supervisor reads the persona's role + watchlist + style, so 'show me the trade' (Marcus) vs 'show me the lineage' (Sarah) produce different answers." },
    ],
  },
  "search": {
    title: "Find by name or by meaning",
    value:
      "Search should find the right dataset, company, or research note whether a subscriber types an exact ticker or describes what they're after in plain language. Helix combines an instant in-app match for exact names with Databricks AI Search for meaning — and runs no search infrastructure of its own.",
    what:
      "Exact-name lookups resolve instantly from a small in-app index. For meaning — natural-language intent and the unstructured research corpus — Helix queries a Databricks AI Search (Vector Search) index in hybrid mode: approximate-nearest-neighbor (semantic) and full-text (keyword) run in parallel and merge via Reciprocal Rank Fusion, so exact terms and intent surface together. A managed reranker (`databricks_reranker`) reorders the top hits for relevance. Embeddings come from a Foundation Model (`databricks-gte-large-en`), and the index Delta-syncs from the source tables, so results stay current with no embedding pipeline to operate.",
    databricks: [
      { component: "AI Search — hybrid",          description: "ANN (semantic) + full-text (keyword) in parallel, merged with Reciprocal Rank Fusion. Exact tickers/titles and plain-language intent rank together — no separate keyword engine to maintain." },
      { component: "Managed reranker",             description: "`databricks_reranker` applies a second-pass relevance reorder on the top hits — ~10% quality lift, no model to host." },
      { component: "Foundation Models API",        description: "`databricks-gte-large-en` produces the embeddings the index serves — no API keys, no embedding model to run." },
      { component: "Delta-sync index + Unity Catalog", description: "The index auto-refreshes from the source tables and inherits UC governance, so search results honor the same grants as the data and never go stale." },
    ],
  },
  "research-library": {
    title: "Semantic discovery over the unstructured research corpus",
    value:
      "A data provider's research is unstructured text — analyst notes, not rows. The value is letting a subscriber find the right note by *meaning*, not keyword, across the whole corpus, and join what they find straight back to the structured prices and universe. The notes live as a governed table like every other product, so unstructured and structured data sit under one governance model and one query plane — no separate document store, no separate access-control system.",
    what:
      "The note bodies + metadata are stored in a Delta table (`analyst_reports`). A managed Databricks Vector Search index (`analyst_reports_idx`) keeps embeddings auto-synced from that Delta source via Change Data Feed — when a note is added or edited, its embedding refreshes automatically. Semantic queries hit the managed index; matches join back through `report_ticker_mentions` to `equity_universe_enriched`, so 'what did research say about X, and how did the call play out?' is one query spanning unstructured text and structured prices.",
    databricks: [
      { component: "Vector Search (Delta-sync index)", description: "Managed index over the note corpus — embeddings auto-refresh from the Delta source via Change Data Feed. Semantic retrieval with no separate vector database to provision and no embedding pipeline to operate." },
      { component: "Delta tables for unstructured data", description: "The note text + metadata live in a governed Delta table (`analyst_reports`) with the same Unity Catalog grants, lineage, and audit as the structured products. Unstructured and structured under one plane." },
      { component: "Foundation Models API (embeddings)", description: "`databricks-gte-large-en` produces the embeddings the index serves — no API keys to manage, no embedding model to host." },
      { component: "report_ticker_mentions join",       description: "Semantic hits join back to the structured equity universe, so discovery by meaning lands directly on prices and factors — structured + unstructured in a single query." },
    ],
  },
  "research-inbox": {
    title: "One governed corpus, turned into a per-subscriber triage queue",
    value:
      "The library is the whole corpus, discoverable by meaning. The inbox is the analyst's *personal* view of it — filtered to the watchlist they follow + the categories they care about, with unread / pin / dismiss state that survives sessions. The value is turning one shared, governed corpus into a tailored queue per subscriber with no copy of the data and no per-customer pipeline — the personalization is just a governed filter over the same tables.",
    what:
      "The page reads `analyst_reports` joined to `report_ticker_mentions` via the Statement Execution API, then filters to the persona's watchlist tickers + focus-area categories — the same Unity Catalog entitlements that gate every other surface decide what a subscriber can see. Triage state (read / pinned / dismissed) is persisted per-persona. Full note bodies are fetched lazily on open. For discovery beyond the watchlist, the same corpus is semantically searchable via the library's Vector Search index.",
    databricks: [
      { component: "analyst_reports + report_ticker_mentions", description: "The same governed Delta tables the library uses. Joining them yields a personalized inbox with no separate index or copy." },
      { component: "Unity Catalog (persona entitlements)", description: "Watchlist + focus-area filtering is governed by UC grants — each subscriber's inbox shows only the coverage their entitlements allow." },
      { component: "Statement Execution API",    description: "Inbox query returns metadata + tickers; the full-body fetch is lazy on open. Same warehouse, same governance as every other read." },
      { component: "Vector Search",              description: "For 'find related' beyond the watchlist, the inbox draws on the same managed semantic index over the note corpus (see the library) — discovery by meaning, not just the structured filter." },
    ],
  },
  "governance": {
    title: "Audit + governance, native to the platform",
    value:
      "Every subscriber action — SQL query, Genie answer, MCP tool call, Vector Search, Delta Share read, AND every Helix AI dock turn — flows into queryable tables. Operations, billing, and compliance reporting are all SQL queries away. No external SIEM, no log forwarder, no per-feature audit code to write.",
    what:
      "Two complementary stores. Unity Catalog's `system.access.audit` and lineage tables capture every data-access surface natively. Lakebase (Databricks-managed Postgres) captures every AI dock turn in `helix_chat.messages` — user message, persona, MAS route, latency, errors. The /audit page joins both streams; the /agents page reads live activity from Lakebase. Same grant model as the data, same SP credentials governing every embed.",
    databricks: [
      { component: "system.access.audit",   description: "Native UC table capturing every SQL / Genie / MCP / share-read event with caller identity, latency, row counts." },
      { component: "system.access.table_lineage", description: "Auto-populated lineage graph linking shares → views → downstream consumers." },
      { component: "Lakebase (helix_chat)",  description: "Managed Postgres holding every dock conversation. `messages` table stores prompt, persona, mas_route, latency_ms, error, timestamp. Joinable in SQL with UC audit for a complete per-user picture." },
      { component: "AI/BI Dashboard",       description: "Dashboard built directly on the audit tables (UC + Lakebase), embedded via a plain /embed iframe authenticated by the viewer's workspace SSO." },
      { component: "Workspace-level allowlist", description: "Embedding origins controlled by the workspace; sensitive operations require explicit grants." },
    ],
  },
  "licenses": {
    title: "Entitlements as governed objects",
    value:
      "Subscriber entitlements aren't a separate billing system — they're catalog grants. A license to a dataset is a UC grant to a share. A license to an analytical model is a UC grant on the function. Per-recipient Delta Shares mean each customer sees only their own slice with zero ETL.",
    what:
      "The page reads from `subscriber_entitlements` (the row-per-product/customer/tier control table) joined to Unity Catalog's `system.access.audit` for the usage panel — actual reads, not synthetic counters. Billing rolls up from real audit events. Renewals + upgrades flip a single grant.",
    databricks: [
      { component: "Unity Catalog grants",       description: "GRANT SELECT ON SHARE … TO RECIPIENT … — the single source of truth for entitlement. No second permission system to keep in sync." },
      { component: "Delta Sharing (per-recipient)", description: "Each subscriber gets their own share object; turning a feature on/off is a grant flip, not a code change." },
      { component: "system.access.audit",        description: "Usage counts on this page are real query counts against the subscriber's share — same audit stream the /audit page uses." },
      { component: "subscriber_entitlements table", description: "Catalog object holding tier / seat / expiry / metered-usage caps. Joinable to share grants for billing reporting in one SQL query." },
    ],
  },
  "workbench": {
    title: "Direct SQL against the same governed catalog",
    value:
      "When the analyst wants to escape the rails and write a query against the raw tables, Workbench is the same Unity Catalog, the same row-level filters, the same column masks, the same warehouse that powers Genie, dashboards, and the dock. There is no separate read-replica or staging copy — what they query in the editor is what the dashboards aggregate.",
    what:
      "The editor POSTs to `/api/sql/execute` which calls the SQL Statement Execution API on a Serverless SQL Warehouse. Default catalog + schema are session-scoped (the deployment default catalog + schema), so unqualified names resolve. Autocomplete reads the same catalog tree as the side rail. Sample-query chips are starter queries that exercise canonical tables across the demo surface.",
    databricks: [
      { component: "Serverless SQL Warehouse",   description: "Auto-suspending, sub-5s cold start, Photon vectorized engine. Same warehouse handles dock turns + dashboard tiles + this editor." },
      { component: "SQL Statement Execution API", description: "REST shape; one POST per statement, sync result if it returns within wait_timeout, otherwise poll. No JDBC driver needed in the app." },
      { component: "Default catalog + schema",   description: "Set on the session so 2-part names like `bond_etf_universe` and unqualified names resolve correctly." },
      { component: "Catalog autocomplete",       description: "Tree view + lang-sql autocomplete share the same fixture of catalogs/schemas/tables/columns the warehouse sees — full path or in-line, both work." },
    ],
  },
  "data-explorer": {
    title: "One catalog, every consumer surface",
    value:
      "The Data Explorer shows the actual catalog tree the warehouse sees — same governance, same grants, same row-level filters as Genie, the dock, dashboards, and the API. Click through to a table, you land on its product detail with schema, sample SQL, lineage, and the Genie space that grounds against it.",
    what:
      "The tree reads the demo catalog from a static fixture matched to the live catalog. Tables route to their `/products/[id]` page for analyst-friendly schema + sample SQL + downstream consumers. Schema browsing is purely metadata — no row reads, no warehouse spin-up.",
    databricks: [
      { component: "Unity Catalog",              description: "Three-level namespace (catalog.schema.table) governing every read path. The tree here mirrors what `SHOW TABLES` would return for the active subscriber." },
      { component: "Catalog tags + descriptions", description: "Tags surface in the tree row; descriptions surface in the product page. Same metadata the LLM sees as grounding." },
      { component: "Table lineage",              description: "`system.access.table_lineage` powers the 'used by' panel on the product detail — auto-populated, no manual mapping." },
    ],
  },
  "developer": {
    title: "Every dataset, every model — addressable from any agent",
    value:
      "The publisher doesn't build an SDK per language or a custom MCP wrapper per dataset. Every Genie space, every semantic search index, and every UC function is exposed as an MCP tool by the workspace itself. Drop a new dataset, get a new tool. Add a function, get a callable.",
    what:
      "The page lists the four exposed surfaces: (1) SQL execution API for arbitrary queries, (2) per-Genie-space MCP servers for natural-language data Q&A, (3) the analyst-reports semantic search index, (4) UC functions like `search_notes` as agent-callable tools. In-workspace agents call them today; external client integration follows when the platform's OAuth flow supports Dynamic Client Registration.",
    databricks: [
      { component: "Managed MCP servers",        description: "Workspace-provided endpoints — one per Genie space, one per VS index, one for UC functions. Zero engineering to expose a new dataset." },
      { component: "SQL Statement Execution API", description: "REST API for arbitrary SQL. Same warehouse, same governance, full audit trail per call." },
      { component: "Vector Search index",        description: "`analyst_reports_idx` — embeddings on 50 notes, refreshed via change-data-feed. Callable by the dock, by Genie via UC function, by external agents via MCP." },
      { component: "UC Functions",               description: "`search_notes(query, k)` — a governed function wrapping the VS index. Same UC grants apply; agents see only what the caller is entitled to." },
    ],
  },
  "genie": {
    title: "Publisher-branded NL→SQL on the Genie Conversation API",
    value:
      "The chat surface customers see is the publisher's own UI — built on Databricks' Genie Conversation API rather than the workspace-native Genie iframe. The publisher owns the look, the conversation lifecycle, and the curation reveal (left pane). The engine and governance stay Databricks. \"View in Databricks\" lets the same space round-trip to the workspace-native editor.",
    what:
      "Four Genie spaces (Bond Risk Insights, Equity Markets, Stress Testing & Capital, Research × Market) live in the publisher's Databricks workspace with curated instructions, certified Q→SQL pairs, declared joins, reusable snippets, and benchmarks. The Helix `/genie` page calls `POST /api/2.0/genie/spaces/{id}/start-conversation` + `/messages` from a server-side route authed with the publisher's SP. Status polls + attachment query-result fetches drive the chat experience. The same spaces are addressable via MCP for external agents (Claude Desktop, Cursor) on the same governance.",
    databricks: [
      { component: "Genie Conversation API",     description: "REST endpoints for start-conversation, message turns, polling status, fetching attachment results. SP-authed and Built-on-Databricks deliverable — no first-party iframe required." },
      { component: "Serialized space metadata",  description: "GET space returns the curated content (text instructions, certified Q→SQL, joins, snippets, sample questions, benchmarks). The left pane is a read-only render of that publisher IP." },
      { component: "Genie spaces",               description: "Managed NL-to-SQL surface bound to specific UC tables. Per-space curated instructions + example questions + trusted joins — no app-side prompt engineering." },
      { component: "Metric Views",               description: "Where used, Genie answers come from governed metric definitions — same number the dashboard tile shows. No drift between analyst chart and exec deck." },
      { component: "MCP server per space",       description: "Each Genie space is also addressable as an MCP tool. Same answer reachable from Claude Desktop, from a notebook, or from a third-party agent — same UC entitlements gate it." },
    ],
  },
};

export function WhyDatabricks({
  sectionId,
  variant = "default",
}: {
  sectionId: string;
  /**
   * "default" → full chip with icon + "Why Databricks" label (h-9), used in
   * page headers.
   * "compact" → icon-only square button (~22px) for tight contexts like
   * the Helix AI dock header where it sits next to other small icon buttons.
   */
  variant?: "default" | "compact";
}) {
  const [open, setOpen] = useState(false);
  const handleClose = useCallback(() => setOpen(false), []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") handleClose();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [open, handleClose]);

  const explainer = EXPLAINERS[sectionId];
  if (!explainer) {
    if (typeof window !== "undefined") {
      console.warn(`<WhyDatabricks sectionId="${sectionId}"/> — no explainer registered.`);
    }
    return null;
  }

  return (
    <>
      {variant === "compact" ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="inline-flex items-center justify-center p-1 rounded text-slate-500 hover:text-slate-800 hover:bg-slate-100"
          title="Why Databricks?"
          aria-label="Why Databricks"
        >
          <Image src="/logos/databricks.svg" alt="" width={14} height={14} />
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="inline-flex items-center gap-1.5 h-9 px-3 rounded-md text-[12.5px] font-medium text-slate-700 border border-slate-300 bg-white hover:bg-slate-50"
          title="Why Databricks?"
        >
          <Image src="/logos/databricks.svg" alt="" width={16} height={16} />
          <span>Why Databricks</span>
        </button>
      )}

      {open && (
        <>
          <div
            onClick={handleClose}
            className="fixed inset-0 bg-black/50 z-[9998]"
            aria-hidden
          />
          <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4">
            <BrandedText>
            <div className="relative w-full max-w-[640px] max-h-[85vh] overflow-y-auto bg-white rounded-xl shadow-2xl">
              {/* Header */}
              <div className="sticky top-0 bg-white flex items-center justify-between px-6 pt-5 pb-4 border-b border-slate-200">
                <div className="flex items-center gap-2.5">
                  <Image src="/logos/databricks.svg" alt="" width={22} height={22} />
                  <span className="text-[15px] font-bold" style={{ color: "#FF3621" }}>
                    Why Databricks
                  </span>
                </div>
                <button
                  onClick={handleClose}
                  className="h-7 w-7 inline-flex items-center justify-center rounded border border-slate-300 text-slate-500 hover:bg-slate-50"
                  aria-label="Close"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="px-6 py-5">
                <h3 className="text-[18px] font-bold text-slate-900 mb-4">
                  {explainer.title}
                </h3>

                <div className="mb-5">
                  <div className="text-[10px] font-bold uppercase tracking-[0.1em] text-slate-400 mb-1.5">
                    Business Value
                  </div>
                  <p className="text-[14px] text-slate-700 leading-[1.65]">
                    {explainer.value}
                  </p>
                </div>

                <div className="mb-5">
                  <div className="text-[10px] font-bold uppercase tracking-[0.1em] text-slate-400 mb-1.5">
                    What&apos;s Happening Under the Hood
                  </div>
                  <p className="text-[14px] text-slate-700 leading-[1.65]">
                    {explainer.what}
                  </p>
                </div>

                <div className="bg-slate-50 rounded-lg p-4">
                  <div className="text-[10px] font-bold uppercase tracking-[0.1em] text-slate-400 mb-2.5">
                    Databricks Components
                  </div>
                  {explainer.databricks.map((c, i) => (
                    <div key={i} className="flex items-start gap-2.5 mb-2.5 last:mb-0">
                      <span
                        className="mt-[7px] h-2 w-2 rounded-full shrink-0"
                        style={{ background: "#FF3621" }}
                      />
                      <div>
                        <span className="font-semibold text-slate-900 text-[13px]">
                          {c.component}
                        </span>
                        <div className="text-[13px] text-slate-600 mt-0.5 leading-[1.55]">
                          {c.description}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            </BrandedText>
          </div>
        </>
      )}
    </>
  );
}
