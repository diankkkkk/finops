# Agentic Controller Workbench — CFO Office
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cfo-controller-ai-workbench demo.

| Overview |  |
|---|---|
| What it is | A GL-to-Risk reconciliation demo for bank CFO-office controllers that detects breaks between the General Ledger and the Risk system, quantifies the trapped regulatory capital (RWA/CET1), and drives each break to resolution through an agentic maker-checker workflow: an AI analyst investigates against governed evidence in Unity Catalog, proposes a fix, a human Lead Controller approves, and the correction is applied at source — auto-resolving the break and releasing capital. Every state transition, AI proposal, and evidence citation is persisted with a full audit trail. |
| Intended audience | Teams pursuing GL-to-Risk reconciliation automation; Regulatory capital (RWA) break triage, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Mosaic AI / GenAI, Model Serving, Vector Search, Unity Catalog (Governance), Lakebase, Databricks Apps). |
| Time to deploy | About 45–60 minutes for the demo (including data build and Vector Search index creation); 3–6 months to a production deployment. |
| Built with | Mosaic AI / GenAI, Model Serving, Vector Search, Unity Catalog (Governance), Lakebase, Databricks Apps |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

GL-to-Risk reconciliation spans two fundamentally different data regimes: immutable analytical facts (positions, rates, collateral, counterparty master) and mutable transactional workflow state (break status, approvals, audit transitions). A stitched stack forces those regimes apart and breaks governance. Databricks unifies them: Delta Lake and Databricks SQL hold the golden-source facts under Unity Catalog governance, while Lakebase provides the transactional Postgres layer for workflow state, all within the same trust boundary. Mosaic AI and Foundation Model APIs power the agentic investigation loop, and a Vector Search index over the resolved-break knowledge base grounds AI proposals in prior evidence. Model Serving delivers the scoring layer, and a Databricks App ties the entire maker-checker workflow into a governed, auditable front end, with no data leaving the platform.

**The problem this solves:**

In banking and payments, data breaks between the General Ledger and the Risk system cause Risk-Weighted Assets to be overstated and regulatory capital to be trapped. Controllers today work these breaks manually: hunting across systems for evidence, applying fixes outside any governed workflow, and leaving no reconstructable audit trail. The result is slow resolution cycles, capital that stays locked longer than necessary, and reconciliation processes that cannot satisfy a regulatory examiner. This solution replaces that manual process with an agentic maker-checker workflow where AI investigates each break against governed evidence, proposes a resolution, a human approves it, and the fix is applied at source, releasing trapped capital and producing a complete, immutable audit trail automatically.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Controllers manually cross-reference GL and Risk positions across disconnected systems, with no governed evidence trail and no enforced approval workflow. | An agentic AI investigates each break against Unity Catalog golden-source data, proposes an evidence-cited resolution, and a maker-checker workflow enforces human approval before any fix is applied. |
| Data breaks persist until a controller has bandwidth to work them, keeping RWA overstated and regulatory capital trapped for days or weeks. | Approved fixes are written back to the canonical Risk position and detection re-runs automatically, releasing trapped capital and updating the capital-impact dashboard in real time. |
| Audit evidence is scattered across emails, spreadsheets, and manual notes, making regulatory reconstruction slow and incomplete. | Every state transition, AI proposal, evidence reference, and approval is persisted in Lakebase and queryable through Unity Catalog, producing a complete and reconstructable audit trail by design. |

## 2. Solution Components
The Agentic Controller Workbench delivers five interconnected capabilities that take a CFO-office controller from break discovery through governed AI investigation to audited remediation and capital release.

