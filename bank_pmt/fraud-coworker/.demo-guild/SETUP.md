# Fraud False-Decline Desk — Demo Setup Guide

> **SYNTHETIC DATA.** All transactions, cardholders, merchants, and labels in this demo are synthetic. No customer data is used or stored. Internal use only.

---

## Overview

This demo illustrates how a card issuer can identify which fraud score source over-declines which customer segments, propose a governed routing change, and approve it through a multi-layer governance workflow — all on Databricks. It is built for the Payments & Lending Fraud Prevention sales play.

### Databricks Products Demonstrated

| Product | Role in Demo |
|---|---|
| **Delta Lake / Unity Catalog** | Seven-domain data model (transactions, cardholders, fraud scores, disputes, routing rules, ops, ML); governed access control |
| **Databricks Model Serving (Serverless)** | Real-time scoring endpoint serving four fraud scores + TreeSHAP reasons per authorization |
| **MLflow (Unity Catalog)** | XGBoost issuer model registered with `@champion` alias; model versioning and promotion |
| **AI Runtime (GPU)** | XGBoost training with Ray on GPU compute |
| **Lakebase (Postgres-compatible online store)** | Sub-millisecond feature lookup for the scoring endpoint; routing version cache |
| **Databricks Apps** | React + FastAPI application hosting the fraud analyst desk |
| **Genie (AI/BI)** | Natural-language Q&A over fraud metrics and chargeback data |
| **AI Gateway** | Governed LLM access for the portfolio agent (Claude) and the analyst chat |
| **Declarative Asset Bundles (DAB)** | Full infrastructure-as-code deployment of all jobs, the app, schemas, volumes, and the serving endpoint |
| **Serverless SQL Warehouse** | OBO reads from the app; gate job queries |
| **Databricks Workflows (Jobs)** | Setup pipeline, live simulation, portfolio agent, gate tests, grants enforcement |
| **Feature Engineering** | Batch feature tables seeded into Lakebase; streaming feature path (staged) |

### Use Case Summary

1. **The decline.** A long-tenure cardholder's cross-border travel purchase is declined by the network score.
2. **The comparison.** Four score sources (Network, Consortium, Bureau, Issuer model) are evaluated side-by-side on a held-out test window at equal fraud catch (80%). A matrix shows false-decline rates by source and segment.
3. **The proposal.** A portfolio agent (LangGraph + Claude via AI Gateway) reads the matrix and proposes a routing change for over-declining segments.
4. **The approval.** A human approver approves the exact proposal in the app. The change lands as a new governed routing version under three enforcement layers: the approval broker (exact digest, four-eyes), Unity Catalog MODIFY grants, and a Lakebase role.

---

## Prerequisites

Before deploying, ensure the following are in place:

### Local Tooling

- **Databricks CLI** ≥ 1.21 on `PATH`
- **Python 3.12** and **`uv`** (Python package manager)
- **`bun`** (JavaScript runtime, for the React UI build)
- **`apx`** (the app build tool, installed via `uv`)
- Authenticated CLI profile for the target workspace:
  ```bash
  databricks auth login --host <workspace-url> --profile <profile>
  ```

### Workspace Features Required

- Unity Catalog enabled
- Serverless compute (for SQL warehouse and job tasks)
- Serverless Model Serving
- Lakebase Autoscaling (for the online feature store)
- AI Runtime with GPU (for XGBoost training via Ray)
- A catalog the deployer owns (or can create schemas in)

### Manual Pre-Deploy Steps

The bundle does **not** create the following — they must exist before the first deploy:

| Item | Purpose | Variable |
|---|---|---|
| **UC Catalog** | Holds all demo schemas | `catalog` |
| **Scoring service principal** | Read-only Lakebase access for the serving endpoint | `scoring_sp_application_id` |
| **Agent service principal** | `run_as` identity for the portfolio agent job; no write grants | `agent_sp_application_id` |
| **App service principal** | Created automatically by the bundle on first deploy; fill in after | `app_sp_application_id` |
| **Approvers group** | The only group with MODIFY on the routing rule-version table | `approvers_group` (default: `fraud-demo-approvers`) |
| **Lakebase owner role** | Owns the `fraud_online` database on the production branch | `lakebase_owner_role` |
| **Serverless SQL warehouse** | OBO reads from the app; gate queries | `sql_warehouse_id` |
| **Genie space** | Created after first deploy via a setup script | `genie_space_id` |

See `MANUAL_DEPLOY.md` in the repository root for the full checklist and step-by-step instructions.

---

## Deployment Targets

