# SherlockAML: Agentic Anti-Money Laundering Investigation Platform
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: agentic-aml demo.

| Overview |  |
|---|---|
| What it is | SherlockAML is a full-stack AML investigation workspace that collapses 10+ siloed compliance systems into a single Databricks-native application. It deploys a Supervisor Agent over three Knowledge Assistants, two Genie Spaces, and an optional web-search MCP server to automate data gathering, pattern analysis, and SAR narrative drafting—reducing case processing from 3–6 hours to ~10–20 minutes. The solution includes synthetic data generation, automated agent provisioning, an executive AI/BI dashboard, a graph explorer, and a React/FastAPI app deployed as a Databricks App. |
| Intended audience | Teams pursuing AML alert triage and false-positive reduction; Automated SAR narrative generation, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Mosaic AI / GenAI, Agent Bricks, Model Serving, Vector Search, AI/BI Dashboards, AI/BI Genie). |
| Time to deploy | About 2-3 hours for the demo (including data generation, LLM-based document synthesis, and agent provisioning); 3-6 months to a production deployment. |
| Built with | Mosaic AI / GenAI, Agent Bricks, Model Serving, Vector Search, AI/BI Dashboards, AI/BI Genie |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

AML investigation fails at the integration layer: investigators manually bridge ten siloed systems because no single platform spans structured transaction data, unstructured documents, and governed AI reasoning together. Databricks eliminates that gap. Unity Catalog governs every data asset and AI artifact in one place, so structured signals (transactions, alerts, watchlists) and unstructured content (SAR narratives, EDD memos, adverse-media reports) are co-located and auditable. Mosaic AI Agent Bricks provides the Supervisor Agent and Knowledge Assistants that orchestrate multi-step investigation workflows, while Vector Search indexes the document corpus for semantic retrieval. Model Serving hosts the scoring layer. AI/BI Genie spaces expose natural-language analytics over case data without SQL. AI/BI Dashboards surface program-level KPIs for leadership. Databricks Apps delivers the investigator workspace as a governed, identity-aware front end. No stitching, no data movement, no separate AI stack.

**The problem this solves:**

AML investigators in banking and payments spend three to six hours per alert manually pulling data from more than ten disconnected systems, mapping relationships by hand, and drafting SAR narratives from scratch. Ninety percent of those alerts are false positives, yet each one consumes the same full-investigation effort, creating a backlog that grows faster than teams can clear it. Meanwhile, AML unit leads spend nearly half their time assembling compliance reports from spreadsheet exports, with limited ability to demonstrate program effectiveness to regulators. SherlockAML collapses that manual workflow into an agent-augmented process where data gathering, pattern analysis, and narrative drafting are handled by AI agents, and the human investigator focuses on judgment and sign-off.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Investigators manually aggregate data across more than ten siloed systems, spending three to six hours per alert with no automated triage to separate high-risk cases from false positives. | A Multi-Agent Supervisor orchestrates specialized Knowledge Assistants and Genie spaces to gather data, score risk, surface entity relationships, and produce a regulator-ready SAR draft in roughly ten to twenty minutes. |
| SAR narratives are written from scratch each time, with no consistent structure, making audit documentation labor-intensive and inconsistent across investigators. | The Supervisor Agent generates structured SAR drafts grounded in Vector Search over the document corpus, with every source traceable through Unity Catalog governance for audit readiness by default. |
| AML program reporting is assembled manually from spreadsheet exports, limiting the unit lead's ability to demonstrate control effectiveness to regulators in real time. | AI/BI Dashboards and Genie spaces give unit leads live, natural-language access to program KPIs, alert backlog trends, and detection metrics directly from the governed lakehouse. |

## 2. Solution Components
The solution delivers five integrated capabilities across the Databricks Data Intelligence Platform, spanning ingestion through agent-driven investigation and reporting.

