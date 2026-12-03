# Fraud False-Decline Coworker

Card false declines: four score sources, routed by segment. (Bundle name `fraud-false-decline-demo` is the deploy identity and stays.)

Reference build for the Payments & Lending Fraud Prevention sales play. Owner: Spencer Cook (Industry Captain, Payments & Lending).

## Overview

### The problem

Issuers decline good customers. The decline usually comes from a network score plus static rules that over-penalize one kind of customer. An issuer already buys three or four fraud scores, but it can't easily say which source over-declines which customers, so the bias stays in place.

### What the demo shows

1. **The decline.** A long-tenure cardholder's cross-border travel purchase is declined because the network score crossed the threshold. Ground truth says it was a good customer.
2. **The comparison.** The same authorization is scored by four sources on one governed plane: Network score, Consortium score, Bureau score and Issuer model. A matrix shows the false-decline rate by source and segment, with every source held to the same 80% fraud catch. No single source wins everywhere. On the test window the issuer model wins most segments, long-tenure travel included, and the bureau score wins young-account online retail, where synthetic-identity fraud hides. Figures come from `fraud_ops.t4_source_matrix`.
3. **The proposal.** A portfolio agent reads the matrix and proposes a routing change for the segments the network over-declines, with the replayed impact on the test window.
4. **The approval.** A person approves it in the app. The change lands as a new governed routing version, and the next authorization from those segments is recommended for approval under the new version. Databricks returns a score and a recommendation; the issuer's authorization host makes the decision.

Every number on screen comes from a gate table (`ops.*`) or a replay at render time.

### Named data and the outcome

- **Data.** Synthetic authorizations in `transaction.authorization`, cardholders in `cardholder.cardholder_profile`, score events in `fraud.score_event`, routing versions in `fraud.rule_version`, and the source matrix in `fraud_ops.t4_source_matrix`. Nothing is real card data and no PAN is stored.
- **Outcome the gate tests (T4).** On the held-out test window, the issuer model's false-decline rate in the three hero segments is at most 70% of the network score's rate (a 30% cut, `MAX_RATIO` 0.70, Demo PRD Rev 3). Fraud catch is held at the same 80% for every source.
- **Who it is for.** Issuer fraud and decisioning teams that buy several fraud scores and need to see which source over-declines which customers before they change routing.

## Architecture

| Layer | What runs | Code |
|---|---|---|
| Data | Synthetic card authorizations (about 5M, 90 days, 50,000 cardholders) in the shape of the Databricks Payments & Fintech industry data model, plus three model-native extensions. Seeded and reproducible. | `src/schema/`, `src/data/` |
| Score sources | Three simulated vendor scores with documented biases (the network penalizes cross-border travel, the consortium score flags freshly linked bank accounts, the bureau score flags young accounts), plus the issuer model. | `src/common/vendor_sim.py`, `src/data/generator/scores.py` |
| Issuer model | XGBoost trained on Ray, registered in Unity Catalog with a `champion` alias. Trained on the issuer's first-party features only (19). Exact TreeSHAP reasons on every score. | `src/features/`, `src/model/` |
| Scoring | One serverless Model Serving endpoint (`fraud-demo-scoring`). It reads card features, vendor inputs and the active routing row from a Lakebase online store, and returns all four scores, the reasons and a recommendation. | `src/serving/`, `resources/serving.yml`, `resources/lakebase.yml` |
| Gates | Every test is a bundle job that first fails on a planted failure, then passes, and writes `fraud_ops.gate_run`. | `src/gates/`, `tests/gates/` |
| Live jobs | `feed_simulator` plays the auth host: it replays test-window authorizations through the endpoint and appends each request, response and context to `fraud_ops.feed_event`. `segment_metrics_eval` builds `fraud.segment_metrics` every 6 hours. `injector_pick` saves the hero authorization the app injects, with its response under today's routing. | `src/sim/`, `src/eval/`, `resources/jobs_live.yml` |
| App | Databricks App `fraud-desk-governed` on the `governed` target (`fraud-ffd-ui` on `disputes`; apx: FastAPI and React) in live mode. The feed, the four-source comparison, the agent's proposal and the approval. Screen reads run as the signed-in user (OBO). Approval goes through the fins-coworker-kit broker, which needs an exact approval record. | `app/`, `resources/app.yml` |
| Portfolio agent | LangGraph on the fins-coworker-kit graph, run as its own service principal by job `portfolio_agent` (every 15 minutes, plus Run now in the app). It reads the matrix through three read-only UC functions, calls Claude through AI Gateway, and appends a proposal to `fraud_ops.routing_proposal`. It has no write tool. | `src/agent/`, `resources/jobs_agent.yml` |
| Genie | G1: an Ask panel on the comparison and detail screens. It calls the Genie Conversation API as the signed-in user. G2 (explain this decline) and G3 (analyst chat, three read-only tools) are built and wait to merge. | `app/`, branch `g2-genie` |

