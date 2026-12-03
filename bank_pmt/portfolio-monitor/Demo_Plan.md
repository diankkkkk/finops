# Ironshore Capital Partners -- Databricks Demo Plan

**Note:** We're a high velocity team and don't need to worry about how long it takes the average person. We should focus on making it the best it can be, not worrying about what we can do in the deadline window.
**Account:** Ironshore Capital Partners
**AE:** [TBD] | **SE:** George Theodosopoulos
**Customer Contact:** [Reviewer] (MD, Head of Data Management)
**Platform:** Azure Databricks
**Format:** Virtual (team distributed across NYC, Boston, Jersey City, Philadelphia)

**NOTE:** Intros, Industry POV, pricing, and competitive positioning are being developed separately. This document covers the Databricks demo assets and architecture overview only.

---

## Session Agenda (2 Hours)

| Time | Section | Duration | Owner |
|------|---------|----------|-------|
| 2:30 - 2:35 | Welcome & Introductions | 5 min | Victoria |
| 2:35 - 2:55 | **Part 1: Industry POV -- Data + AI in Asset Management** | 20 min | George |
| 2:55 - 3:05 | **Part 2: High-Level Proposed Architecture for Ironshore** | 10 min | George |
| 3:05 - 4:05 | **Part 3: Live Demo -- "Ironshore Capital Partners Portfolio Intelligence Hub"** | 60 min | George |
| 4:05 - 4:20 | **Part 4: Pricing & Commercial Walk-Through** | 15 min | Victoria |
| 4:20 - 4:30 | Q&A + Next Steps | 10 min | Both |

---

## High-Level Proposed Architecture for Ironshore (10 min)

**Goal:** Show a concrete, firm-specific architecture diagram before diving into the demo. Give Brett's team a mental model for everything they're about to see.

### Architecture Diagram

```
                         Ironshore Capital Partners -- Proposed Lakehouse Architecture
                                        (Azure Databricks)

    +------------------------------- DATA SOURCES ---------------------------------+
    |                                                                              |
    |  SEI/SWP       Bloomberg   Addepar     GoldenSource   Salesforce  Quarterly  |
    |  (Custody/     (Market/    (Portfolio   (Ref Data)     (CRM/       Packages   |
    |   Fund Acctg)   Ref Data)  Aggregation)                Deals)     (PDFs/XLS) |
    |                                                                              |
    |      |             |           |            |             |           |       |
    |   Auto          Auto        REST API     Auto         Lakeflow    UC Volume  |
    |   Loader        Loader      Ingestion    Loader       Connect     + Mosaic   |
    |                                                                   AI Parse   |
    +------+----------+-----------+------------+-----------+------------+----------+
           |          |           |            |           |            |
           v          v           v            v           v            v
    +-------------------------------------------------------------------------+
    |                     LAKEFLOW DECLARATIVE PIPELINES                       |
    |                     (Medallion Architecture on ADLS)                     |
    |                                                                         |
    |  +----------+     +-----------+     +------------------------------+    |
    |  |  BRONZE   | --> |  SILVER    | --> |            GOLD              |    |
    |  |  Raw      |     |  Cleansed  |     |  +------------------------+ |    |
    |  |  Ingested |     |  Validated |     |  | gold_portfolio_kpis    | |    |
    |  |  As-Is    |     |  SCD Type2 |     |  | gold_covenant_compliance| |    |
    |  |  (incl.   |     |  Quality   |     |  | gold_fund_performance  | |    |
    |  |  extracted |     |  Checks    |     |  | gold_portfolio_companies| |    |
    |  |  doc data)|     |            |     |  | gold_mgmt_commentary   | |    |
    |  +----------+     +-----------+     |  +------------------------+ |    |
    |                                      +------------------------------+    |
    +-------------------------------+------------------------------------------+
                                    |
               +--------------------+---------------------+
               |                    |                      |
               v                    v                      v
    +------------------+ +------------------+   +------------------------+
    |  UNITY CATALOG    | |  CONSUMPTION      |   |  MOSAIC AI             |
    |                   | |                   |   |                        |
    |  Governance       | |  AI/BI Dashboard  |   |  Document Intelligence |
    |  Lineage          | |  (Portfolio       |   |  +-- Extraction Agent  |
    |  RLS / Col Mask   | |   Health Scorecard)|   |  +-- Covenant Monitor  |
    |  Tags (PII/MNPI)  | |  Genie Rooms      |   |  +-- Research Agent    |
    |  Delta Sharing    | |  Qlik / PowerBI   |   |                        |
    |  Audit Logs       | |  SQL Analytics    |   |                        |
    +------------------+ +------------------+   |  AI Gateway             |
                                                |  Vector Search          |
    +------------------+                        |  Inference Tables       |
    |  ML / FEATURE     |                       |  MLflow Tracing         |
    |  STORE            |                       +------------------------+
    |                   |
    |  Feature Store    |
    |  (UC-managed)     |
    |  Credit Risk      |
    |  Early Warning    |
    |  Model            |
    |  Model Serving    |
    |  MLflow Registry  |
    +------------------+
    +----------------------------------------------+
    |  DATABRICKS APP: "Portfolio Monitor Hub"      |
    |  (React + FastAPI, OAuth-secured)             |
    |                                               |
    |  Analytics:                                   |
    |   Portfolio Analytics | Covenant Modeling  |
    |   Systematic Credit Risk | Factor Attribution |
    |  AI & Agents:                                 |
    |   Document Intelligence  | AI Agent Chat      |
    |   Agent Orchestration                         |
    |  Platform:                                    |
    |   R-to-Python Migration Hub                   |
    +-----------------------------------------------+

    +------------------+
    |  LEGACY BRIDGE    |
    |  (Lakehouse       |
    |   Federation)     |
    |                   |
    |  Oracle DW #1     |
    |  Oracle DW #2     |
    |  (read-only,      |
    |   phased migrate, |
    |   consolidate to  |
    |   ONE Lakehouse)  |
    +------------------+

    +---------------------------- OPERATIONS -----------------------------------+
    |  Lakeflow Jobs (Orchestration) | DABs (CI/CD) | System Tables (Monitoring) |
    |  DEV / TEST / PROD Workspaces  | Cost Governance | Alerting                 |
    +-------------------------------------------------------------------------- +
```

### Architecture Talking Points

Walk through the diagram top-to-bottom:

1. **Data Sources (top):** "These are the systems you named in your RFP. Each has a purpose-built ingestion method -- Auto Loader for batch files from SEI/SWP, Bloomberg, and GoldenSource; API for Addepar; a native managed connector for Salesforce. And critically for Capital Partners: quarterly document packages -- PDFs, Excel files, management letters -- land in Unity Catalog Volumes where our AI extraction pipeline processes them automatically."

2. **Medallion Architecture (middle):** "Data flows through three layers. Bronze is raw -- exactly as it arrives, including extracted text and tables from your quarterly packages. Silver is cleansed, validated, with SCD Type 2 history tracking on your securities and portfolio company master. Gold is consumption-ready -- the enriched, structured datasets your portfolio monitoring analysts, deal teams, and compliance teams actually use."

3. **Consumption Layer + Portfolio Monitor Hub App (bottom-left):** "Business users interact through one front door: the Portfolio Monitor Hub -- a custom Databricks App built with React and FastAPI, secured with OAuth. It brings together the Portfolio Health Scorecard, covenant alerts, AI agent chat, document viewer, quant analytics, and model serving status -- all in one tabbed interface. Your deal team never leaves the app. And behind it, the same governed gold layer also connects to your existing BI tools -- Qlik and PowerBI are both first-class citizens. Compute scales elastically -- as your analytics workloads grow exponentially (which you expect), the platform scales with you without provisioning new hardware."

4. **AI Layer (bottom-right):** "This is what you can't do on your current platform. A document intelligence system that extracts KPIs from your quarterly packages automatically, monitors covenant compliance, and detects conflicting signals across portfolio companies -- all grounded in your governed data with full citation to source documents."

5. **Legacy Bridge:** "You have two separate Oracle data warehouses today. You don't rip and replace on day one. Lakehouse Federation connects to both Oracle instances so teams can query old and new systems with a single SQL statement while you consolidate and migrate table by table. The end state: two warehouses become one governed Lakehouse."

6. **Operations (bottom):** "Everything deploys as code. DEV/TEST/PROD promotion. Cost governance. Monitoring. This is production-grade from day one."

**Transition to demo:** "Now let me show you this running live."

---

## Confirmed Data Sources (from RFP)

These are the systems the firm explicitly named in their RFP (Data Ingestions & Integrations, Rows 11-18):

| Source | Role | Simulated As |
|--------|------|--------------|
| **SEI/SWP** | Custodian, fund accounting, NAV, positions | Batch file drop (CSV, simulating SWP export) |
| **Bloomberg** | Market data, pricing, reference data | Batch file drop (CSV, simulating DL+ feed) |
| **Addepar** | Wealth/portfolio reporting, aggregation | API pull (JSON, simulating Addepar API) |
| **GoldenSource** | Enterprise data management, securities master (also being evaluated as MDM toolkit) | Batch file drop (CSV, simulating EDM export) |
| **Salesforce** | CRM, deal pipeline, client data | Lakeflow Connect native connector |
| **Seismic** | Sales enablement, content management | API pull (JSON) or file-based |
| **Legacy DW #1 (Oracle)** | First legacy Oracle on-prem warehouse | Lakehouse Federation JDBC source |
| **Legacy DW #2 (Oracle)** | Second legacy Oracle on-prem warehouse | Lakehouse Federation JDBC source |
| **Quarterly Document Packages** | Portfolio company financials, compliance certs, management letters, credit agreements | PDF/Excel files into Unity Catalog Volumes |