| Capability | Purpose | Databricks products |
|---|---|---|
| AML alert triage and false-positive reduction | Score and prioritize incoming alerts automatically, surfacing only high-risk cases for investigator review | Model Serving, Agent Bricks (Knowledge Assistants, Supervisor Agent), Lakeflow, Unity Catalog |
| Automated SAR narrative generation | Draft regulator-ready Suspicious Activity Report narratives from case evidence, ready for human sign-off | Agent Bricks (Supervisor Agent, Knowledge Assistants), Vector Search, Model Serving, Unity Catalog |
| Customer risk graph exploration | Traverse entity relationships and surface hidden network patterns across customers, transactions, and counterparties | Databricks Apps, Agent Bricks (Knowledge Assistants), Lakebase, Unity Catalog |
| Regulatory compliance reporting | Deliver audit-ready program-effectiveness dashboards for AML unit leads and regulators | Genie (natural-language analytics), Lakeflow, Unity Catalog |
| AML investigator workflow automation | Orchestrate end-to-end case investigation across data gathering, pattern analysis, and documentation in a single workspace | Databricks Apps, Agent Bricks (Multi-Agent Supervisor), Vector Search, Model Serving, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_rag_agentic` — bind @ HIGH.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · AI Gateway | Corpus + endpoint governance; model policy, rate limits, safety |
| Ingest | Auto Loader · parsing/chunking | Documents + context into Volumes/tables |
| Index | Mosaic AI Vector Search | Embedding index over chunks |
| Intelligence | Model Serving · FMAPI · Agent Bricks | Retrieval-augmented generation; agents + tools |
| Experience | Databricks Apps | Chat / copilot / agent UI |
| Orchestrate | Workflows | Corpus refresh + index rebuild jobs |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze | Raw documents + context landed as-is | raw_docs, source_tables |
| Silver | Parsed, chunked, cleaned text + metadata | doc_chunks |
| Gold | Vector index + retrieval-ready views; eval sets | vs_index, eval_questions |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic AML data generator (demo only) | Customer profiles, transactions, alerts, cases, SAR filings, watchlist screening results, and graph relationships (nodes and edges) | Generated programmatically by a data-generation notebook pipeline within the Databricks data bundle; results written directly to Unity Catalog Delta tables and a knowledge-base Volume | Regenerated on each full bundle run; incremental rebuilds controlled via a `force_rebuild` flag |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|
| `{{catalog}}.{{schema}}.accounts` | serving | account_id, account_number, account_type, average_balance | Stores financial account records linked to entity profiles, used as a join anchor for transaction and alert en |
| `{{catalog}}.{{schema}}.alerts` | serving | alert_id, customer_id, account_id, scenario_code | Holds transaction-monitoring alert records with scenario classification and disposition status, consumed by in |
| `{{catalog}}.{{schema}}.case_audit_log` | serving | action, action_date, case_id, log_id | Immutable append-only audit trail of all state changes and actions taken on investigation cases, supporting re |
| `{{catalog}}.{{schema}}.cases` | serving | customer_id, account_action, alert_id, assigned_analyst | Tracks the lifecycle of an AML investigation from alert escalation through disposition, serving as the primary |
| `{{catalog}}.{{schema}}.customers` | serving | address_city, address_country, address_line1, address_state | Master entity profile table containing KYC attributes and risk classifications for subjects under investigatio |
| `{{catalog}}.{{schema}}.graph_edges` | serving | source_node_id, source_node_type, target_node_id, target_node_type | Encodes directed relationships between financial entities (e.g. fund flows, shared attributes) for link-analys |
| `{{catalog}}.{{schema}}.graph_node_embeddings` | serving | node_id, node_type, node_label, risk_score | Stores dense vector representations of graph nodes to enable semantic similarity search and anomaly detection  |
| `{{catalog}}.{{schema}}.graph_node_embeddings_index` | serving | node_id, node_type, node_label, risk_score | Managed Vector Index (Delta Sync) over node embeddings, enabling approximate nearest-neighbour retrieval for g |
| `{{catalog}}.{{schema}}.graph_nodes` | serving | node_id, node_type, node_label, risk_score | Canonical registry of all entities (customers, accounts, transactions, etc.) represented as nodes in the finan |
| `{{catalog}}.{{schema}}.sar_filings` | serving | sar_id, case_id, customer_id, filing_type | Records Suspicious Activity Report filings generated from closed cases, including agent-drafted narratives and |
| `{{catalog}}.{{schema}}.transactions` | serving | account_id, amount, branch_id, channel | Core financial transaction ledger used as the primary signal source for alert generation, graph construction,  |
| `{{catalog}}.{{schema}}.v_alert_backlog_by_scenario` | serving | team_name, scenario_code, scenario_name, total_alerts | Aggregated view of open alert volume segmented by detection scenario, supporting backlog management and progra |
| `{{catalog}}.{{schema}}.v_analyst_performance` | serving | team_name, assigned_analyst, total_assigned, closed_count | Aggregates per-analyst throughput, false-positive rate, SAR quality, and case-processing time for performance  |
| `{{catalog}}.{{schema}}.v_analyst_queue` | serving | alert_id, team_name, assigned_analyst, customer_id | Real-time view of open alerts and cases assigned to each analyst, ordered by priority or age, to support workl |
| `{{catalog}}.{{schema}}.v_customer_360` | serving | address_city, address_country, address_line1, address_state | Unified single-entity view combining identity, transaction behaviour, risk scores, screening status, and case  |
| `{{catalog}}.{{schema}}.v_customer_network` | serving | edge_id, source_node_id, source_node_type, source_label | Graph-ready projection of entity relationships (shared accounts, counterparties, beneficial owners) to support |
| `{{catalog}}.{{schema}}.v_executive_kpis` | serving | total_alerts, open_alerts, closed_alerts, false_positive_rate_pct | Programme-level summary metrics (alert backlog, detection rate, regulatory exam readiness, SAR filing counts)  |
| `{{catalog}}.{{schema}}.v_team_performance` | serving | team_name, total_alerts, closed_alerts, open_alerts | Aggregates analyst-level metrics to team or unit level, enabling managers to compare throughput, quality, and  |
| `{{catalog}}.{{schema}}.watchlist_screening` | serving | customer_id, disposition, disposition_by, disposition_date | Records the outcome of screening each monitored entity against sanctions, PEP, and adverse-media watchlists, i |
| `{{catalog}}.{{schema}}.watchlists` | serving | alias_names, country, entity_name, entity_type | Reference table of sanctioned entities, politically exposed persons, and adverse-media subjects used as the ma |

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |

> ℹ️ **Demo-staged data:** 19 serving tables are populated with engineered/example data in the demo (e.g. the Boeing arc); in production they are fed from the §4.1 sources. Per-table lineage, readiness, and `staged` flags are in the build-spec.

## 5. Modules in Detail
### Module 1 — Alert Triage and False-Positive Reduction

**Purpose:** Automatically score and prioritize AML alerts so investigators focus time on genuinely high-risk cases rather than working every alert at equal depth. **Primary persona:** AML Investigator.

**Functionality:** A Multi-Agent Supervisor orchestrates specialized Knowledge Assistants that pull transaction, KYC, and watchlist signals from the lakehouse to produce a risk score and triage recommendation for each alert; investigators review a ranked queue instead of raw, undifferentiated alerts. The workflow reduces the manual data-gathering phase from over an hour to under a minute and surfaces only the cases that warrant full investigation.

**Databricks products:** Agent Bricks (Multi-Agent Supervisor, Knowledge Assistants), Model Serving, Unity Catalog, Lakeflow pipelines, Databricks Apps

---

### Module 2 — SAR Narrative Generation

**Purpose:** Draft regulator-ready Suspicious Activity Report narratives automatically from structured case data, reducing manual authoring from hours to minutes. **Primary persona:** AML Investigator.

**Functionality:** The Multi-Agent Supervisor synthesizes transaction patterns, entity relationships, and prior case documentation retrieved from a Vector Search index over the knowledge corpus to produce a complete, structured SAR draft; the investigator reviews and signs off rather than writing from scratch. The output is audit-ready by default and consistent across analysts.

**Databricks products:** Agent Bricks (Multi-Agent Supervisor, Knowledge Assistants), Vector Search, Model Serving, Unity Catalog, Databricks Apps

---

### Module 3 — Customer Risk Graph Exploration

**Purpose:** Give investigators an interactive view of the entity relationship graph around any customer or account so they can discover hidden connections and typology matches without querying multiple systems. **Primary persona:** AML Investigator.

**Functionality:** A graph explorer surface renders nodes and edges (customers, accounts, transactions, counterparties, beneficial owners) drawn from a managed graph backend, with sub-second query response; investigators can expand any node to traverse the network and identify ring structures, layering patterns, or shared-infrastructure clusters. In the demo, Lakebase Postgres serves the graph reads at single-digit millisecond latency as an alternative to the SQL warehouse path.

**Databricks products:** Lakebase, Unity Catalog, Agent Bricks (Knowledge Assistants), Databricks Apps

---

### Module 4 — Natural-Language Analytics for Investigators

**Purpose:** Let investigators and unit leads ask ad hoc questions about alert volumes, case outcomes, and customer risk distributions in plain English without writing SQL. **Primary persona:** AML Investigator, AML Investigation Unit Lead.

**Functionality:** A Genie space for natural-language analytics sits over the core AML data tables, translating free-text questions into SQL and returning results with explanations; users can explore false-positive rates, case aging, typology breakdowns, and entity-level histories interactively.

**Databricks products:** Genie, Unity Catalog, Databricks Apps

---

### Module 5 — Regulatory Compliance Reporting

**Purpose:** Provide the AML Investigation Unit Lead with an always-current, audit-ready view of program effectiveness metrics that can be shared directly with regulators and the board. **Primary persona:** AML Investigation Unit Lead.

**Functionality:** A Lakeview executive dashboard aggregates alert backlog, SAR filing rates, detection rates, case processing times, and false-positive trends from the lakehouse, refreshed automatically by Lakeflow pipelines; a companion Genie space allows the unit lead to drill into any metric or generate ad hoc compliance summaries without analyst support.

**Databricks products:** Lakeflow pipelines, Genie, Unity Catalog, Databricks Apps

---

### Module 6 — AML Investigator Workflow Automation

**Purpose:** Collapse the end-to-end investigation workflow (data gathering, pattern analysis, SAR drafting, case documentation) into a single agent-augmented workspace so investigators never leave one surface to chase data across external systems. **Primary persona:** AML Investigator.

**Functionality:** A Databricks App front end unifies the alert queue, graph explorer, SAR drafting, and conversational investigation into one interface; behind it, a Multi-Agent Supervisor routes each investigator action to the appropriate Knowledge Assistant, Genie space, or external web-search tool, with all retrieved evidence and agent reasoning logged to Unity Catalog for auditability. Optional integration with an external search tool via an MCP server extends the agent's reach to real-time adverse media and sanctions updates.

**Databricks products:** Databricks Apps, Agent Bricks (Multi-Agent Supervisor, Knowledge Assistants), Genie, Vector Search, Model Serving, Unity Catalog, Lakeflow pipelines

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.299.1 or newer; a configured CLI profile pointing at the target workspace. Workspace features must be enabled: Unity Catalog, serverless compute for jobs, Agent Bricks (Knowledge Assistants and Supervisor Agents visible under "Agents"), Genie Spaces, and Vector Search. The deploying user needs CAN_USE on a SQL warehouse, CAN_MANAGE on the target catalog and schema, and permission to create Knowledge Assistants, Genie Spaces, and Supervisor Agents. Optionally, a You.com API key for the external web-search sub-agent, and Lakebase Autoscaling if graph queries will be served from managed Postgres.

**Compute:** Serverless compute exclusively (data bundle jobs; no pinned Databricks Runtime required).

```bash
# ── 0. Clone the repo ────────────────────────────────────────────────────────
git clone <repo-url>
cd sherlockaml

