# Private Equity Portfolio Monitor — Databricks Lakehouse Demo
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: portfolio-monitor demo.

| Overview |  |
|---|---|
| What it is | A fully deployed private equity portfolio monitoring platform built on Databricks, demonstrating medallion lakehouse ingestion from 8 source systems, AI-powered extraction of KPIs and covenants from 210 quarterly PDF packages, ML credit-risk early warning, a multi-agent supervisor, and a React/FastAPI Databricks App — all governed by Unity Catalog. The demo shows how covenant breaches are detected automatically within hours of data landing, replacing days of manual analyst work. |
| Intended audience | Teams pursuing Portfolio Monitoring; Document Intelligence, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Lakebase, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 1.5–2 hours for the demo (including synthetic data generation and the full pipeline and model training run); 3–6 months to a production deployment. |
| Built with | Data Engineering (Lakeflow), Lakebase, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Private equity portfolio monitoring spans structured fund accounting and position data, unstructured quarterly reporting documents, predictive credit risk models, and natural-language analytics — capabilities that a stitched stack forces across four or five separate tools with no shared governance. The Databricks Data Intelligence Platform unifies all of it. Lakeflow pipelines ingest and refine multi-source position and performance data through a governed medallion architecture, while Lakebase and Lakehouse Federation bring legacy data warehouses into the same query layer without migration. Databricks SQL and AI/BI Genie deliver governed self-service analytics over curated gold tables. Mosaic AI and MLflow manage the full credit-risk model lifecycle from Feature Store through batch scoring on Model Serving. A Multi-Agent Supervisor orchestrates natural-language reasoning across both structured and document data. Unity Catalog enforces lineage, column-level masking, and access control across every layer — one platform, one governance boundary.

**The problem this solves:**

PE credit teams operating across multiple fund accounting, order management, market data, and portfolio reporting systems face a structural lag problem: covenant breaches surface weeks after the signal was present in the data, quarterly document packages are processed manually at high analyst cost, and position data reconciliation consumes recurring analyst time because no single governed source of truth exists. Historical fund performance locked in legacy warehouses requires DBA intervention to answer LP questions. This solution replaces that fragmented, latency-prone workflow with continuous automated ingestion, AI-powered document extraction, ML-driven early warning, and a conversational analytics layer — compressing multi-day manual cycles into near-real-time monitoring.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Analysts manually re-key KPIs from quarterly PDF packages into spreadsheets, delaying covenant breach detection by weeks. | Lakeflow pipelines and AI document extraction automatically parse quarterly packages and score extraction confidence, surfacing covenant headroom alerts within the hour data lands. |
| Position and performance data disagrees across fund accounting, order management, and reporting systems, making reconciliation a standing weekly task. | A unified medallion lakehouse ingests all source systems through governed Lakeflow pipelines, producing a single reconciled gold layer for analytics and reporting. |
| Historical fund performance locked in legacy data warehouses requires DBA involvement to answer LP questions. | Lakebase and Lakehouse Federation expose legacy warehouse data through Databricks SQL and a Genie space for natural-language analytics, eliminating the DBA bottleneck. |

## 2. Solution Components
The solution spans five capability areas, each mapped to the Databricks products that deliver it.

