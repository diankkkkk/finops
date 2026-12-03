# SherlockAML: Agentic Anti-Money Laundering Investigation Platform

## Business Context & Customer Pain

### The $206 Billion Compliance Problem

Anti-money laundering compliance is one of the most resource-intensive obligations in banking. Globally, financial institutions spend an estimated $206 billion per year on AML programs — yet the work itself remains stubbornly manual, fragmented, and inefficient.

The root cause is structural: AML investigation is fundamentally a **data and reasoning problem** trapped inside a collection of siloed systems. A typical institution runs separate platforms for KYC, transaction monitoring, sanctions screening, credit bureau lookups, and case management. None of these systems talk to each other. The investigator is the integration layer.

### The Investigator's Day

For a first-line AML analyst, every alert triggers the same exhausting ritual:

- Sign into ten or more separate systems
- Copy data out by hand and map relationships on a notepad
- Spend 60–90 minutes just gathering the facts before any analysis begins
- Conduct pattern analysis and link discovery — another 60–120 minutes of manual work
- Hand-draft a SAR narrative from scratch — another 60–120 minutes

End to end, a single alert consumes **3–6 hours**. And roughly **90% of those alerts are false positives** — yet every one receives the full treatment because nothing automatically filters or prioritizes them. The backlog grows faster than the team can clear it.

### The Manager's Problem

The Head of AML or Investigation Unit Lead faces a different but equally acute pain. They must demonstrate program effectiveness to regulators with flat budgets and increasing scrutiny. **42% of their time goes to compliance reporting**, most of it assembled from Excel exports. The fear of enforcement actions and reputational damage is constant, and audit-ready documentation is the exception rather than the rule.

---

## Target Personas

| Persona | Role | Primary Pain | Key KPIs |
|---|---|---|---|
| **AML Investigator** (first-line user) | Conducts alert triage, case investigation, SAR filing | 3–6 hours per case across 10+ systems; 90% false positive rate; repetitive SAR drafting | False Positive Rate · Case Processing Time · SAR Quality Score |
| **AML Investigation Unit Lead** (economic buyer) | Manages the program, interfaces with regulators and the board | 42% of time on compliance reporting; fear of enforcement actions; no audit-ready documentation by default | Alert Backlog · Regulatory Exam Readiness · Detection Rate |

---

## The Demo Narrative: SherlockAML

SherlockAML is a complete, partner-deployable reference solution that collapses the ten siloed systems into one governed lakehouse and deploys a small set of AI agents to do the data-gathering, pattern analysis, and narrative drafting that the human investigator used to do by hand. The human stays in the loop for judgment and sign-off — the agents handle the busywork.

The demo follows two characters through a single investigation workflow:

**Sarah Chen** (AML Investigator) opens an alert in the SherlockAML interface. Instead of logging into ten systems, she sees a pre-assembled case view: customer profile, flagged transactions, risk scores, watchlist hits, and a graph of related entities — all surfaced automatically. She asks the AI chat interface a natural-language question about the customer's transaction patterns. Within seconds, the Supervisor Agent has queried three Knowledge Assistants (case notes, policies, adverse media), two Genie Spaces (structured alert and case data), and optionally an external web-search tool — and returned a synthesized answer with citations. She reviews the AI-drafted SAR narrative, makes minor edits, and downloads a regulator-ready PDF. Total time: roughly 10–20 minutes.

**Marcus Johnson** (Investigation Unit Lead) opens the Executive Overview tab. He sees a Lakeview dashboard embedded directly in the application: alert volumes, false positive rates, average investigation times, SAR conversion rates, and a Sankey diagram showing how alerts flow from detection scenario through analyst team to resolution. He can ask natural-language questions about program performance without touching a spreadsheet.

---

## Databricks Products in Use

### Data Foundation — Unity Catalog & Delta Lake
All AML data — customers, accounts, transactions, alerts, cases, SAR filings, watchlist results, graph nodes and edges — is stored as Delta tables governed by Unity Catalog. A four-notebook data pipeline generates synthetic but realistic AML data at deploy time, including LLM-generated SAR narratives, EDD memos, adverse-media reports, and case notes stored as unstructured documents in a Unity Catalog Volume. Unity Catalog provides fine-grained access control: the application's service principal receives only the minimum grants (`USE_CATALOG`, `USE_SCHEMA`, `SELECT`, `READ_VOLUME`) needed to serve the UI.

### Agentic AI — Agent Bricks (Knowledge Assistants, Genie Spaces, Supervisor Agent)
The intelligence layer is built entirely on Agent Bricks:

- **Three Knowledge Assistants** index the unstructured document corpus in the Unity Catalog Volume — one for case details (EDD memos, SAR narratives, case notes, correspondence), one for policies and regulations, and one for adverse media reports. Each KA is backed by a Vector Search index and answers natural-language questions grounded in the documents.
- **Two Genie Spaces** provide natural-language access to the structured Delta tables — one covering alerts and transaction data (Alert360), one covering cases and SAR filings (Case360).
- **One Supervisor Agent (Multi-Agent Supervisor)** orchestrates all five sub-agents (plus an optional sixth: a You.com web-search MCP server for real-time adverse media lookups). When an investigator asks a question, the Supervisor Agent routes it to the appropriate sub-agents, synthesizes the responses, and streams the result back to the UI in real time.

