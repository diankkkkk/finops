# Fraud False-Decline Coworker Demo (Banking & Payments)
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: fraud-coworker demo.

| Overview |  |
|---|---|
| What it is | An interactive Databricks App that shows how an issuer can identify which fraud score source over-declines good customers by segment, then lets a portfolio AI agent propose a routing change and an approver approve it through a governed, four-eyes workflow. The demo uses synthetic card authorization data, an in-house XGBoost model, and three simulated vendor scores to prove a measurable reduction in false declines at equal fraud catch. |
| Intended audience | Teams pursuing Fraud false-decline reduction; AI-assisted routing change governance, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Model Serving, Lakebase, Machine Learning (MLflow), Unity Catalog (Governance), AI/BI Genie). |
| Time to deploy | About 2 to 3 hours for the demo (including synthetic data generation, model training, and the multi-step bundle setup); 3 to 6 months to a production deployment. |
| Built with | Databricks Apps, Model Serving, Lakebase, Machine Learning (MLflow), Unity Catalog (Governance), AI/BI Genie |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Fraud false-decline analysis sits at the intersection of high-velocity transaction data, multiple external score feeds, a trained issuer model, and a governed change-management workflow. A stitched stack forces each of those concerns onto a separate platform, creating latency, lineage gaps, and ungoverned hand-offs. The Databricks Data Intelligence Platform eliminates that fragmentation. Lakebase provides a low-latency online store that the Model Serving scoring endpoint reads at authorization time, returning all four score sources, SHAP explanations, and a routing recommendation in a single call. MLflow and Unity Catalog govern the issuer model through its full lifecycle, from XGBoost training on AI Runtime through champion promotion to live serving. A Mosaic AI portfolio agent, orchestrated via LangGraph, reads the source-comparison matrix through Unity Catalog functions and proposes routing changes without holding any write grant. A Genie space surfaces natural-language analytics on the same governed tables. A Databricks App ties feed, comparison, agent proposal, and four-eyes approval into one auditable interface, with every write path enforced by Unity Catalog grants and Lakebase role controls.

**The problem this solves:**

Card issuers that purchase multiple fraud scores have no systematic way to see which score over-declines which customer segment. The network score that triggers a decline may be the worst-performing source for a specific segment, such as long-tenure cross-border travelers, while a different source outperforms it for young-account online retail. Without a governed, side-by-side comparison held to a consistent fraud-catch constraint, the bias stays in place and good customers are declined. This solution gives fraud and decisioning teams a single governed plane where all score sources are evaluated together, a portfolio agent that identifies the over-declining source and proposes a targeted routing change, and an auditable approval workflow that enforces separation of duties before any routing version is written.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Score sources are evaluated in separate systems with no common fraud-catch baseline, so it is impossible to identify which source is responsible for false declines in a given segment. | A governed comparison matrix evaluates all score sources side by side at a consistent fraud-catch threshold, surfacing exactly which source over-declines which segment. |
| Routing changes are proposed informally and applied without a documented, enforced approval chain, leaving no auditable record of who authorized a change or why. | A Mosaic AI portfolio agent proposes routing changes through a Databricks App, and every change requires explicit human approval enforced by Unity Catalog grants and Lakebase role controls before a new routing version is written. |
| Fraud analysts must query multiple systems to investigate a single decline, with no unified view of score reasons, cardholder context, or routing history. | A Databricks App with an embedded Genie space for natural-language analytics gives analysts a single interface spanning the authorization feed, multi-source score detail, SHAP explanations, and full routing version history. |

## 2. Solution Components
This solution assembles five integrated capabilities on the Databricks platform, covering real-time scoring, multi-source analytics, governed agentic proposal, human-in-the-loop approval, and natural-language exploration.