# ── 1. (Optional) Create the You.com secret scope for web-search sub-agent ──
databricks secrets create-scope youcom --profile <your-profile>
databricks secrets put-secret youcom api_key --profile <your-profile>
# Paste your You.com API key when prompted.

# ── 2. Configure your target workspace ───────────────────────────────────────
# In fins-aml-app-bundle/databricks.yml, copy the example target and fill in:
#   host, workspace_id, warehouse_id
# Leave mas_endpoint_url, mas_endpoint_name, and dashboard_id as placeholders.
# Workspace-specific overrides can go in a gitignored databricks.local.yml.

# ── 3. Deploy and run the data bundle ────────────────────────────────────────
cd fins-aml-data-bundle

# deploy.sh renders the parametrized dashboard template and runs
# `databricks bundle deploy` for the data bundle.
# Prefix with YOUCOM_SECRET_SCOPE/KEY vars if you created the secret above.
./deploy.sh <your-profile> <your-catalog> <your-schema> <your-warehouse-id> false

# Run the pipeline: generates synthetic AML data AND provisions the full
# agent graph (3 Knowledge Assistants, 2 Genie Spaces, Supervisor Agent,
# optional You.com MCP server).
# Expect 60-120 minutes; the knowledge-base notebook and Knowledge Assistant
# indexing inside the agent-provisioning step are the longest tasks.
databricks bundle run aml_data_generation_pipeline --profile <your-profile> \
  --var catalog=<your-catalog> \
  --var schema=<your-schema> \
  --var warehouse_id=<your-warehouse-id> \
  --var force_rebuild=false

