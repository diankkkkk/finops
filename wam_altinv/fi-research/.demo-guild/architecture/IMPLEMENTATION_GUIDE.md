# Fixed Income Research Intelligence Platform
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: fi-research demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App for fixed income quant research teams that unifies credit spread analysis, SEC filing ingestion, NLP-augmented factor model experimentation, portfolio construction, and continuous strategy surveillance into a single governed, AI-augmented platform. The demo follows a Boeing fallen-angel credit arc, showing how the NLP-enhanced factor model flags an IG-to-HY downgrade roughly two quarters early—compressing per-issuer research cycles from weeks to minutes. |
| Intended audience | Teams pursuing Credit research acceleration; Alternative signal factor modeling, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 1.5–2 hours for the demo (including the EDGAR pull and full SQL layer build); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Fixed income research demands a platform that can hold structured market data, unstructured filings, and a governed agentic layer in one place without data copies or access-control gaps. Databricks delivers exactly that: Lakeflow pipelines ingest and transform credit spreads, SEC filings, and macro data into Delta tables governed by Unity Catalog, while Databricks SQL powers low-latency analytical queries across that same data. Mosaic AI and Model Serving host the NLP-augmented factor model and multi-agent orchestration layer on the same platform, eliminating the latency and governance risk of a stitched stack. AI/BI Genie exposes natural-language analytics to analysts without SQL expertise, AI/BI Dashboards surface portfolio surveillance metrics, MLflow tracks every experiment run, and a Databricks App ties all four research workflows into a single governed, auditable interface.

**The problem this solves:**

Quant fixed income teams at large asset managers operate across disconnected tools: spreadsheets for factor research, separate NLP pipelines for filing analysis, manual processes for portfolio construction, and ad hoc monitoring for strategy surveillance. Each handoff loses context, introduces lag, and creates governance gaps. A credit deterioration signal buried in an 8-K filing may not reach the portfolio manager until after a downgrade has already moved spreads. This solution compresses the per-issuer research cycle from weeks of manual assembly to minutes, surfaces forward-looking NLP signals that the traditional workflow misses entirely, and replaces fragmented tooling with a single governed platform spanning signal generation, factor modeling, portfolio construction, and continuous strategy surveillance.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Credit analysts manually review SEC filings and assemble spreadsheets over days or weeks, with no systematic way to surface deteriorating issuer sentiment before a rating action. | A Knowledge Assistant over the full filings corpus and an NLP-augmented factor model registered in Unity Catalog surface forward credit-risk signals automatically, flagging deterioration quarters ahead of a downgrade. |
| Factor model experiments are run ad hoc with results scattered across individual notebooks, making it impossible to query prior findings or build on institutional knowledge across research cycles. | MLflow tracks every parameter sweep in a queryable experiment store, and a persistent research memory layer lets the Research Accelerator agent start each new cycle from accumulated team knowledge rather than from zero. |
| Portfolio surveillance relies on periodic manual checks across strategy types, with breach detection and escalation handled through email chains that lack audit trails. | A Multi-Agent Supervisor continuously monitors all strategy types, detects constraint breaches in real time, and routes maker-checker escalations with a full audit trail stored in Lakebase. |

## 2. Solution Components
The platform delivers five AI-augmented capabilities across the fixed income research lifecycle, each backed by purpose-built Databricks products.