| Capability | Purpose | Databricks products |
|---|---|---|
| Real-time card authorization scoring | Score every authorization across four sources simultaneously and return reasons and a routing recommendation within a latency budget | Model Serving, Lakebase (online feature store), Unity Catalog (model registry) |
| Multi-source fraud score comparison | Surface false-decline rates by score source and customer segment at equal fraud-catch, so analysts can see which source over-declines which customers | Lakeflow pipelines (segment metrics refresh), Unity Catalog (governed tables), Genie (natural-language analytics panel) |
| Governed agentic routing-change proposal | Read the comparison matrix through read-only Unity Catalog functions and produce a routing-change proposal with replayed impact, without any direct write access | Agent Bricks (LangGraph portfolio agent), AI Gateway (model access), Unity Catalog (function-level tool grants) |
| Human-approval governance for routing changes | Enforce a four-eyes approval workflow so only authorized humans can write a new routing version, with every layer of write protection auditable | Databricks Apps (approval UI, on-behalf-of token flow), Unity Catalog (MODIFY grant scoped to approvers group), Lakebase (role-gated upsert) |
| Natural-language analytics | Let fraud analysts ask free-form questions about decline patterns, segment metrics, and authorization detail without writing SQL | Genie (conversational analytics space) |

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
| genie_space | Natural-language analytics over the solution's gold tables |
| databricks_app | Interactive front end for the solution |
| uc_registered_model | Registered by job. Alias must be set manually after first training run: . |
| uc_volume | Governed storage for the solution's files/documents |
| job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic card authorization generator | ~5M authorization records spanning 90 days across ~50,000 cardholders, shaped to the Databricks Payments & Fintech industry data model with three model-native extensions; no PANs stored | Generated once by a dedicated data-generation job (`generate_history`) that seeds all tables deterministically; a separate chargeback derivation job produces dispute records from the authorization history | Static after initial seed; re-runnable for a clean reset |
| Simulated vendor score engine | Three vendor-score streams with documented, planted biases (cross-border travel penalty, linked-account flag, young-account flag) appended to each authorization record | Score values are produced by a vendor-simulation module executed as part of the same history-generation job; outputs land in the score-event table alongside issuer model scores | Static after initial seed |
| Issuer XGBoost model (batch scoring) | First-party issuer scores with exact TreeSHAP reason codes for every authorization in the training and test windows | A batch-scoring job (`batch_score_champion`) reads the registered `@champion` model from Unity Catalog and writes scored records to the feature and score tables | Run once post-training; re-run whenever a new champion alias is set |
| Live authorization replay simulator | Streaming authorization requests replayed through the Model Serving scoring endpoint, with each request, response, and routing context appended to the feed-event table | A continuously running simulator job (`feed_simulator`) replays test-window authorizations against the live endpoint and appends results in near-real time | Continuous; runs as a persistent live job |
| Segment metrics evaluation job | Per-segment false-decline rates and fraud-catch rates across all four score sources, used to populate the source-comparison matrix | A scheduled evaluation job (`segment_metrics_eval`) reads authorization and score-event data and writes aggregated metrics | Every 6 hours |
| Portfolio agent proposal writer | Routing-change proposals generated by the LangGraph portfolio agent after reading the source matrix via read-only Unity Catalog functions | A scheduled job (`portfolio_agent`) runs the agent on a 15-minute cadence; proposals are also triggered on demand from the app UI | Every 15 minutes, plus on-demand |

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
---

### Module 1 — Real-Time Card Authorization Scoring

**Purpose:** Score every inbound card authorization across four fraud-signal sources and return a recommendation in a single, low-latency call. **Primary persona:** Fraud decisioning engineer / authorization platform owner.

**Functionality:** A scoring service accepts card features, cardholder context, and the active routing configuration, then returns all four scores (network, consortium, bureau, and issuer model), TreeSHAP reason codes for the issuer score, and a pass/decline recommendation. The issuer's authorization host consumes the response; Databricks supplies the score and recommendation but does not make the final authorization decision.

**Databricks products:** Model Serving (serverless endpoint hosting the XGBoost issuer model and vendor score aggregation), Lakebase (online feature store providing sub-millisecond reads of card features and the active routing row), Unity Catalog (model registry with a versioned champion alias for the issuer model)