**Downstream BI Consumption:**
| Tool | Role |
|------|------|
| **Qlik** | Existing BI tool -- connects to gold layer via JDBC/ODBC |
| **Power BI** | Existing BI tool -- connects to gold layer via native connector |

**NOTE on Charles River:** The RFP explicitly lists Charles River as an in-scope data source for this engagement (Data Ingestions & Integrations, Row 12). Charles River is an OMS used for public markets trade execution; Capital Partners' funds hold both PE portfolio companies and public market securities (equities + fixed income), so Charles River covers the liquid sleeve. Our demo includes CR Positions, Orders, and Compliance data (bronze sources 06-08).

---

## Live Demo -- "Ironshore Capital Partners Portfolio Intelligence Hub" (60 min)

### Presenter Guide: 80% App / 20% Workspace

**The Portfolio Monitor Hub app is the default surface for this demo.** Every step below is tagged:

- **`[APP]`** -- You are in the Portfolio Monitor Hub browser tab. This is where the audience lives.
- **`[WORKSPACE]`** -- You switch to the Databricks Workspace browser tab for a specific proof point, then return to the app.

**Rule:** Never stay in the Workspace for more than 2-3 minutes at a time. Every workspace excursion ends with a transition back to the app. The audience should feel that the app IS the product and the workspace is the engine room you peek into to build trust.

**Browser Setup:** Two tabs open -- Tab 1: Portfolio Monitor Hub app, Tab 2: Databricks Workspace (pre-navigated to the pipeline DAG). Pin both tabs.

### Demo Flow Overview

| Act | Duration | Focus | App% | Key Proof Point |
|-----|----------|-------|------|----------------|
| 0. Portfolio Monitor Hub App | ~2 min | Open the App -- the single front door | 100% | "Your team lives here. One app, every workflow, governed by Unity Catalog." |
| 1. Data Foundation | 16 min | Ingestion, Medallion, SCD2, Federation | 50% | Quarterly package to structured KPIs in seconds; 30x SCD performance |
| 2. Governance + Trust | 10 min | Unity Catalog, lineage, RLS, Delta Sharing | 30% | Gold-stamped sources of truth with full lineage; document-to-KPI traceability |
| 3. Portfolio Analytics + Quant + ML | 16 min | Scorecard + Genie + Credit Risk + Quant | 90% | VP asks question in English; ML model predicts next-quarter risk |
| 4. Document Intelligence + AI Agents | 13 min | KPI extraction, covenant monitoring, agents | 90% | AI extracts, flags, and drafts -- new capability not possible on current platform |
| 5. Operations + Migration Path | 7 min | DABs, system tables, R-to-Python, consolidation | 60% | Production-grade deployment; clear path from 2 Oracle DWs to 1 Lakehouse |
| | **64 min** | | **~75%** | |

---

### Act 0: Portfolio Monitor Hub -- The Single Front Door (~2 min)

**Story:** "Before we dive into the data platform, let me show you where your team will actually live day to day. This is the Portfolio Monitor Hub -- a custom Databricks App, built with React and FastAPI, secured with your existing identity provider via OAuth. Every workflow we're about to demonstrate lives inside this single application."

#### What to Build

**0a. Databricks App: "Portfolio Monitor Hub" (React + FastAPI)**

```
Tech Stack: React frontend + FastAPI backend, deployed as a Databricks App
Auth: Databricks OAuth (user identity flows through to Unity Catalog)
Backend: FastAPI routers (portfolio, scoring, jobs, agent) query gold layer via SQL Warehouse,
         call Model Serving endpoints, invoke agents
Live URL: https://fevm-ironshore-capital-ironshore-portfolio-monitor.dev.databricksapps.com

Sidebar sections & tabs (branded quant finance terminology):

  ANALYTICS
  1. Portfolio Analytics    -- KPI cards (companies, watch, action required, on track, avg risk, total NAV),
                                  Portfolio Health Scorecard table with expandable per-company trend drilldowns
                                  (EBITDA, leverage, margin line charts), status/sector pie charts, leverage bar chart,
                                  management commentary themes table. Live data from gold layer.
  2. Covenant Modeling         -- Breach/Watch/Pass summary cards, full covenant detail table (threshold, actual,
                                  headroom, status, source document, extraction confidence, cure right badges),
                                  headroom bar chart (sorted), covenant history line chart (click a row),
                                  management context for flagged companies. Live data from gold layer.
  3. Systematic Credit Risk    -- Live Model Scorer (real-time inference via ironshore-credit-risk-scorer endpoint),
                                  Batch Scoring + Quant Analytics job runners (trigger Lakeflow Jobs from UI),
                                  Red/Yellow/Green KPI cards, deterioration probability bar chart,
                                  predictions table. Live data from ml.credit_risk_predictions + model serving.
  4. Factor Attribution        -- Avg 1Y PD, Portfolio Expected Loss (PD x LGD x EAD), Stressed Breach Count,
                                  Avg Concentration KPI cards. Model lineage card (Unity Catalog), SHAP feature
                                  importance chart, executive summary grid (HHI, median leverage, breach risk, QoQ shifts).
                                  Macro scenario stress test (Base -10% / Recession -20% / +150bps rate shock) with
                                  leverage bar chart, 1Y PD vs. concentration scatter plot, QoQ PD shift table.
                                  Live data from ml.credit_risk_predictions + quant_analytics_summary.

  AI & AGENTS
  5. Document Intelligence     -- UC Volume browser (folder tree), live PDF viewer with highlighted AI extractions
                                  (yellow overlays on extracted values), AI Extractions sidebar with confidence scores
                                  and page citations, Metadata tab. Live API integration fetching from UC Volumes
                                  and bronze_extracted tables.
  6. AI Agent Chat             -- Multi-agent supervisor chat interface connected to ironshore-portfolio-supervisor
                                  endpoint. Suggested prompts, markdown rendering with GFM tables, conversation
                                  persistence via localStorage. Fully functional.
  7. Agent Orchestration       -- Agent topology diagram (Supervisor -> KA + Genie with capabilities list),
                                  MLflow Inference Traces panel with example trace walkthroughs (span IDs,
                                  latency, token counts per step). Currently static mockup with 2 hardcoded
                                  example traces. NOTE: No live MLflow trace fetching yet.

  PLATFORM
  8. R-to-Python Migration Hub -- Platform asset links (AI/BI Dashboard, Genie Space, Supervisor Agent,
                                  Credit Risk Scorer, DLT Pipeline, Knowledge Assistant -- all link to workspace).
                                  Lakehouse Federation section with live Fund NAV bar chart and Client Accounts
                                  table from legacy_datawarehouse foreign catalog.
                                  NOTE: Does not include system tables dashboard, cost/compute metrics, or
                                  pipeline health monitoring (those are not built).
```

**0b. Demo Sequence: App Introduction**

1. `[APP]` Open the Portfolio Monitor Hub in the browser -- show the sidebar with all 8 tabs grouped under Analytics / AI & Agents / Platform
2. `[APP]` Briefly click through 2-3 tabs to establish the scope: Portfolio Analytics (live data loading), Covenant Modeling (breach cards), AI Agent Chat (chat interface)
3. `[APP]` **Call-out:** "This is one application powered by the entire Databricks platform -- the data pipeline, the governance layer, the AI agents, the serving endpoints. Your deal team, portfolio monitoring analysts, and compliance team all use this same app, each seeing only the data they're authorized to see via Unity Catalog. Every workflow we're about to show you feeds into or is accessed through this hub."
4. `[APP]` **Transition:** "Now let me show you what powers it -- starting with how data gets into the platform."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| Architecture | 4 | Customizable UI/UX | Custom Databricks App with 8 tabs across Analytics / AI & Agents / Platform |
| Architecture | 5 | Custom application development | React + FastAPI on Databricks Apps platform |
| GenAI Technical | 42 | Chat functionality | AI Agent Chat tab with multi-agent supervisor |
| GenAI Technical | 43 | Is it AI driven? | Entire app powered by Mosaic AI agents + Genie + Model Serving |
| Security & Support | 24 | Segregation of duties | OAuth identity flows through to UC -- each user sees only their authorized data |

---

### Act 1: Data Foundation -- Structured Ingestion + Document Intelligence Pipeline (16 min)