| Capability | Purpose | Databricks products |
|---|---|---|
| Credit research acceleration | Automate parameter sweeps and retain queryable institutional research memory across cycles | Agent Bricks, Genie, MLflow, Unity Catalog, Lakebase |
| Alternative signal factor modeling | Extract NLP sentiment signals from SEC filings and macro documents, validate against market data, and quantify factor-model lift | Foundation Model APIs, MLflow, Model Serving, Lakeflow, Databricks SQL |
| Agentic portfolio construction | Accept natural-language problem definitions and execute a structured Define-Constrain-Solve-Validate-Explain agent chain | Agent Bricks, Model Serving, Databricks SQL, Databricks Apps |
| Credit risk and rating-migration monitoring | Surface early-warning signals from unstructured filings and structured spread data ahead of rating actions | Vector Search, Agent Bricks, Genie, Databricks SQL, Unity Catalog |
| Strategy surveillance and breach detection | Continuously monitor multi-strategy portfolios for constraint breaches, drift, and process failures, then route maker-checker escalations | Agent Bricks, Lakeflow, Databricks SQL, Lakebase, Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_ml_risk_scoring` — scaffold_review @ LOW.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Data + model registry, lineage source→feature→model→prediction, audit |
| Store | Delta Lake / UC gold + feature tables | Training features + prediction outputs |
| Features | Feature Engineering (UC) | Consistent train/serve features |
| Train | MLflow · AutoML | Tracked experiments, evaluation, champion selection |
| Serve | Model Serving · batch jobs | Real-time endpoint or scheduled batch scoring |
| Orchestrate | Workflows | Feature build → train → evaluate → register → score |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | (upstream) raw → conformed | (from bound ingestion pattern) |
| Gold — features | Engineered, point-in-time-correct features | customer_features |
| Gold — predictions | Model outputs written back, versioned by model | risk_scores, fraud_flags |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| Genie Space | Natural-language analytics over the solution's gold tables |
| Knowledge Assistant endpoint | Retrieval-augmented Q&A over the governed document corpus |
| MAS supervisor endpoint | Orchestrates the solution's multi-agent workflow |
| Lakeview dashboard | Curated dashboards over the gold tables |
| Databricks App | Interactive front end for the solution |
| MLflow experiment | Tracks model experiments and the certified champion |
| UC registered model | The governed, certified champion model |
| UC volume | Governed storage for the solution's files/documents |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| FRED (Federal Reserve Economic Data) | Credit spreads, Treasury yields, macro time series | Python fetcher script pulls via FRED public API; writes CSV to a Unity Catalog staging volume; SQL generator promotes to Delta bronze table | On-demand / pipeline re-run |
| SEC EDGAR | 8-K and 10-K filings for a universe of fixed income issuers (in the demo, ~28 issuers across four FI sectors) | Python fetcher script pulls real filings via the EDGAR public API using a declared User-Agent; writes document text to a Unity Catalog filings volume; SQL generator registers metadata to a Delta bronze documents table (~30 min fetch) | On-demand / pipeline re-run |
| Federal Reserve (FOMC minutes) | Full text of FOMC meeting minutes for macro sentiment analysis | Python fetcher script downloads minutes from the Federal Reserve public website; writes text files to the Unity Catalog filings volume and metadata CSV to the staging volume | On-demand / pipeline re-run |
| Synthetic issuer forward documents (demo only) | Fabricated forward-looking credit documents for the deteriorating issuer narrative used in the demo scenario | Python generation script produces synthetic text files and writes them to the Unity Catalog filings volume alongside real EDGAR content | Generated once at data-build time; not a live external feed |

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
### Module 1 — Credit Research Acceleration

**Purpose:** Compress the per-issuer research cycle from weeks of manual filing review to minutes by combining agent-orchestrated experimentation with a persistent, queryable research memory. **Primary persona:** Quantitative Researcher / Research Director.

**Functionality:** A researcher defines signal experiments and parameter sweeps in natural language; the agent generates scenario grids, orchestrates parallel backtests tracked in MLflow, and writes results to a durable research memory so that future work starts from prior findings rather than from scratch. A Genie space exposes the full experiment history for ad-hoc natural-language queries, and a Knowledge Assistant answers questions grounded in the underlying filing corpus.

**Databricks products:** Agent Bricks (agent orchestration), MLflow (experiment tracking and model registry), Unity Catalog (governed research memory and model versioning), Genie (natural-language query over experiment history), a Knowledge Assistant backed by a Vector Search index over the filing corpus, Databricks SQL Warehouse, Databricks Apps (front end).

---

### Module 2 — Alternative Signal Factor Modeling

**Purpose:** Extract forward-looking credit-risk signals from unstructured alternative data sources and quantify their incremental lift over traditional factor models. **Primary persona:** Credit Analyst / Quantitative Researcher.

**Functionality:** Ingestion scripts pull real regulatory filings (SEC EDGAR 8-K and 10-K) and central-bank communications (FOMC minutes) into Unity Catalog Volumes; Foundation Model APIs score each document for sentiment, categorized events, and cross-source agreement; the resulting NLP-derived features feed an MLflow factor-model sweep whose certified champion is registered in Unity Catalog and served via Model Serving. In the demo, this pipeline flags issuer credit deterioration roughly two quarters before a rating-agency downgrade, illustrating the lead-time advantage of NLP-augmented signals over spread-only models.

**Databricks products:** Lakeflow pipelines (ingestion and feature engineering), Foundation Model APIs (NLP scoring), MLflow (72-run factor sweep, experiment tracking, champion model registration), Unity Catalog (governed feature tables and model registry), Model Serving (champion model endpoint), Genie (signal explorer for analysts), Databricks SQL Warehouse, Databricks Apps (front end).

---

### Module 3 — Agentic Portfolio Construction

**Purpose:** Let portfolio managers define construction problems in plain English and have a multi-agent system handle optimization, constraint validation, and explainability end-to-end. **Primary persona:** Portfolio Manager / Quantitative Researcher.

**Functionality:** The manager describes the objective and constraints in natural language; a Multi-Agent Supervisor routes the request through a structured role chain (Define, Constrain, Solve, Validate, Explain) that covers strategy types including alpha-model, risk-minimization, sparse index replication, buy-and-hold, and ESG overlay. The agent produces a validated solution with full constraint-satisfaction reporting and a client-ready attribution narrative, with optimization state persisted in Lakebase for audit and iteration.

**Databricks products:** Agent Bricks with a Multi-Agent Supervisor (role-chain orchestration), Model Serving (scoring model consumed by the optimizer), MLflow (champion model registry), Databricks SQL Warehouse (holdings and optimizer tables), Lakebase (OLTP state for solutions and audit log), Databricks Apps (front end).

---

### Module 4 — Credit Risk and Rating-Migration Monitoring

**Purpose:** Provide continuous, issuer-level surveillance of credit-risk indicators so that spread widening, fundamental deterioration, and rating-migration risk are detected well before a formal rating action. **Primary persona:** Credit Analyst / Risk Manager.

**Functionality:** Lakeflow pipelines refresh daily market data (credit spreads, CDS, bond pricing, distance-to-default) and quarterly fundamentals from external sources into governed Delta tables; a watchlist layer aggregates signals into alert scores and case-study timelines that analysts can explore through a Genie space or a Lakeview dashboard. In the demo, the combined signal stack surfaces issuer stress at the door-plug incident stage, long before the eventual investment-grade-to-high-yield crossing.

**Databricks products:** Lakeflow pipelines (market and fundamental data ingestion), Databricks SQL Warehouse, Unity Catalog (Delta tables across bronze-silver-gold layers), Genie (natural-language credit signal explorer), Lakeview dashboard (watchlist and timeline visualization), Databricks Apps (front end).

---

### Module 5 — Strategy Surveillance and Breach Detection

**Purpose:** Monitor live fixed-income strategies continuously across multiple strategy types and route actionable, AI-diagnosed escalations when constraints are breached or metrics drift. **Primary persona:** Portfolio Manager / Risk Manager / Compliance.

**Functionality:** Lakeflow pipelines compute daily strategy metrics (tracking error, duration drift, liquidity, concentration, constraint status) against each strategy's mandate; when a breach is detected, a Multi-Agent Supervisor runs a cascade (detect, constraint-map, root-cause, evidence retrieval, recommendation) and surfaces a structured escalation with a maker-checker workflow persisted in Lakebase. In the demo, the supervisor diagnoses an active strategy's investment-grade-only constraint breach triggered by a fallen-angel downgrade event and routes the escalation for PM review.

**Databricks products:** Lakeflow pipelines (strategy metrics and drift computation), Databricks SQL Warehouse, Unity Catalog (strategy holdings and metrics tables), Agent Bricks with a Multi-Agent Supervisor (breach-cascade orchestration), Lakebase (escalation and maker-checker OLTP state), Genie (cross-strategy natural-language analytics), Lakeview dashboard (strategy surveillance overview), Databricks Apps (front end).

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Python 3.9+, Node.js v22+, npm (bundled with Node 22), Databricks CLI v0.200+ (DABs-capable), and a Unity Catalog workspace with a SQL Warehouse (Serverless or Pro), Apps, Genie, Model Serving, and Lakebase access. Install Python dependencies with `pip install databricks-sdk requests`.

**Compute:** The data pipeline executes SQL against a SQL Warehouse (Serverless or Pro). The Databricks App is deployed via Asset Bundles and runs on Databricks Apps managed compute. No pinned interactive cluster runtime is required.

```bash
# 1. Clone and install
git clone https://github.com/MikeHarrington15/dais-pm-workflow.git
cd dais-pm-workflow
pip install databricks-sdk requests

