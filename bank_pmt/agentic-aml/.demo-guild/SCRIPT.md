# SherlockAML — Agentic AML Investigation Platform: Demo Script

## Overview

**SherlockAML** is a complete, deployable reference solution for Anti-Money Laundering (AML) investigation, built entirely on the Databricks Data Intelligence Platform. It demonstrates how Databricks collapses ten siloed compliance systems into one governed lakehouse, and how a coordinated set of AI agents can reduce case processing time from 3–6 hours to roughly 10–20 minutes — while keeping the human investigator in the loop for judgment and sign-off.

---

## Demo Narrative

### The Pain

AML is a **$206B/year global compliance line item**, and the people doing the work are drowning.

A typical investigator opens an alert and spends **3–6 hours** chasing it across ten or more separate systems — KYC, transaction monitoring, sanctions screening, case management, and more. They copy data by hand, map relationships on a notepad, and draft SAR narratives from scratch. **90% of those alerts turn out to be false positives**, but every one gets the full treatment because nothing connects the dots automatically.

Their manager — the Head of AML — has a different problem: demonstrating program effectiveness to regulators with flat budgets, increasing scrutiny, and a board asking pointed questions. **42% of their time goes to compliance reporting**, stitched together from Excel exports.

The pain isn't one bad tool. It's that AML investigation is a *data and reasoning* problem trapped inside ten siloed *systems* — and the analyst is the integration layer.

### Two Personas

| Persona | Role | Top KPIs |
|---|---|---|
| **Sarah Chen** — AML Investigator | First-line user; opens alerts, investigates, files SARs | False Positive Rate · Case Processing Time · SAR Quality Score |
| **Marcus Johnson** — AML Investigation Unit Lead | Buyer; demonstrates program effectiveness to regulators | Alert Backlog · Regulatory Exam Readiness · Detection Rate |

### What Changes

Databricks collapses the ten siloed systems into one governed lakehouse. A small set of AI agents — orchestrated by a **Supervisor Agent** over three **Knowledge Assistants**, two **Genie Spaces**, and an optional external web-search tool — handles the data gathering, pattern analysis, and narrative drafting that the human used to do by hand. The human stays in the loop for judgment and sign-off.

| Step | Before | After |
|---|---|---|
| Data gathering | 60–90 min manual | <1 min via orchestrated agents |
| Triage / false-positive filtering | 30–45 min | 5–10 min |
| Pattern analysis & link discovery | 60–120 min | 5–10 min |
| SAR narrative drafting | 60–120 min | 2–5 min |
| **End-to-end** | **3–6 hours** | **~10–20 minutes** |

**Expected outcomes for a large institution:** 8–10× faster case processing · ~75% reduction in false positives · $5–10M annual efficiency gain · audit-ready SAR documentation by default.

---

## Demo Script (~5 Minutes)

### Step 1 — Set the Stage (30 seconds)

**What to say:**

> "AML compliance costs the industry over $200 billion a year, and most of that cost is human labor — investigators manually stitching together data from ten different systems for every single alert, 90% of which turn out to be false positives. Today I'm going to show you what happens when you put all of that data in one place and let AI agents do the busywork."

**What to show:** The application landing page — the **Executive Overview** tab.

---

### Step 2 — Executive Overview: The Manager's View (60 seconds)

**What to show:** The Executive Overview tab, which embeds a live **Lakeview dashboard** published from Unity Catalog.

**What to say:**

> "This is what Marcus — the Head of AML — sees every morning. Real-time KPIs: total alerts, false positive rate, average investigation time, SAR conversion rate. Below that, a Sankey diagram showing how alerts flow from detection scenario through analyst team to resolution. All of this is live data from the lakehouse — no Excel exports, no manual stitching."

**Value to emphasize:**

- The dashboard is a **Databricks Lakeview dashboard** embedded directly in the app via a scoped OAuth token — the same governed data the analysts query, surfaced for the executive without any separate BI tool.
- The KPIs are computed directly from Unity Catalog tables — one source of truth for both the investigator and the regulator.
- Point to the Sankey: *"Marcus can see exactly where cases are getting stuck — which scenarios are generating the most volume, which teams are clearing them, and what the resolution rate looks like. This is the audit-ready evidence regulators ask for."*

---