**Story:** "Let me show you how your data lands in the Lakehouse. SEI delivers fund accounting data. Bloomberg sends reference pricing. Addepar provides portfolio aggregation. GoldenSource updates the securities master. And critically -- your portfolio companies' quarterly packages arrive as PDFs and Excel files. All of it flows through three layers of quality control and lands in consumption-ready, gold-stamped tables. Both of your existing Oracle warehouses stay connected the whole time through Federation -- two legacy silos unified into a single governed platform."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| Data Ingestions | 2 | Data transport methods | Batch (SEI/Bloomberg/GoldenSource), API (Addepar), managed connector (Salesforce), document ingestion (quarterly packages) |
| Data Ingestions | 9 | Near real-time ingestion (< 5 min latency) | Auto Loader detects new files in seconds; document extraction pipeline triggers on ingestion |
| Data Ingestions | 11 | Bloomberg integration | Bloomberg DL+ file via Auto Loader |
| Data Ingestions | 15 | SEI/SWP integration | SEI position/NAV file via Auto Loader |
| Data Ingestions | 16 | Addepar integration | Portfolio data via REST API ingestion |
| Data Ingestions | 18 | GoldenSource integration | Reference data via Auto Loader |
| Data Ingestions | 19 | CDC support | AUTO CDC in Lakeflow Declarative Pipelines |
| Data Ingestions | 20 | Data formats supported | CSV (SEI/Bloomberg), JSON (Addepar), Parquet (internal), PDF/Excel (quarterly packages) |
| Data Ingestions | 22 | Hybrid ingestion (on-prem + cloud) | Lakeflow Connect + Auto Loader from on-prem sources |
| Data Ingestions | 23 | Reprocessing and reproducibility | Lakeflow Jobs repair, Auto Loader checkpointing |
| Data Ingestions | 24 | Data validation and error handling | Lakeflow expectations, rescue data, quarantine tables |
| Architecture | 2 | SaaS delivery | Azure Databricks workspace |
| Architecture | 3 | Platform architecture | Lakehouse with control plane / data plane |
| Architecture | 15 | Independent scaling of compute/storage | ADLS storage separate from SQL Warehouse compute |
| Architecture | 18 | Migrating legacy data warehouses | Lakehouse Federation querying Oracle alongside new tables |
| Architecture | 19 | Hybrid data architecture | Federation to Oracle + new Delta tables side by side |
| Architecture | 20 | Phased migration strategy | Federation as bridge -- query both, migrate table by table |
| Architecture | 22 | Scalable storage for analytics | Delta Lake on ADLS with Photon |
| Architecture | 25 | Large-scale data processing | Distributed Spark + Photon |
| Architecture | 26 | ELT and transformation | Lakeflow Declarative Pipelines (SQL + Python) |
| Architecture | 27 | Performance optimization | Liquid clustering, predictive optimization |
| Security & Support | 55 | Dimensional modeling | Fact (KPIs, covenants) and dimension (portfolio companies, funds) tables |
| Security & Support | 57 | SCD support | SCD Type 2 on Portfolio Company Master with MERGE INTO |
| Data & Scale | 19 | Maximum data volume | No limit -- ADLS scales infinitely |
| Data & Scale | 22 | How is data migrated | Auto Loader, Lakeflow Connect, Federation |
| Data & Scale | 27 | Data refresh frequency | Quarterly batch (document packages) + scheduled batch (SEI/Bloomberg) |

#### What to Build

**1a. Lakeflow Declarative Pipeline (Medallion Architecture)**

```
Bronze Layer (Raw Ingestion):
  - bronze_sei_fund_accounting       <- Auto Loader (ADLS landing zone, CSV files)
  - bronze_bloomberg_reference       <- Auto Loader (ADLS landing zone, CSV/JSON files)
  - bronze_addepar_portfolios        <- REST API ingestion job (JSON)
  - bronze_goldensource_securities   <- Auto Loader (ADLS landing zone, CSV files)
  - bronze_salesforce_deals          <- Lakeflow Connect (native connector)
  - bronze_quarterly_documents       <- Unity Catalog Volumes (PDFs, Excel files)
  - bronze_extracted_financials      <- Mosaic AI extraction output (JSON -> Delta)
  - bronze_extracted_covenants       <- Mosaic AI extraction output (JSON -> Delta)
  - bronze_extracted_commentary      <- Mosaic AI NLP extraction output (JSON -> Delta)

Silver Layer (Cleansed + Validated):
  - silver_fund_accounting           <- Deduplicated, schema-enforced, quality expectations
  - silver_reference_pricing         <- Staleness checks, outlier detection, null validation
  - silver_portfolio_companies       <- SCD Type 2 via MERGE INTO (key proof point)
  - silver_portfolios                <- Normalized portfolio structures from Addepar
  - silver_deals                     <- PII tagged, deal lifecycle tracked
  - silver_portfolio_kpis            <- Extracted KPIs validated, confidence scored
  - silver_covenant_definitions      <- Covenant terms structured from credit agreements
  - silver_mgmt_commentary           <- NLP themes extracted and scored

Gold Layer (Consumption-Ready):
  - gold_portfolio_kpis_quarterly    <- All companies x all KPIs, current + trailing quarters
  - gold_covenant_compliance         <- Covenant name, threshold, tested value, headroom, status
  - gold_portfolio_health_scorecard  <- Aggregated health status per portfolio company
  - gold_fund_performance            <- NAV, IRR, MOIC, DPI by fund
  - gold_portfolio_companies         <- Master entity: sector, fund, vintage, deal team, status
  - gold_mgmt_commentary_themes     <- Cross-portfolio NLP theme extraction
  - gold_document_ingestion_log      <- Processing status per document per quarter
```

**1b. Demo Sequence: "The Quarterly Monitoring Cycle"**

1. `[WORKSPACE]` Open the Lakeflow Declarative Pipeline graph -- show the full DAG from Bronze to Gold. Narrate the medallion flow: "SEI, Bloomberg, Addepar, GoldenSource, Salesforce, and quarterly document packages all flow through three layers of quality control."
2. `[WORKSPACE]` Show pipeline event log -- data quality expectations passing/failing
3. `[WORKSPACE]` Show Unity Catalog Volume with quarterly document packages (PDFs, Excel) already landed
4. `[WORKSPACE]` Show the AI extraction pipeline stage in the DAG: a compliance certificate PDF goes in -> structured covenant data comes out in `bronze_extracted_covenants`. Point at the `ai_parse_document` / `ai_extract` nodes.
5. `[APP]` **Return to app** -- click **Portfolio Analytics** tab. "And here's where all that data lands. These KPIs were extracted from 14 sets of quarterly packages." Scroll the scorecard table showing all 14 companies with live data.
6. `[APP]` **Call-out:** "Instead of analysts manually keying numbers into spreadsheets, you have a governed, auditable extraction pipeline producing gold-stamped KPIs that feed this app directly. This is a capability your current platform simply can't provide."

**1c. SCD Type 2 on Portfolio Company Master**

1. `[WORKSPACE]` Open a SQL Editor or notebook. Show `silver_portfolio_companies` with history -- current and historical records
2. `[WORKSPACE]` Show a GoldenSource update (e.g., sector reclassification, credit rating change)
3. `[WORKSPACE]` Run the MERGE INTO -- show old record closed (end_date, is_current=false), new record inserted
4. `[WORKSPACE]` Query with time travel: "What was this company's credit rating last quarter vs today?"
5. `[WORKSPACE]` **Call-out:** "SMBC processes 400 million records with this same pattern in 4 minutes. Their legacy SQL Server took 2 hours. That's 30x faster."

**1d. Lakehouse Federation (Migration Bridge)**

