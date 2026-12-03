# Investment Research & Demand Intelligence Workspace
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: research-demand-intelligence demo.

| Overview |  |
|---|---|
| What it is | A governed, model-agnostic AI workspace that turns a firm's executed trading flow and public SEC filings into forward demand signals, ranked cross-sell opportunities, and citation-grounded research notes. It features a natural-language research agent, a Brief Studio for persisting governed demand briefs to Unity Catalog, and side-by-side Unity Catalog governance demonstration with real column masking and row-level filtering. |
| Intended audience | Teams pursuing Demand & flow intelligence; Cross-sell whitespace identification, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, AI/BI Genie, Mosaic AI / GenAI, Model Serving, Vector Search, Unity Catalog (Governance)). |
| Time to deploy | About 1.5 to 2 hours for the demo (including the EDGAR filing pull and full data build); 3 to 6 months to a production deployment. |
| Built with | Databricks Apps, AI/BI Genie, Mosaic AI / GenAI, Model Serving, Vector Search, Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Investment research intelligence requires joining sensitive structured flow data with unstructured filing text, running batch AI scoring, serving real-time generative outputs, and enforcing fine-grained access controls, all in one governed environment. A stitched stack forces teams to copy data across systems, rebuild governance at every boundary, and manage separate ML, search, and serving infrastructure. The Databricks Data Intelligence Platform eliminates that fragmentation: Delta Lake and Unity Catalog govern structured flow signals and unstructured filing corpora in a single catalog with column-masking and row-filtering enforced at the data layer, not in application code. Mosaic AI and AI Functions run batch forecasting and sentiment scoring directly in SQL. Vector Search powers citation-grounded retrieval over filing chunks. Model Serving and AI Gateway route every generative call, model-agnostically, across any live endpoint. A Genie space exposes the flow star schema to natural-language queries. A Databricks App ties every surface together under workspace SSO, with no data leaving the platform.

**The problem this solves:**

Research, coverage, and asset-management teams hold a structural edge in their own executed client flow, but rarely convert it into forward signal. Demand rotations across asset classes go undetected until they are already priced in. Cross-sell whitespace is invisible because no one systematically benchmarks a client against its peers. Turning a 10-K or 10-Q into a house-style, citation-grounded research note is a manual, hours-long process. And because the underlying data carries client identity and desk entitlements, most analysts get no access at all. This solution converts that same proprietary flow into ranked demand forecasts, scored cross-sell opportunities with model-drafted outreach, and one-click first-draft research notes grounded in cited filing text, all under enforced, role-aware governance.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Demand rotations are spotted late because executed client flow is never aggregated into a monitored, forward-looking signal by asset class. | Lakeflow pipelines aggregate flow into a continuously refreshed demand view with an AI-generated forward forecast curve and confidence bands per asset class. |
| Cross-sell whitespace is identified manually and inconsistently, with no systematic peer benchmarking or prioritization. | Every client is automatically scored against peers in Unity Catalog, surfacing ranked whitespace products, propensity scores, estimated opportunity value, and a model-drafted outreach note. |
| Producing a citation-grounded, house-style research note from SEC filings takes hours of analyst time and varies in quality. | A Vector Search index over parsed filing chunks and a Model Serving-backed generation layer produce a cited, house-style first-draft note in seconds from a single click. |

## 2. Solution Components
This solution delivers five integrated capabilities across demand intelligence, opportunity identification, AI-generated content, natural-language analytics, and governed data access.

