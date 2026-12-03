# Technical Overview: Fraud False-Decline Coworker Demo

> **SYNTHETIC DATA.** All transactions, cardholders, merchants, and labels in this demo are synthetic. No customer data is used or stored.

---

## 1. Business Context

Card issuers routinely decline legitimate customers because their fraud decisioning relies on a single external score source (typically a network score) combined with static rules that over-penalize specific customer segments. An issuer may already purchase three or four fraud scores but lacks a governed, unified plane to compare them — so the bias persists.

This demo shows how Databricks enables an issuer to:

1. **See the decline** — a long-tenure cardholder's cross-border travel purchase is declined by the network score while the issuer's own model scores it low-risk.
2. **Compare four score sources** — Network, Consortium, Bureau, and Issuer model — on one governed plane, held to the same 80% fraud-catch constraint, with false-decline rates broken out by customer segment.
3. **Propose a routing change** — an AI agent reads the comparison matrix and drafts a segment-level routing change with a replayed impact estimate.
4. **Approve the change with governance** — a human approver confirms the exact proposal through a three-layer approval gate; the new routing version lands under the approver's own identity.

---

## 2. Databricks Products Used

| Product | Role in the Demo |
|---|---|
| **Delta Lake / Unity Catalog** | Single governed catalog for all demo tables across seven domain schemas; row-level security, column grants, append-only tables for audit |
| **Lakebase (Postgres-compatible online store)** | Sub-millisecond feature lookup at scoring time; active routing row; approval execution records; per-run branch isolation |
| **Databricks Model Serving (serverless)** | Real-time scoring endpoint serving all four scores, reasons, and a recommendation per authorization |
| **MLflow (Unity Catalog model registry)** | Versioned XGBoost model with `@champion` alias; batch scoring; model lineage |
| **AI Runtime (GPU)** | XGBoost training with Ray on a GPU cluster; registered model version |
| **Databricks Jobs (serverless + classic)** | Setup, gate, live simulation, agent, and reset jobs; Declarative Automation Bundle (`databricks.yml`) |
| **Databricks Apps** | Full-stack demo application (FastAPI + React) running on the Databricks Apps runtime with OBO identity forwarding |
| **Genie** | Natural-language Q&A over fraud and chargeback data; "Ask about this" panel in the app |
| **AI/BI (SQL Warehouse)** | Serverless SQL warehouse for OBO reads from the app; Genie trusted SQL |
| **AI Gateway** | All LLM calls (Claude) routed through the workspace AI Gateway; budget enforcement; inference logging |
| **Unity Catalog Governance** | Fine-grained grants (MODIFY on routing table restricted to approvers group only); row filters; append-only Delta properties; drift detection job |
| **Databricks Workflows / Lakeflow** | Orchestrated pipeline jobs for data generation, feature engineering, training, scoring, live simulation, and gate validation |
| **Vector Search** | Not present in this demo. |

---

## 3. Architecture