Unity Catalog holds the demo in seven domain schemas (transaction, cardholder, fraud, dispute, idm_ext, and Fraud's own tile schemas fraud_ops and fraud_ml), so every table keeps the schema its domain gives it. go/fins-demo normally gives each demo one schema in its vertical catalog (here `bank_pmt`). This demo is an approved exception: it runs in its own catalog, `fins_governed_bank`, because the agent and the app must be refused writes, and in `bank_pmt` the FINS platform roles hold write on every table (see "The governed target" below). The earlier one-schema build (`bank_pmt.fraud_false_decline_desk`, made by `scripts/collapse_schemas.py`) is retired; this is the seven-schema build again (`scripts/spread_schemas.py`, the inverse of the collapse). Deployment is one Declarative Automation Bundle (`databricks.yml`) with one target per workspace. The main target is `governed` (fins_governed_bank in fevm-fins-demo, app `fraud-desk-governed`), which is where the demo runs. `disputes` (fevm-disputes-demo) is the earlier home, the seven-schema build this branch came from. `demo` is the old workspace's target and retires when that workspace expires (BUILD-SPEC D14).

Diagrams of the as-built system are in [`docs/architecture/`](docs/architecture/README.md). They show the seven-domain build (`ops`, `fraud`, `ml`, ...), which `governed` deploys. On `fins` those domains are one schema.

### Governance

A routing change is the one write that matters, so it is guarded three ways.

Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three.

- The approver writes the new `fraud.rule_version` rows and the audit rows on their own OBO token.
- The app SP and the agent SP hold no write on either path. The app SP reads what the attestor and the retry need.
- The grants are versioned files: `src/schema/grants/gate2_grants.sql` (UC) and `src/schema/grants/gate2_lakebase_grants.sql` (Lakebase). Job `apply_grants_gate2` applies them and checks for drift.
- Group members could still write `fraud.rule_version` outside the app. That is named as a limit, not fixed here.
- In the retired one-schema build on `bank_pmt` the UC layer was: only approvers, plus the demo platform's admins. The FINS platform roles (`role.fe-industry-contributors-fins`, `role.fe-industry-leads-fins`) hold write on every `bank_pmt` table through the catalog, and a table owner cannot revoke an inherited grant. The grants file declares them, so the drift check still fails on any demo principal that gains MODIFY. Members of those roles are not valid auditors here: their auditor write is accepted by UC (the app reports it as a grant defect; the insert writes no row). The broker and Lakebase layers are unchanged. Account users also hold EXECUTE catalog-wide, so any account user can call the fraud-chat and fraud-agent services directly; the app and the agent call them as their own service principals, and every call lands in the services' inference tables. T1 (scoring e2e p99 under 288 ms at 50 clients) is not met on this workspace: 292 to 349 ms at Large, a 16/16 pool and 8 Lakebase CU, with server p99 165 to 198 ms. The per-replica pool is the limit, and the Lakebase pooled host that would lift it refuses OAuth, while the scorer signs in as its service principal over OAuth; the one-identity model is kept, so this is a stated trade-off.

## Setup

### Prerequisites

- Databricks CLI 1.21 or later, with a profile for the target workspace.
- A workspace with Unity Catalog, serverless compute, serverless Model Serving, Lakebase Autoscaling and AI Runtime (GPU) for training. Classic compute (DBR 19.9 ML, Ray) is needed only by the retiring `demo` target.
- The scoring service principal and its secret scope: the endpoint reads Lakebase as that principal through OAuth machine-to-machine, with read-only grants.
- Python 3.12 and `uv` for local tests.
- Workspace-specific values, none of them in the repo. The `dev` target lists each one as a `REPLACE-WITH-...` placeholder in `databricks.yml`. Set the real values with `BUNDLE_VAR_<name>` or in `.databricks/bundle/dev/variable-overrides.json` (gitignored):

```json
{
  "workspace_host": "https://<your-workspace>.cloud.databricks.com",
  "lakebase_host": "<lakebase production endpoint host>",
  "sql_warehouse_id": "<serverless SQL warehouse id>",
  "scoring_sp_application_id": "<application id of the scoring service principal>",
  "agent_sp_application_id": "<application id of the agent service principal>",
  "app_sp_application_id": "<application id of the app service principal>",
  "genie_space_id": "<genie space id>",
  "lakebase_owner_role": "<lakebase role that owns database fraud_online>"
}
```

Principals, the approvers group, the Lakebase role, the catalog and the Genie space are created by hand. `MANUAL_DEPLOY.md` lists them. `setup.sh` stops before it deploys if a principal id or the Lakebase role is still empty.

### Targets

| Target | Use |
|---|---|
| `dev` | A fresh serverless workspace or a fork. Development mode, no UC schemas of its own: create the schemas and the scratch volume first (`setup.sh` checks). Placeholders stop `setup.sh` before deploy. |
| `governed` | **Main target.** fins_governed_bank (fevm-fins-demo): the owner's own catalog, where no platform role holds a grant. Creates the seven schemas, the scratch volume in `fraud_ops`, and the app `fraud-desk-governed`. See "The governed target" below. |
| `disputes` | The earlier home (fevm-disputes-demo). Owns every UC schema and the scratch volume. |
| `demo` | The old classic-compute workspace. Retires with that workspace. It owns no UC objects. |

Check the bundle without deploying: `databricks bundle validate -t dev -p <profile>`.

### The governed target

go/fins-demo was set up for demos that only read data. Coworker demos are different: the agent changes things, and the demo proves who is allowed to. In bank_pmt, everyone who builds FINS demos (the FINS leads and contributors roles) can write to every table, and no demo owner can turn that off. So when the demo shows someone being refused, that isn't true for anyone in those roles. A customer wouldn't run that way.

So `governed` deploys the demo to `fins_governed_bank`, a catalog the owner created and owns in fevm-fins-demo. Nothing there is granted to a platform role. The grants in `src/schema/grants/` go only to the bank's groups and service principals: `fraud-demo-approvers` (the only MODIFY on `fraud.rule_version`), `fraud-demo-readers`, `fraud-demo-auditors` (SELECT only), the agent SP and the app SP. The app opens for the three demo groups only.

Before the first deploy the target needs values that do not exist yet. They are in `.databricks/bundle/governed/variable-overrides.json` (gitignored), set to `pending-first-deploy` (`lakebase_host`), `pending-genie` (`genie_space_id`) and `pending-app` (`app_sp_application_id`). Fill them after the first deploy, in that order: the app's service principal, then the Lakebase host, then the Genie space (`src/genie/apply_space.py --create`).

### Install

Run every command from the repo root. `<target>` is `governed` (the main target), `fins`, `disputes`, `demo` or `dev` (see Targets above). `<profile>` is the CLI profile for that workspace.

1. **Prerequisites.** Databricks CLI 1.21 or later on `PATH`. A profile for the workspace: `databricks auth login --host <workspace-url> --profile <profile>`. Python 3.12 and `uv`. The workspace features listed under Prerequisites above.
2. **Create what the bundle does not.** Follow "Before the first deploy" in [`MANUAL_DEPLOY.md`](MANUAL_DEPLOY.md): the catalog, the scoring and agent service principals, the approvers group, the Lakebase owner role, the SQL warehouse, and the Kafka secret scope if you run that proof. Their values go into the target's variables.
3. **Set the workspace variables.** For `dev`, save the JSON under Prerequisites as `.databricks/bundle/dev/variable-overrides.json`, or set each value as `BUNDLE_VAR_<name>`. `dev` refuses to deploy while a `REPLACE-WITH-...` placeholder is left.
4. **Validate.** `databricks bundle validate -t <target> -p <profile>`. Nothing is deployed. The `demo_reset` permissions warning in `MANUAL_DEPLOY.md` is expected.
5. **Deploy and run the setup jobs.** `deploy/setup.sh -t <target> -p <profile> [--from STEP] [--scoring-version N]` (it starts the SQL warehouse before each app deploy, so a cold warehouse does not fail the app's startup). `demo` runs the classic sequence: validate, deploy, then `create_tables`, `generate_history`, `build_features_and_train` and `seed_online_store`. `governed`, `fins`, `disputes` and `dev` run the serverless sequence: `create_tables`, `generate_history`, `derive_chargebacks`, `seed_online_store`, `build_training_features`, `sync_replay_features`, `train_xgb_airuntime` (AI Runtime), `batch_score_champion`, `segment_metrics_eval`, `log_scoring_model`, `create_functions`, `log_portfolio_agent`, `configure_gateway`, `apply_grants_gate2`. Three steps need a person, and the script stops at each one with the command to run: the schemas on `dev`, the first `@champion` on the issuer model (the trainer registers a version without an alias), and the serving version (after `log_scoring_model`, redeploy with the version the script prints, then `--from service_version`). Resume with `--from STEP`. Every step is safe to re-run, but a re-run of `train_xgb_airuntime` adds a model version, so resume past it instead.
6. **Apply the grants and the Genie space.** `databricks bundle run -t <target> -p <profile> apply_grants_gate2` applies the UC and Lakebase grants. Then `uv run python src/genie/apply_space.py --profile <profile> --catalog <catalog> --catalog-guard <catalog>`, where `<catalog>` is the `catalog` variable (default `fraud_false_decline_demo_catalog`). The caller needs CAN EDIT on the space, and its id must match `genie_space_id`.
7. **Verify.** Run `uv sync` once, so `.venv` exists, then `FRAUD_DEMO_TARGET=<target> FRAUD_DEMO_PROFILE=<profile> scripts/preflight.sh`. Without those two variables the script checks the `disputes` target with the `disputes-demo` profile. The check is read-only. It prints PASS or FAIL for each beat and exits non-zero on any FAIL. `--expect-sha` defaults to the commit you have checked out, so a deploy from another commit fails on purpose. `--skip-grants` skips the grants check (a serverless run, several minutes), `--skip-genie` skips the Genie check, and `--wait-feed SECONDS` waits for the first 60 feed rows. The gate results are in `fraud_ops.gate_run`.
8. **Tear down (optional).** Run `deploy/teardown.sh -t <target> -p <profile>` first. It is a dry run. Add `--yes` to delete. What it removes and what it keeps is under [Teardown](#teardown).

### Teardown

```bash
deploy/teardown.sh -t <target> -p <profile>          # dry run: prints what it would delete
deploy/teardown.sh -t <target> -p <profile> --yes    # deletes
```

It removes leftover gate scratch endpoints, the two UC models, and the bundle, including the history schemas and the Lakebase project, which are protected from accidental destroy. The UC schemas belong to the `disputes` state, so tear down that target to remove them. The catalog stays. The Genie space and the MLflow experiments are not removed; delete them by hand.

### Enablement

- Pitch deck: https://docs.google.com/presentation/d/1wtkz3DUXBSpFvKwWQPB_dNCZXzeIY8IQ-rtr4Lam82A/edit
- Databricks assets: in live mode the account menu (top right) lists the Genie space, scoring endpoint, catalog, SQL warehouse, Lakebase project and jobs the demo runs on, as links built on the workspace the app runs in.
- Usage reporting: the app reports screen views with dbdemos-tracker (demo id `fins-fraud-coworker`): the workspace id, the demo id, the page path, and a SHA-256 hash of an @databricks.com viewer's email (other viewers send no email). Set the bundle variable `usage_tracking` to `off` to send nothing.
- Demo video: [docs/video/fraud-demo-walkthrough-2026-11-17.mp4](docs/video/fraud-demo-walkthrough-2026-11-17.mp4) (about 3 minutes, captioned, no audio; recorded 2026-11-17 on the live governed build). It walks every beat up to the approval; the captions say what Approve does.
- Demo script: the run of show and its captions are in `scripts/video_captions.yml`; the presenter's talk track and rehearsal notes are in the field kit, which the owner keeps outside this repo.

## Usage

### Tests

```bash
uv run --python 3.12 pytest tests/unit -q     # local, no workspace
uv run --python 3.12 pytest tests/gates -q    # runs the gate jobs on the workspace
```

| Gate | Checks |
|---|---|
| T1 | End-to-end p99 latency of the scoring call under 50 ms at 50 concurrent clients |
| T2 | Every issuer score has TreeSHAP reasons that add up to the model margin |
| T4 | On the held-out test window, the issuer model cuts false declines in the three hero segments by at least 30% (`MAX_RATIO` 0.70) at equal or better fraud catch. The four-source matrix has at least one segment won by another source. Each row records `holdout_status`. |
| T5 | A direct routing write by the agent SP or the app SP is refused by every layer (six refusals), and nothing changes |
| T7 | No PAN-shaped values in any table |
| RUNS | On a run's branch another presenter's and a joined auditor's routing writes are refused, one approval is refused while a co-approver holds the hat, and live routing is untouched |

### Status

The demo runs on the `governed` target: the governed bank build in `fins_governed_bank`, in the FINS demo workspace (fevm-fins-demo).

Live there:

- The coworker shell, built on the fins-coworker-kit.
- Four-eyes approval and budgets.
- Per-analyst memory.
- Join a run from a list, with no run ID to type.
- Write protection: direct writes to routing are refused by the approval broker, the UC grants and the Lakebase role.

Optional and off: teams by segment.

Read results from `fraud_ops.gate_run`, not from this file.

## Limits, stated plainly

- All vendor scores are simulated and shown with neutral labels. Nothing here is real network or vendor output.
- The data is synthetic and contains no PANs. The fraud mix in the hero segments is planted to make the pattern visible; on a customer's data, a score bake-off measures it.
- Features are seeded in batch until the real-time path (Spark Real-Time Mode into Lakebase) lands. The screens say so.
- Model Serving runs in a single region.
- Joining a run needs the readers or approvers group's grant on `fraud_ops.run_join_request`. The auditors group holds read only (CS-10), so an auditor-only account cannot join.
- A two-person change needs its second approval within 5 minutes of the first. After that, the first person approves again.
- On a run's branch the hats are Postgres grants. The two-person rule is the app's approval path: the kit broker, its execute_quorum and the stored quorum lock. The owner and a co-approver can both write that branch directly, outside the app, so the rule holds only for changes made through the app. Live routing is never touched. The RUNS gate's co-approver probe is the app SP's role, on the gate's own branch only.
- Share a join link only with the intended co-approver. While eligibility is open (`coworker_eligibility_group` empty), any workspace user with the link can join in any hat.
- Lakebase Autoscaling isn't PCI-live yet; the data here is non-PAN.
- SR 11-7 model validation is the bank's job or a partner's.
- License: the Databricks License in `LICENSE`.

## Design credit

The architecture pattern (simulator, Model Serving, Lakebase speed layer, explain agent, FastAPI and React app) comes from Ed Bullen's EMEA bank-fraud demo, built with Peter Stern for the FS demo catalog. This repo rebuilds that pattern on card authorizations and adds the issuer layer. No code was copied.