### Step 3 — Alert Investigation: The Analyst's View (90 seconds)

**What to show:** Navigate to the **Alert Investigation** tab. Select a high-priority alert from the queue (e.g., a "Structuring" or "Rapid Fund Movement" alert with a critical priority score).

**What to say:**

> "Now let's step into Sarah's world. She opens her alert queue and sees this — a critical-priority structuring alert, score 94 out of 100. In the old world, she'd spend the next three to six hours pulling data from ten different systems. Here, everything is already assembled: customer profile, KYC status, PEP flag, the flagged transactions, key metrics."

Point to the transaction timeline:

> "Seven cash deposits in nine days, every one just under the $10,000 CTR reporting threshold. The system has already identified the pattern — Sarah doesn't have to find it herself."

**Now open the AI chat panel and type a question** (illustrative example):

> *"What does the customer's transaction history suggest about the likelihood of intentional structuring? Are there any prior SAR filings or adverse media hits?"*

Watch the activity indicators stream in real time — the Supervisor Agent routing to the Case Details Knowledge Assistant, the Policies & Regulations Knowledge Assistant, the Adverse Media Knowledge Assistant, and the Genie Spaces for structured data queries.

**What to say as the response streams:**

> "Watch what's happening here. The Supervisor Agent — built on Databricks Agent Bricks — is orchestrating three Knowledge Assistants and two Genie Spaces simultaneously. The Knowledge Assistants are doing semantic search over unstructured documents: prior SAR narratives, EDD memos, adverse media reports, case notes — all stored as files in a Unity Catalog Volume and indexed by Databricks Vector Search. The Genie Spaces are querying the structured tables — cases, alerts, transactions — in natural language. The Supervisor synthesizes everything into a single answer."

**Value to emphasize:**

- **Agent Bricks** (Knowledge Assistants + Genie Spaces + Supervisor Agent) — all provisioned and governed within Databricks, no external orchestration framework.
- **Vector Search** — semantic retrieval over unstructured compliance documents, not just keyword search.
- **Real-time streaming** — the analyst sees the agent's reasoning as it happens, not a black box.
- *"Sarah went from 'I need to check ten systems' to 'I have a synthesized answer with citations' in under a minute."*

---

### Step 4 — Graph Explorer: Seeing the Network (60 seconds)

**What to show:** Navigate to the **Graph Explorer** tab. Either load the customer subgraph from the alert you just investigated, or use the semantic search bar to type a natural language query (illustrative example: *"customers with offshore counterparty connections flagged for rapid fund movement"*).

**What to say:**

> "AML isn't just about individual transactions — it's about networks. Who is this customer connected to? Are any of their counterparties on a watchlist? Do they share accounts or addresses with other flagged entities?"

Point to the graph visualization:

> "This is a live subgraph pulled from Unity Catalog — customers, accounts, transactions, counterparties, watchlist matches, alerts — all as nodes and edges. The graph data lives in two Delta tables governed by Unity Catalog. For sub-10-millisecond reads on large graphs, the app can optionally route queries through **Lakebase**, Databricks' managed Postgres service, with automatic fallback to the SQL warehouse."

Use the semantic search:

> "And here's where it gets interesting. I can search this graph in natural language. The query goes through a **Vector Search** index — each node has an embedding built from its type, label, risk score, and properties. The Foundation Model rewrites my query, finds the most semantically relevant nodes, and pulls their subgraphs. I'm not writing SQL or Cypher — I'm just asking a question."

**Value to emphasize:**

- Graph data governed by **Unity Catalog** — no separate graph database to operate for most use cases.
- **Semantic graph search** powered by Vector Search + a Foundation Model via AI Gateway — natural language over a knowledge graph.
- Optional **Lakebase** backend for latency-sensitive graph reads — same data, faster path.

---

### Step 5 — SAR Generation: Closing the Loop (60 seconds)

**What to show:** Back on the Alert Investigation tab, click the **Generate SAR** button.

**What to say:**

> "Sarah has reviewed the evidence. The agent has confirmed the structuring pattern, found no legitimate business explanation in the EDD memos, and surfaced a prior adverse media hit. Now she needs to file a SAR. In the old world, this is another 60 to 120 minutes of writing from scratch."

Watch the SAR narrative generate:

