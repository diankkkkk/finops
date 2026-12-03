# LP / Investor Reporting — Buyside Office of the CFO
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cap-markets-lp-reporting demo.

| Overview |  |
|---|---|
| What it is | Demonstrates how a private-markets manager can assemble per-LP quarterly investor reports (ILPA Reporting Template v2.0) at scale on Databricks. Side-letter terms are extracted to structured data via Vector Search, capital-account metrics (IRR, DPI, TVPI, RVPI) are computed by governed Unity Catalog functions, and a four-agent supervisor assembles each LP's letter in parallel with a full chain of custody. The demo includes a planted $1.56M MFN fee anomaly caught before distribution, an honest agent refusal on ambiguous terms, four-eyes CFO approval, and a versioned restatement trail. |
| Intended audience | Teams pursuing LP investor reporting; Side-letter term extraction and fee reconciliation, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Unity Catalog (Governance), Vector Search, Mosaic AI / GenAI, Databricks Apps, Lakebase, Data Warehousing (Databricks SQL)). |
| Time to deploy | About 1.5–2 hours for the demo (including the data build); 8–12 weeks to a production deployment. |
| Built with | Unity Catalog (Governance), Vector Search, Mosaic AI / GenAI, Databricks Apps, Lakebase, Data Warehousing (Databricks SQL) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**
LP reporting demands a single governed lineage from raw cash-flow transactions through computed LP-level metrics to a signed, auditable deliverable — with unstructured side-letter obligations resolved alongside structured fund data at every step. Databricks delivers this on one platform: Delta Lake and Lakebase provide the transactional, versioned foundation; Unity Catalog enforces column-level governance and a chain of custody across every metric; Databricks SQL and AI/BI Genie expose those governed views to analysts without moving data; Vector Search retrieves the relevant side-letter clauses that shape each LP's calculations; and a Mosaic AI multi-agent supervisor assembles, reviews, and routes the final report through a CFO approval workflow surfaced in a Databricks App. No external orchestration layer, no ungoverned hand-offs between systems.

**The problem this solves:**
Buy-side CFO teams producing quarterly LP reports today stitch together fund-accounting exports, spreadsheet waterfalls, manual side-letter lookups, and email-based approval chains. The result is a process that is slow, error-prone, and impossible to audit at the individual LP level. Regulatory and LP expectations — ILPA templates, side-letter commitments, per-LP IRR and MOIC computed from that LP's own dated cash flows — raise the bar further. This solution replaces that fragmented workflow with an automated, governed pipeline that honors side-letter terms programmatically, computes per-LP metrics from source data, and produces a report with a verifiable chain of custody for every number.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Analysts manually export fund-accounting data, rebuild waterfalls in spreadsheets, and look up side-letter obligations by hand, introducing errors and consuming days of cycle time. | Lakeflow pipelines and Lakebase materialize per-LP metrics automatically from source transactions, with Vector Search resolving applicable side-letter terms at compute time. |
| Side-letter compliance is checked informally and inconsistently, creating regulatory and LP-relationship risk that is invisible until a dispute arises. | Unity Catalog governed functions encode side-letter logic as versioned, auditable UC functions applied uniformly to every LP's calculation, with full lineage to source data. |
| Report approval is managed over email with no structured audit trail, making it impossible to demonstrate four-eyes review or reconstruct who approved which numbers. | A Databricks App surfaces a CFO approval workflow backed by a Lakebase audit log, capturing every review action and producing a chain of custody tied to the final delivered report. |