1. `[APP]` Click **R-to-Python Migration Hub** tab. Show the Federation section with the live Fund NAV bar chart and Client Accounts table -- "This data is coming live from your two legacy Oracle warehouses via Lakehouse Federation."
2. `[WORKSPACE]` Switch to workspace briefly -- show the Federation connection configuration (two foreign catalogs representing Oracle DW #1 and DW #2)
3. `[WORKSPACE]` Run a three-way JOIN query: `legacy_oracle_dw1.historical_fund_performance` joined with `legacy_oracle_dw2.client_accounts` joined with `gold_fund_performance` -- data from all three systems in one query
4. `[APP]` **Return to app** -- "And your teams never need to write that SQL. The app surfaces the unified view automatically."
5. `[APP]` **Call-out:** "Today you have two separate Oracle warehouses with no unified view. Federation connects to both while you consolidate and migrate table by table. No downtime, no big-bang cutover. The end state: one governed platform replacing two legacy silos."

**1e. Data Quality Expectations**

1. `[WORKSPACE]` Back to the pipeline graph briefly -- click into a Silver table node. Show Lakeflow expectations: schema validation, null checks, staleness, referential integrity
2. `[WORKSPACE]` Show extraction confidence expectations: flag any extracted KPI with confidence < 0.85 for human review
3. `[WORKSPACE]` Show what happens when bad data arrives: quarantine table captures failures, pipeline continues
4. `[APP]` **Return to app** -- click **Covenant Modeling** tab. Point to the extraction confidence column on the covenant detail table. "Back in the app, the only data your team sees has passed all these quality gates."
5. `[APP]` **Call-out:** "Every row is validated before it enters the Silver layer. For AI-extracted data, we add confidence scoring -- low-confidence extractions get routed to analysts for manual review. You get automation with human-in-the-loop quality assurance."

---

### Act 2: Governance + Trust -- Gold-Stamped Sources of Truth (10 min)

**Story:** "Your #1 priority is gold-stamped single sources of truth. That requires governance built into the foundation -- not bolted on after the fact. Every piece of data is governed from the moment it enters the platform, whether it's a structured feed from SEI or a KPI extracted from a PDF. Lineage is automatic. Access is enforced by role. You can version data, reproduce historical views, and answer 'what did I know when I knew it' -- which is exactly what your team told us matters most. And as a side benefit, this same governance infrastructure satisfies regulatory requirements like SOX and DORA without any additional work."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| Data Governance | 2 | Technical and business metadata | Unity Catalog with tags, descriptions, custom properties |
| Data Governance | 3 | Data catalog integration | Unity Catalog IS the catalog -- built in |
| Data Governance | 4 | Data lineage across ingestion, transformation, reporting | Column-level lineage from source document -> extracted KPI -> gold table -> dashboard |
| Data Governance | 5 | Governance workflows and stewardship | RBAC, ABAC, row filters, column masks |
| Data Governance | 6 | Metadata across datasets, pipelines, reports | Centrally managed through Unity Catalog |
| Data Governance | 8 | Data sharing across business domains | Delta Sharing between CP divisions (PE, MFO, IM) |
| Data Governance | 9 | Secure external data sharing | Delta Sharing with recipient authentication |
| Data Governance | 10 | Data product publishing | Unity Catalog + Marketplace patterns |
| Data Governance | 11 | Security controls on shared data | Row filters, column masks applied to shares |
| Data Governance | 13-16 | Cost transparency, allocation, optimization | System tables billing + budget policies |
| Security & Support | 13-14 | Platform roles, customizable | Account Admin, Workspace Admin, custom Unity Catalog privileges |
| Security & Support | 16 | Controls to restrict sensitive data | Row-level security, column masking, governed tags |
| Security & Support | 22-23 | Row-level and column-level security | Row filters on fund data, column masks on financial data |
| Security & Support | 24 | Segregation of duties | Separate roles for deal team vs. compliance vs. LP reporting |
| Security & Support | 25-27 | Encryption in transit and at rest | Platform-level encryption, customer-managed keys |
| Security & Support | 28 | Audit logging and compliance monitoring | System tables: audit logs |
| Security & Support | 30-33 | SOX, FedRAMP, GDPR compliance | Certified compliance programs |

#### What to Build

**2a. Unity Catalog Namespace**

```
ironshore_capital_catalog (catalog)
  +-- portfolio_monitoring (schema)
  |   +-- portfolio_companies
  |   +-- portfolio_kpis_quarterly
  |   +-- covenant_compliance
  |   +-- mgmt_commentary_themes
  |   +-- document_ingestion_log
  +-- fund_operations (schema)
  |   +-- fund_performance
  |   +-- fund_accounting
  |   +-- investor_reporting
  +-- deal_pipeline (schema)
  |   +-- active_deals
  |   +-- pipeline_stages
  |   +-- deal_team_assignments
  +-- reference_data (schema)
  |   +-- securities_master
  |   +-- bloomberg_reference
  |   +-- counterparties
  +-- document_intelligence (schema)
      +-- quarterly_packages (Volume -- raw PDFs/Excel)
      +-- credit_agreements (Volume -- raw documents)
      +-- extracted_data_staging
      +-- extraction_confidence_log
      +-- vector_search_index
```

**2b. Demo Sequence: Lineage -- From Source Document to Dashboard KPI**

1. `[APP]` Start in **Covenant Modeling** tab. Click on the Titan Aerospace Interest Coverage row. "Let me show you where this number comes from."
2. `[WORKSPACE]` Switch to Catalog Explorer. Navigate to `gold_covenant_compliance` -> click "Lineage" -- show the full column-level graph: PDF (Unity Catalog Volume) -> Mosaic AI extraction -> bronze_extracted_covenants -> silver_covenant_definitions -> gold_covenant_compliance
3. `[WORKSPACE]` Click into `tested_value` column -- show it derives from the extraction pipeline with confidence score and source document reference
4. `[APP]` **Return to app** -- point at the same row in Covenant Modeling. "Every number in this app has that same lineage trail behind it."
5. `[APP]` **Call-out:** "Anyone on your team can answer 'where did this number come from?' in seconds. Every KPI traces back to the source document, the page, and the paragraph it was extracted from. This is what makes it a gold-stamped source of truth -- not just accurate data, but provably accurate data with full lineage. And because the lineage is automatic, you get auditability for regulators as a built-in side benefit."

**2c. Demo Sequence: Row-Level Security + Column Masking**

1. `[WORKSPACE]` In Catalog Explorer, show row filter on `portfolio_monitoring.portfolio_kpis_quarterly`: `current_user() IN (SELECT team_member_email FROM deal_team_assignments WHERE company_id = portfolio_kpis_quarterly.company_id)`
2. `[WORKSPACE]` Show column mask on `fund_operations.investor_reporting.carried_interest`: returns `NULL` for non-GP users
3. `[WORKSPACE]` Show tags: `confidential` on fund economics, `mnpi` on unreleased portfolio company financials, `pii` on investor personal data
4. `[WORKSPACE]` **Live demo:** Query as "Deal Team A analyst" -- sees only their 4 portfolio companies. Switch to "VP Portfolio Management" -- sees all companies, full financial detail.
5. `[APP]` **Return to app.** "And this same RLS flows through to the app. When Deal Team A logs in, they only see their four companies in every tab."
6. `[APP]` **Call-out:** "The same table, the same query, different results based on who's asking. Deal Team A only sees their portfolio companies. The VP sees everything. LP reporting gets a filtered view with carried interest masked. This is enforced at the platform level -- no application code to maintain."

**2d. Demo Sequence: Delta Sharing**

1. `[WORKSPACE]` Show a share: `gold_fund_performance` shared with "Ironshore Investor Services" recipient
2. `[WORKSPACE]` Show recipient authentication setup and audit log: who accessed the share, when, what they queried
3. `[WORKSPACE]` **Call-out:** "Capital Partners shares curated fund performance data with Investor Services without copying data. External auditors or LPs get governed access with a full audit trail. This directly supports the CPDW goal of breaking down silos between divisions."

**2e. GoldenSource + Unity Catalog: Complementary Governance (talking point)**

- `[APP]` Deliver this verbally while back in the app (any tab). **Call-out:** "We understand you're evaluating GoldenSource as your master data management toolkit. Unity Catalog and GoldenSource are complementary, not competitive. GoldenSource owns master data management -- securities master, reference data, entity resolution. Unity Catalog owns platform governance -- access control, lineage, audit, data sharing. GoldenSource feeds authoritative master data into the Lakehouse; Unity Catalog governs how that data is accessed, transformed, and consumed across your analytics and AI workloads. They work together."

---

### Act 3: Portfolio Analytics + Quant + ML -- Scorecard, Self-Service, Predictive Risk, and Python Analytics (16 min)

**Story:** "This is where your gold-stamped sources of truth come to life. Your portfolio monitoring analysts and VPs open a dashboard and see the health of every portfolio company at a glance. They ask a question in plain English and get a governed answer. And your quant team has a credit risk model that predicts which companies are likely to deteriorate next quarter -- trained on the same governed data, with features managed in Feature Store so there's zero drift between training and production. This is analytics, AI, and ML unified on one platform."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| Architecture | 4 | Customizable UI/UX | Dashboards, Genie, Apps |
| Architecture | 24 | SQL-based analytics | Databricks SQL on gold layer |
| Architecture | 22-23 | Scalable storage + high-performance query engine | Photon on Serverless SQL Warehouse |
| Architecture | 33-36 | Query optimization, partitioning | Liquid clustering, Photon, adaptive query execution |
| Security & Support | 58 | Subject-area data marts | Unity Catalog schemas as logical data marts |
| Security & Support | 59 | Consumption-ready datasets | Gold layer + Genie + Dashboard + Feature Store |
| Security & Support | 60 | Enterprise-wide data model consistency | Unity Catalog single metastore across workspaces |
| Data Ingestions | 37 | BI tool integration (Qlik, PowerBI, Tableau) | Native connectors via JDBC/ODBC, Partner Connect |
| Data Ingestions | 38-39 | Consumption-ready datasets, self-service analytics | Dashboard + Genie |
| GenAI Technical | 14 | Model auditing approach | MLflow experiment tracking, model registry, Feature Store lineage |
| GenAI Technical | 15 | Different models per use case | Credit risk model (traditional ML) + agents (GenAI) -- both governed in Unity Catalog |
| GenAI Technical | 16-17 | Model drift / behavior monitoring | Feature Store eliminates training/serving skew; Lakehouse Monitoring for drift |
| GenAI Technical | 42 | Chat functionality | Genie |
| GenAI Technical | 43 | Is it AI driven? | Genie uses LLMs with Unity Catalog context |
| GenAI Technical | 44 | Chat discussions stored / exportable | Genie conversation history, exportable |
| GenAI Technical | 45 | Can the firm control what users can chat about | Genie Space scoped to specific tables + instructions |

#### What to Build

**3a. AI/BI Dashboard: "Capital Partners Portfolio Health Scorecard"**

Tiles:
- **Portfolio Health Overview** (table -- all active portfolio companies ranked by status: On Track / Watch / Action Required, with key metrics: Revenue Growth, EBITDA Margin, Leverage, DSCR, Covenant Headroom)
- **Covenant Compliance Summary** (table -- all covenants across all companies, status Pass/Breach/Waiver, headroom, color-coded)
- **EBITDA Trend by Portfolio Company** (line chart -- trailing 8 quarters, all companies)
- **Leverage (Total Debt / EBITDA) by Company** (bar chart -- current quarter, threshold lines overlaid)
- **Covenant Headroom Distribution** (scatter plot -- headroom vs. threshold, flagging companies below 0.5x)
- **Document Processing Status** (status table -- which quarterly packages received, parsed, flagged for review this cycle)
- **Sector Allocation** (pie chart -- portfolio exposure by sector: Electrification, Digital Infrastructure, Onshoring)

**3b. Demo Sequence: Dashboard**

1. `[APP]` You should already be in the **Portfolio Analytics** tab from Act 1. Narrate the KPI cards and scorecard table -- how it maps to Ironshore's quarterly monitoring workflow.
2. `[APP]` Click into Titan Aerospace in the scorecard table -- expand the trend drilldown (EBITDA, leverage, margin line charts). Show covenant headroom compressed from 1.2x to 0.4x, flagged as Action Required.
3. `[APP]` Show the sector allocation pie chart and leverage bar chart. Point to quarter-over-quarter delta indicators on every KPI.
4. `[APP]` Scroll to Management Commentary table -- show themes and sentiment badges for flagged companies.
5. `[APP]` **Call-out:** "This dashboard is powered by your gold-stamped sources of truth -- unified structured and unstructured data, governed end-to-end. Every number traces back to its source. This is the data-driven decision making your strategy is designed to enable."

**3c. Genie Room: "Capital Partners Portfolio Intelligence"**

Scoped to gold layer tables with custom instructions:
- `gold_portfolio_kpis_quarterly`
- `gold_covenant_compliance`
- `gold_portfolio_health_scorecard`
- `gold_fund_performance`
- `gold_portfolio_companies`
- `gold_mgmt_commentary_themes`

Custom instructions should include firm-specific terminology: fund vintages, sector names (Electrification, Digital Infrastructure, Onshoring), financial metric conventions (leverage as "x" multiples, margins in bps), portfolio company names.

**3d. Demo Sequence: Genie**

Ask 4-5 questions live, progressively more complex:
1. `[WORKSPACE]` Open the Genie Room "Capital Partners Portfolio Intelligence." Ask: "Which portfolio companies have covenant headroom below 0.5x this quarter?"
2. `[WORKSPACE]` "Show me Trident Industrial Services's EBITDA trend for the last 6 quarters"
3. `[WORKSPACE]` "Which companies had the largest leverage increase quarter-over-quarter?"
4. `[WORKSPACE]` "Compare Q1 2026 vs Q4 2025 for the 3 companies flagged as Watch"
5. `[WORKSPACE]` "What is the total debt burden across the portfolio as of Q1 2026?"

After each question, show the generated SQL and the result.
- **Call-out on Q1:** "Your VP Portfolio Management just asked that question in plain English and got a governed, accurate answer. This is the kind of self-service analytics capability that turns your gold-stamped data into real decision-making power."
- **Call-out on Q4:** "This cross-company comparison pulls from your unified gold layer -- structured data from quarterly packages, covenant tables, and fund performance all in one governed platform. One question, one answer, one source of truth."

**3e. BI Tool Integration (verbal only)**

- `[APP]` Deliver this verbally while still in the app. **Call-out:** "If your teams are already in Qlik or PowerBI, they connect directly to the same governed gold layer via native connectors. The portfolio KPIs, covenant data, fund performance -- all available through your existing tools. Genie doesn't replace your BI tools -- it supplements them for ad hoc questions. We can show the Partner Connect setup if you'd like."

**3f. Credit Risk Early Warning Model -- Feature Store + Model Serving + MLflow**

**Narrative:** "Beyond dashboards and self-service SQL, your team needs predictive analytics -- models that tell you what's coming next quarter, not just what happened last quarter. Let me show you a credit risk early warning model built entirely on the governed gold layer."

**Feature Store (Unity Catalog):**
- Features engineered from `gold.portfolio_kpis_quarterly` + `gold.covenant_compliance`:
  - QoQ deltas: leverage_change_qoq, margin_change_qoq, dscr_change_qoq, interest_coverage_change_qoq
  - Rolling averages: leverage_3q_avg, ebitda_margin_3q_avg, dscr_3q_avg
  - Trend indicators: consecutive_quarters_leverage_increasing, consecutive_quarters_margin_declining
  - Covenant proximity: min_covenant_headroom, covenant_breaches_trailing_4q, pct_covenants_below_1x_headroom
  - Concentration risk: top_customer_concentration_pct, revenue_growth_volatility_4q
- Stored as Unity Catalog Feature Table: `ironshore_capital_catalog.ml.credit_risk_features`
- Features auto-looked up at serving time -- no training/serving skew

**Model Training:**
- LightGBM classifier predicting **next-quarter deterioration** (probability company moves to Watch or Action Required)
- Trained on historical feature snapshots, logged to MLflow with full experiment tracking
- Registered in Unity Catalog: `ironshore_capital_catalog.default.credit_risk_early_warning`
- Feature importance: shows which metrics drive risk (leverage trend, covenant headroom compression, margin decline)

**Model Serving Endpoint:**
- Deployed on Databricks Model Serving with Feature Store auto-lookup
- Real-time scoring: pass company_id + quarter, get risk probability back
- Powers the App's Portfolio Scorecard and Covenant Alerts tabs

**Demo Sequence:**
1. `[APP]` Click **Systematic Credit Risk** tab. Show the KPI cards (Red/Yellow/Green counts), the deterioration probability bar chart, and the predictions table. "These are live predictions from a credit risk model running on Model Serving."
2. `[APP]` Use the **Live Model Scorer** panel -- score Titan Aerospace Systems for Q1 2026 live. Show the 82% risk probability returned in real time.
3. `[WORKSPACE]` Briefly switch to workspace. Show Unity Catalog Feature Table `ml.credit_risk_features` -- click Lineage to show features derived from gold tables. Show MLflow experiment: training run with metrics (AUC, precision, recall), feature importance plot. Show the model in Unity Catalog model registry -- version history.
4. `[APP]` **Return to app.** Show Feature Store auto-lookup concept: "The endpoint only received company_id + quarter -- Feature Store hydrated all 15+ features automatically. Zero training/serving skew."
5. `[APP]` **Call-out:** "This model was trained on your governed gold layer, features are managed in Unity Catalog Feature Store, and every prediction traces back to the source data through lineage. When your quant team improves the model, they register a new version -- the serving endpoint updates automatically. This is MLOps built into the governance layer, not bolted on."

**3g. Quant Analytics: Factor Attribution + Stress Testing**

**Narrative:** "Now let me show you what your quant team does with these predictions."

1. `[APP]` Click **Factor Attribution** tab. Show KPI cards: Avg 1Y PD, Portfolio Expected Loss, Stressed Breach Count, Avg Concentration.
2. `[APP]` Show SHAP feature importance chart -- "These are the features driving risk across the portfolio: leverage trend, covenant headroom compression, margin decline."
3. `[APP]` Show the executive summary grid (HHI, median leverage, breach risk, QoQ shifts).
4. `[APP]` Run the **Macro Scenario Stress Test** -- select "Recession -20%" scenario. Show the leverage bar chart update, the 1Y PD vs. concentration scatter plot, and the QoQ PD shift table. "What if EBITDA drops 20% across the portfolio? Two additional companies would breach covenants."
5. `[WORKSPACE]` Briefly show the Quant Analytics notebook (Python) -- show the parameter widget `quarter = Q1 2026`, a few cells of real Python code (pandas/Polars, plotly). "This notebook runs as a parameterized Job after every quarterly data load. The charts you just saw in the app are generated here."
6. `[APP]` **Return to app.** **Call-out:** "Your quant team sets the quarter, clicks Run, and gets a complete portfolio risk assessment in minutes. The same governed gold layer powers the dashboard, the agents, and the quant analytics. And when you're ready to migrate your legacy R analytics, Databricks supports R natively during the transition period."

---

### Act 4: Document Intelligence + AI-Powered Portfolio Monitoring (13 min)

**Story:** "This is where it gets transformative. The critical data that drives your investment decisions is locked inside PDFs and Excel files -- quarterly packages, compliance certificates, management letters. On your current platform, there's no way to systematically extract, cross-reference, and act on that data. What we're about to show you is a capability that doesn't exist in your environment today: a system that extracts every KPI, flags covenant breaches proactively, detects conflicting signals across portfolio companies, and drafts a preliminary memo for your deal team -- turning unstructured documents into structured, governed, actionable intelligence."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| GenAI Technical | 2 | Current Gen AI use cases | Document extraction, KPI monitoring, covenant compliance, NL querying, agentic workflows |
| GenAI Technical | 3 | AI strategy for future functions | Multi-agent document intelligence, NL as universal interface |
| GenAI Technical | 4 | Ethical guidelines -- privacy, bias, compliance | AI Gateway guardrails, governed data access |
| GenAI Technical | 6 | Controls for our information | Unity Catalog governs what the agent can access |
| GenAI Technical | 8 | Third party AI providers | Model selection in AI Gateway (Anthropic, OpenAI, Meta, etc.) |
| GenAI Technical | 9 | AI functionality configurable on/off | Admin toggle for AI features per workspace |
| GenAI Technical | 11 | What data do models have access to | Only governed data via Unity Catalog + Vector Search |
| GenAI Technical | 13 | Human input and safety controls | AI Gateway guardrails, extraction confidence scoring, human-in-the-loop review |
| GenAI Technical | 14 | Model auditing approach | MLflow experiment tracking, inference tables |
| GenAI Technical | 15 | Different models per use case | Agent router selects tool/model per query type |
| GenAI Technical | 16-17 | Model drift / behavior monitoring | Lakehouse Monitoring + inference tables |
| GenAI Technical | 24 | How long are prompts stored | Inference tables with configurable retention |
| GenAI Technical | 25 | Privacy controls for grounding data | Vector Search governed by Unity Catalog |
| GenAI Technical | 26 | Ownership of inputs and outputs | Customer owns all; Databricks makes no claims |
| GenAI Technical | 27 | Prompt/response retained for other purposes? | No -- zero data retention for third-party models |
| GenAI Technical | 28 | Minimize hallucinations | RAG grounding, extraction confidence scoring, citation to source documents |
| GenAI Technical | 29 | Prevent prompt injection | AI Gateway input guardrails, safety filters |
| GenAI Technical | 32 | Is customer data shared for model training? | No -- customer data never used for training |
| GenAI Technical | 34-35 | IP protection, prevent certain data as input | AI Gateway guardrails + column masking |
| GenAI Technical | 38 | Lineage of generated content | MLflow tracing + inference tables |
| GenAI Technical | 40 | Transparency and explainability | MLflow tracing shows full agent execution chain |
| GenAI Technical | 44 | Chat stored / exportable to Smarsh | Inference tables -> export to compliance monitoring |

#### What to Build

**4a. Document Intelligence Pipeline -- Mosaic AI Extraction**

```
Quarterly Package (PDF/Excel) lands in Unity Catalog Volume
    |
    v
+----------------------------------+
|  Document Classification Agent    |  Auto-classifies: financial statement,
|  (Mosaic AI)                      |  compliance certificate, management letter,
+----------------------------------+  credit agreement, board deck
    |
    v
+----------------------------------+
|  KPI Extraction Agent             |  Structured extraction per document type:
|  (Mosaic AI + Vector Search)      |  - Financial: Revenue, EBITDA, margins, cash flow
+----------------------------------+  - Covenant: threshold, tested value, headroom
    |                                  - Commentary: themes, sentiment, risk flags
    v
+----------------------------------+
|  Confidence Scoring + Validation  |  Every extracted value gets:
|  (MLflow)                         |  - Confidence score (0-1)
+----------------------------------+  - Source citation (doc, page, paragraph)
    |                                  - Cross-reference check vs. prior quarter
    v
Delta Live Tables -> Silver -> Gold
(portfolio_kpis_quarterly, covenant_compliance, mgmt_commentary_themes)
```

**4b. Agent Framework -- Multi-Agent Portfolio Monitoring System**

```
User Query / Automated Trigger
    |
    v
+---------------------------+
|   Portfolio Supervisor     |  Routes queries to specialist agents
|   Agent                    |  Synthesizes multi-agent responses
|   (Mosaic AI Agent         |  Maintains conversation context
|    Framework)              |  Enforces citation requirements
+-----------+---------------+
            |
      +-----+------------------+
      v     v                  v
+----------+ +-----------+ +---------------+
| Portfolio | | Document  | | Covenant      |
| Data      | | Research  | | Monitoring    |
| Agent     | | Agent     | | Agent         |
| (Genie    | | (RAG /    | | (Rule-based   |
|  API)     | | Vector    | |  + LLM)       |
|           | | Search)   | |               |
+----------+ +-----------+ +---------------+
```

**Portfolio Data Agent (Genie-backed):**
- Queries governed gold layer via Genie API / SQL execution
- Answers: "What's the current leverage for Trident Industrial Services?", "Show EBITDA trend for all infrastructure companies"
- Respects Unity Catalog permissions -- can only see data the user has access to

**Document Research Agent (RAG):**
- Vector Search index over quarterly packages, credit agreements, management letters, investment memos
- Answers: "What did management say about the leverage increase in Trident Industrial's management letter?", "Pull the exact EBITDA definition from Titan Aerospace's credit agreement", "Show me the cure right provision for Titan Aerospace"
- Grounded in Ironshore's own documents -- every response cites document, page, and paragraph

**Covenant Monitoring Agent:**
- Automated surveillance: runs after each quarterly ingestion cycle
- Detects covenant headroom compression, threshold breaches, trend deterioration
- Cross-references management commentary for context (one-time items, cure rights)
- Generates alerts with full context: covenant definition, tested value, headroom, trend, management explanation

**4c. Demo Sequence: Document Intelligence in Action**

1. `[APP]` Click **Document Intelligence** tab. **Show the extraction pipeline results:**
   - Browse the UC Volume tree in the left panel -- click into Q1_2026_Packages folder
   - Select a Titan Aerospace compliance certificate PDF -- the PDF viewer loads it in the center panel
   - In the right panel, show the AI Extractions sidebar: extracted fields (Total Debt, LTM EBITDA, Leverage Ratio, DSCR, CapEx Limit) with confidence scores and page citations
   - Click a field -- highlight jumps to the extracted value in the PDF (yellow overlay)
   - Click the **Metadata** tab -- show UC Volume path, file size, ingestion timestamp, pipeline name
   - `[APP]` **Call-out:** "This compliance certificate was automatically classified, extracted, confidence-scored, and routed to your gold layer. Every number is traceable to its source page and paragraph. This is an entirely new analytical capability -- structured intelligence from unstructured documents, governed end-to-end."

2. `[APP]` **Wow Moment 1 -- The Proactive Flag (Covenant Breach Detection):**
   - Click **Covenant Modeling** tab. Point to Titan Aerospace's Interest Coverage row: 2.2x vs. 2.5x threshold, status = Breach, headroom = -0.30x
   - Show the cure right badge and management context below the table: one-time maintenance event ($2.1M), cure right provision in Section 7.4, normalized headroom = 1.10x
   - Click the covenant history chart for Titan Aerospace -- show the trend compression over 4 quarters
   - `[APP]` **Call-out:** "Your analyst didn't find this risk -- the platform brought it to them. With the full context: the breach, the cause, the cure right, and the normalized calculation. This is an entirely new way to monitor your portfolio -- proactive, AI-driven intelligence grounded in your governed data. This capability simply doesn't exist on your current platform."

3. `[APP]` **Wow Moment 2 -- Conflicting Signal Detection:**
   - Click **AI Agent Chat** tab. Type: "Are there any companies where EBITDA is growing but DSCR is declining?"
   - The agent cross-references `gold_portfolio_kpis_quarterly` and `gold_mgmt_commentary_themes` -- identifies Lumos Technology as the anomaly
   - Response renders in markdown with citations: "Revenue and EBITDA grew 8% QoQ, but DSCR declined from 1.45x to 0.80x due to a new term loan tranche drawn in January. [Financial Statements Q1 2026, p.6][Credit Agreement Amendment, Exhibit A]"
   - `[APP]` **Call-out:** "This is the kind of cross-referencing that's impossible without a unified data platform. The agent correlated structured KPIs with unstructured management commentary across multiple documents -- surfacing a signal that would be invisible in siloed systems."

4. `[APP]` **Complex multi-agent question:** Still in AI Agent Chat, type: "Walk me through Trident Industrial: revenue -> EBITDA -> leverage -> covenant headroom -- what's the story?"
   - Show the response: Supervisor routes to BOTH Portfolio Data Agent (structured KPIs) AND Document Research Agent (management commentary) in parallel -> synthesizes -> response with full citation chain
   - `[APP]` **Call-out:** "One question, two agents working in parallel, every number traced to its source document. This is the integrated client intelligence capability your RFP envisions -- structured data and unstructured documents unified in a single governed interaction."

**4d. Multi-Agent Orchestration Flow**

1. `[APP]` Click **Agent Orchestration** tab. Show the topology diagram (Supervisor -> Knowledge Assistant + Genie) with capability labels.
2. `[APP]` Show the MLflow trace walkthrough panel -- walk through a trace showing the multi-agent covenant analysis: span IDs, latency per step, token counts. "You can see exactly how the supervisor routed that question, which tools each agent called, and how long each step took."

**4e. AI Gateway + Inference Tables + Tracing**

1. `[WORKSPACE]` Switch to workspace briefly. Show AI Gateway endpoint configuration: model selection (Claude, GPT-4, Llama), guardrails enabled, rate limiting per user/group.
2. `[WORKSPACE]` Show inference table: every prompt/response pair logged with metadata (user, timestamp, model, token count). "Every AI interaction is logged in a Delta table. You export this to your Smarsh monitoring pipeline with a simple scheduled query."
3. `[WORKSPACE]` Show MLflow trace for the multi-agent covenant analysis: visual execution graph showing each agent's contribution.
4. `[APP]` **Return to app.** **Call-out:** "Your admin team controls which models are available, who can use them, and what guardrails apply. You can swap models without changing any application code. Full audit trail for regulators."

**4f. Agent Evaluation (brief, verbal)**

- `[APP]` Deliver verbally while in the app. **Call-out:** "Before any agent goes to production, we evaluate it against your test cases -- real quarterly packages with known KPIs. You see exactly how accurate the extractions are. This is how you build trust in AI-powered portfolio monitoring. We can walk through the evaluation dashboard in a follow-up session."

---

### Act 5: Operations, Environments, and Migration Path (7 min)

**Story:** "Everything you've seen today is production-grade. Let me show you how it deploys, how it's monitored, how you manage environments, and the clear path from two Oracle warehouses to one governed Lakehouse."

#### RFP Questions Answered

| RFP Sheet | Row | Question | How Demo Answers It |
|-----------|-----|----------|-------------------|
| Architecture | 38 | TEST region | Separate workspace or catalog for DEV/TEST |
| Architecture | 39 | Data scrambling in TEST | Column masking + synthetic data |
| Architecture | 40 | Data purge in TEST | DROP TABLE, VACUUM |
| Architecture | 41 | Different access in TEST vs PROD | Independent RBAC per workspace |
| Architecture | 42 | TEST region refresh | DEEP CLONE from production |
| Architecture | 43 | Production copy to TEST | Explicit only, no automatic copy |
| Architecture | 44 | How many lower environments | Unlimited workspaces |
| Architecture | 45 | New environment creation speed | Minutes via DABs / Terraform |
| Security & Support | 62 | Monitoring platform health | System tables dashboard |
| Security & Support | 63 | Job scheduling and orchestration | Lakeflow Jobs |
| Security & Support | 64 | Logging and observability | Audit logs, driver logs, system tables |
| Security & Support | 65 | Alerting mechanisms | SQL Alerts, workflow notifications |
| Security & Support | 67 | Workload isolation | Separate SQL Warehouses per workload type |
| Security & Support | 68-69 | Query performance optimization | Query Profile, liquid clustering, predictive optimization |
| Security & Support | 70 | Elastic scaling | SQL Warehouse auto-scaling, serverless |
| Security & Support | 71 | Interactive + scheduled workloads | SQL Warehouses + Lakeflow Jobs |
| Data & Scale | 14-16 | Hot patches, upgrades, release notes | Managed SaaS, runtime versioning |
| Data & Scale | 17 | Automation/regression testing compatibility | DABs + CI/CD integration |

#### What to Build

**5a. Databricks Asset Bundles (DABs)**

1. `[WORKSPACE]` Show `databricks.yml` defining the entire demo as deployable infrastructure
2. `[WORKSPACE]` Show targets: `dev`, `test`, `prod` with different workspace/catalog bindings
3. `[WORKSPACE]` **Call-out:** "We understand you don't have CI/CD in place today -- your DBA team promotes objects via internal workflow and change requests. DABs is the foundation for getting there. Everything you've seen today is defined as code. Your team can start with manual `databricks bundle deploy --target prod` and evolve to full CI/CD integration with GitHub Actions or Azure DevOps at your own pace. No manual configuration, no drift."

**5b. System Tables Dashboard: "Platform Operations" (verbal + brief workspace)**

1. `[WORKSPACE]` If built: show the system tables dashboard briefly -- cost by workload type, compute scaling events, query performance trends, audit log summary. If not built: narrate verbally.
2. `[WORKSPACE]` **Call-out:** "Cost governance is built into the platform. You see cost by workload type, by team, and by division. Compute scales elastically and you set budget policies to prevent runaway costs."

**5c. Lakeflow Jobs -- Orchestration + Batch Scoring**

1. `[APP]` Click **Systematic Credit Risk** tab. Show the **Batch Scoring** and **Quant Analytics** job runner buttons. "These buttons trigger Lakeflow Jobs directly from the app."
2. `[APP]` Click the Batch Scoring button -- show the job submission confirmation. "The credit risk model is now re-scoring all 14 portfolio companies for Q1 2026."
3. `[WORKSPACE]` Briefly switch to workspace -- show the Lakeflow Jobs orchestration DAG: document ingestion -> AI extraction -> validation -> gold refresh -> feature engineering -> batch scoring -> alert evaluation. Show alerting configuration (email/Slack on failure or covenant breach detection).
4. `[APP]` **Return to app.** **Call-out:** "After every quarterly data load, three things happen automatically: the pipeline refreshes gold tables, the credit risk model re-scores every portfolio company, and the quant analytics notebook generates an updated risk assessment. Your data engineering team has full visibility into every step -- failures are alerted instantly, and failed runs can be repaired without re-running the entire pipeline."

**5d. Migration Path: R-to-Python + Oracle Consolidation (brief)**

1. `[APP]` Click **R-to-Python Migration Hub** tab. Show the platform asset links (pipeline, Genie, agents, model serving -- all linking to workspace artifacts). Show the Federation data one more time.
2. `[APP]` **Call-out on R migration:** "Your analytics teams have legacy R code to migrate to Python. Databricks supports both natively -- you can run R notebooks today while migrating to Python at your own pace. Both languages access the same governed gold layer through the same Unity Catalog permissions."
3. `[APP]` **Call-out on consolidation:** "To summarize the migration story: two separate Oracle warehouses consolidate into one governed Lakehouse. Lakehouse Federation keeps both connected during the transition. Legacy R analytics migrate to Python on elastic compute. And your entire data estate -- structured feeds, unstructured documents, AI workloads -- lives in one platform with one governance model."

---

## Data Generation Requirements

All data should be synthetic but realistic for a lower middle-market PE firm managing 10-20+ portfolio companies across electrification/infrastructure, technology/digital infrastructure, and onshoring of US supply chains:

### Structured Data (Delta Tables)

| Dataset | Volume | Key Fields |
|---------|--------|------------|
| Portfolio companies | 14 active companies | company_id, company_name, sector (Electrification, Digital Infrastructure, Onshoring), fund_vintage, entry_date, entry_ebitda, entry_leverage, target_exit_year, deal_team_lead, status (On Track / Watch / Action Required) |
| Portfolio KPIs quarterly | 14 companies x 16 quarters | company_id, quarter, revenue_ltm, ebitda_ltm, ebitda_margin, net_debt, total_debt_ebitda, dscr, interest_coverage, cash, revolver_drawn, free_cash_flow, capex, headcount, top_customer_concentration_pct, ebitda_vs_underwriting_pct |
| Covenant compliance | 14 companies x ~3 covenants each x 16 quarters | company_id, quarter, covenant_name, covenant_type (Maintenance/Incurrence), threshold, tested_value, headroom, compliance_status (Pass/Breach/Waiver), source_document, source_page |
| Management commentary themes | 14 companies x 4 quarters | company_id, quarter, theme, sentiment (Positive/Neutral/Negative/Concerning), confidence_score, source_text_excerpt, source_page |
| Fund performance | 3-4 fund vintages | fund_id, vintage_year, committed_capital, invested_capital, realized_value, unrealized_value, total_value, dpi, net_irr, moic, as_of_date |
| SEI/SWP fund accounting | ~500 records daily | fund_id, account_id, security_id, quantity, market_value, cost_basis, accrued_income, nav_date |
| Bloomberg reference | ~10K securities | security_id, ticker, ISIN, CUSIP, bid, ask, last, close, volume, date, source, sector, rating |
| GoldenSource securities master | ~10K securities + updates | security_id, CUSIP, ISIN, SEDOL, issuer, sector, asset_class, rating, currency, country, maturity_date, effective_date, end_date, is_current |
| Addepar portfolios | ~200 accounts | client_id, account_id, account_type, strategy, inception_date, benchmark, advisor_id |
| Salesforce deals | ~50 active/pipeline deals | deal_id, company_name, stage, sector, deal_team, entry_date, committed_capital, status |
| Document ingestion log | 14 companies x ~4 docs x 4 quarters | company_id, quarter, doc_type, file_name, ingestion_timestamp, extraction_status, confidence_score |

### Unstructured Data (Unity Catalog Volumes)

Generate synthetic but realistic PE documents per portfolio company (Python + Faker + LLM generation):

| Document Type | Count | Content |
|---------------|-------|---------|
| Quarterly financial statements | 14 companies x 4 quarters (56 docs) | Income statement, balance sheet, cash flow -- PDF format |
| Compliance certificates | 14 companies x 4 quarters (56 docs) | Structured covenant test table -- PDF format |
| Management letters | 14 companies x 4 quarters (56 docs) | 2-3 page narrative with embedded KPIs, themes -- PDF format |
| Credit agreements | 14 companies (14 docs) | Covenant definitions, cure rights, financial maintenance terms -- PDF format |
| Investment memos | ~20 historical memos | Fund name, date, author, thesis, risks, recommendations -- PDF/markdown |

### Pre-Wired Demo Scenarios

These scenarios should be pre-loaded to guarantee the "wow moments" work:

- **Titan Aerospace Systems (Sequa):** Interest Coverage drops from 2.8x to 2.2x (below 2.5x threshold). Management letter cites one-time facility remediation event ($8.5M) and lingering COVID-era commercial aviation MRO impact. Credit agreement has asset sale cure right provision in Section 7.4 (analogous to the real $1.3B Precoat divestiture that deleveraged the parent). Normalized covenant headroom = 1.10x after adjustment. Real: Moody's downgraded Sequa to Caa3 in May 2020; Carlyle→Veritas exit Dec 2022.
- **Trident Industrial Services (NYSE: TISI):** Leverage increases 0.5x QoQ. Management commentary flags customer concentration (top 2 refinery customers = 62% of revenue). Revenue growing but EBITDA margins compressing to 6.4%. Real: $852M revenue, $54M EBITDA, $38M net loss in 2024, ABL amendment with Eclipse Business Capital and J.F. Lehman.
- **Crestline Fiber Networks (EQT Infrastructure):** DSCR declines from 1.45x to 0.80x despite EBITDA growth of 8% QoQ (27% EBITDA margin). Cause: new $45M fiber securitization tranche to fund accelerated FTTH buildout. Conflicting signal — strong operating metrics but cash flow stress from capex-heavy fiber construction. Real: $123.5M revenue, $33M EBITDA, separated from Segra, EQT-backed.
- **Solaris Energy Components (Oaktree → IPO):** Strong performance across all metrics — 35% EBITDA margins, 70% revenue CAGR, deleveraging toward exit. Positive story to balance the dashboard. Real: $176M revenue, $61M EBITDA, proprietary BLA system, clean IPO exit at $2.2B (Jan 2021). SEC S-1 verified.

### Key Financial Terminology (for Ironshore Authenticity)

**Leverage & Credit:**
- Total Debt / EBITDA -- primary leverage metric; <= 4.0x-4.5x typical for Ironshore CP investments
- Net Leverage (Net Debt / EBITDA) -- cash-adjusted leverage; what management will cite
- DSCR (Debt Service Coverage Ratio) -- Operating Cash Flow / Total Debt Service; typically must be >= 1.25x
- Interest Coverage -- EBITDA / Interest Expense; typically >= 2.5x-3.0x
- Covenant Headroom -- cushion to threshold (e.g., 0.4x = 0.4 turns of EBITDA before breach)

**Private Equity Specific:**
- LTM (Last Twelve Months) -- standard PE measurement period; always extract on LTM basis
- Normalized EBITDA -- reported EBITDA adjusted for owner comp, one-time items, add-backs
- DPI (Distributions to Paid-In) -- for fund-level reporting
- Net IRR / MOIC -- exit performance metrics; relevant for exit-track companies
- Maintenance Covenant -- tested every quarter regardless of action (most relevant for Ironshore CP)
- Incurrence Covenant -- only triggered by a specific action (e.g., new debt issuance)
- Cure Right -- contractual right to remedy a covenant breach (e.g., within 30 days via equity injection)

**Design Tip:** Always show leverage as "x" multiples (e.g., "3.8x" not "380%"). Use "bps" for margin changes. Show quarterly snapshots in table format with trailing 4Q columns. Flag covenant status with Pass / Warning / Breach icons -- never just red/green alone (colorblind accessible).

---

## Pre-Demo Checklist

### Infrastructure
- [ ] Azure Databricks workspace provisioned (FE Vending Machine or OneEnv)
- [ ] Unity Catalog metastore configured with `ironshore_capital_catalog` catalog
- [ ] ADLS storage account for landing zones (Bronze ingestion)
- [ ] Unity Catalog Volumes created for quarterly document packages
- [ ] SQL Warehouse (Serverless) for Genie + Dashboard
- [ ] GPU-enabled cluster or Model Serving endpoint for document extraction + agents

### Data
- [ ] Synthetic structured data generated for all datasets (see Data Generation Requirements)
- [ ] Historical KPI data loaded (16 quarters of portfolio company financials -- expanded for ML training)
- [ ] Synthetic quarterly document packages created (PDFs: financial statements, compliance certs, management letters)
- [ ] Synthetic credit agreements created (14 companies)
- [ ] Investment memos created (~20 synthetic documents)
- [ ] Data loaded into Bronze landing zones
- [ ] Pre-wired scenarios validated (Titan Aerospace breach, Trident Industrial concentration, Lumos conflicting signal, Solaris positive)

### Pipelines
- [ ] Lakeflow Declarative Pipeline running (Bronze -> Silver -> Gold)
- [ ] SCD Type 2 working on `silver_portfolio_companies`
- [ ] Data quality expectations configured on Silver tables (including extraction confidence thresholds)
- [ ] Document extraction pipeline functional (PDF -> structured data)

### Federation
- [ ] Lakehouse Federation connected to TWO simulated "legacy" sources (representing Oracle DW #1 and DW #2)
- [ ] Sample historical fund performance data in legacy source #1
- [ ] Sample client account data in legacy source #2
- [ ] Cross-system three-way JOIN query tested (DW #1 + DW #2 + gold layer)

### Analytics + Quant
- [ ] AI/BI Dashboard "Portfolio Health Scorecard" built with all tiles
- [ ] Genie Room configured with gold tables + custom PE instructions
- [ ] Sample questions tested and validated
- [ ] Python Quant notebook built (risk scores + performance attribution + stress testing + risk concentration)
- [ ] Quant notebook validated with inline visualizations (plotly)
- [ ] Quant notebook parameterized (quarter widget) and registered as a Lakeflow Job

### ML / Feature Store / Model Serving
- [ ] `ml` schema created in `ironshore_capital_catalog` catalog
- [ ] Feature engineering SQL added to DLT pipeline (`ml.credit_risk_features` table)
- [ ] Feature table registered in Unity Catalog Feature Store
- [ ] Feature lineage visible in Catalog Explorer (gold tables -> feature table -> model)
- [ ] LightGBM credit risk model trained, logged to MLflow experiment
- [ ] Model registered in Unity Catalog: `ironshore_capital_catalog.default.credit_risk_early_warning`
- [ ] Model Serving endpoint deployed with Feature Store auto-lookup
- [ ] Serving endpoint tested: pass company_id + quarter, get risk probability
- [ ] Batch scoring notebook built (parameterized: quarter) writing to `ml.credit_risk_predictions`
- [ ] Batch scoring job configured in Lakeflow Jobs
- [ ] Pre-wired scenario validated: Titan Aerospace scores ~80%+ risk, Solaris scores <10% risk

### AI / Document Intelligence
- [ ] Document classification agent working (PDF type detection)
- [ ] KPI extraction pipeline functional (financial statement -> structured KPIs)
- [ ] Covenant extraction pipeline functional (compliance cert -> covenant table)
- [ ] Management commentary NLP pipeline functional (themes, sentiment)
- [ ] Multi-agent supervisor deployed on Mosaic AI Agent Framework
- [ ] Portfolio Data Agent connected to Genie API / SQL execution
- [ ] Document Research Agent: Vector Search index created with quarterly packages + credit agreements
- [ ] Covenant Monitoring Agent: threshold rules configured, alert generation working
- [ ] AI Gateway configured with guardrails
- [ ] Inference tables capturing agent interactions
- [ ] MLflow tracing enabled
- [ ] Agent Evaluation run completed (extraction accuracy on test documents)

### Portfolio Monitor Hub App
- [x] Databricks App created (React + FastAPI) and deployed
- [x] OAuth authentication working (user identity flows to UC via data_service._token())
- [x] Portfolio Analytics tab -- KPI cards, health scorecard table with expandable trend drilldowns, pie charts, leverage chart, commentary table (LIVE)
- [x] Covenant Modeling tab -- breach/watch/pass cards, covenant detail table with cure rights + extraction confidence, headroom chart, history chart, flagged-company management context (LIVE)
- [x] Systematic Credit Risk tab -- live model scorer, batch scoring + quant analytics job runners, prediction KPIs + chart + table (LIVE)
- [x] Factor Attribution tab -- PD/EL/stress/concentration KPIs, SHAP chart, exec summary, macro stress test, concentration scatter, QoQ PD shift table (LIVE)
- [ ] Document Intelligence tab -- UC Volume browser + PDF viewer + AI extractions sidebar (LIVE API -- integration with UC Volumes and extract tables in progress)
- [x] AI Agent Chat tab -- connected to ironshore-portfolio-supervisor endpoint, suggested prompts, markdown rendering, conversation persistence (LIVE)
- [ ] Agent Orchestration tab -- agent topology + MLflow traces (STATIC MOCKUP -- needs live MLflow trace fetching)
- [x] R-to-Python Migration Hub tab -- platform asset links + federation data (Fund NAV chart, Client Accounts table) (LIVE)
- [x] App deployed and accessible: https://fevm-ironshore-capital-ironshore-portfolio-monitor.dev.databricksapps.com

### Operations
- [ ] System tables dashboard built
- [ ] DABs config for DEV/TEST/PROD
- [ ] Lakeflow Jobs orchestration configured

### Dry Run
- [ ] Full end-to-end dry run completed (Act 1 -> Act 5)
- [ ] Timing validated (60 min total)
- [ ] Backup plan for each demo section if something fails live
- [ ] Screenshots captured for fallback slides
- [ ] Wow moments validated: Titan Aerospace breach detection, Lumos conflicting signal, Trident Industrial concentration
- [ ] Virtual delivery tested: screen sharing quality, demo pacing for remote audience, engagement checkpoints planned
