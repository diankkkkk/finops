# Anti‑Financial‑Crime Suite (Banking & Payments)
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: anti-financial-crime-suite demo.

| Overview |  |
|---|---|
| What it is | End-to-end banking anti‑financial‑crime narrative delivered as a Databricks App, spanning onboarding/KYC, real-time payment screening, transaction monitoring, investigations, and regulatory filing. It demonstrates governed data, auditable agent workflows (with trace inspection), and executive insights so teams can run the full compliance lifecycle on one platform. |
| Intended audience | Teams pursuing KYC onboarding; Real-time payment screening, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Unity Catalog (Governance), Lakebase, Model Serving, AI/BI Dashboards, AI/BI Genie). |
| Time to deploy | About 2 hours for the demo (including the data build); 6 to 12 months to a production deployment. |
| Built with | Databricks Apps, Unity Catalog (Governance), Lakebase, Model Serving, AI/BI Dashboards, AI/BI Genie |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Anti-financial-crime work is fundamentally a data unification problem: sanctions lists, payment streams, KYC documents, beneficial-ownership graphs, and regulatory filings all need to move through a single governed lineage or the audit trail breaks. Databricks delivers that on one platform. Unity Catalog governs every structured and unstructured asset with consistent access controls and lineage. Lakebase keeps the live payment stream and the agent decision ledger in sync with the analytical layer without an external database. Structured Streaming ingests ISO 20022, SWIFT, and ACH messages in real time for payment screening. Model Serving hosts the risk-scoring and transcription models. MLflow tracks every model version. Genie spaces give investigators natural-language access to case data. AI/BI Dashboards surface queue health and SAR timeliness to operations and board audiences. A Databricks App ties every scene into one auditable workflow, and a governed agentic layer logs every automated decision for regulatory review.

**The problem this solves:**

Financial-crime teams at banks and payment processors face a structural squeeze: alert volumes grow faster than investigator headcount, and analysts juggle a dozen disconnected tools spanning screening, case management, graph analytics, document review, and regulatory filing. Every suspicious case runs against a hard regulatory clock, and the cost of failure is asymmetric -- a missed filing draws penalties while over-alerting buries genuine signals under false positives. This solution consolidates the entire lifecycle -- onboarding through SAR filing -- on one governed platform, so investigators work a single workflow, every automated decision is logged and auditable, and the time from detection to filed report shrinks from days of manual reconciliation to hours. In the demo, a round-trip laundering loop across three related accounts is detected in 7 hours and a SAR is filed on day 18 of the 30-day regulatory clock.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Investigators context-switch across disconnected screening, case-management, and filing tools, losing audit continuity at every handoff. | A single Databricks App carries the full lifecycle -- onboarding, screening, monitoring, investigation, and regulatory filing -- with Unity Catalog maintaining governed lineage throughout. |
| Risk models and agent decisions are opaque, making it difficult to demonstrate to regulators how a disposition was reached. | Every automated decision is written to a governed agent decision ledger with a full trace inspector showing tool calls, reasoning steps, and human-review outcomes. |
| Operational and board reporting is assembled manually from multiple system exports, arriving too late to act on queue backlogs or SAR-clock risk. | Role-based AI/BI Dashboards and Genie spaces deliver real-time queue health, detection effectiveness, and SAR timeliness metrics directly from the governed data layer. |

## 2. Solution Components
The AFC Suite delivers five integrated financial-crime capabilities on a single governed Databricks platform, from customer onboarding through regulatory disclosure.

