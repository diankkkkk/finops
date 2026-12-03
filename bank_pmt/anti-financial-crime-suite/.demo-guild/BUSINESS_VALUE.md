# Anti-Financial Crime (AFC) Suite: End-to-End Compliance on Databricks

## Business Context & Sub-Industry Fit
Within the **Banking and Payments** sub-industry, financial institutions face a compounding structural squeeze. Transaction and alert volumes are climbing far faster than compliance headcount, while regulatory scrutiny has never been higher. Compliance teams are forced to operate across a fragmented landscape of disconnected tools—spanning sanctions screening, transaction monitoring, graph analytics, document review, and regulatory filing. 

This fragmentation introduces severe operational risks:
* **The 30-Day Regulatory Clock:** Institutions face a strict, legally mandated 30-day window to investigate and file a Suspicious Activity Report (SAR) once a red flag is raised. Delays or missed filings carry catastrophic regulatory penalties.
* **The False Positive Tax:** Legacy rules-based systems flood investigators with false positives, burying genuine financial crime under operational noise.
* **Auditability Gaps:** As institutions adopt AI and automated decision-making to cope with alert volumes, they struggle to provide regulators with a clear, step-by-step audit trail of why an automated system cleared or escalated a customer.

The **Anti-Financial Crime (AFC) Suite** solves these challenges by consolidating the entire compliance lifecycle onto a single, governed data intelligence platform. It demonstrates how a financial institution can transition from reactive, siloed operations to a proactive, AI-assisted, and fully auditable financial crime program.

---

## Target Audience & Personas
This demo is designed for key decision-makers across compliance, operations, and technology:
* **Money Laundering Reporting Officers (MLROs) & BSA Officers:** Executive leaders who oversee the institution's regulatory risk, compliance strategy, and relationship with financial supervisors.
* **Financial Crime Operations Leaders:** Directors focused on queue health, investigator capacity, operational metrics, and reducing the cost of compliance.
* **Compliance Investigators & Analysts:** First-line and second-line users who perform enhanced due diligence (EDD), review transaction loops, and draft SARs.
* **Data & Platform Engineering Teams:** Technology leaders responsible for building secure, governed, and real-time data pipelines that support compliance workflows.

---

## The Demo Narrative: One Criminal, One Lifecycle
Rather than presenting disconnected feature demos, the AFC Suite follows **one synthetic criminal through a single, continuous lifecycle**. This unified narrative allows presenters to tell a cohesive story of detection, investigation, and resolution.

### The Illustrative Scheme
The narrative centers on a synthetic customer profile—such as a high-school chemistry teacher earning a modest declared income (e.g., $43,700/year)—who is secretly moving significant illicit funds (e.g., $1.28 million) across three controlled accounts in a circular loop:
1. **Personal Checking Account:** The central individual node.
2. **Business Current Account:** A cash-intensive front business (e.g., a local car wash) receiving structured deposits.
3. **Non-Profit / Charity Account:** A trust or foundation used to establish a cross-border corridor.

### Classic Typologies Detected
The suite automatically surfaces and visualizes four classic financial crime typologies:
* **Structuring:** Cash deposits kept deliberately below regulatory reporting thresholds.
* **Round-Tripping:** Moving funds through related parties to obscure their origin and return them to the source.
* **Trade-Based Money Laundering:** Utilizing business and non-profit entities to justify cross-border fund transfers.
* **Micro-Deposit Aggregation:** Funneling small, seemingly innocuous deposits into a central account.

---

## Solution Walkthrough & Business Value

The solution is structured into five sequential scenes supported by three always-on platform layers, demonstrating a complete end-to-end compliance workflow.

```
[Onboarding & KYC] ──> [Real-Time Screening] ──> [Transaction Monitoring] ──> [EDD Investigation] ──> [Regulatory Filing]
                                 │                                                 │
                                 └───────────────> [ ALWAYS-ON PLATFORM LAYERS ] <─┘
                                    (Risk Engine  •  Agent Decision Ledger  •  Insights Dashboards)
```

### 1. Onboarding & KYC (Know Your Customer)
* **The Workflow:** The system demonstrates three onboarding journeys of increasing complexity (Personal, Business, and Non-Profit). It contrasts the customer-facing application with an automated operations checklist (document capture, parsing, screening, risk scoring, and guardrail enforcement).
* **AI Capability:** For high-risk entities, live verification calls are transcribed and structured in real time. Corporate registry documents and beneficial ownership structures are parsed automatically.
* **Business Value:** Standardized, automated compliance gates ensure that identity verification is completed *before* an account is opened, preventing regulatory breaches at the point of entry.

### 2. Real-Time Payment Screening
* **The Workflow:** A live payment flow screens incoming and outgoing payment messages (such as ISO 20022, SWIFT, or ACH) against sanctions, Politically Exposed Persons (PEP), and adverse media lists.
* **Business Value:** High-throughput, low-latency screening stops prohibited transactions in real time, while clean payments flow uninterrupted, preserving customer experience.