| Capability | Purpose | Databricks products |
|---|---|---|
| Portfolio Monitoring | Unified, continuously refreshed view of positions, NAV, returns, and fund-level KPIs across all portfolio companies and funds | Lakeflow Declarative Pipelines, Unity Catalog, Databricks SQL, Databricks Apps |
| Document Intelligence | Automated extraction of financial KPIs, covenant metrics, and management commentary from quarterly reporting packages, with confidence scoring and human-review alerting | `ai_parse_document` (Mosaic AI), Lakeflow Declarative Pipelines, Databricks SQL Alerts, Unity Catalog |
| Credit Risk Early Warning | ML model that scores portfolio companies on deterioration probability each quarter, surfacing at-risk positions before a covenant breach occurs | Feature Engineering (Feature Store), Model Serving, Unity Catalog, Databricks Apps |
| Covenant Compliance Automation | Continuous headroom monitoring with automated alerts that fire within the hour data lands, replacing manual spreadsheet review | Databricks SQL Alerts, Lakeflow Declarative Pipelines, Databricks SQL, Databricks Apps |
| Legacy Data Warehouse Modernization | Federated query access to historical fund performance and client-account data held in legacy systems, without a full migration | Lakehouse Federation, Unity Catalog, Genie (natural-language analytics over federated and lakehouse gold tables) |
| AI-Powered Portfolio Q&A | Natural-language answers that combine live structured analytics with document-grounded evidence from quarterly reporting packages | Multi-Agent Supervisor (Agent Framework), Genie, Model Serving, Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind_with_review @ MED.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · Lakebase roles | Analytical governance + operational access; unified identity |
| Store — OLTP | Lakebase (Postgres) | Low-latency app state, transactional reads/writes |
| Store — analytical | Delta Lake / UC tables | Governed system of record + analytics/ML |
| Sync | Lakebase ↔ lakehouse | Keep operational + analytical copies coherent |
| Intelligence | Model Serving · Genie · SQL | Endpoints the app calls |
| Experience | Databricks Apps | Interactive UI / API |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Operational | App reads/writes to Lakebase (OLTP) | app_sessions, transactions |
| Silver/Gold | Synced into the governed lakehouse; conformed + aggregated | orders, daily_activity |
| Serving | Governed endpoints the app calls back into | scoring_endpoint, genie_room |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| genie_space | Natural-language analytics over the solution's gold tables |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| SEI (fund accounting system) | NAV, capital calls, distributions | Auto Loader reading parquet drops into a Lakeflow Declarative Pipeline bronze streaming table | Continuous streaming as files land |
| Bloomberg (market data) | Security reference data and daily pricing across the monitored security universe | Auto Loader reading parquet drops into a Lakeflow Declarative Pipeline bronze streaming table | Continuous streaming as files land |
| Charles River (order management system) | Positions, orders, compliance checks | Auto Loader reading parquet drops into Lakeflow Declarative Pipeline bronze streaming tables | Continuous streaming as files land |
| Addepar (portfolio reporting) | Portfolio structures and returns | Auto Loader reading parquet drops into a Lakeflow Declarative Pipeline bronze streaming table | Continuous streaming as files land |
| GoldenSource (security master) | Security master reference data | Auto Loader reading parquet drops into a Lakeflow Declarative Pipeline bronze streaming table | Continuous streaming as files land |
| Salesforce (CRM) | Deal pipeline data | Auto Loader reading parquet drops into a Lakeflow Declarative Pipeline bronze streaming table | Continuous streaming as files land |
| Quarterly reporting packages (PDF) | Financial statements, covenant compliance certificates, management letters | PDFs landed to a Unity Catalog Volume; parsed via `ai_parse_document` into bronze extraction tables | Quarterly batch; confidence scoring triggers a SQL alert for low-confidence extractions requiring human review |
| Legacy data warehouses (2 systems) | Historical fund performance and client account data | Lakehouse Federation over a Lakebase PostgreSQL connection; queried in place without full migration | Federated query on demand; no scheduled copy |

> All sources are synthetic/demo-only. No live external system connections are required.

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |


## 5. Modules in Detail
### Module 1 — Lakehouse Data Foundation

**Purpose:** Ingest, unify, and govern position and fund data from the full set of capital-markets source systems into a single, continuously updated lakehouse. **Primary persona:** Data Engineer / Platform Team.

**Functionality:** A Lakeflow Declarative Pipeline streams raw files through a bronze landing layer, applies SCD2 change tracking and data-quality expectations in silver, and materializes gold-layer views and ML feature tables ready for analytics and scoring. Legacy data warehouse history is joined to live lakehouse data through Lakehouse Federation, eliminating the need for a DBA to answer historical fund-performance questions.

**Databricks products:** Lakeflow Declarative Pipelines (Auto Loader, SCD2, quality expectations, materialized views), Unity Catalog, Lakehouse Federation (Lakebase PostgreSQL connection)

---

### Module 2 — Portfolio Analytics and Reporting