> "The Supervisor Agent drafts a three-section FinCEN-compliant narrative: Summary, Activity Details, Conclusion. It pulls the transaction data, the customer profile, the agent's findings — and produces a regulator-ready draft in under two minutes. Sarah reviews it, makes any edits she wants, and downloads a formatted PDF."

**Value to emphasize:**

- The SAR narrative is generated by the **same Supervisor Agent** that answered the investigation questions — consistent reasoning, traceable to the underlying data.
- The PDF is produced entirely within the Databricks App — no external document service.
- *"Marcus gets audit-ready documentation by default. Every SAR has a traceable chain from raw transaction data through agent reasoning to the filed narrative. That's what regulators want to see."*

---

### Step 6 — Close: The Platform Story (30 seconds)

**What to say:**

> "What you just saw isn't a point solution for AML. It's what happens when you build on a platform. The data — transactions, customers, alerts, cases, documents — lives in **Unity Catalog**, governed and auditable. The AI — Knowledge Assistants, Genie Spaces, Supervisor Agent — is provisioned and managed in **Agent Bricks**, with no external orchestration. The app runs on **Databricks Apps**, authenticated via OAuth M2M, with no separate infrastructure to operate. And the whole thing deploys from two Databricks Asset Bundles — data pipeline and app — into any workspace in about two hours."

> "For a large institution, the expected outcome is 8 to 10 times faster case processing, a 75% reduction in false positives, and $5 to $10 million in annual efficiency gains — with audit-ready documentation as the default, not the exception."

---

## Key Databricks Products Demonstrated

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Single governed source of truth for all AML tables, volumes (documents), and graph data |
| **Agent Bricks — Knowledge Assistants** | Semantic search over unstructured compliance documents (SAR narratives, EDD memos, adverse media, case notes, policies) |
| **Agent Bricks — Genie Spaces** | Natural language queries over structured AML tables (cases, alerts, transactions, watchlist) |
| **Agent Bricks — Supervisor Agent** | Orchestrates all sub-agents; synthesizes answers; drives SAR narrative generation |
| **Vector Search** | Embedding index over graph nodes for semantic graph search; backing store for Knowledge Assistant document retrieval |
| **Databricks Apps** | Hosts the FastAPI + React investigation application; OAuth M2M authentication via service principal |
| **Lakeview Dashboards** | Executive overview embedded in the app; live KPIs and case flow visualization |
| **Lakebase** (optional) | Managed Postgres for sub-10ms graph reads; automatic fallback to SQL warehouse |
| **Databricks Asset Bundles** | Reproducible, parameterized deployment of both the data pipeline and the application |
| **Serverless Compute** | Data generation pipeline runs entirely serverless — no cluster management |
| **AI Gateway / Foundation Models** | Query rewriting and graph search summarization via a managed FM endpoint |

---

## Anticipated Questions

**"How long does it take to deploy?"**
The data bundle pipeline (synthetic data generation + agent provisioning) takes 60–120 minutes, most of which is Knowledge Assistant indexing. The app bundle deploys in a few minutes. Total from zero to running demo: approximately 2 hours.

**"Is this synthetic data or real data?"**
The demo uses fully synthetic AML data — customers, transactions, alerts, cases, SAR filings — generated fresh on every deploy by a four-notebook pipeline. The data bundle structure is designed to be swapped out: replace the generation notebooks with your own data sources and the downstream agents and app queries work unchanged.

**"What if the customer already has a graph database?"**
A reference Neo4j integration is included in the repository for teams that prefer a labeled-property graph database. The active implementation uses two Delta tables in Unity Catalog, which covers the majority of use cases without a separate graph database to operate.

**"How is the agent secured?"**
The app authenticates entirely via OAuth M2M (service principal). The Databricks Apps runtime injects the service principal credentials automatically — no PAT tokens in production. The Supervisor Agent endpoint is bound as an app resource, so the service principal gets `CAN_QUERY` automatically on deploy.

**"Can this be customized for a specific institution?"**
Yes — the repo is designed to be forked. The agent graph (Supervisor Agent, Knowledge Assistants, Genie Spaces, MCP connection) is captured as JSON and replayed idempotently into any target workspace. The frontend is a single React file with inline styles. The data pipeline is four notebooks that can be replaced with institution-specific data sources.