### 3.1 High-Level Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                          DATABRICKS PLATFORM                                    │
│                                                                                 │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  UNITY CATALOG  ({catalog})                                              │   │
│  │                                                                          │   │
│  │  transaction.*   cardholder.*   fraud.*   dispute.*                      │   │
│  │  idm_ext.*       fraud_ml.*     fraud_ops.*                              │   │
│  │                                                                          │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                   │   │
│  │  │  BRONZE       │  │  SILVER       │  │  GOLD         │                  │   │
│  │  │ authorizations│  │ score_events  │  │ segment_      │                  │   │
│  │  │ cardholders   │  │ rule_versions │  │ metrics       │                  │   │
│  │  │ (synthetic)   │  │ chargebacks   │  │ t4_source_    │                  │   │
│  │  │               │  │               │  │ matrix        │                  │   │
│  │  └──────┬────────┘  └──────┬────────┘  └──────┬────────┘                  │   │
│  │         │                  │                  │                           │   │
│  │         └──────────────────┴──────────────────┘                           │   │
│  │                            │                                              │   │
│  │              ┌─────────────▼──────────────┐                               │   │
│  │              │  fraud_ml.*                 │                               │   │
│  │              │  issuer_inhouse_xgb @champ  │                               │   │
│  │              │  fraud_scoring_service @champ│                              │   │
│  │              │  (MLflow / UC Model Registry)│                              │   │
│  │              └─────────────┬──────────────┘                               │   │
│  └────────────────────────────┼─────────────────────────────────────────────┘   │
│                               │                                                 │
│  ┌────────────────────────────▼─────────────────────────────────────────────┐   │
│  │  LAKEBASE (online store)                                                  │   │
│  │  fraud_online DB: card features, active routing row, approval records     │   │
│  │  Per-run branch isolation; approver OBO role for routing writes           │   │
│  └────────────────────────────┬─────────────────────────────────────────────┘   │
│                               │                                                 │
│  ┌────────────────────────────▼─────────────────────────────────────────────┐   │
│  │  MODEL SERVING (serverless endpoint)                                      │   │
│  │  fraud_scoring_service @champion                                          │   │
│  │  • Reads features from Lakebase (scoring SP, OAuth M2M)                  │   │
│  │  • Scores all 4 sources + TreeSHAP reasons                               │   │
│  │  • Returns recommendation + routing version                               │   │
│  └────────────────────────────┬─────────────────────────────────────────────┘   │
│                               │                                                 │
│  ┌────────────────────────────▼─────────────────────────────────────────────┐   │
│  │  DATABRICKS JOBS (serverless)                                             │   │
│  │                                                                           │   │
│  │  Setup jobs:  create_tables → generate_history → derive_chargebacks       │   │
│  │               seed_online_store → build_training_features                 │   │
│  │               train_xgb_airuntime (AI Runtime/GPU) → batch_score          │   │
│  │               log_scoring_model → create_functions → apply_grants         │   │
│  │                                                                           │   │
│  │  Live jobs:   feed_simulator (replays auths through endpoint, 1 TPS)      │   │
│  │               segment_metrics_eval (every 6 hours)                        │   │
│  │               injector_pick (saves hero auth for app injection)            │   │
│  │                                                                           │   │
│  │  Gate jobs:   T1 (latency), T2 (explainability), T4 (offline eval)        │   │
│  │               T4P (replay parity), T4L (screen trace), T5 (write refusal) │   │
│  │               T7 (PAN scan), RUNS (run isolation)                         │   │
│  │                                                                           │   │
│  │  Agent job:   portfolio_agent (LangGraph, every 15 min)                   │   │
│  └────────────────────────────┬─────────────────────────────────────────────┘   │
│                               │                                                 │
│  ┌────────────────────────────▼─────────────────────────────────────────────┐   │
│  │  DATABRICKS APP  (FastAPI + React, OBO identity)                          │   │
│  │                                                                           │   │
│  │  Feed → Detail → Comparison → Proposal → Approve                         │   │
│  │  Genie "Ask" panel │ Analyst chat │ MCP surface (/mcp)                   │   │
│  │  fins-coworker-kit shell (approval broker, budget, run isolation)         │   │
│  └────────────────────────────┬─────────────────────────────────────────────┘   │
│                               │                                                 │
│  ┌────────────────────────────▼─────────────────────────────────────────────┐   │
│  │  AI GATEWAY                                                               │   │
│  │  fraud-chat service  (dock chat, analyst Q&A)                             │   │
│  │  fraud-agent service (portfolio agent LLM calls)                          │   │
│  │  Claude Sonnet (heavy) + Claude Haiku (fast)                              │   │
│  │  Budget enforcement │ Inference logging │ Token metering                  │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                 │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  GENIE SPACE  ("Fraud Chargebacks and Score Source Analysis")             │   │
│  │  Trusted SQL over fraud_ops.*, fraud.segment_metrics, dispute.*           │   │
│  │  Called as the signed-in user (OBO) from the app's Ask panel             │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┘