## 2. Solution Components
| Capability | Purpose | Databricks products |
|---|---|---|
| LP investor reporting | Produce ILPA-style LP reports from governed fund and cash-flow data | Lakeflow, Unity Catalog, Databricks SQL, Databricks Apps |
| Side-letter term extraction and fee reconciliation | Retrieve side-letter clauses and reconcile fees to LP-specific terms | Vector Search, Agent Bricks, Model Serving, Unity Catalog |
| Multi-agent report assembly | Orchestrate specialist agents to draft narratives, tables, and supporting rationale | Agent Bricks, Model Serving, Unity Catalog |
| Four-eyes approval and audit trail | Enforce reviewer sign-off and preserve lineage for every reported number | Databricks Apps, Unity Catalog, Lakeflow |
| MFN compliance monitoring | Detect and flag most-favored-nation term conflicts across LP agreements | Vector Search, Agent Bricks, Model Serving, Unity Catalog |
| Natural-language analytics for CFO and IR | Ask questions over governed metrics and explanations in plain language | Genie, Unity Catalog, Databricks SQL |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind @ HIGH.)*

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
| vector_search_index | Created by scripts from the side-letter source table |
| genie_space | Natural-language analytics over the solution's gold tables |
| mosaic_ai_serving_endpoint | Serves the solution's model for real-time/batch scoring |
| databricks_app | Interactive front end for the solution |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Fund operations foundation data (upstream CFO Demo Hub layer) | Fund-level operational data used as the foundation for LP reporting calculations | Batch materialization into Delta tables via a Databricks script (idempotent setup and load) | On-demand (re-run during setup or when upstream changes) |
| Synthetic LP reporting layer (demo-generated) | Seeded, generated LP reporting data derived from the upstream foundation (for demo purposes) | Batch generation into Delta tables via a Databricks script (seeded and idempotent) | On-demand (re-run during setup) |
| Side-letter documents (demo corpus) | Side-letter terms used for entitlement and term-aware reporting; indexed for retrieval | Batch load into Delta followed by Vector Search index build using DELTA_SYNC with hybrid search | On-demand (rebuild when the corpus changes) |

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
### Module 1 — LP Reporting Data Foundation and Metric Computation
**Purpose:** Produce LP-specific, period-specific investor reporting metrics from governed fund operations data. **Primary persona:** Fund accountant / reporting analyst.  
**Functionality:** Lakeflow pipelines materialize the reporting layer and compute per-LP metrics from each LP’s dated cash flows, ensuring calculations reflect the correct ownership, timing, and allocations for the reporting period. Outputs are exposed through governed SQL objects for downstream reporting and analytics.  
**Databricks products:** Lakeflow pipelines, Unity Catalog, Databricks SQL

### Module 2 — Side-Letter Term Ingestion, Extraction, and Retrieval
**Purpose:** Convert side-letter documents into structured, searchable terms that can be applied automatically in reporting. **Primary persona:** Legal operations / fund operations analyst.  
**Functionality:** Side-letter content is ingested and indexed so users and downstream automation can retrieve relevant clauses (for example, fee breaks, reporting obligations, or bespoke calculations) with semantic and keyword search. Extracted terms are stored in governed form for controlled reuse.  
**Databricks products:** Vector Search, Unity Catalog, Lakeflow pipelines

### Module 3 — Fee and Expense Reconciliation Against Side-Letter Terms
**Purpose:** Validate that LP-level fees and related calculations honor negotiated side-letter terms. **Primary persona:** Controller / fund finance.  
**Functionality:** The solution reconciles computed fees and allocations to the applicable side-letter provisions and flags exceptions for review, supporting consistent application of bespoke terms across LPs. Results feed the reporting workflow and the audit trail.  
**Databricks products:** Databricks SQL, Unity Catalog, Lakeflow pipelines

### Module 4 — Multi-Agent Report Assembly (ILPA Template Output)
**Purpose:** Assemble an investor-ready report package with traceable numbers and narrative support. **Primary persona:** Reporting analyst.  
**Functionality:** A Multi-Agent Supervisor orchestrates specialist agents to gather required metrics, apply LP-specific terms, draft commentary, and assemble the ILPA-style report outputs, with citations back to governed data and retrieved side-letter evidence. In the demo, this targets an ILPA Reporting Template v2.0-style quarterly package.  
**Databricks products:** Agent Bricks (Multi-Agent Supervisor), Model Serving, Vector Search, Unity Catalog