### 3. Transaction Monitoring
* **The Workflow:** The system monitors relationship-level transaction behavior. When a suspicious pattern is detected, it generates an alert prioritized by regulatory urgency (the SAR clock) rather than a simple chronological queue.
* **Business Value:** By focusing investigators on alerts with the highest risk and tightest regulatory deadlines, institutions optimize analyst capacity and reduce the risk of missed filing deadlines.

### 4. Enhanced Due Diligence (EDD) & Investigation
* **The Workflow:** The investigator is presented with a unified EDD case file. The platform automatically aggregates beneficial ownership graphs, link analysis, adverse media, transaction structuring timelines, and cross-border corridors into a single view.
* **Business Value:** Instead of forcing investigators to manually query eight different systems, the platform automatically assembles the evidence and proposes a recommended disposition, reducing investigation time from days to hours.

### 5. Disclosure & Regulatory Filing
* **The Workflow:** Once a "File SAR" disposition is approved under a four-eyes review policy, the system automatically pre-populates the regulatory SAR form. It manages the submission through a governed workflow (Draft -> QA Sign-off -> Filed).
* **Business Value:** Automated form generation ensures high-quality, compliant submissions to Financial Intelligence Units (FIUs) while maintaining a strict audit trail of the evidence supporting the filing.

---

## Always-On Platform Layers

### Risk-Based Spine (Risk Engine)
The platform features a pluggable, configuration-driven risk engine that calculates inherent and residual risk scores. This score dynamically calibrates controls across the entire suite—deepening KYC requirements, tightening screening thresholds, and elevating alert priorities.

### The Agent Decision Ledger
Every automated decision, LLM tool call, and reasoning step is logged to a governed, immutable ledger. 
* **Trace Inspector:** Investigators and auditors can open any automated decision to view the underlying decision graph, the exact prompts used, the tool calls executed, and the specific evidence retrieved.
* **Human-in-the-Loop:** When an agentic workflow is suspended for human review, the human's decision and subsequent actions are traced within the same session, providing a continuous audit trail.

### Executive & Operational Insights
Role-based interactive dashboards provide real-time visibility into compliance health:
* **Operations Dashboard:** Monitors queue health, alert aging, and analyst throughput.
* **MLRO & Board Dashboard:** Tracks overall risk exposure, SAR filing timeliness, and systemic financial crime trends across the institution's book of business.

---

## Powered by the Databricks Lakehouse Platform
The AFC Suite is built natively on Databricks, showcasing how the platform's core capabilities solve complex financial crime use cases:

| Databricks Product | Role in the AFC Suite | Business Value |
| :--- | :--- | :--- |
| **Databricks Apps** | Hosts the entire interactive suite as a secure, unified web application. | Delivers a seamless, consolidated user experience for compliance teams without external hosting overhead. |
| **Unity Catalog** | Governs all data assets, tables, volumes, and machine learning models across logical layers (silver, gold, reference, audit). | Ensures strict data lineage, fine-grained access control, and PII masking, satisfying stringent banking privacy regulations. |
| **Lakebase (Postgres)** | Powers the real-time payment screening interface and the Agent Ledger's operational tables. | Enables high-concurrency, low-latency transactional reads and writes synced directly with the analytical lakehouse. |
| **Model Serving** | Serves LLMs for agent reasoning, document parsing, and call transcription, alongside traditional ML models for risk scoring. | Provides a secure, enterprise-grade gateway for both generative and classical AI, ensuring model versioning and reproducibility. |
| **Genie** | Powers natural-language "Ask the Ledger" and "Ask the Data" interfaces. | Empowers non-technical compliance officers and auditors to query complex transaction and audit data using plain English. |
| **Structured Streaming** | Ingests and processes continuous streams of payment messages. | Enables real-time detection and screening of financial transactions at scale. |
| **AI/BI Dashboards** | Delivers embedded, interactive operational and executive dashboards. | Provides leadership with immediate, data-driven insights into compliance performance and regulatory risk. |
| **MLflow Tracing** | Captures step-by-step execution traces of AI agents. | Guarantees absolute auditability and explainability for AI-assisted compliance decisions, satisfying regulatory transparency mandates. |

---

## Concrete Business Outcomes
By unifying data, AI, and compliance workflows on Databricks, the AFC Suite delivers measurable operational improvements:
* **Accelerated Detection:** Complex, multi-account laundering loops are detected and visualized in **7 hours** instead of days of manual, retrospective database queries.
* **Streamlined Investigations:** Enhanced due diligence files are automatically compiled from multiple data sources, allowing investigators to file a SAR on **day 18 of the 30-day clock** with complete confidence.
* **Bulletproof Auditability:** Every automated decision is backed by an immutable trace, transforming the "black box" of AI into a transparent, regulator-ready audit ledger.