External (simulated):
  Issuer Authorization Host ──► Model Serving endpoint (score + recommendation)
  Network / Consortium / Bureau score vendors ──► Simulated in data generator
```

### 3.2 Governance Flow (Beat 3 → Beat 4)

```
Portfolio Agent (agent SP)
  │  reads fraud_ops.t4_source_matrix via 3 read-only UC functions
  │  calls Claude via AI Gateway (fraud-agent service)
  │  appends proposal to fraud_ops.routing_proposal (APPEND only, no MODIFY)
  ▼
App (analyst OBO session)
  │  displays proposal card with replay figures
  │  analyst clicks Approve
  ▼
fins-coworker-kit ExactApprovalBroker (Layer 1)
  │  recomputes proposal digest from stored rows
  │  verifies approver ≠ proposer
  │  verifies approval not expired (5-minute window)
  ▼
Unity Catalog grant check (Layer 2)
  │  MODIFY on fraud.rule_version → fraud-demo-approvers only
  │  no service principals in approvers group
  ▼
Lakebase role check (Layer 3)
  │  only approver's OBO Lakebase role may upsert active routing row
  ▼
New fraud.rule_version row written under approver's OBO identity
New fraud_ops.routing_change_audit row (append-only)
New Lakebase active routing row
  ▼
Next authorization from affected segments → recommended for approval
```

---

## 4. Data Flow and Medallion Architecture

### 4.1 Bronze Layer — Raw Synthetic Data

Synthetic data is generated deterministically by a data generator (approximately 5 million authorizations, 90 days, 50,000 cardholders) shaped to the Databricks Payments & Fintech industry data model.

| Domain Schema | Key Tables |
|---|---|
| `{catalog}.transaction` | `authorization` — raw auth requests with network score |
| `{catalog}.cardholder` | `cardholder_profile`, `segment` — tenure, tier, channel |
| `{catalog}.fraud` | `score_event` — all four source scores per authorization |
| `{catalog}.dispute` | `dispute_case` — chargebacks derived from approved fraud |
| `{catalog}.idm_ext` | Model-native extensions (E1–E3) for industry data model gaps |

Three simulated vendor scores are generated with documented biases:
- **Network score**: over-penalizes cross-border travel for long-tenure cardholders
- **Consortium score**: flags freshly linked bank accounts
- **Bureau score**: flags young accounts (catches synthetic-identity fraud in online retail)

### 4.2 Silver Layer — Engineered Features and Labels

A feature engineering job reads bronze tables and produces:

| Schema | Key Tables |
|---|---|
| `{catalog}.fraud_ml` | Training feature set (19 first-party features), chargeback labels |
| `{catalog}.fraud` | `rule_version` — routing configuration per segment |
| `{catalog}.fraud_ops` | `feed_event` — live scored authorizations from the simulator |

The chargeback label pipeline (`derive_chargebacks`) joins approved transactions to dispute outcomes with a configurable lag window, producing training labels that reflect what the model would have seen at training cutoff.

### 4.3 Gold Layer — Evaluated Metrics and Gate Results

| Schema | Key Tables |
|---|---|
| `{catalog}.fraud_ops` | `t4_source_matrix` — false-decline rate per source per segment at 80% catch |
| `{catalog}.fraud` | `segment_metrics` — rolling false-decline and catch metrics, refreshed every 6 hours |
| `{catalog}.fraud_ops` | `gate_run` — every gate job's pass/fail result with planted-failure evidence |
| `{catalog}.fraud_ops` | `routing_proposal` — agent-drafted proposals (append-only) |
| `{catalog}.fraud_ops` | `routing_change_audit` — approved changes (append-only) |

### 4.4 Online Store (Lakebase)

The Lakebase online store (`fraud_online` database) holds:
- **Card features** — point-in-time feature values seeded from the silver layer, updated by a streaming job
- **Active routing row** — the current source and threshold per segment, read at scoring time
- **Approval execution records** — the fins-coworker-kit's exact approval records for reconstruction

The scoring service principal holds read-only access via OAuth machine-to-machine. The approver's OBO Lakebase role is the only identity that may upsert the active routing row.

---

## 5. Component Details

### 5.1 Issuer Model (XGBoost + AI Runtime)

- Trained on 19 first-party features using XGBoost via Ray on AI Runtime (GPU cluster)
- Registered in Unity Catalog model registry (`{catalog}.fraud_ml.issuer_inhouse_xgb`) with a `@champion` alias
- Exact TreeSHAP reason codes on every score; T2 gate verifies contributions sum to the model margin
- Batch-scored on the test window to populate `fraud_ops.t4_source_matrix`

### 5.2 Scoring Endpoint (Model Serving)

The serverless Model Serving endpoint (`fraud_scoring_service @champion`) handles real-time scoring:

```
Authorization request
  → Feature lookup from Lakebase (scoring SP, OAuth M2M, sub-millisecond)
  → Active routing row lookup from Lakebase
  → Score all 4 sources (3 simulated vendors + issuer XGBoost)
  → TreeSHAP reasons for issuer score
  → Routing decision (source + threshold from active row)
  → Return: scores, reasons, recommendation, routing_version, timing_ms