---

### Module 2 — Multi-Source Fraud Score Comparison

**Purpose:** Give fraud analysts a side-by-side view of false-decline rates and fraud-catch rates across all four score sources, segmented by cardholder type, so the team can see exactly where each source over-declines. **Primary persona:** Fraud analyst / fraud operations manager.

**Functionality:** A comparison matrix displays false-decline rate and fraud-catch rate for each score source broken down by cardholder segment, all held to a common fraud-catch floor so the comparison is apples-to-apples. Analysts can drill into any segment or individual authorization to see the full four-score detail and the issuer model's reason codes. In the demo, this surfaces the pattern where the network score over-declines long-tenure cross-border cardholders while a bureau score outperforms on young-account online retail.

**Databricks products:** Databricks Apps (React and FastAPI front end rendering the matrix and detail views), Genie (natural-language Ask panel embedded in the comparison and detail screens, querying the score matrix via the Genie Conversation API on behalf of the signed-in user), Unity Catalog (governed tables backing the matrix, queried on-behalf-of the viewer)

---

### Module 3 — Agentic Routing-Change Proposal

**Purpose:** Automatically analyze the score comparison matrix and draft a routing change proposal that would reduce false declines in the segments where the active source underperforms. **Primary persona:** Fraud strategy analyst / portfolio manager.

**Functionality:** A portfolio agent reads the source matrix through read-only Unity Catalog functions, identifies segments where the current routing source produces excess false declines, and appends a structured proposal, including the recommended routing change and its replayed impact on the held-out test window, to a governed proposals table. The agent runs on a schedule and can also be triggered on demand from the application; it holds no write access to routing configuration.

**Databricks products:** Mosaic AI Agent Framework (LangGraph-based agent registered and versioned in Unity Catalog), AI Gateway (Claude model access with rate limiting and audit logging), Unity Catalog (read-only functions the agent calls as tools; proposals table the agent appends to), Databricks Apps (Run Now trigger and proposal display surface)

---

### Module 4 — Governed Routing-Change Approval Workflow

**Purpose:** Enforce a human-in-the-loop, multi-layer approval gate so that no routing change can take effect without an authorized approver acting on their own identity, and so that every approval is auditable. **Primary persona:** Fraud risk officer / compliance approver.

**Functionality:** An approver reviews the agent's proposal in the application and, if satisfied, submits an approval that is validated by three independent controls: an approval broker that checks an exact proposal digest and requires the approver to be distinct from the proposer, a Unity Catalog MODIFY grant restricted to the approvers group, and a Lakebase role that permits the routing upsert only via the approver's on-behalf-of token. On approval, a new versioned routing row is written and an audit record is created; the application service principal and the agent service principal are refused at every layer.

**Databricks products:** Databricks Apps (approval UI and on-behalf-of token flow), Lakebase (online store enforcing row-level write control via role-based policy), Unity Catalog (column-level and table-level grants restricting MODIFY to the approvers group; versioned routing and audit tables), Mosaic AI Agent Framework (fins-coworker-kit approval broker providing digest verification and quorum logic)

---

### Module 5 — Fraud False-Decline Reduction Monitoring

**Purpose:** Continuously measure whether the active routing configuration is delivering the expected reduction in false declines across hero segments, and surface any drift to the operations team. **Primary persona:** Fraud operations analyst / model risk manager.

**Functionality:** A recurring pipeline replays authorizations through the scoring service, computes per-segment false-decline and fraud-catch metrics under the current routing version, and writes results to a governed metrics table that the application and Genie space query. A live authorization feed streams recent scoring activity so analysts can confirm that newly approved routing changes are influencing recommendations in real time.