# 2. Authenticate the CLI
databricks auth login --host https://<your-workspace-host>

# 3. Configure the data pipeline
#    Edit data/config.py or export FI_* environment variables:
#      FI_CATALOG, FI_SCHEMA, FI_WAREHOUSE_ID, FI_PROFILE, FI_DEMO_AS_OF, FI_START_DATE

# 4. Build the data foundation (idempotent; safe to re-run)
#    Bootstraps the UC schema and volumes, fetches external data from FRED,
#    the Federal Reserve, and SEC EDGAR, uploads files to UC Volumes,
#    and builds all SQL layers D1 through D10 in strict phase order.
bash setup.sh

# --- OR run the steps individually ---

# 4a. Bootstrap UC schema and volumes
python3 data/run_sql.py data/sql/d0_bootstrap.sql

# 4b. Fetch external data (credit spreads/yields, FOMC minutes, SEC EDGAR filings ~30 min,
#     and synthetic forward documents)
python3 data/fetch_fred.py
python3 data/fetch_fomc.py
python3 data/fetch_edgar.py
python3 data/gen_synthetic_ba_docs.py

# 4c. Upload fetched data to UC Volumes
PROFILE=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.PROFILE)")
VOL=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.VOL)")
for csv in macro fomc_meta edgar_meta synth_meta; do
  databricks fs cp "data/out/$csv.csv" "dbfs:$VOL/staging/$csv.csv" -p "$PROFILE" --overwrite
done
databricks fs cp data/out/fomc  "dbfs:$VOL/filings/fomc"  -p "$PROFILE" -r --overwrite
databricks fs cp data/out/edgar "dbfs:$VOL/filings/edgar" -p "$PROFILE" -r --overwrite

# 4d. Build SQL layers D1 through D10 in order
for f in \
  d1_dim_issuer d1_dim_bond d1_dim_date d1_dim_strategy_benchmark \
  d2_bronze_macro_daily d2_bronze_fomc \
  d3_silver_issuer_spread_daily d3_bronze_fundamentals_quarterly \
  d3_rating_actions_case_studies d3_supporting \
  d4_bronze_documents \
  d5_extracted_sentiment d5_events_agreement_features \
  d6_factor_model d6_watchlist_backtest \
  d7_experiments \
  d8_strategy_book d8_metrics_drift \
  d9_inputs

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Operational Excellence** — MLflow tracking + UC registry make training reproducible and certifiable.
- **Reliability** — champion/challenger + governed serving; consistent train/serve features.
- **Performance Efficiency / Cost** — serverless training + serving instead of a standing grid.
- **Production gap-fill (for IGs):** monitoring/drift, retraining cadence, feature-store adoption,
  A/B or shadow serving, model-risk documentation.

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