```

T1 gate validates end-to-end p99 latency under 50 concurrent clients. The stated trade-off on the FINS demo workspace is approximately 292–349 ms e2e p99 at Large workload size with a 16/16 Lakebase connection pool, versus the 288 ms target — due to the Lakebase pooled host refusing OAuth for the scoring service principal's one-identity model.

### 5.3 Portfolio Agent (LangGraph + AI Gateway)

The portfolio agent runs as a dedicated service principal on a 15-minute schedule (or on-demand from the app):

1. Reads `fraud_ops.t4_source_matrix` through three read-only Unity Catalog functions
2. Selects segments where the network score's false-decline rate exceeds the best alternative by the configured threshold
3. Runs a replay of the proposed routing change over the test window
4. Drafts a proposal card with exact figures (number-checked before recording)
5. Appends the proposal to `fraud_ops.routing_proposal` (APPEND only — no MODIFY grant)

The agent holds **no write grant** on `fraud.rule_version` or any routing table. T5 gate verifies this with six refusal probes across three layers.

### 5.4 Databricks App (FastAPI + React)

Built on the `apx` framework (FastAPI backend + React/TanStack Router frontend), deployed as a Databricks App:

**Backend** (`app/src/.../backend/`):
- `DataSource` interface with `MockDataSource` (deterministic fixtures) and `LiveDataSource` (OBO reads)
- `Governance` module wrapping the fins-coworker-kit `ExactApprovalBroker`
- `Warehouse` module for OBO SQL reads via the serverless SQL warehouse
- `Lakebase` module for online store reads and the approver's routing write
- `mcp.py` — MCP server at `POST /mcp` exposing 10 read tools and 2 propose tools (no approve, no routing write)
- AI surfaces: Genie conversation API, analyst chat via AI Gateway, case note generation

**Frontend** (`app/src/.../ui/`):
- Feed screen (live scored authorizations)
- Authorization detail (all four scores, reasons, decision)
- Comparison screen (T4 source matrix, segment breakdown)
- Proposals screen (agent draft, replay figures, approve/override)
- Coworker shell (agent dock, queue, standup brief, budget display, run isolation)

**Identity model**: Every governed read runs on the signed-in user's OBO token. Specific reads (agent step output, T5 refusal rows) run as the app service principal by design, with documented rationale.

### 5.5 Genie Space

A Genie space ("Fraud Chargebacks and Score Source Analysis") with trusted SQL covering seven closing questions:
- Which source over-declines which customers?
- What changed in routing, and who approved it?
- How many good customers did the approved change stop declining?
- Did fraud catch hold for the hero cohort?
- How much interchange revenue does the approved change keep?
- How has the false decline rate trended week by week?
- Which approved transactions came back as chargebacks?

Called as the signed-in user (OBO) from the app's Ask panel. Managed as code via a space definition file and an apply script.

### 5.6 MCP Surface

An MCP server is embedded in the demo app at `POST /mcp` (streamable HTTP, stateless). It exposes 12 tools:
- 10 READ tools (feed, authorization detail, comparison, source matrix, routing, proposals, audit record, gate rows, etc.)
- 2 PROPOSE tools (draft note, request approval link)
- **No approve tool, no routing write tool** — enforced by contract test

Every call attests the caller's identity via the Apps proxy's forwarded token before any read. Compatible with Claude Desktop and Genie Code via `uc-mcp-proxy`.

---

## 6. Governance Architecture

Three independent layers guard the one consequential write (a new routing version):

| Layer | Mechanism | What it prevents |
|---|---|---|
| **Layer 1: Approval Broker** | fins-coworker-kit `ExactApprovalBroker` — exact proposal digest, approver ≠ proposer, 5-minute expiry | Unsigned writes, replay attacks, self-approval |
| **Layer 2: Unity Catalog Grant** | MODIFY on `{catalog}.fraud.rule_version` restricted to `fraud-demo-approvers` group; no service principals in the group | Agent SP or app SP writing routing directly |
| **Layer 3: Lakebase Role** | Only the approver's OBO Lakebase role may upsert the active routing row | Any non-approver identity updating live routing |

Additional governance controls:
- `fraud_ops.routing_proposal` and `fraud_ops.routing_change_audit` are Delta append-only (`delta.appendOnly = true`)
- Grants are versioned IaC files; a drift-detection job (`apply_grants_gate2`) applies and verifies them
- T5 gate runs six refusal probes (agent SP and app SP against all three layers) and records results in `fraud_ops.t5_refusal`
- T7 gate scans every catalog table and the Lakebase online store for PAN-shaped values (13–19 digits)

### Per-Presenter Run Isolation

The demo supports per-presenter runs via the fins-coworker-kit run isolation mechanism:
- Each presenter starts a named run; a co-approver joins via a link
- Run state is isolated on a Lakebase branch; live routing is never touched
- RUNS gate verifies: auditor write refused, co-approver quorum enforced, group write-back refused

---

## 7. Deployment Model

The demo is deployed via a **Databricks Asset Bundle** (`databricks.yml`) with multiple targets:

| Target | Purpose |
|---|---|
| `governed` | **Primary demo target.** Owner-controlled catalog (`{catalog}`) in the FINS demo workspace; no platform role holds a grant; full seven-schema layout |
| `disputes` | Earlier home; owns all seven schemas |
| `dev` | Fresh workspace or fork; development mode with placeholder variables |

The bundle manages: UC schemas, scratch volume, Model Serving endpoint, Databricks App, all Jobs, and Lakebase project. Items managed manually (not bundle resources): catalog creation, service principals, approvers group, Lakebase owner role, SQL warehouse, Genie space.

---

## 8. Quality Gates

Every gate job follows the same pattern: first fail on a planted failure (proving the gate detects the defect), then pass on real data, and write a row to `fraud_ops.gate_run`.

| Gate | What it proves | Key threshold |
|---|---|---|
| **T1** | End-to-end scoring latency under load | p99 < 288 ms at 50 concurrent clients (stated trade-off on FINS workspace: ~292–349 ms) |
| **T2** | TreeSHAP reasons present and sum to model margin | All issuer scores have valid reason codes |
| **T4** | Issuer model cuts false declines in hero segments vs. network score at equal fraud catch | MAX_RATIO ≤ 0.70 (≥30% reduction) at 80% catch |
| **T4P** | Live endpoint returns same issuer score as batch evaluation for test-window hero requests | Exact score match |
| **T4L** | Comparison screen figures trace to the champion T4 run | Segment metrics match T4 gate rows |
| **T5** | Direct routing writes by agent SP and app SP are refused by all three layers | 6 refusals recorded |
| **T7** | No PAN-shaped value in any catalog table or Lakebase store | Zero Luhn-valid 13–19 digit strings |
| **RUNS** | Per-presenter run isolation: auditor write refused, quorum enforced, group write-back refused | All probes refused |

Gate evidence is captured in the `fraud_ops.gate_run` table and bound to the deployed app wheel digest via the fins-coworker-kit certification manifest (K1–K6 evidence chain).

---

## 9. Prerequisites

To deploy this demo to a new workspace, the following are required:

### Platform Requirements
- Databricks workspace with Unity Catalog enabled
- Serverless compute (SQL, Jobs, Model Serving)
- Lakebase Autoscaling (note: not PCI-live; demo uses non-PAN synthetic data)
- AI Runtime with GPU (for XGBoost/Ray training; `GPU_1xA10` or equivalent)
- Databricks Apps enabled
- AI Gateway with Claude model access (Sonnet for heavy tier, Haiku for fast tier)

### Infrastructure (Manual Pre-Creation)
- A Unity Catalog catalog owned by the deployer (no platform role grants)
- Scoring service principal (read-only Lakebase access via OAuth M2M)
- Agent service principal (no write grants; `run_as` for the portfolio agent job)
- App service principal (created automatically by the bundle on first deploy)
- `fraud-demo-approvers` account group (MODIFY on routing table; no service principals)
- Lakebase owner role on the production branch
- Serverless SQL warehouse (auto-stop ≤ 10 minutes)
- Genie space (applied via the space definition script after first deploy)

### Local Tooling
- Databricks CLI 1.21 or later
- Python 3.12 and `uv`
- Node.js / Bun (for frontend build via `apx`)

### Bundle Variables (Workspace-Specific)
All workspace-specific values are set via `.databricks/bundle/{target}/variable-overrides.json` (gitignored) or `BUNDLE_VAR_<name>` environment variables. The `dev` target uses `REPLACE-WITH-...` placeholders that fail loudly at deploy if not replaced. Key variables include:

```
{workspace_host}          # Workspace URL
{lakebase_host}           # Lakebase production endpoint host
{sql_warehouse_id}        # Serverless SQL warehouse ID
{scoring_sp_application_id}  # Scoring service principal application ID
{agent_sp_application_id}    # Agent service principal application ID
{genie_space_id}          # Genie space ID
{lakebase_owner_role}     # Lakebase role owning the online store database
```

---

## 10. Stated Limits

The following are documented trade-offs and known constraints, not defects:

- All vendor scores are **simulated** with documented biases; no real network, consortium, or bureau output is used
- Synthetic data contains no PANs; the fraud mix in hero segments is planted to make the pattern visible
- Features are seeded in batch; the real-time Spark streaming path into Lakebase is built but not the primary path shown
- T1 latency target (288 ms e2e p99) is not met on the FINS demo workspace due to the Lakebase pooled host refusing OAuth for the scoring service principal's one-identity model
- Lakebase Autoscaling is not PCI-live; the demo data is non-PAN
- A two-person approval expires after 5 minutes; the first approver must re-approve after expiry
- Members of FINS platform roles (`role.fe-industry-contributors-fins`, `role.fe-industry-leads-fins`) inherit MODIFY on all `bank_pmt` tables through the catalog and cannot be blocked — this is why the `governed` target uses a separate owner-controlled catalog
- SR 11-7 model validation is the bank's responsibility or a partner's; this demo does not perform it