| Capability | Purpose | Databricks products |
|---|---|---|
| GL-to-Risk reconciliation detection | Continuously derives data breaks between General Ledger and Risk positions by comparing against golden-source reference data | Lakeflow pipelines, Unity Catalog, SQL warehouse |
| Regulatory capital break triage | Quantifies RWA and CET1 capital trapped by each break type and surfaces capital-impact analytics to controllers | Unity Catalog, Genie space, Databricks Apps |
| Agentic break investigation | Runs a tool-calling AI loop over governed evidence to produce an evidence-cited resolution proposal for each break | Mosaic AI Agent Framework, Model Serving (Foundation Model APIs), Vector Search |
| Maker-checker approval workflow | Enforces human-in-the-loop approval with role-separated analyst and approver identities, full state-transition audit trail, and write-back of corrections to source | Lakebase (Postgres), Unity Catalog, Databricks Apps |
| Basel III / CRR compliance grounding | Grounds AI proposals in a searchable knowledge base of resolved breaks and regulatory reference material to support CRR-aligned remediation reasoning | Vector Search, Unity Catalog |
| Controller productivity workbench | Provides a unified front end for break management, capital dashboards, counterparty views, and configuration uploads | Databricks Apps, Unity Catalog, SQL warehouse |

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
| vector_search_endpoint | Vector Search endpoint |
| vector_search_index | DELTA_SYNC index |
| databricks_app | Interactive front end for the solution |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| None (demo uses synthetic data only) | Synthetic GL positions, Risk positions, golden-source configuration (FX rates, counterparty master, risk-weight config, collateral register), and supporting evidence datasets used for break detection and investigation | Seeded into Unity Catalog by an automated setup script during deployment (procedural table creation and data load) | On deployment and when the setup is re-run (no external feed refresh) |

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
### Module 1 — GL-to-Risk Reconciliation Monitoring

**Purpose:** Continuously derive and surface data breaks between the General Ledger and the Risk system so controllers have a single, governed view of every open discrepancy. **Primary persona:** Finance Analyst / Lead Controller.

**Functionality:** A break-detection process compares live Risk positions against golden-source configuration (FX rates, counterparty master, risk-weight config, collateral register) held in Unity Catalog and classifies each divergence by type — covering misclassification, FX mismatch, collateral gaps, CRM ineligibility, maturity mismatch, and LEI mapping gaps. Controllers see the full break inventory in a filterable table with severity, capital impact, and current workflow state.

**Databricks products:** Unity Catalog (golden-source facts and Risk positions), SQL Warehouse (break-detection queries), Databricks Apps (controller UI)

---

### Module 2 — Regulatory Capital (RWA) Impact Dashboard

**Purpose:** Quantify and visualize the capital trapped by open breaks so the CFO office can prioritize remediation by regulatory impact. **Primary persona:** Lead Controller / CFO.

**Functionality:** An executive summary view aggregates open breaks into their estimated RWA inflation and CET1 capital at risk, with trend charts that update in real time as breaks are resolved. Drilling into the capital impact view shows the per-break contribution and the projected capital release on resolution.

**Databricks products:** Unity Catalog (reconciliation and trend data), SQL Warehouse, Databricks Apps (dashboard and charting layer)

---

### Module 3 — Agentic Break Investigation

**Purpose:** Automate the evidence-gathering and root-cause analysis step for each break so analysts receive a cited, reasoned resolution proposal rather than a blank work item. **Primary persona:** Finance Analyst.

**Functionality:** When an analyst opens a break for investigation, an AI agent executes a tool-calling loop over governed evidence tables (payment history, counterparty credit status, facility terms, GL entries) and a Vector Search index over previously resolved breaks, then produces a structured resolution proposal with evidence citations. The analyst reviews the proposal and the underlying evidence before deciding whether to advance the break.

**Databricks products:** Foundation Model APIs (agentic tool-calling reasoning), Vector Search (similarity retrieval over resolved-break knowledge base), Unity Catalog (evidence tables), Lakebase (proposal and advice log persistence), Databricks Apps (investigation UI)

---

### Module 4 — Maker-Checker Approval Workflow

**Purpose:** Enforce a two-person control on every break resolution so no single user can both propose and approve a correction. **Primary persona:** Lead Controller (approver).