| Capability | Purpose | Databricks products |
|---|---|---|
| Demand and flow intelligence | Turns executed client trading flow into per-asset-class notional trends and a forward demand forecast with confidence bands | Lakeflow, AI Functions (`ai_forecast`), Unity Catalog, Databricks Apps |
| Cross-sell whitespace identification | Scores each client against peers to surface untraded products, propensity rankings, and estimated revenue opportunity | AI Functions (`ai_query`), Unity Catalog, Model Serving, Databricks Apps |
| AI-generated research notes and outreach drafts | Converts SEC filing text into citation-grounded coverage scorecards and produces house-style first-draft research notes and client outreach copy in seconds | Vector Search, Model Serving, AI Gateway, AI Functions, Databricks Apps |
| Natural-language analytics over trade data | Lets users query the flow star schema in plain English and receive answers, generated SQL, and result previews | Genie, Unity Catalog, Databricks Apps |
| Unity Catalog governance demonstration | Shows row-level filtering and column masking enforced by Unity Catalog policy functions, not application code, with side-by-side entitled and restricted views | Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_rag_agentic` — bind_with_review @ MED.)*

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
|--------|---------------|-----------------|---------|
| SEC EDGAR (public) | 10-K and 10-Q filing text for covered equities | Downloaded live from EDGAR via an ingestion script at setup time; parsed, chunked, and loaded into a Unity Catalog Volume, then indexed in Vector Search | On-demand at setup; re-ingested on full reset |
| Synthetic client flow star schema | Executed client trading flow across asset classes, instruments, accounts, and exchanges (FactTrades, FactPositions, FactRevenue, and associated dimension tables) -- demo-only/synthetic, no real client data | Generated and seeded by a data-foundation build script; stored as Delta tables in Unity Catalog | Full re-seed on manual reset job; signal recomputed daily by the scheduled refresh job |
| House style-guide examples (demo-only/synthetic) | Tone and formatting examples used to steer AI-generated research note drafts | Loaded into a Unity Catalog Volume at setup time by the ingestion script | Static; reloaded on full reset |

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
### Module 1 — Demand & Flow Intelligence

**Purpose:** Surface where client demand is today and where it is heading, by asset class, using the firm's own executed trading flow. **Primary persona:** Research analyst, coverage desk.

**Functionality:** The module aggregates executed client flow into per-asset-class traded notional and trade counts over a rolling window, computes trend versus the prior period, and projects a forward demand curve with confidence bands using the `ai_forecast` SQL AI Function. Users can also slice concentration by venue, region, and client segment to identify rotation signals early.

**Databricks products:** Lakeflow (pipeline refresh of the flow star schema), AI Functions (`ai_forecast` for the forward curve), Unity Catalog (governed flow tables), Databricks Apps (visualization and interaction layer)

---

### Module 2 — Cross-Sell Whitespace Identification

**Purpose:** Rank every client by the products it should be trading but is not, and quantify the revenue opportunity. **Primary persona:** Coverage banker, relationship manager.

**Functionality:** Each client is scored against peer-segment behavior using `ai_query` to produce a propensity score, a peer penetration percentage, and an estimated annual dollar opportunity; the ranked whitespace list is surfaced in the app so coverage teams can prioritize outreach by expected return.

**Databricks products:** AI Functions (`ai_query` for peer-scoring), Unity Catalog (governed cross-sell output table), Databricks Apps (ranked opportunity list and client drilldown), Model Serving / AI Gateway (outreach draft generation, described in Module 3)

---

### Module 3 — AI-Generated Research Notes and Outreach Drafts

**Purpose:** Produce house-style, citation-grounded research note drafts and personalized client outreach copy in seconds rather than hours. **Primary persona:** Research analyst, coverage banker.

**Functionality:** For research notes, the module retrieves cited passages from SEC filing chunks via Vector Search, combines them with a house style guide, and routes a structured prompt through any available Model Serving endpoint to produce a complete first-draft note with inline citations. For outreach, the top-ranked cross-sell recommendation for a selected client is similarly routed to produce a personalized draft message ready for review and send.

**Databricks products:** Vector Search (retrieval over indexed filing chunks), Model Serving / AI Gateway (model-agnostic generation; any allowlisted endpoint can be selected at runtime), Unity Catalog (storage of draft notes as governed artifacts), Databricks Apps (one-click draft reveal and outreach generation)

---

### Module 4 — Natural Language Analytics over Trade Data

**Purpose:** Let any desk user ask free-form questions about the firm's flow star schema and receive answers with the underlying SQL exposed. **Primary persona:** Research analyst, portfolio manager, coverage desk.

**Functionality:** A Genie space trained over the flow star schema accepts natural-language questions, generates and executes SQL against the underlying trade, position, and dimension tables, and returns the answer alongside the generated query and a result preview so users can verify and iterate.

**Databricks products:** Genie (natural-language analytics space over the flow star schema), Unity Catalog (governed tables the Genie space queries), Databricks Apps (embedded Genie chat rail within the workspace UI)

---

### Module 5 — AI Coverage Scorecard and Filing Intelligence

**Purpose:** Distill SEC 10-K and 10-Q filings into structured AI signals and cited findings that orient analysts before they read the source document. **Primary persona:** Research analyst, portfolio manager.

**Functionality:** Filing text is chunked, embedded, and indexed so that retrieval surfaces cited passages alongside each signal; `ai_query` and `ai_analyze_sentiment` run in SQL over the indexed chunks to populate a coverage scorecard covering management tone, guidance direction, top risk, investment thesis, leverage concern, and filing sentiment. Analysts can drill into any covered name to see the scorecard, expand individual cited excerpts, and trigger a one-click full draft note.

**Databricks products:** Lakeflow (ingestion and parsing of SEC filings from EDGAR), Vector Search (delta-sync index over filing chunks with `databricks-gte-large-en` embeddings), AI Functions (`ai_query`, `ai_analyze_sentiment` for batch scorecard generation), Unity Catalog (coverage scorecard and doc-intelligence tables), Databricks Apps (company deep-dive slide-over with cited findings)

---

### Module 6 — Live Demand Brief Generation and Persistence

**Purpose:** Generate a narrative demand brief on demand and persist it as a governed, reusable artifact. **Primary persona:** Research analyst, desk head.

**Functionality:** A user triggers brief generation from the demand intelligence view; the app routes a structured prompt through the selected Model Serving endpoint to produce a markdown narrative summarizing current flow signals and the forward outlook, then writes the output to a Unity Catalog Volume and records a metadata row in a brief library table so the artifact is discoverable and auditable.

**Databricks products:** Model Serving / AI Gateway (model-routed brief generation), Unity Catalog (Volume for markdown storage, governed brief library table), Databricks Apps (generation trigger and brief display)

---

### Module 7 — Unity Catalog Governance Demonstration

**Purpose:** Show, side by side, how Unity Catalog row filters and column masks enforce data entitlements at the platform level rather than in application code. **Primary persona:** Data governance lead, compliance officer, solution evaluator.

**Functionality:** The same account table is queried by two identities simultaneously; an entitled user sees the full record set with all PII fields, while an un-entitled user sees a row-filtered subset and masked PII columns, with the filtering and masking enforced by Unity Catalog policy functions that are invisible to the application layer.

**Databricks products:** Unity Catalog (row-filter and column-mask functions applied to the account table), Databricks Apps (dual-view governance demonstration UI)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI ≥ 0.298 with a configured profile; rights to create schemas, tables, and volumes in an existing Unity Catalog; rights to create Vector Search indexes and endpoints, Genie spaces, and Databricks Apps; a serverless SQL warehouse (its ID is required at setup time); Foundation Model endpoints available in-region (`databricks-gte-large-en` for embeddings, plus at least one chat endpoint routed through AI Gateway); outbound internet access on the build machine so the SEC filing ingestion script can reach EDGAR; Python 3.12+ and Node 20+ if running or redeploying the app locally.

**Compute:** Serverless SQL warehouse (required; passed as `APP_WAREHOUSE_ID`). The two scheduled and on-demand jobs also run on serverless compute. No pinned Databricks Runtime cluster is required.

```bash
# ── Step 1: Build the data foundation (idempotent; safe to re-run).
# Creates the research_* schemas, runs all SQL/Python build scripts including
# SEC filing ingestion from EDGAR, star-schema construction, AI-function-derived
# tables (ai_forecast demand forecast, ai_query cross-sell scoring,
# ai_analyze_sentiment coverage scorecard), and the Vector Search index.
# Governance grants auto-skip at this stage because the app service principal
# does not yet exist.
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  ./setup/setup.sh