The bundle (`databricks.yml`) defines multiple targets. The primary target for demos is **`governed`**.

| Target | Description |
|---|---|
| `governed` | **Main demo target.** Owner-controlled catalog (`fins_governed_bank`), no platform-role grants. Creates all seven schemas, scratch volume, and the app. |
| `fins` | go/fins-demo Gateway workspace; single-schema layout (`bank_pmt.fraud_false_decline_desk`). |
| `disputes` | Earlier home workspace; seven-schema layout. |
| `dev` | Fresh workspace or fork; development mode, placeholder variables. |
| `demo` | Legacy classic-compute workspace (retiring). |

For a new deployment, use `dev` (fresh workspace) or `governed` (the main demo workspace).

---

## Step-by-Step Setup

All commands are run from the **repository root** unless otherwise noted.

### Step 1 — Clone and Install Local Dependencies

```bash
git clone <repo-url>
cd <repo-directory>
uv sync                          # installs Python deps into .venv
cd app && bun install --frozen-lockfile && cd ..
```

### Step 2 — Create Manual Prerequisites

Follow `MANUAL_DEPLOY.md` to create:
- The UC catalog
- The scoring, agent, and approvers group
- The Lakebase owner role
- The serverless SQL warehouse

### Step 3 — Configure Bundle Variables

For the `dev` target, create the variable overrides file (gitignored):

```
.databricks/bundle/dev/variable-overrides.json
```

With content:

```json
{
  "workspace_host": "https://{your-workspace}.cloud.databricks.com",
  "lakebase_host": "{lakebase-production-endpoint-host}",
  "sql_warehouse_id": "{serverless-sql-warehouse-id}",
  "scoring_sp_application_id": "{scoring-service-principal-application-id}",
  "agent_sp_application_id": "{agent-service-principal-application-id}",
  "genie_space_id": "{genie-space-id}",
  "lakebase_owner_role": "{lakebase-owner-role-name}"
}
```

For the `governed` target, use `.databricks/bundle/governed/variable-overrides.json`. Three values start as placeholders and are filled in after the first deploy (in order): `app_sp_application_id`, `lakebase_host`, `genie_space_id`.

### Step 4 — Validate the Bundle

```bash
databricks bundle validate -t {target} -p {profile}
```

This performs a dry-run validation with no workspace changes. A warning about `demo_reset` permissions is expected and does not block deployment.

### Step 5 — Deploy and Run Setup Jobs

The setup script handles the full pipeline: deploy, schema creation, data generation, model training, serving endpoint configuration, and grants.

```bash
deploy/setup.sh -t {target} -p {profile}
```

The script runs these steps in order for serverless targets (`governed`, `fins`, `disputes`, `dev`):

| Step | Job / Action | Description |
|---|---|---|
| `create_tables` | `create_tables` job | Creates all UC schemas, tables, functions, and the Lakebase online store schema |
| `generate_history` | `generate_history` job | Generates ~5M synthetic authorizations (90 days, 50,000 cardholders) |
| `derive_chargebacks` | `derive_chargebacks` job | Derives chargeback labels from approved fraud for model training |
| `seed_online_store` | `seed_online_store` job | Seeds cardholder features into the Lakebase online store |
| `build_training_features` | `build_training_features` job | Builds the 19-feature training set for the issuer XGBoost model |
| `sync_replay_features` | `sync_replay_features` job | Syncs replay features for the T4 gate |
| `train_xgb_airuntime` | `train_xgb_airuntime` job | Trains XGBoost on AI Runtime (GPU); registers model in Unity Catalog |
| *(manual stop)* | Set `@champion` alias | The script stops here — set the alias manually (see below) |
| `batch_score_champion` | `batch_score_champion` job | Batch-scores the test window with the champion model |
| `segment_metrics_eval` | `segment_metrics_eval` job | Computes segment-level false-decline and fraud-catch metrics |
| `log_scoring_model` | `log_scoring_model` job | Logs the scoring service model to MLflow; registers in UC |
| *(manual stop)* | Set serving version | The script stops here — redeploy with the printed version (see below) |
| `create_functions` | `create_functions` job | Creates UC SQL functions used by the agent and Genie |
| `log_portfolio_agent` | `log_portfolio_agent` job | Logs the LangGraph agent model to MLflow |
| `configure_gateway` | `configure_gateway` job | Creates AI Gateway model services for the agent and chat |
| `apply_grants_gate2` | `apply_grants_gate2` job | Applies and verifies all UC and Lakebase grants |

**Two manual stops during setup:**