### Module 5 — Natural-Language Analytics and Ad Hoc Investor Questions
**Purpose:** Enable business users to answer investor reporting questions quickly using governed data. **Primary persona:** Office of the CFO analyst / investor relations.  
**Functionality:** A Genie space provides natural-language analytics over governed views and functions so users can ask questions about performance, cash flows, fees, and LP-specific outcomes and receive explainable results grounded in the reporting layer.  
**Databricks products:** Genie, Databricks SQL, Unity Catalog

### Module 6 — Four-Eyes Approval Workflow and Chain-of-Custody Audit Trail
**Purpose:** Enforce controlled release of investor reports with full traceability for every number and decision. **Primary persona:** CFO / Controller.  
**Functionality:** A Databricks App supports preparation, review, and four-eyes approval, capturing who generated outputs, what inputs were used, what checks passed, and what was approved before distribution. The workflow records an auditable chain of custody across calculations, agent outputs, and approvals.  
**Databricks products:** Databricks Apps, Lakebase, Databricks SQL, Unity Catalog

### Module 7 — MFN Compliance Monitoring and Ongoing Term Drift Detection
**Purpose:** Monitor most-favored-nation obligations and detect when new or updated terms require action. **Primary persona:** Compliance / legal operations.  
**Functionality:** The solution continuously evaluates side-letter terms for MFN-relevant clauses and compares them across LPs to identify potential entitlement gaps or inconsistencies, generating review items for compliance sign-off. Monitoring outputs are governed and auditable for downstream reporting and controls.  
**Databricks products:** Vector Search, Lakeflow pipelines, Databricks SQL, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Unity Catalog enabled; a pre-provisioned Vector Search endpoint (shared, not created by this demo); a pre-provisioned Lakebase instance (optional — the app falls back to a SQL warehouse when not configured); a SQL warehouse; the Databricks CLI installed and authenticated; Python environment with repo dependencies installed.

**Compute:** Serverless SQL is used for governed views and UC functions; the Databricks App runtime is serverless. No pinned Databricks Runtime cluster is required for the deploy path.

```bash
# 0. Clone the repo and install dependencies
git clone <repo-url>
cd cap-markets-lp-reporting
pip install -r requirements.txt

# 1. Set workspace resource names (Vector Search endpoint, SQL warehouse,
#    Lakebase host, catalog/schema targets, etc.) via a local .env file,
#    then source it
set -a && . ./.env && set +a

# 2. Build the data foundation
python scripts/setup.py               # create the UC schema (idempotent)
python scripts/load_upstream.py       # materialize the fund-operations foundation
python scripts/generate_data.py       # generate the LP-reporting layer (seeded)
python scripts/apply_sql.py           # deploy governed UC functions and semantic views

# 3. Build the Vector Search index over the side-letter corpus
python scripts/build_vector_index.py  # DELTA_SYNC, HYBRID index using databricks-gte-large-en

# 4. Deploy the Databricks App (stages shared libraries, injects resource names,
#    and deploys the flat app tree)
python scripts/deploy_app.py          # add --build to run an npm production build first
```

**Validation:** Run `python scripts/validate.py` to execute the full validation suite (39 checks covering schema, data, UC functions, Vector Search index, and app reachability). Run `python scripts/benchmark.py` to grade the 20 Genie discovery benchmarks and confirm expected accuracy. Run `python scripts/validate.py --config-lint` to confirm no catalog, schema, or resource name is hard-coded outside the central config.

**Note — components not deployable via Asset Bundle:** The following require manual provisioning steps outside the bundle and are each covered by the scripts above or by workspace UI actions:

- **Vector Search index** — DAB does not manage Vector Search indexes; use the index-build script after the shared endpoint is in place.
- **Genie space** — created manually in the workspace UI; point it at the governed semantic views and paste the space instructions and benchmark questions from the planning artifacts.
- **Multi-agent supervisor endpoint** — the supervisor and specialist agents are defined in code, but serving the supervisor as a Mosaic AI managed endpoint is a manual Agent Bricks step and is not a DAB resource.
- **Lakebase instance** — a shared workspace prerequisite; configure the relevant environment variables to enable the Lakebase path, or leave unset to use the SQL warehouse fallback.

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