| Capability | Purpose | Databricks products |
|---|---|---|
| KYC Onboarding | Ingest, parse, and screen identity documents; score applicant risk; enforce deterministic control checklists across personal, business, and non-profit journeys | Databricks Apps, Model Serving, Unity Catalog, Agent Bricks |
| Real-Time Payment Screening | Stream ISO 20022 / SWIFT / ACH messages and screen each payment against sanctions, PEP, and AML signals before settlement | Lakeflow (Structured Streaming), Model Serving, Unity Catalog, Databricks Apps |
| Transaction Monitoring | Rank open alerts by regulatory urgency, detect behavioral typologies (structuring, round-tripping, micro-deposit aggregation), and surface activity inconsistent with a customer's KYC profile | Model Serving, Unity Catalog, Lakeflow, Databricks Apps |
| Case Investigation and EDD | Consolidate beneficial ownership, link analysis, adverse media, source-of-funds, and cross-border signals into a single EDD case file with a recommended disposition and residual-risk score | Agent Bricks, Vector Search, Genie, Unity Catalog, Databricks Apps |
| Regulatory Reporting (SAR/STR) | Assemble and route suspicious-activity reports through a QA-and-filing workflow tracked against the regulatory clock; log every automated decision with full trace for audit | Databricks Apps, Unity Catalog, AI/BI Dashboards, Model Serving |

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

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic payment messages (ISO 20022 / MT103 / ACH) | Real-time payment events streamed across geographic corridors for sanctions, PEP, and AML screening | Structured Streaming job generates and sinks messages to Lakebase (Postgres); app reads via per-connection OAuth | Continuous (streaming); demo-only / synthetic |
| Synthetic customer and KYC records | Customer identity, onboarding documents, beneficial ownership, and KYC profile data for personal, business, and non-profit account types | Setup and seed jobs write governed tables into Unity Catalog via DDL notebooks; loaded at deploy time | Batch, seeded at setup; demo-only / synthetic |
| Synthetic transaction and alert data | Transaction history, monitoring alerts with SAR-clock countdowns, round-trip loop activity, and structuring patterns | Seed jobs populate Unity Catalog tables; monitoring job generates alert records | Batch, seeded at setup; demo-only / synthetic |
| Synthetic investigation and EDD records | Enhanced due diligence workstreams including link analysis, adverse media, source of funds/wealth, cross-border escalation, and shell-entity data | Seed job writes investigation tables into Unity Catalog | Batch, seeded at setup; demo-only / synthetic |
| Synthetic SAR and disclosure records | Suspicious Activity Report lifecycle data (prepared, QA, filed) with 30-day regulatory clock state | Seed job writes reporting tables into Unity Catalog | Batch, seeded at setup; demo-only / synthetic |
| Agent decision ledger (Lakebase) | Automated agent recommendations, human-review decisions, outcome variance, and MLflow UC traces for every AFC workflow run | Lakebase (Postgres) tables written by the agent framework at runtime; live traces ingested via a dedicated seed job; app reads via per-connection OAuth | Near-real-time (written on each agent run); demo-only / synthetic |
| AI/BI dashboard data | Aggregated operational metrics covering queue health, SAR timeliness, detection effectiveness, and target-vs-actual KPIs across Operations, Executive, and Board/Audit views | Insights seed job writes reporting-layer tables into Unity Catalog; AI/BI dashboard deployed via bundle | Batch, seeded at setup; demo-only / synthetic |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|
| `{{catalog}}.{{schema}}.__17bbbf87_dffe_452e_81ea_0534af8e017c_databricks_postgres_anti_financial_crime_suite_pg_alerts_6bee350d_99f6_463d_b535_a2709c2249c1` | serving |  | Serving proxy for the operational alert queue; exposes alert records with regulatory-urgency metadata for down |
| `{{catalog}}.{{schema}}.__34eb6b52_95a4_4575_be72_6699b865ac95_databricks_postgres_anti_financial_crime_suite_pg_agent_steps_f8c48bdc_d098_485f_91cd_78eb31ee8e3a` | serving |  | Serving proxy for persisted agentic step records extracted from trace spans; supports audit and replay of agen |
| `{{catalog}}.{{schema}}.__42799802_c630_45bc_b22e_fcd4f805f5d9___online_index_view` | serving |  | Serving view over an online index (vector or feature) enabling low-latency similarity or feature lookup for re |
| `{{catalog}}.{{schema}}.__7c3a4cdd_ae71_4696_916b_536bdf014318_databricks_postgres_anti_financial_crime_suite_pg_agent_decisions_13ffdb5c_5aea_4b3d_a513_b9dee73c1770` | serving |  | Serving proxy for the persisted agent decision ledger in Postgres; provides durable, auditable record of autom |
| `{{catalog}}.{{schema}}.__92d53909_777b_4772_8fe0_b4bcd184251a_databricks_postgres_anti_financial_crime_suite_pg_agent_summary_55fbad8c_1791_412b_a42f_0cacf41d275a` | serving |  | Serving proxy for rolled-up agent session summaries; supports executive dashboards and case-level status views |
| `{{catalog}}.{{schema}}.__a771956e_50c7_4ebf_87bb_3aec0ae8f517_databricks_postgres_anti_financial_crime_suite_pg_monitoring_detections_68292592_d4ba_4f91_b34a_40cac934e7be` | serving |  | Serving proxy for transaction-monitoring detection events; exposes flagged typology hits for alert generation  |
| `{{catalog}}.{{schema}}.__e2b3f0d9_0b0d_4551_8c7c_0568548434be_databricks_postgres_anti_financial_crime_suite_pg_clean_spans_95169742_4023_4abb_ae38_532c91414284` | serving |  | Serving proxy for cleaned and normalised MLflow trace spans persisted to Postgres; provides the canonical span |
| `{{catalog}}.{{schema}}.agent_ledger__extraction_failures` | serving | session_id, reason, failed_at | Operational error log capturing sessions or spans that failed during LLM-based step extraction; used for monit |
| `{{catalog}}.{{schema}}.agent_ledger__skipped_sessions` | serving | session_id, reason, skipped_at | Audit log of sessions intentionally bypassed by the extraction job (e.g. already processed, insufficient spans |
| `{{catalog}}.{{schema}}.agent_ledger__tmp_growing_20260920172051` | serving | session_id | Transient staging table written by an in-flight extraction job run; accumulates intermediate results before at |
| `{{catalog}}.{{schema}}.agent_ledger_agent_decisions` | serving | session_id, event_seq, actor, outcome | Deterministic decision ledger promoted from structured span attributes without LLM inference; records agent re |
| `{{catalog}}.{{schema}}.agent_ledger_agent_steps` | serving | session_id, trace_ids, step_id, step_number | Append-only store of conceptual agentic steps extracted from trace spans via LLM query; idempotent insertion e |
| `{{catalog}}.{{schema}}.agent_ledger_agent_summary` | serving | session_id, parent_run_id, trace_ids, use_case_name | One free-text paragraph summarising each agent trace, written for embedding and semantic retrieval via a manag |
| `{{catalog}}.{{schema}}.agent_ledger_agent_summary_idx` | serving | session_id, agent_run_timestamp, summary, __db_summary_vector | Managed vector index enabling semantic similarity search over agent-trace summaries |
| `{{catalog}}.{{schema}}.agent_ledger_clean_spans` | serving | trace_id, session_id, parent_run_id, use_case_name | Cleaned and field-extracted representation of raw agent spans, with sanitised input/output payloads ready for  |
| `{{catalog}}.{{schema}}.agent_ledger_combined_spans` | serving | session_id, parent_run_id, trace_ids, use_case_name | Aggregates all non-redundant cleaned spans for a trace into a single JSON array per trace, forming the direct  |
| `{{catalog}}.{{schema}}.agent_ledger_raw_spans` | serving | session_id, trace_id, use_case_name, record_id | Landing table for raw agent observability spans as emitted by the instrumented agent runtime, prior to any cle |
| `{{catalog}}.{{schema}}.audit_demo_kyc_otel_annotations` | serving | annotation_id, target_type, target_id, annotation_type | Stores structured key-value annotations attached to KYC agent spans, providing human-readable or machine-reada |
| `{{catalog}}.{{schema}}.audit_demo_kyc_otel_logs` | serving | record_id, time, date, service_name | Captures structured log events emitted during KYC agent execution, enabling step-level audit replay and debugg |
| `{{catalog}}.{{schema}}.audit_demo_kyc_otel_metrics` | serving | record_id, time, date, service_name | Stores numeric telemetry metrics emitted by the KYC agent (e.g. latency, token counts, step durations) for per |
| `{{catalog}}.{{schema}}.audit_demo_kyc_otel_spans` | serving | record_id, time, date, service_name | Core OpenTelemetry span table for KYC agent traces, recording the execution tree of every agent step for audit |
| `{{catalog}}.{{schema}}.audit_demo_kyc_trace_metadata` | serving | trace_id, client_request_id, tags, trace_metadata | Trace-level summary metadata derived from span data, providing a lightweight index of KYC agent trace outcomes |
| `{{catalog}}.{{schema}}.audit_demo_kyc_trace_unified` | serving | trace_id, client_request_id, request_time, state | Unified, denormalised view of a complete KYC agent trace combining spans, logs, annotations, metrics, and meta |
| `{{catalog}}.{{schema}}.event_log_17bbbf87_dffe_452e_81ea_0534af8e017c` | serving | id, sequence, origin, timestamp | Auto-generated Delta Live Tables or Structured Streaming internal event log table tracking pipeline execution  |
| `{{catalog}}.{{schema}}.event_log_34eb6b52_95a4_4575_be72_6699b865ac95` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.event_log_42799802_c630_45bc_b22e_fcd4f805f5d9` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.event_log_7c3a4cdd_ae71_4696_916b_536bdf014318` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.event_log_92d53909_777b_4772_8fe0_b4bcd184251a` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.event_log_a771956e_50c7_4ebf_87bb_3aec0ae8f517` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.event_log_e2b3f0d9_0b0d_4551_8c7c_0568548434be` | serving | id, sequence, origin, timestamp | Agent decision ledger for one agent/chain invocation — records every step, tool call, and output for auditabil |
| `{{catalog}}.{{schema}}.gold_alerts` | gold | alert_id, alert_type, customer_id, transaction_id | Unified alert surface — single write path regardless of originating detection module; supports queue ordering  |
| `{{catalog}}.{{schema}}.gold_cases` | gold | case_id, case_type, customer_id, case_priority | Investigation case registry — current status is the O(1) scalar on this row; full state history lives in case_ |
| `{{catalog}}.{{schema}}.gold_cdd_dispositions` | gold | disposition_id, cdd_id, disposition_outcome, system_decision | Append-only human-judgement log for CDD/EDD verdicts — captures reviewer override or confirmation of machine-g |
| `{{catalog}}.{{schema}}.gold_cdd_evidence_plans` | gold | plan_id, cdd_id, customer_id, cdd_trigger_type | Structured record of what an agent-driven review established for each CDD verdict — maps evidence workstreams  |
| `{{catalog}}.{{schema}}.gold_cdd_records` | gold | cdd_id, customer_id, cdd_type, cdd_trigger_type | One row per due-diligence action lifecycle — monotonic timestamps are the authoritative lifecycle markers; cov |
| `{{catalog}}.{{schema}}.gold_customer_risk_profiles` | gold | risk_profile_id, customer_id, risk_score, risk_classification | Immutable score history — every row is a point-in-time snapshot pinning the full scoring recipe (model version |
| `{{catalog}}.{{schema}}.gold_monitoring_alert_dispositions` | gold | monitoring_disposition_id, alert_id, disposition_decision, disposition_rationale | Append-only ledger of reviewer decisions on monitoring alerts; separates the detection fact from the human or  |
| `{{catalog}}.{{schema}}.gold_monitoring_detections` | gold | monitoring_detection_id, alert_id, subject_customer_ids, observation_started_at | Append-only record of every rule or model firing against a transaction or behaviour pattern; one row per detec |
| `{{catalog}}.{{schema}}.gold_ownership_structures` | gold | structure_id, resolution_id, legal_entity_customer_id, parent_party_id | Append-only evidence snapshot of ownership-chain edges as reported at resolution time; party facts inlined per |
| `{{catalog}}.{{schema}}.gold_screening_checks` | gold | screening_id, customer_id, transaction_id, list_type | Append-only record of every screening execution — pass or hit — against watchlists; reviewer dispositions of h |
| `{{catalog}}.{{schema}}.insights_detail_metrics` | serving | insight_detail_metric_id, snapshot_version, snapshot_at, dashboard_page | Granular serving layer for drill-down analytics; exposes per-event or per-entity metric rows to support dashbo |
| `{{catalog}}.{{schema}}.insights_metrics` | serving | insight_metric_id, snapshot_version, snapshot_at, organisation | Summary serving layer of pre-aggregated KPIs for executive dashboards and Genie spaces; one row per metric per |
| `{{catalog}}.{{schema}}.inv_alerts` | serving | alert_id, customer_id, case_id, alert_score | Serving view of the active alert queue for investigator worklists; enriches raw detections with regulatory dea |
| `{{catalog}}.{{schema}}.inv_cases` | serving | case_id, case_type, customer_id, case_priority | Serving view of investigation cases aggregating alerts, entity links, and workstream outputs into a single cas |
| `{{catalog}}.{{schema}}.inv_demo_inv_otel_annotations` | serving | annotation_id, target_type, target_id, annotation_type | Serving table for human-readable or system-generated annotations attached to specific trace spans; supports au |
| `{{catalog}}.{{schema}}.inv_demo_inv_otel_logs` | serving | record_id, time, date, service_name | Serving table of structured log records correlated to distributed traces; enables log-to-trace navigation for  |
| `{{catalog}}.{{schema}}.inv_demo_inv_otel_metrics` | serving | record_id, time, date, service_name | Serving table of OpenTelemetry metric time-series from platform and agent components; supports latency, throug |
| `{{catalog}}.{{schema}}.inv_demo_inv_otel_spans` | serving | record_id, time, date, service_name | Serving table of distributed trace spans providing end-to-end latency and dependency visibility across platfor |
| `{{catalog}}.{{schema}}.inv_demo_inv_trace_metadata` | serving | trace_id, client_request_id, tags, trace_metadata | Stores metadata descriptors for investigation trace records, enabling audit and lineage tracking of investigat |
| `{{catalog}}.{{schema}}.inv_demo_inv_trace_unified` | serving | trace_id, client_request_id, request_time, state | Unified view of investigation trace records across all workstreams, supporting end-to-end auditability of case |
| `{{catalog}}.{{schema}}.inv_evidence_manifest` | serving | evidence_id, artifact_name, artifact_path, sha256 | Catalogs all evidence items attached to an investigation case, providing a structured manifest for document re |
| `{{catalog}}.{{schema}}.inv_geography_findings` | serving | case_id, country, corridor, risk_tier | Records geographic risk findings associated with a subject or case, including cross-border corridors and high- |
| `{{catalog}}.{{schema}}.inv_negative_news` | serving | news_id, subject_name, headline, source | Stores adverse media and negative news findings linked to investigation subjects, supporting the enhanced due  |
| `{{catalog}}.{{schema}}.inv_network_links` | serving | link_id, from_customer_id, from_name, to_party_id | Represents the network graph of relationships between subjects, entities, and accounts, enabling link analysis |
| `{{catalog}}.{{schema}}.inv_ownership_structures` | serving | structure_id, resolution_id, legal_entity_customer_id, parent_party_id | Captures beneficial ownership and corporate structure data for legal entities under investigation, supporting  |
| `{{catalog}}.{{schema}}.inv_screening_findings` | serving | case_id, check_type, list_name, list_version | Stores the results of sanctions, PEP, and AML watchlist screening runs against investigation subjects, support |
| `{{catalog}}.{{schema}}.inv_sibling_detail` | serving | case_id, subject, jurisdiction, subject_type | Holds detail records for sibling entities or individuals related to a primary investigation subject, supportin |
| `{{catalog}}.{{schema}}.inv_sof_findings` | serving | case_id, item, stated, observed | Records source-of-funds and source-of-wealth findings for investigation subjects, highlighting discrepancies b |
| `{{catalog}}.{{schema}}.inv_subject_individuals` | serving | customer_id, full_name, date_of_birth, nationalities | Master reference table for individual subjects under investigation, storing identity attributes collected duri |
| `{{catalog}}.{{schema}}.inv_subject_legal_entities` | serving | customer_id, legal_name, legal_form, registered_office_address | Master reference table for legal entity subjects under investigation, storing registration and identity attrib |
| `{{catalog}}.{{schema}}.inv_transactions` | serving | transaction_id, customer_id, transaction_type, amount | Core ledger of financial movements across monitored accounts, used as the evidentiary backbone for monitoring, |
| `{{catalog}}.{{schema}}.inv_v_agent_decisions` | serving | case_id, actor, recommendation, investigation_risk | View exposing the AI/automated agent decision log for auditability; surfaces every automated recommendation an |
| `{{catalog}}.{{schema}}.inv_ws_cross_border` | serving | case_id, item, value | Investigation workstream table capturing cross-border payment corridors and associated escalation signals for  |
| `{{catalog}}.{{schema}}.inv_ws_entity_resolution` | serving | case_id, item, value, detail | Investigation workstream table recording entity disambiguation and linkage results, mapping aliases, related p |
| `{{catalog}}.{{schema}}.inv_ws_outcome` | serving | case_id, item, value | Aggregated investigation outcome table consolidating findings from all EDD workstreams into a single recommend |
| `{{catalog}}.{{schema}}.inv_ws_related_scheme` | serving | case_id, item, value | Investigation workstream table identifying connections between the subject and broader criminal schemes or rel |
| `{{catalog}}.{{schema}}.inv_ws_screening` | serving | case_id, kind, subject, result | Investigation workstream table recording sanctions, PEP, and AML screening results for entities and transactio |
| `{{catalog}}.{{schema}}.inv_ws_shell_entity` | serving | case_id, item, value | Investigation workstream table assessing whether subject entities exhibit shell-company characteristics, inclu |
| `{{catalog}}.{{schema}}.inv_ws_source_of_funds` | serving | case_id, claim, as_of, status | Investigation workstream table comparing observed fund flows against declared income and wealth sources to ide |
| `{{catalog}}.{{schema}}.inv_ws_txn_analysis` | serving | case_id, account, credits, debits | Investigation workstream table containing detailed transaction-pattern analysis, including typology scoring fo |
| `{{catalog}}.{{schema}}.lb_monitoring_alert_dispositions_history` | serving | _pg_change_type, _pg_lsn, _pg_xid, _timestamp | Append-only history table recording investigator and automated dispositions on monitoring alerts, supporting a |
| `{{catalog}}.{{schema}}.pg_agent_decisions` | serving | session_id, event_seq, actor, outcome | Postgres-resident replica of the agent decision ledger, enabling low-latency reads by the FastAPI application  |
| `{{catalog}}.{{schema}}.pg_agent_steps` | serving | session_id, trace_ids, step_id, step_number | Postgres-resident replica of agent decision step records for low-latency app reads |
| `{{catalog}}.{{schema}}.pg_agent_summary` | serving | session_id, parent_run_id, trace_ids, use_case_name | Postgres-resident replica of per-run agent summary records for low-latency app reads |
| `{{catalog}}.{{schema}}.pg_alerts` | serving | alert_id, alert_type, customer_id, transaction_id | Postgres-resident replica of transaction-monitoring alert records for low-latency app reads |
| `{{catalog}}.{{schema}}.pg_clean_spans` | serving | trace_id, session_id, parent_run_id, use_case_name | Postgres-resident replica of observability/trace span records for low-latency app reads |
| `{{catalog}}.{{schema}}.pg_monitoring_detections` | serving | monitoring_detection_id, alert_id, subject_customer_ids, observation_started_at | Postgres-resident replica of model-generated detection records for low-latency app reads |
| `{{catalog}}.{{schema}}.reference_controls_quality` | serving | controls_quality_version, controls_quality_score, change_description, published_by | Composite controls-quality score (AMLA RTS step 2) rolled up from weighted domain assessments for a given vers |
| `{{catalog}}.{{schema}}.reference_controls_quality_components` | serving | controls_quality_component_id, controls_quality_version, control_domain, control_domain_score | Governed per-domain control assessments underlying each controls-quality version (AMLA RTS step 2); seven fixe |
| `{{catalog}}.{{schema}}.reference_country_designations` | serving | country_designation_id, country_code, sanctions_status, eu_high_risk_listed | Universal published regulatory facts mapping countries to EU high-risk and FATF grey/black list status; slow-m |
| `{{catalog}}.{{schema}}.reference_country_risk` | serving | country_risk_id, country_code, risk_level, effective_from | Institution-specific country risk tier (low/medium/high/prohibited) reflecting compliance-function judgement c |
| `{{catalog}}.{{schema}}.reference_policies` | serving | policy_id, policy_type, policy_version, policy_text | Versioned compliance-checker policy definitions mirrored from the MLflow Prompt Registry; business key is (pol |
| `{{catalog}}.{{schema}}.reference_risk_category_weights` | serving | risk_category_weights_version, risk_factors_version, segment, factor_category | Inter-category weighting configuration (AMLA RTS step 1) defining how customer, product, channel, and geograph |
| `{{catalog}}.{{schema}}.reference_risk_factor_versions` | serving | risk_factors_version, change_description, published_by, effective_from | First-class versioned records of complete risk-factor configuration sets; a version is published, takes effect |
| `{{catalog}}.{{schema}}.reference_risk_factors` | serving | risk_factor_id, risk_factors_version, segment, factor_category | Versioned, segment-scoped risk-factor weight registry aligned to regulatory RTS; a complete set becomes effect |
| `{{catalog}}.{{schema}}.reference_typologies` | serving | typology_version_id, typology_id, typology_name, typology_description | Effective-dated catalogue of money-laundering and terrorist-financing typology definitions; drives detection-r |
| `{{catalog}}.{{schema}}.reference_v_controls_quality_current` | serving | controls_quality_version, controls_quality_score, change_description, published_by | Current-slice view over the versioned controls catalogue enriched with latest quality-assessment metadata; eli |
| `{{catalog}}.{{schema}}.reference_v_country_designations_current` | serving | country_designation_id, country_code, sanctions_status, eu_high_risk_listed | Current-slice view of country-level sanctions and regulatory designation flags; used by screening and risk-sco |
| `{{catalog}}.{{schema}}.reference_v_country_risk_current` | serving | country_risk_id, country_code, risk_level, effective_from | Current-slice view of country-level AML/CFT risk ratings and tier classifications; simplifies joins for transa |
| `{{catalog}}.{{schema}}.reference_v_risk_factors_current` | serving | risk_factor_id, risk_factors_version, segment, factor_category | Current-slice view over the versioned risk-factor weight registry; exposes only the in-force weights per segme |
| `{{catalog}}.{{schema}}.rep_approval_steps` | serving | case_id, step_seq, lane, step_name | Immutable audit log of approval-workflow state transitions for regulated filings; captures actor, role, timest |
| `{{catalog}}.{{schema}}.rep_feature_snapshot` | serving | case_id, customer_id, feature_name, feature_value | Point-in-time immutable snapshot of model input features captured at the moment of an automated risk decision; |
| `{{catalog}}.{{schema}}.rep_model_card` | serving | model_name, model_version, training_lineage, validation_summary | Structured model-governance record satisfying SR 11-7 / OCC 2011-12 requirements; links a deployed model versi |
| `{{catalog}}.{{schema}}.rep_policy_version` | serving | policy_name, policy_version, effective_date, approver | Immutable record of the governing prompt-registry version active at the time of each automated decision; enabl |
| `{{catalog}}.{{schema}}.rep_sar_filing` | serving | case_id, form_type, filing_institution, activity_from_day | Immutable record of Suspicious Activity Report filing facts conforming to FinCEN SAR Form 111 structure; ancho |
| `{{catalog}}.{{schema}}.reporting_insights_detail_metrics` | serving | insight_detail_metric_id, snapshot_version, snapshot_at, dashboard_page | Immutable, ordered detail rows supporting management dashboard tables and control summaries; deduplication key |
| `{{catalog}}.{{schema}}.reporting_insights_metrics` | serving | insight_metric_id, snapshot_version, snapshot_at, organisation | Immutable dimensional snapshots aggregating case lifecycle, alert, filing, and risk metrics for management, co |

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |

> ℹ️ **Demo-staged data:** 90 serving tables are populated with engineered/example data in the demo (e.g. the Boeing arc); in production they are fed from the §4.1 sources. Per-table lineage, readiness, and `staged` flags are in the build-spec.

## 5. Modules in Detail
### Module 1 — KYC Onboarding

**Purpose:** Automate identity capture, document extraction, sanctions screening, and risk scoring for new account applicants across personal, business, and non-profit entity types. **Primary persona:** KYC operations analyst / onboarding officer.

**Functionality:** An AI agent works through a deterministic control checklist — document capture and parsing, watchlist screening, beneficial-ownership assessment, risk scoring, and guardrail checks — producing a structured onboarding record and a risk-tier decision for each applicant type. For higher-risk journeys (such as non-profit entities), a live verification call is transcribed and structured in-flight before the agent completes its assessment.

**Databricks products:** Databricks Apps (workflow front end), Model Serving (document parsing, call transcription, and agent reasoning), Unity Catalog (governed identity and reference data), Lakeflow (DDL and data preparation jobs)

---

### Module 2 — Real-Time Payment Screening

**Purpose:** Screen streaming ISO 20022, SWIFT MT103, and ACH payment messages against sanctions, PEP, and AML signals as each message arrives. **Primary persona:** Payments compliance analyst / screening operations.

**Functionality:** A Structured Streaming job ingests live payment messages and routes each through a real-time scoring endpoint, flagging high-risk corridors and contrasting them against clean payments on a geographic flow view. Results are written to a Lakebase-backed store so the screening state is always current and queryable.

**Databricks products:** Databricks Apps (screening UI), Structured Streaming (payment ingestion pipeline), Model Serving (real-time AML scoring endpoint), Lakebase (live payment state store), Unity Catalog (reference watchlist and sanctions data)

---

### Module 3 — Transaction Monitoring

**Purpose:** Surface and prioritize alerts on suspicious transaction patterns — structuring, round-tripping, micro-deposit aggregation, and cross-border corridors — ordered by regulatory urgency. **Primary persona:** BSA/AML analyst / transaction monitoring team.

**Functionality:** An alert queue ranks open cases by their remaining SAR-clock window rather than elapsed time, giving analysts a clear regulatory priority order. Opening a case exposes the underlying pattern evidence (in the demo, a round-trip loop closing in 7 hours across three related accounts), with activity benchmarked against the customer's KYC profile to surface material inconsistency.

**Databricks products:** Databricks Apps (alert queue and case view), Model Serving (monitoring scoring endpoint), Unity Catalog (governed alert and transaction data), Lakeflow (monitoring data preparation job), Genie (natural-language query over screening and transaction data)

---

### Module 4 — Case Investigation and Enhanced Due Diligence

**Purpose:** Consolidate every investigative workstream — beneficial ownership, link analysis, adverse media, network mapping, structuring analysis, source-of-funds/wealth, cross-border escalation, and shell-entity review — into a single EDD case file with a recommended disposition. **Primary persona:** Financial crime investigator / MLRO.

**Functionality:** A Multi-Agent Supervisor orchestrates specialist agents across all workstreams in parallel, assembling their outputs into a unified case file that includes a residual-risk score and a disposition recommendation. Investigators can query the assembled evidence in natural language through a Genie space embedded in the case view, and every agent step is traceable through the Agent Ledger.

**Databricks products:** Databricks Apps (investigator case file UI), Agent Bricks / Multi-Agent Supervisor (EDD orchestration), Model Serving (agent reasoning and specialist scoring), Vector Search (adverse media and document corpus retrieval), Genie (natural-language case analytics), Unity Catalog (governed investigation data), Lakeflow (investigation seed and data preparation jobs)

---

### Module 5 — Regulatory Reporting (SAR/STR Filing)

**Purpose:** Assemble, quality-assure, and file Suspicious Activity Reports within the regulatory deadline, with full audit traceability from detection through submission. **Primary persona:** Compliance officer / disclosure team / MLRO.

**Functionality:** A swimlane workflow moves a draft SAR through preparation, QA sign-off, and filing stages, with a live 30-day clock that is shared with the investigation module so deadline risk is visible end-to-end. Where law enforcement requests account preservation, the module records a watchlist condition against the relationship rather than triggering an exit, and the complete filing record is written to a governed audit layer in Unity Catalog.

**Databricks products:** Databricks Apps (SAR filing workflow UI), Unity Catalog (governed reporting and audit data), Lakeflow (reporting seed and data preparation jobs), Model Serving (SAR narrative drafting via agent reasoning)

---

### Module 6 — Risk Engine (Always-On)

**Purpose:** Provide a continuously updated, factor-level residual-risk calculation that backs the risk tier displayed throughout every module. **Primary persona:** Platform / risk model owner (consumed by all operational personas).

**Functionality:** The risk engine decomposes each customer's residual risk into named contributing factors and exposes the calculation as a governed endpoint, so every scene draws from the same score rather than maintaining separate risk logic. The breakdown is human-readable, not a debug artifact, enabling analysts to understand and challenge the tier assigned to any customer or alert.

**Databricks products:** Model Serving (risk scoring endpoint), Unity Catalog (governed risk model and feature data), Lakeflow (model training and deployment jobs)

---

### Module 7 — Agent Decision Ledger (Always-On)

**Purpose:** Log every automated agent decision to a governed, auditable ledger that records the recommendation, the human review outcome, and any variance, supporting model governance and regulatory examination. **Primary persona:** Compliance officer / model risk / internal audit.

**Functionality:** The ledger captures agent recommendation versus final human decision across all use cases, including quarantined runs, and surfaces outcome variance at a glance. Each run opens into a trace inspector showing the full decision graph, step-by-step tool calls, and the evidence each reasoning step relied on, so any automated decision can be fully reconstructed.

**Databricks products:** Databricks Apps (ledger and trace inspector UI), Lakebase (live ledger state), Unity Catalog (governed audit tables), Model Serving (agent runs whose traces are captured), Lakeflow (ledger population and live-trace ingestion jobs)

---

### Module 8 — Operational and Executive Insights (Always-On)

**Purpose:** Deliver role-differentiated visibility into queue health, SAR timeliness, detection effectiveness, and operational metrics for operations managers, executives, and board or audit audiences. **Primary persona:** AFC operations manager, CFO/CRO, board risk committee / internal audit.

**Functionality:** Role-based AI/BI dashboards (Operations, Executive, and Board and Audit views) aggregate governed data across all modules into a single performance picture, covering alert backlog, SAR clock adherence, false-positive rates, and target-versus-actual throughput. Dashboards are embedded directly in the suite and also accessible as standalone Databricks assets, so the same governed data serves both the operational workflow and executive reporting.

**Databricks products:** AI/BI Dashboards (Lakeview, role-based views), Unity Catalog (governed gold-layer analytics data), Lakeflow (insights data preparation job)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Unity Catalog enabled and serverless compute available. Databricks CLI (recent version) configured against the target workspace via U2M OAuth (`databricks auth login -p <profile>`). `uv` installed locally (used to build shared wheels). A provisioned UC catalog and a single writable schema must already exist in the workspace; the demo creates neither. The deploy identity needs permission to create jobs (including a streaming job), Model Serving endpoints, a SQL warehouse, and Lakebase database instances. The Databricks App must already exist and be bound to the workspace before deployment.

**Compute:** Serverless compute throughout (jobs, Model Serving endpoints, SQL warehouse, and the Databricks App all run serverless).

```bash
# 0. Authenticate once against the target workspace
databricks auth login -p <profile>

# 1. Validate the bundle resolves cleanly for the target
databricks bundle validate -t <target> -p <profile>

# 2. Deploy all bundle-managed resources:
#    streaming job, Model Serving and transcription endpoints,
#    SQL warehouse, AI/BI dashboard, and Lakebase instances
#    (the app is bound, not created by the bundle)
databricks bundle deploy -t <target> -p <profile>

# 3. Run the setup job — creates all governed tables and UC functions
#    in the provided schema, loads reference data, trains and registers
#    the risk model, builds and installs shared wheels, and grants the
#    app service principal the required object-level permissions;
#    also initialises the Agent Ledger schema
databricks bundle run afc_demo_setup -t <target> -p <profile>

# 4. Deploy and start the Databricks App with its full environment config
databricks bundle run afc_demo_onboarding -t <target> -p <profile>

# 5. Seed scene and analytics data (each step is a discrete, idempotent job)
databricks bundle run afc_demo_investigation_seed  -t <target> -p <profile>
databricks bundle run afc_demo_reporting_seed      -t <target> -p <profile>
databricks bundle run afc_demo_ledger_demo_records -t <target> -p <profile>
databricks bundle run afc_demo_monitoring          -t <target> -p <profile>
databricks bundle run afc_insights_data_setup      -t <target> -p <profile>

# 6. Populate live MLflow UC traces into the Agent Ledger
databricks bundle run afc_demo_link_trace_locations -t <target> -p <profile>

# 7. Retrieve the running app URL
databricks apps get <app-name> -p <profile>
```

**Validation:** Confirm that `databricks bundle validate` exits cleanly before deploying. After the setup job completes, verify that all subsequent seed jobs report success in the Databricks Jobs UI (each is idempotent and safe to re-run). Retrieve the app URL with `databricks apps get` and open it in a browser; a healthy deploy presents the narrative timeline with all scene modules listed in the left rail and the always-on platform components (Risk Engine, Agent Ledger, Insights) accessible. Deep-links within the app to the underlying Unity Catalog tables, Genie spaces, and AI/BI dashboard confirm that governed assets were created correctly in the provided schema.

> **Note:** The Databricks App is provisioned and bound to the workspace before deployment and is not created by the Asset Bundle. Similarly, the UC catalog and writable schema are institution-owned and must be provided in advance. These three components cannot be deployed via `databricks bundle deploy` and require manual provisioning or coordination with the workspace administrator before running the steps above. See SETUP.md for the object-level grants and any metastore-admin actions (Delta Sharing, live-trace `CREATE TABLE` grant) that are optional but may be needed for full functionality.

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