**Databricks products:** Lakeflow (scheduled pipelines for segment metric evaluation and authorization feed replay), Model Serving (endpoint called during replay to produce live scores under the current routing), Databricks Apps (feed and metrics display), Genie (analyst chat interface over the metrics and feed tables, with read-only Unity Catalog function tools), Unity Catalog (versioned metrics and feed tables with governed access)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI 1.21 or later on `PATH`, authenticated with a profile for the target workspace (`databricks auth login --host <workspace-url> --profile <profile>`). The workspace must have Unity Catalog, serverless compute, serverless Model Serving, Lakebase Autoscaling, and AI Runtime (GPU) for model training. Python 3.12 and `uv` installed locally. Before running any deploy step, create by hand the catalog, the scoring and agent service principals, the approvers group, the Lakebase owner role, and a serverless SQL warehouse (auto-stop 10 minutes or less), then record their ids in the target's variable-overrides file. The Genie space id, the app service principal id, and the Lakebase host are filled in after the first deploy, in that order. See `MANUAL_DEPLOY.md` for the full pre-deploy checklist.

**Compute:** Serverless compute throughout (SQL warehouses, serverless Model Serving, Lakebase Autoscaling). AI Runtime (GPU) is required for the XGBoost training step. Classic compute (Databricks Runtime 19.9 ML with Ray) applies only to the retiring `demo` target and is not needed for the main `governed` target.

```bash
# 1. Validate the bundle (no resources are deployed)
databricks bundle validate -t governed -p <profile>

# 2. Run the full setup sequence.
#    The script deploys the bundle, starts the SQL warehouse before each app deploy,
#    and runs the setup jobs in order:
#      create_tables, generate_history, derive_chargebacks, seed_online_store,
#      build_training_features, sync_replay_features, train_xgb_airuntime,
#      batch_score_champion, segment_metrics_eval, log_scoring_model,
#      create_functions, log_portfolio_agent, configure_gateway, apply_grants_gate2.
#    The script stops at three manual steps and prints the command to run at each one.
#    Resume after each manual step with --from STEP.
deploy/setup.sh -t governed -p <profile>

# --- Manual step 1: set the @champion alias on the registered issuer model ---
#     (the trainer prints the version number; substitute it below)
databricks registered-models set-alias <catalog>.fraud_ml.issuer_inhouse_xgb champion <version>

# Resume from the champion step
deploy/setup.sh -t governed -p <profile> --from champion

# --- Manual step 2: redeploy with the scoring service version log_scoring_model printed ---
deploy/setup.sh -t governed -p <profile> --scoring-version <N> --from service_version

# --- Manual step 3: apply UC and Lakebase grants ---
databricks bundle run -t governed -p <profile> apply_grants_gate2

# 4. Create or update the Genie space
#    (the caller needs CAN EDIT on the space; its id must match genie_space_id in the variables)
uv run python src/genie/apply_space.py --profile <profile> --catalog <catalog> --catalog-guard <catalog>

# 5. Install local dependencies, then run the preflight check
uv sync
FRAUD_DEMO_TARGET=governed FRAUD_DEMO_PROFILE=<profile> scripts/preflight.sh
```

**Validation:** After the preflight script runs, it prints PASS or FAIL for each check and exits non-zero on any failure. Key checks include the scoring endpoint round-trip, TreeSHAP reason integrity (T2), the false-decline reduction gate against the source matrix (T4), write-refusal probes for the agent and app service principals across all three governance layers (T5), and a PAN-absence scan (T7). Gate results are written to the ops gate-run table and can be read directly from there. To confirm the live feed is running, pass `--wait-feed 60` to the preflight script; it waits for the first feed rows before reporting. Use `--skip-grants` or `--skip-genie` to shorten the check during iterative deploys.

**Note on components not deployable via Asset Bundles:** The Genie space is not a bundle resource type in this workspace and must be applied with the Genie space management script after deploy. The sibling MCP app is staged but excluded from `resources/` by default; deploying it requires moving its manifest into `resources/` and confirming grants with the demo owner. The AI Runtime spike specs in `air/` are superseded by the deployed training job and do not need to be applied. The MLflow experiments and the Genie space are not removed by the teardown script; delete them by hand if needed.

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