# ── Step 2: Build the React frontend before deploying the app.
cd app/frontend
npm install
npm run build        # outputs app/frontend/dist (served statically by FastAPI)
cd ../..

# ── Step 3: Deploy the Asset Bundle (jobs + app) to the prod target.
# Registers the daily-refresh job, the full-reset job, and the Databricks App.
databricks bundle deploy -t prod -p <profile>

# ── Step 4: Run the bundle job to roll the app onto the deployed code
# (deploy alone does not restart a running app).
databricks bundle run research_workspace -t prod -p <profile>

# ── Step 5: Re-run setup now that the app service principal exists,
# so Unity Catalog column-mask, row-filter, and SELECT grants are applied.
# Data steps are idempotent; only the governance/grants block is new work.
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  APP_SP=<app-service-principal-id> ./setup/setup.sh

# ── Step 6: Locate the live app URL.
databricks apps list -p <profile>                        # find the app by name
databricks apps get research-workspace -p <profile>      # read its url field
# Alternatively: Compute -> Apps in the workspace UI.
```

**Validation:** After the deploy completes, open the app URL (SSO-gated to workspace users) and confirm the Intelligence view loads with the Demand Intelligence section populated (asset-class traded notional tiles and the `ai_forecast` forward curve visible), the Opportunities section returning ranked cross-sell rows, and the Coverage & Filings section showing the coverage universe with AI tone/sentiment badges. In the Terminal view, run `DEMAND`, `OPP`, and `COV` commands to verify all three data paths respond. Open the Research Agent rail and submit a natural-language question to confirm the Genie space is reachable and returns a generated SQL result. If the Demand or Opportunities sections return empty data after deploy, the most likely cause is a missing `SELECT` grant on the flow star-schema for the app service principal; re-running setup with `APP_SP` set (Step 5 above) resolves this.

> **Note:** The Genie space is not deployable via the Asset Bundle. It is created by the setup scripts using the `genie_space_builder` plugin (set `GENIE_BUILDER_PATH` before running setup, or skip with `RUN_GENIE=0` and create the space manually). The Vector Search index and endpoint are likewise provisioned by the setup scripts, not by the bundle. Teardown of these components requires passing the Genie space IDs explicitly to the teardown script via `GENIE_SPACE_IDS`.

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