# ── 4. Backfill the Supervisor Agent endpoint and dashboard ID ───────────────
# Retrieve the Supervisor Agent serving-endpoint name:
databricks api get "/api/2.0/tiles?tile_type=MAS" --profile <your-profile> \
  | python3 -c "import json,sys; \
    [print(t['serving_endpoint_name']) for t in json.load(sys.stdin)['tiles'] \
     if t['name']=='FIN-AML-mas']"

# Retrieve the dashboard ID:
databricks api get "/api/2.0/lakeview/dashboards" --profile <your-profile> \
  | python3 -c "import json,sys; \
    [print(d['dashboard_id']) for d in json.load(sys.stdin)['dashboards'] \
     if d['display_name']=='AML Executive Dashboard']"

# Plug both values into your target in fins-aml-app-bundle/databricks.yml:
#   mas_endpoint_url: "https://<workspace-host>/serving-endpoints/<name>/invocations"
#   mas_endpoint_name: "<name>"
#   dashboard_id: "<id>"

# ── 5. Deploy the app bundle ─────────────────────────────────────────────────
cd ../fins-aml-app-bundle

# deploy.sh validates config, runs `databricks bundle deploy` (uploads code and
# binds the SQL warehouse and Supervisor Agent serving-endpoint resources),
# resolves and uploads app.yaml, starts the app, runs `databricks apps deploy`,
# and grants the app's service principal read access to the catalog and schema.
./deploy.sh my-workspace <your-profile>
# The app URL is printed on completion.
```

**Validation:** The app deploy script waits for the app to reach RUNNING status and prints the app URL on success. Open the URL, sign in with your Databricks identity, and confirm the Executive Overview loads with data. For the agent graph, use the Databricks playground to send a test message through the Supervisor Agent and verify responses from the Knowledge Assistants and Genie Spaces. If Lakebase is enabled, open the Graph Explorer and confirm query latency is in the tens-of-milliseconds range; check Postgres index-scan counts via `pg_stat_user_tables` for `graph_nodes` and `graph_edges` to confirm the read path is active.

> **Note:** The agent graph components (Knowledge Assistants, Genie Spaces, and the Supervisor Agent) are provisioned by the data bundle pipeline's `provision_agents` task rather than by an Asset Bundle. They are not deployable via `databricks bundle deploy` directly. If a re-deploy is needed for agents only, re-run the pipeline or invoke the agent-provisioning script directly against the target workspace.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Governance / Security** — governed corpus + AI-Gateway-mediated model access; no direct external LLM.
- **Reliability** — model failover and rate limits live in the gateway, not the app.
- **Performance Efficiency** — serverless retrieval + serving scale with demand.
- **Production gap-fill (for IGs):** real corpus + refresh, retrieval + answer evals, guardrails,
  human feedback loop, cost/telemetry monitoring.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Foundation | Workspace + UC + access; deploy the demo | Running reference | 1-2 weeks |
| Data integration | Connect sources; map to the target tables; data quality | Production data flowing | 2-4 weeks |
| Hardening | Governance, CI/CD, observability, tuning | Production-ready | 2-3 weeks |
| Go-live | UAT, validation, cutover | Live | 1-2 weeks |

## 8. Professional Services Sizing
| Scenario | Scope | Indicative PS effort |
|---|---|---|
| Small | Supported sources, light governance, single environment | S |
| Medium | Some custom ingestion, multi-environment, standard governance | M |
| Large | Complex/custom integration, strict compliance, multi-region | L |

## 9. Resources & Next Steps
| Resource | Location |
|---|---|
| Source code | demo repository |
| Product documentation | docs.databricks.com |
| Guided build | Engage your Databricks Solutions Architect or a partner |

*Prepared by Databricks Field Engineering. Generated from the demo's `.demo-meta.yaml` + Unity Catalog schema.*