The entire agent graph is captured as JSON specifications and provisioned idempotently by a script that runs as the final task of the data pipeline — no manual UI clicks required for a partner deployment.

### Semantic Graph Search — Vector Search
Beyond the Knowledge Assistant indexes, a dedicated Vector Search endpoint and Delta Sync index covers the graph node corpus. Each node (customer, account, alert, counterparty, watchlist entry) is embedded with a per-type text description. The Graph Explorer's search bar uses this index to find semantically relevant entities — "customers flagged for structuring with offshore connections" — and then pulls their subgraphs from Delta for visualization.

### Graph Visualization — Delta Tables + Optional Lakebase
The customer relationship graph is stored as two Delta tables (`graph_nodes` and `graph_edges`) in Unity Catalog. The Graph Explorer visualizes multi-hop subgraphs — customers, accounts, counterparties, alerts, watchlist matches — using a Cytoscape-based frontend. For latency-sensitive deployments, the graph read path can be switched to **Lakebase** (managed Postgres), reducing query times from 500ms–2s (SQL warehouse) to single-digit milliseconds, with automatic fallback to the warehouse if Lakebase is unavailable.

### Executive Reporting — Lakeview Dashboards
An embedded Lakeview dashboard provides the Investigation Unit Lead view: KPI cards (alert volume, false positive rate, average investigation time, SAR conversion rate), a daily alert volume area chart, an alerts-by-scenario bar chart, a priority/status heatmap, and a Sankey diagram showing the full case resolution flow from detection scenario through analyst team to disposition. The dashboard is generated from a parameterized template at deploy time and embedded directly in the application's Executive Overview tab using a scoped OAuth token.

### Application Hosting — Databricks Apps
The entire investigation platform — FastAPI backend and React frontend — runs as a **Databricks App**. The Apps runtime injects the service principal credentials automatically (OAuth M2M), eliminating the need for PAT tokens or external secret management. Resource bindings declared in the bundle configuration grant the app's service principal `CAN_USE` on the SQL warehouse and `CAN_QUERY` on the Supervisor Agent serving endpoint at deploy time.

### Deployment Automation — Databricks Asset Bundles
The solution ships as two Databricks Asset Bundles: a data bundle (pipeline, dashboard, agent provisioning) and an app bundle (the investigation application). Both are deployed via the Databricks CLI. The data bundle's pipeline runs six tasks in sequence — dashboard template rendering, base data generation, watchlist screening, graph model construction, knowledge base document generation, and agent provisioning — and is idempotent by design. A companion teardown script removes all runtime-created resources (agents, Vector Search index and endpoint, UC schema) in dependency order.

---

## Business Value & Concrete Outcomes

| Metric | Before | After | Improvement |
|---|---|---|---|
| End-to-end case processing time | 3–6 hours | ~10–20 minutes | **8–10× faster** |
| False positive triage burden | 90–95% of alerts require full manual review | Cognitive agents score and surface only high-risk cases | **~75% reduction in false positives** |
| Data gathering across systems | 60–90 min manual, 10+ systems | <1 min via orchestrated data agents | **Eliminated** |
| SAR narrative drafting | 60–120 min from scratch | 2–5 min AI draft for human review | **20–30× faster** |
| Compliance reporting (manager) | 42% of manager time, Excel-based | Real-time embedded dashboard, natural-language queries | **Significant time recapture** |
| Audit-ready documentation | Exception | Default | **Structural improvement** |

For a large institution processing thousands of alerts per month, the expected efficiency gain is **$5–10M annually**, driven primarily by investigator time savings and reduced false positive handling.

---

## Where This Fits in the Sub-Industry

This demo addresses the **banking and payments** sub-industry's most expensive and most scrutinized compliance function. AML program failures carry existential risk — enforcement actions, consent orders, and reputational damage that can cost multiples of the compliance budget itself. Regulators (FinCEN, OCC, FRB, FCA) are increasingly focused on the quality of SAR narratives and the defensibility of investigation workflows, not just the existence of a program.

SherlockAML is positioned as a **Tier 1 and Tier 2 bank accelerator** — institutions large enough to have dedicated AML operations teams but constrained by the same manual workflows that afflict the industry. It is equally relevant to **payments processors and fintechs** subject to BSA/AML obligations who lack the legacy infrastructure to build this capability from scratch.

The demo is designed to be forked and adapted: synthetic data can be replaced with real data sources, the agent graph can be tuned to institution-specific typologies and policies, and the graph backend can be swapped between Delta, Lakebase, or a Neo4j reference implementation included in the repository. The goal is a working, deployable starting point — not a proof of concept.