1. **Set `@champion` alias** — After `train_xgb_airuntime` completes, the script prints the registered model version. Set the alias:
   ```bash
   databricks registered-models set-alias {catalog}.fraud_ml.issuer_inhouse_xgb champion {version}
   ```
   Then resume:
   ```bash
   deploy/setup.sh -t {target} -p {profile} --from champion
   ```

2. **Set serving version** — After `log_scoring_model` completes, the script prints the scoring service version. Redeploy with that version:
   ```bash
   deploy/setup.sh -t {target} -p {profile} --scoring-version {N} --from service_version
   ```

To resume from any step after a failure:
```bash
deploy/setup.sh -t {target} -p {profile} --from {STEP_NAME}
```

Every step is safe to re-run, except `train_xgb_airuntime` (which registers a new model version each run — resume past it instead of re-running).

### Step 6 — Apply Grants and Create the Genie Space

Apply UC and Lakebase grants:
```bash
databricks bundle run -t {target} -p {profile} apply_grants_gate2
```

Create or update the Genie space (the caller needs CAN EDIT on the space):
```bash
uv run python src/genie/apply_space.py \
  --profile {profile} \
  --catalog {catalog} \
  --catalog-guard {catalog}
```

For a first-time creation on a new catalog, add `--create {warehouse-id}`:
```bash
uv run python src/genie/apply_space.py \
  --profile {profile} \
  --catalog {catalog} \
  --catalog-guard {catalog} \
  --create {warehouse-id}
```

After creation, update `genie_space_id` in the target's variable overrides file and redeploy.

### Step 7 — Verify the Deployment

Run the read-only preflight check:
```bash
FRAUD_DEMO_TARGET={target} FRAUD_DEMO_PROFILE={profile} scripts/preflight.sh
```

Options:
- `--skip-grants` — skips the grants check (saves several minutes)
- `--skip-genie` — skips the Genie space check
- `--wait-feed SECONDS` — waits for the first feed rows before checking

The script prints `PASS` or `FAIL` for each check and exits non-zero on any failure. Gate results are readable from the ops schema's `gate_run` table.

---

## Data: How It Is Sourced and Generated

### Synthetic Data Generation

All data is **fully synthetic**. No real card data, PANs, or customer information is used at any point.

The data generation pipeline produces:

| Dataset | Description | Generator |
|---|---|---|
| **Cardholders** | ~50,000 synthetic cardholders with tenure, tier, and segment attributes | Cardholder generator script |
| **Authorizations** | ~5M transactions over 90 days, shaped to the Payments & Fintech industry data model | Authorization generator script |
| **Vendor scores** | Three simulated vendor scores (Network, Consortium, Bureau) with documented biases | Vendor simulation module |
| **Issuer model scores** | Batch-scored by the trained XGBoost champion model | Batch scoring job |
| **Chargebacks** | Derived from approved fraud authorizations (training labels) | Chargeback derivation job |
| **Routing versions** | Initial routing rules per segment | Schema creation job |

**Vendor score biases (illustrative, for demo narrative):**
- Network score: over-penalizes cross-border travel for long-tenure cardholders
- Consortium score: flags freshly linked bank accounts
- Bureau score: flags young accounts (effective for synthetic-identity fraud)

### Regenerating Synthetic Data

To regenerate from scratch (e.g., after a teardown or for a fresh workspace):

```bash
deploy/setup.sh -t {target} -p {profile} --from create_tables
```

This re-runs the full pipeline from table creation onward. The generator is deterministic (seeded), so the same data is produced on each run.

To regenerate only the data without recreating tables:
```bash
databricks bundle run -t {target} -p {profile} generate_history
databricks bundle run -t {target} -p {profile} derive_chargebacks
```

### Live Simulation Jobs

Once deployed, three continuous jobs keep the demo live:

| Job | Schedule | Description |
|---|---|---|
| `feed_simulator` | Continuous (1 req/sec default) | Replays test-window authorizations through the scoring endpoint; appends to the feed events table |
| `segment_metrics_eval` | Every 6 hours | Recomputes false-decline and fraud-catch metrics by segment and source |
| `injector_pick` | On demand / scheduled | Saves the hero authorization the app injects for Beat 1 of the demo |

---

## Running the Application

### Starting the App (Live Mode)

The Databricks App is deployed by the bundle. After `deploy/setup.sh` completes:

1. Navigate to the Databricks Apps section of the workspace.
2. Open the app named by the `app_name` variable (e.g., `fraud-desk-governed` for the `governed` target — illustrative example).
3. The app starts automatically. The first load wakes the SQL warehouse and Lakebase endpoint if cold (up to ~4 minutes).