**Purpose:** Give portfolio managers and analysts a governed, self-service view of fund NAV, positions, returns, and deal pipeline across all source systems. **Primary persona:** Portfolio Manager / Investment Analyst.

**Functionality:** Users explore consolidated fund and position data through interactive dashboards built on gold-layer materialized views, and ask natural-language questions via a Genie space that translates plain-English queries directly into SQL over those same tables. The combination covers both structured reporting and ad-hoc investigation without requiring SQL expertise.

**Databricks products:** Databricks Dashboards, Genie (natural-language analytics over gold tables), Unity Catalog, Serverless SQL Warehouse

---

### Module 3 — Document Intelligence and KPI Extraction

**Purpose:** Automatically parse quarterly reporting packages (financial statements, covenant certificates, and management letters) and extract structured KPIs with confidence scoring. **Primary persona:** Credit Analyst.

**Functionality:** An ingestion job applies `ai_parse_document` to each incoming PDF, writing extracted financial metrics, covenant values, and management commentary into structured tables alongside a per-field confidence score. A SQL alert fires when extraction confidence falls below threshold, routing low-quality results to a human reviewer rather than silently propagating errors downstream.

**Databricks products:** Lakeflow (document ingestion job), `ai_parse_document` (built-in AI function), Unity Catalog Volumes, Serverless SQL Warehouse, SQL Alerts

---

### Module 4 — Covenant Compliance Monitoring

**Purpose:** Continuously monitor covenant headroom for every portfolio company and alert the deal team within the hour a breach or near-breach condition appears in the data. **Primary persona:** Credit Analyst / Portfolio Manager.

**Functionality:** Gold-layer materialized views compute headroom metrics against each company's covenant thresholds on every pipeline refresh; SQL alerts are configured for both confirmed breaches and headroom below a warning threshold, so the team receives notification as soon as new data lands rather than at the next quarterly review.

**Databricks products:** Lakeflow (gold materialized views), Serverless SQL Warehouse, SQL Alerts, Databricks Dashboards

---

### Module 5 — Credit Risk Early Warning

**Purpose:** Score each portfolio company's probability of financial deterioration one quarter ahead of a potential covenant breach, giving the deal team time to act. **Primary persona:** Risk Manager / Credit Analyst.

**Functionality:** A machine-learning model trained on historical financial KPIs and fund-accounting signals is registered in Unity Catalog and served for batch scoring; a scheduled scoring job writes updated risk scores back to the lakehouse, where they surface in the portfolio monitor application and trigger alerts when a company crosses a high-risk threshold.

**Databricks products:** Databricks Feature Store, MLflow (model training and registration), Unity Catalog (model registry), Model Serving (batch scoring endpoint), Lakeflow (scoring job), SQL Alerts

---

### Module 6 — AI Agent for Portfolio Q&A

**Purpose:** Let analysts ask complex, cross-source questions in natural language and receive answers that combine live structured data with insights drawn from quarterly document commentary. **Primary persona:** Investment Analyst / Portfolio Manager.

**Functionality:** A Multi-Agent Supervisor orchestrates two tools: a Genie tool that generates and executes SQL over gold-layer portfolio tables, and a document-search tool that retrieves relevant passages from extracted quarterly-package text. The agent synthesizes both signals into a single coherent response, enabling questions such as which companies are trending toward covenant breach and what management has said about the underlying drivers.

**Databricks products:** Multi-Agent Supervisor (LangGraph-based), Genie (NL-to-SQL tool), Model Serving (agent endpoint), Unity Catalog (model and tool registration)

---

### Module 7 — Portfolio Monitor Application

**Purpose:** Deliver a unified, role-aware front end that surfaces portfolio health, covenant status, risk scores, and AI-agent access in a single governed interface. **Primary persona:** Portfolio Manager / LP Relationship Manager.

**Functionality:** A Databricks App hosts a React and FastAPI application that presents dashboards, covenant scorecards, ML risk scores, and an embedded chat interface to the AI agent; the app runs under its own service principal with scoped permissions, so access to underlying data and endpoints is governed through Unity Catalog grants rather than individual user credentials.

