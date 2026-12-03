# Anti-Financial-Crime Suite — Technical Overview

The **Anti-Financial-Crime (AFC) Suite** is a comprehensive, end-to-end Databricks-native demonstration of financial-crime compliance workflows for banking and payments. It showcases how a single, governed Databricks platform can carry a suspicious-activity case from initial customer onboarding through real-time payment screening, transaction monitoring, investigation, regulatory filing, and relationship exit—eliminating the fragmented tooling that typically plagues financial-crime operations.

---

## Architecture

The suite is built as a **single Databricks Asset Bundle** deploying multiple interconnected modules. Every component—data, compute, governance, and user interface—runs natively on Databricks, with no external dependencies for core functionality.

### High-Level Flow (Medallion Architecture)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         INTEGRATION LAYER                                │
│  (Institution's source systems feed silver tables via ETL)               │
└────────────────┬────────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      BRONZE / SILVER (Ingestion)                         │
│  • customers, customers_individuals, customers_legal_entities            │
│  • transactions, payment_messages, crypto_transfers                      │
│  • sanctions_lists, pep_lists, watchlists, adverse_media                │
│  • country_risk, financial_institutions (reference data)                 │
│                                                                           │
│  [Change Data Feed enabled on mutable state tables]                      │
└────────────────┬────────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         GOLD (Operational)                               │
│  • cdd_records, customer_risk_profiles (KYC + Risk Engine output)        │
│  • screening_checks, travel_rule_validations                             │
│  • alerts, monitoring_detections, monitoring_alert_dispositions          │
│  • cases, case_evidence, case_actions, case_dispositions                 │
│  • beneficial_owners, ownership_structures, customer_relationships       │
│                                                                           │
│  [Append-only events + mutable state with monotonic lifecycle columns]   │
└────────────────┬────────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    REPORTING / GOVERNANCE                                │
│  • sar_reports, regulatory_submissions (AMLR Art. 69 SAR filing)         │
│  • insights_metrics, insights_detail_metrics (AI/BI dashboards)          │
│  • bwra_assessments, bwra_publications (firm-wide risk assessment)       │
│  • policies, typologies, risk_factors (versioned methodology config)     │
└─────────────────────────────────────────────────────────────────────────┘
```

**Data flow principles:**
- **Silver** = integration contract (institution-fed current state + append-only events)
- **Gold** = operational output (module-owned, governed, with Unity Catalog lineage)
- **Audit** = compliance records (gate results, overrides, BWRA narrative drafts)
- **Reference** = platform methodology (effective-dated, versioned configuration)
- **Agent Ledger** = decision trace (MLflow UC spans → extracted steps/summaries)

---

## Components & Databricks Products Used

### 1. **Data Model & Governance (Unity Catalog)**

All data lives in **Unity Catalog** with fine-grained access control. The suite defines ~60 governed tables across seven logical schemas:

- **`silver`**: Integration contract (customers, transactions, reference lists)
- **`gold`**: Operational output (CDD records, risk profiles, alerts, cases)
- **`audit`**: Compliance audit trail (gate results, overrides, BWRA drafts)
- **`reference`**: Versioned methodology (risk factors, typologies, policies)
- **`reporting`**: Regulatory submissions (SARs, supervisory exports, insights)
- **`agent_ledger`**: Decision ledger (agent steps, summaries, decisions)
- **`governance`**: Firm-level governance (BWRA assessments, publications)

**Key Unity Catalog features:**
- **Column-level PII masking** (native UC masks on every `pii: true` column)
- **Change Data Feed** on mutable state tables (perpetual-KYC change detection)
- **Foreign-key constraints** (validated at deploy, enforced via reconcile logic)
- **Effective-dated reference data** (versioned lists, risk config, policies)
- **Delta Sharing** (OCC examiner share for SAR filings, optional)

**Schema modes:**
- **Multi-schema** (default): one UC schema per logical schema
- **Single-schema** (FINS Demo Gateway): all tables in one provided schema, logical schema folded into table-name prefix (e.g., `silver_customers`, `gold_alerts`)

### 2. **KYC / Onboarding (LangGraph + Databricks Apps)**

Customer due diligence (CDD) runs as both a **conversational agent** (live intake) and a **headless batch pipeline** (bulk onboarding). Both paths share one pure decision core and pass the same compliance gate.

**Databricks products:**
- **Databricks Apps** (FastAPI): conversational intake UI (`/api/kyc/onboarding-step` SSE endpoint)
- **LangGraph**: agent orchestration (chat graph for live, headless graph for batch)
- **Model Serving**: `databricks-claude-sonnet-4-5` for agent reasoning
- **Unity Catalog Functions**: screening, enrichment, UBO resolution (registered as UC functions, bound via `UCFunctionToolkit`)
- **Lakebase (Postgres)**: LangGraph checkpointer for conversational state
- **MLflow Tracing**: UC-backed traces (`audit.kyc_otel_spans`) for Agent Ledger extraction

**Data flow:**
1. Applicant uploads identity document → `ai_parse_document` → `gold.documents`
2. Agent runs screening battery (sanctions, PEP, adverse media) → `gold.screening_checks`
3. Risk Engine scores customer → `gold.customer_risk_profiles`
4. Compliance gate evaluates → `audit.compliance_checks`
5. Pass → `gold.cdd_records` (status=complete); Block → human review queue

**Human review path:**
- Agent writes reviewer briefing → graph **suspends** at LangGraph `interrupt`
- Reviewer decision (concur/override/request more evidence) **resumes** the graph
- Entire journey (diligence + review) traces under one `thread_id` → Agent Ledger shows continuous story

### 3. **Risk Engine (Model Serving + MLflow)**

Produces one risk signal per customer (AMLA RTS three-step: inherent → controls → residual) that calibrates every other module's controls.

**Databricks products:**
- **Model Serving**: `afc-risk-engine` endpoint (champion scorer, pluggable interface)
- **MLflow**: model registry, experiment tracking, challenger A/B comparison
- **Lakehouse Monitoring**: native drift/fairness/calibration monitor on `gold.customer_risk_profiles`

**Scoring flow:**
1. Extract features from governed tables (`gold.screening_checks`, `gold.beneficial_owners`, `silver.customers_*`)
2. Resolve geography to risk tier via `reference.v_country_risk_current`
3. Apply versioned risk-factor weights (`reference.risk_factors`, `reference.risk_category_weights`)
4. Compute inherent (1.00–4.00) → apply controls quality → residual → tier (low/medium/substantial/high)
5. Write `gold.customer_risk_profiles` (append-only, pins all versions used)

**Business-Wide Risk Assessment (BWRA):**
- **Compute**: aggregate champion scores → `governance.bwra_assessments` (machine snapshot)
- **Draft**: `ai_query` assembles narrative from snapshot → `audit.bwra_narrative_drafts`
- **Ratify**: MLRO reviews + publishes → `governance.bwra_publications` (effective-dated, approved-only)

### 4. **Screening (Structured Streaming + Lakebase)**

Real-time payment screening over ISO 20022 / SWIFT / ACH messages.

**Databricks products:**
- **Structured Streaming**: continuous RTM job (`afc_demo_payment_network_rtm`) generates payment messages
- **Lakebase (Postgres)**: `payments_live` table (autoscaling project, per-connection OAuth)
- **Databricks Apps** (FastAPI): screening backend serves consolidated UI
- **Genie**: "Ask the Data" over `silver.payment_messages`

**Data flow:**
1. Streaming job writes `payments_live` (Lakebase) → mirrors to `silver.payment_messages` (UC)
2. Screen each payment against sanctions/PEP/watchlist/adverse media/country/shell institution
3. Travel Rule validation (TFR AMLR Arts. 4-5) → `gold.travel_rule_validations`
4. Write `gold.screening_checks` (append-only, every screen is a row)
5. Verdict: `pass` (execute) or `hold` (review pending)

### 5. **Monitoring (XGBoost + SHAP)**

Relationship-level transaction monitoring over governed `silver.transactions`.

**Databricks products:**
- **MLflow**: XGBoost model registry + SHAP explainability
- **Lakebase (Postgres)**: monitoring read-model projection (synced from UC)
- **Databricks Apps** (FastAPI): monitoring queue UI

**Data flow:**
1. Extract graph/behaviour features from `silver.transactions` + `gold.customer_relationships`
2. Score via XGBoost model → `gold.monitoring_detections` (immutable, pins feature snapshot + SHAP)
3. Raise alert → `gold.alerts` (shared create-alert routine, three writers by `alert_type`)
4. Analyst disposition → `gold.monitoring_alert_dispositions` (append-only, separate from detection)
5. Escalate → promote to `gold.cases`

### 6. **Investigations (LangGraph + Genie)**

Enhanced due diligence (EDD) case assembly.

**Databricks products:**
- **LangGraph**: investigation agent orchestration
- **Model Serving**: `databricks-claude-sonnet-4-5` for reasoning
- **Genie**: "Ask the Ledger" over investigation data
- **Databricks Apps** (FastAPI): case file UI

**Data flow:**
1. Promoted alert → `gold.cases` (status=open)
2. Agent assembles evidence from eight workstreams (beneficial ownership, link analysis, adverse media, network, structuring, source of funds/wealth, cross-border, shell entity)
3. Write `gold.case_evidence`, `gold.case_actions` (append-only audit trail)
4. Recommended disposition → `gold.case_dispositions` (four-eyes reviewed, append-only)
5. Outcome: `no_action`, `monitor`, `file_sar`, `exit_relationship`

### 7. **Reporting / SAR Filing (Delta Sharing)**

Suspicious Activity Report (SAR) assembly and regulatory submission.

**Databricks products:**
- **Databricks Apps** (FastAPI): SAR filing UI
- **Delta Sharing** (optional): OCC examiner share for filed SARs
- **Lakeview (AI/BI)**: Insights dashboard (operations, MLRO, audit views)

**Data flow:**
1. Case disposition (`file_sar`) → create `reporting.sar_reports` (status=draft)
2. Compliance review → status=review
3. File with FIU → status=filed, `filed_at` timestamp (AMLR Art. 69 prompt-filing SLA)
4. FIU acknowledgement → status=acknowledged
5. Write `reporting.regulatory_submissions` (all submission types)
6. Optional: share via Delta Sharing to `occ_ews_examiner` recipient

### 8. **Agent Ledger (Vector Search + Genie)**

Decision audit trail: every automated decision logged, explainable, searchable.

**Databricks products:**
- **MLflow UC Tracing**: UC-backed trace tables (`audit.*_otel_spans`)
- **Vector Search**: `agent_summary_idx` index on `agent_ledger.agent_summary`
- **Genie**: "Ask the Ledger" over decision data
- **Databricks Apps** (React + FastAPI): trace inspector UI
- **Lakebase (Postgres)**: synced tables (`agent_steps`, `agent_summary`, `agent_decisions`)

**Data flow:**
1. Live agent run → MLflow traces to `audit.kyc_otel_spans` / `audit.inv_otel_spans`
2. Extraction job (`afc_demo_agent_ledger_extract`) reads spans → `ai_query` extracts conceptual steps
3. Write `agent_ledger.agent_steps`, `agent_ledger.agent_summary`, `agent_ledger.agent_decisions`
4. Sync to Lakebase → Vector Search index → Genie space
5. UI: trace inspector (graph + step-by-step reasoning + evidence quotes)

---

## Prerequisites

To deploy the AFC Suite, you need:

1. **Databricks workspace** with Unity Catalog enabled and serverless compute available
2. **Databricks CLI** (recent version) configured with U2M OAuth: `databricks auth login -p <profile>`
3. **`uv`** installed locally (bundle builds shared wheels with `uv build`)
4. **Provided UC catalog and schema**: the demo does NOT create the catalog or schema—these are institution-provisioned. The deploy identity needs object-level grants (CREATE TABLE, SELECT, MODIFY) within the provided schema, not MANAGE on the schema itself.
5. **Permissions** to create: jobs, model-serving endpoints, SQL warehouses, Lakebase database instances, Databricks Apps (the app is bound, not created)

**Schema modes:**
- **Multi-schema** (default): deploy identity creates one UC schema per logical schema
- **Single-schema** (FINS Demo Gateway): all tables land in one provided schema with layer prefixes (e.g., `silver_customers`, `gold_alerts`)

**Optional capabilities** (fail loud with remediation if absent):
- **Delta Sharing**: requires metastore-admin `CREATE SHARE` grant (OCC examiner share)
- **MLflow UC trace tables**: requires deploy identity `CREATE TABLE` on schema OR pre-linked experiments (the `afc_demo_link_trace_locations` job handles this)
- **Agent Ledger M2M token**: requires account-admin SP OAuth secret mint (live extraction)

---

## Deployment Overview

The suite is deployed as a **Databricks Asset Bundle** (`demo/databricks.yml`). A fresh workspace rebuilds the entire demo from this repo—nothing is copied from another workspace.

**High-level steps:**
1. **Validate bundle**: `databricks bundle validate -t <target> -p <profile>`
2. **Deploy resources**: `databricks bundle deploy -t <target> -p <profile>` (jobs, endpoints, warehouses, dashboards, Lakebase)
3. **Run setup**: `databricks bundle run afc_demo_setup -t <target> -p <profile>` (DDL, reference data, risk model, wheels, grants, Agent Ledger)
4. **Deploy app**: `databricks bundle run afc_demo_onboarding -t <target> -p <profile>` (app gets `config.env` from bundle)
5. **Seed scenes**: run `afc_demo_investigation_seed`, `afc_demo_reporting_seed`, `afc_demo_ledger_demo_records`, `afc_demo_monitoring`, `afc_insights_data_setup`, `afc_demo_link_trace_locations`
6. **Get app URL**: `databricks apps get <app-name> -p <profile>`

**Idempotency:** All jobs are safe to re-run between demos. Setup clears before writing (`CREATE OR REPLACE`, `INSERT OVERWRITE`, scoped `DELETE`).

---

## Key Design Principles

1. **Single source of truth**: data model contracts (`data_model/contracts/*.yaml`) generate DDL, ERD, and reconcile logic—never hand-edit generated files
2. **Fail-closed**: missing mandatory inputs raise exceptions; no silent defaults
3. **Append-only events**: machine results and human dispositions are separate tables (rule 7: one row = one actor/moment)
4. **Versioned methodology**: every score/screen/alert pins the exact config version used (rules 6+8: reproducibility)
5. **Monotonic lifecycle**: state transitions are one-way timestamps (`created_at`, `completed_at`, `filed_at`), never rewritten
6. **Governed integration**: modules integrate through governed UC tables, not direct calls (rule 2)
7. **PII protection**: native UC column masks on every `pii: true` column (rule 9)
8. **Effective-dated reference**: past decisions stay defensible ("cleared against which list version?")

---

## Repository Structure

```
demo/                     # Bundle + suite app
  boot.py, onboarding/    # App entrypoint + KYC/onboarding scene
  investigation/          # Investigations scene (+ Genie, seed scripts)
  payment_network/        # Screening scene + live payment streaming job
  monitoring/             # Monitoring scene
  reporting/              # Disclosure / SAR filing scene
  agent_ledger/           # Agent decision ledger (FastAPI + React UI)
  dashboards/             # AI/BI (Lakeview) dashboards
  notebooks/              # Catalog + table DDL, setup, seed notebooks
  resources/              # Bundle resource definitions (app, jobs, endpoints)
data_model/               # Shared reference/seed data model
libs/                     # Shared agent framework (wheel)
modules/                  # KYC / risk_engine / monitoring / agent_ledger (wheels)
SETUP.md                  # Setup, data reproducibility, grants, teardown
```

---

## Summary

The AFC Suite demonstrates how a **single Databricks platform** can replace the fragmented tooling typical of financial-crime operations. Every component—from conversational onboarding through real-time screening, ML-driven monitoring, agentic investigation, and regulatory filing—runs natively on Databricks, with full governance, lineage, and auditability via Unity Catalog. The result: a case that used to take days of manual reconciliation across disconnected systems now completes in hours, with every decision logged, explainable, and reproducible.