### Running the App Locally (Mock Mode)

For development or testing without a workspace:

```bash
cd app
FRAUD_DEMO_DATA=mock uv run uvicorn fraud_false_decline_demo.backend.app:app \
  --host 127.0.0.1 --port 8765
```

Then open `http://127.0.0.1:8765` in a browser. Mock mode serves deterministic fixture data and requires no workspace connection.

### Resetting the Demo State

Before a live demo presentation, reset the routing state to the baseline:

```bash
scripts/demo_reset.sh -t {target} -p {profile}
```

Or trigger the reset job from the app's account menu (if configured).

---

## Running Tests

### Unit Tests (No Workspace Required)

```bash
uv run --python 3.12 pytest tests/unit -q
```

### App Tests (No Workspace Required)

```bash
cd app
uv run pytest -q
```

### Frontend Tests

```bash
cd app
bun run test
```

### Gate Tests (Workspace Required)

```bash
uv run --python 3.12 pytest tests/gates -q
```

Gate tests run the gate jobs on the workspace and verify results. Key gates:

| Gate | What It Checks |
|---|---|
| **T1** | End-to-end scoring endpoint p99 latency under 50 concurrent clients |
| **T2** | Every issuer score has TreeSHAP reasons that sum to the model margin |
| **T4** | Issuer model cuts false declines in hero segments by ≥30% at equal or better fraud catch on the held-out test window |
| **T5** | Direct routing writes by the agent SP and app SP are refused by all three governance layers (six refusals) |
| **T7** | No PAN-shaped values in any catalog table or the Lakebase online store |
| **RUNS** | Per-presenter run isolation: co-approver and auditor write refusals, quorum enforcement, live routing untouched |

---

## Teardown

To remove deployed resources:

```bash
# Dry run — prints what would be deleted
deploy/teardown.sh -t {target} -p {profile}

# Execute teardown
deploy/teardown.sh -t {target} -p {profile} --yes
```

**What is removed:** Scratch endpoints, UC models, the bundle (jobs, app, serving endpoint), history schemas (if `protect_history` is set to `false`), and the Lakebase project.

**What is NOT removed automatically:** The UC catalog, the Genie space, MLflow experiments, service principals, and the approvers group. Delete these manually.

> **Note:** History schemas are protected from accidental deletion by default (`protect_history: true`). The teardown script sets this to `false` only when `--yes` is passed.

---

## Architecture Reference

Architecture diagrams are in `docs/architecture/`. Key components:

```
Synthetic Data (Delta Lake / UC)
    ↓
Feature Engineering → Lakebase Online Store
    ↓
XGBoost Training (AI Runtime / Ray) → MLflow UC Registry (@champion)
    ↓
Model Serving Endpoint (4 scores + TreeSHAP per authorization)
    ↓
Feed Simulator → feed_event table
    ↓
Databricks App (FastAPI + React)
    ├── Feed view (live scored authorizations)
    ├── Comparison view (4-source false-decline matrix)
    ├── Proposals view (agent-drafted routing changes)
    │       ↑
    │   Portfolio Agent (LangGraph + Claude via AI Gateway)
    │       reads: UC functions (read-only)
    │       writes: routing_proposal table only
    └── Approval flow (exact digest, four-eyes, UC grants, Lakebase role)
            ↓
        fraud.rule_version (new routing version, approver OBO identity)
            ↓
        Genie space (Ask panel, closing questions)
```

### Governance Layers (Three-Layer Write Protection)

1. **Approval broker** (fins-coworker-kit): exact proposal digest, approver ≠ proposer, TTL-bounded
2. **Unity Catalog MODIFY grant**: only the `fraud-demo-approvers` group; no service principals
3. **Lakebase role**: only the approver's OBO role may upsert the active routing row

---

## Known Limitations

- All vendor scores are simulated with neutral labels. No real network or vendor output is used.
- The data is synthetic; the fraud mix in hero segments is planted to make the pattern visible.
- Features are seeded in batch; the real-time streaming path into Lakebase is staged but not live.
- Model Serving runs in a single region.
- T1 latency (p99 < 288 ms at 50 clients) is met on the `governed` target at `Large` workload size with a 16/16 Lakebase connection pool. Smaller configurations may not meet this threshold.
- A two-person approval expires 5 minutes after the first approval; the first approver must re-approve after expiry.
- SR 11-7 model validation is the bank's responsibility or a partner's — not demonstrated here.