**Functionality:** A finite-state machine governs each break through states from Open through Investigating, Resolution Proposed, Approved, and onward to closure, persisting every transition, comment, and AI proposal with a full audit trail. Role permissions prevent the analyst who worked a break from approving their own proposal, and the approver receives an in-app approval assistant surfacing the AI rationale alongside the evidence for a one-click decision.

**Databricks products:** Lakebase (mutable workflow state, transitions, comments, role permissions), Databricks Apps (approval UI and role-based access controls)

---

### Module 5 — Close-the-Loop Remediation and Auto-Resolution

**Purpose:** Apply approved corrections directly to the canonical Risk position so the break auto-resolves on the next detection run and trapped capital is released immediately. **Primary persona:** Lead Controller.

**Functionality:** For breaks with a data-correction resolution path, an approved fix is written back to the governed Risk position in Unity Catalog; the detection process then re-runs and confirms the break is closed, releasing the associated RWA and CET1 capital visible live on the dashboard. Breaks requiring external action are handed off with a tracked state transition to Pending External Remediation, and capital is only recognized as released on confirmed closure.

**Databricks products:** Unity Catalog (correction writes to Risk positions), SQL Warehouse (re-run of detection queries), Lakebase (state transition to Auto-Resolved or Pending External Remediation), Databricks Apps (apply-fix and handoff controls)

---

### Module 6 — Golden-Source Configuration Management and Feed Uploads

**Purpose:** Allow controllers to correct upstream configuration errors (stale FX rates, missing collateral records, counterparty master gaps) without requiring an engineering pipeline change. **Primary persona:** Lead Controller / Data Steward.

**Functionality:** An uploads interface accepts structured configuration and feed files (for example, updated FX rate tables or collateral register entries), validates and applies them to the relevant golden-source tables in Unity Catalog, and immediately re-triggers break detection so any breaks caused by the stale config auto-resolve. This closes the remediation loop for configuration-class breaks entirely within the controller workbench.

**Databricks products:** Unity Catalog (golden-source config tables), SQL Warehouse, Databricks Apps (upload and validation UI)

---

### Module 7 — Basel III / CRR Compliance Evidence and Audit Trail

**Purpose:** Provide examiners and internal audit with a complete, reconstructable record of every break, AI proposal, human decision, and evidence reference to support Basel III and CRR regulatory reviews. **Primary persona:** Lead Controller / Internal Audit.

**Functionality:** Every state transition, AI-generated proposal, evidence table consulted, approver identity, and timestamp is persisted in Lakebase and queryable through the workbench, giving auditors a chronological reconstruction of how each break was identified, investigated, and resolved. The Vector Search index over resolved breaks also serves as a growing institutional knowledge base that grounds future AI investigations in prior precedent.

**Databricks products:** Lakebase (immutable audit log of transitions, proposals, and evidence references), Vector Search (resolved-break knowledge base), Unity Catalog (governed evidence and fact tables), Databricks Apps (audit and counterparty review views)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Databricks Apps enabled, Unity Catalog enabled (a target catalog must already exist), a running SQL warehouse (you will provide its ID), access to Databricks Foundation Model API endpoints for chat and embeddings, and local tools: `git`, `python3`, and the Databricks CLI (authenticate with `databricks auth login --host https://<workspace-host> --profile <profile>`).

```bash
git clone https://github.com/databricks-field-eng/cfo-agent-controller-internal.git
cd cfo-agent-controller-internal

python setup/deploy_all.py \
  --profile   <profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   <catalog> \
  --schema    <schema> \
  --app       <app-name>
```

**Validation:** Confirm the deploy completed successfully by opening the Databricks App URL printed by `setup/deploy_all.py` and verifying the UI loads (no 500 errors) and the demo content renders, indicating the app is running and its SQL warehouse and Lakebase bindings are in place.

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