**Databricks products:** Databricks Apps (React + FastAPI), Unity Catalog (service-principal grants, column masking), Model Serving (agent endpoint consumption), Serverless SQL Warehouse

---

### Module 8 — Data Governance and Access Control

**Purpose:** Enforce column-level data masking, capture end-to-end lineage, and ensure that sensitive client-account and fund data is visible only to authorized roles. **Primary persona:** Data Governance Officer / Compliance Team.

**Functionality:** Unity Catalog column masks are applied to sensitive fields in client-account and fund tables, with masking policies that can be toggled live to demonstrate the effect of role-based access; the Unity Catalog lineage graph traces every asset from raw source file through pipeline transformations to the gold tables and downstream consumers, supporting audit and regulatory review.

**Databricks products:** Unity Catalog (column masking with `SET MASK`, lineage graph, data classification), Lakeflow (lineage-tracked pipeline)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace on AWS with serverless compute, a SQL warehouse, and Unity Catalog enabled. Permissions to create catalogs, run serverless jobs and pipelines, and deploy Databricks Apps and Model Serving endpoints. [Databricks CLI](https://docs.databricks.com/dev-tools/cli/) ≥ 0.281, authenticated against your workspace. Python 3.10+ locally (the synthetic-data generators require `pandas`, `pyarrow`, and `reportlab`).

**Compute:** Serverless compute throughout (jobs, pipelines, and the SQL warehouse). No pinned Databricks Runtime is required.

```bash
# 1. Clone the repository
git clone https://github.com/databricks-field-eng/portfoliomonitordemo.git
cd portfoliomonitordemo

# 2. Authenticate the CLI (substitute your workspace host and profile name)
databricks auth login --host https://<your-workspace> --profile <your-profile>

# 3. One-shot idempotent setup:
#    - Creates catalog, schemas, and UC volumes
#    - Generates synthetic source data and 210 quarterly-package PDFs
#    - Uploads data and PDFs to the UC volume
#    - Deploys the Asset Bundle (Lakeflow pipeline, jobs, SQL alerts,
#      Model Serving endpoints, and the Databricks App)
#    - Runs the Lakeflow pipeline (bronze → silver → gold) and the
#      ML training job
#    - Applies column masking policies
#    - Grants the app service principal warehouse, serving-endpoint,
#      and job permissions via UC grants
#    - Creates the Genie space via the Genie REST API (genie_space.py)
#    - Provisions the Lakebase PostgreSQL instance and UC federation
#      connection for legacy-DW data (rebuild_federation.sh)
./setup/setup.sh

# 4. Start the Databricks App
databricks bundle run ironshore_portfolio_monitor

# Optional environment overrides (export before running setup.sh):
#   DATABRICKS_PROFILE   – CLI profile to use
#   WAREHOUSE_ID         – target SQL warehouse
#   CATALOG              – destination catalog name
#   BUNDLE_TARGET        – bundle deployment target (e.g. dev / prod)
```

**Validation:** `setup/setup.sh` is idempotent and exits non-zero on failure; a clean run with a zero exit code confirms all layers deployed successfully. After the app starts, confirm the Lakeflow pipeline has completed a full bronze-to-gold run, that the ML scoring job has produced credit-risk scores, and that the SQL alerts for covenant breach and extraction-confidence thresholds are active in the workspace. The Genie space ID is printed to stdout by `setup/genie_space.py create` and must be non-empty for the supervisor agent's natural-language analytics tool to function.

> **Note on non-Bundle components:** The Genie space and the Lakebase PostgreSQL legacy-DW federation connection are not expressible as Databricks Asset Bundle resource types. Both are fully scripted and wired into `setup/setup.sh` and `setup/teardown.sh` — no manual UI steps are required. See `MANUAL_DEPLOY.md` for the complete inventory.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Performance Efficiency** — Postgres-native OLTP for the app; lakehouse for analytics/ML.
- **Governance** — one governed analytical system of record behind the operational tier.
- **Reliability** — managed Postgres + coherent sync instead of a bolted-on external DB.
- **Production gap-fill (for IGs):** real auth/SSO, connection pooling + scaling, sync SLAs and
  conflict handling, backup/DR for the operational tier.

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
