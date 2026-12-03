# PRD: Gate 2, fraud false-decline demo (live app, agent, approval)

**Version**: 1.0 | **Status**: Draft | **Date**: 2026-10-20 | **Slug**: gate2

## Notes for the loop (read first)

- **Two phases, because gate 1 is still open.** Gate 1 runs on branch `gate-1` in `~/fraud-false-decline-demo` (HEAD `95be376` on 2026-10-20; endpoint `fraud-demo-scoring` serving `fraud_scoring_service` v2; R3 resolved; AC-4 to AC-24 still open, T4 knob iteration 1 in flight).
  - **Phase A (now, worktree `~/fraud-false-decline-demo-app`, branch `gate-2-app`).** Touch only `app/`, `prd_gate2.md` and the state files. Build against the gate 1 Interface with fakes: AC-2, AC-3, AC-14 and the vitest parts of AC-21 and AC-25. No workspace calls.
  - **Phase B (after gate 1 merges to main).** Branch `gate-2` from main, merge `gate-2-app` into it, then do the root bundle, UC, Lakebase, jobs, agent and deploy work. Every other AC is Phase B.
- **Never deploy from `app/`.** `app/databricks.yml` is a separate apx bundle with the same bundle name and root path as the root bundle. Deploying it would delete gate 1's jobs and the scoring endpoint (gate 1 Discoveries, HAZARD). FR-1 folds the app into the root bundle and deletes that file.
- **Three human decisions gate Phase B** (see Open Questions Q2, Q3, Q5). Do not create a principal, a group or a secret, and do not change AI Gateway in a way that needs a token, until Spencer says yes.
  - Q2: the agent's own service principal.
  - Q3: the D13 approvers group and who is in it.
  - Q5: the AI Gateway path.
- The chrome-devtools walkthrough of beats 1 to 4 on the live app belongs to the parent session, not this loop.
- Use the R3 scoring principal from `prd_gate1.md` parent notes as is (`fraud-demo-scoring-sp`, application id `<sp-id>`). Do not reuse it for the agent or the app.

## Summary

Gate 2 takes the four hero beats (DEMO-PRD §4) from the mock to live data, on F6 to F9.

- **F6.** The app on live data: the same apx app and the same response contract, with `FRAUD_DEMO_DATA=live`.
- **F7.** A scheduled MLflow evaluation job writes `fraud.segment_metrics`: false-decline rate (FDR), fraud catch and approval rate, by source by segment, on labeled outcomes.
- **F8.** A portfolio agent on LangGraph, logged as an MLflow ResponsesAgent. It calls models through two AI Gateway tiers and has three read-only UC function tools. It drafts one routing proposal with a replayed impact.
- **F9.** Approval in the app through the vendored fins-coworker-kit `ExactApprovalBroker`. An approval writes routing version N+1 to UC `fraud.rule_version` and to the Lakebase active row, and the endpoint picks it up through its 2-second cache. A UC grant limits `MODIFY` on `fraud.rule_version` to an approvers group. The approver writes both rows under their own OBO identity, and no service principal is in the approvers group (amended 2026-10-22).

Two gate tests carry the gate, and each fails on a planted failure first:

- **T5.** A direct routing write from the agent's own principal is refused by the broker and by the UC grant, and the app shows both refusals.
- **T4 live.** The numbers on the comparison and proposal screens trace to `ops.t4_offline_result` within rounding.

The app deploys as a Databricks App from the root bundle, target `disputes` (D14 amendment: one bundle target per workspace), with every grant in versioned IaC.

## Background

**The app shell (branch `gate-2-app`, `prd_app_shell.md`).** AC-1, AC-2, AC-3, AC-5 and AC-6 pass on mock. AC-4 (the walkthrough) is with the parent.

- `app/src/fraud_false_decline_demo/backend/datasource.py` defines the `DataSource` ABC with nine methods: `feed`, `start_feed`, `stop_feed`, `authorization`, `comparison`, `proposals`, `approve`, `write_routing`, `routing`.
  - `MockDataSource` serves the fixtures.
  - `LiveDataSource` raises `NotImplementedError` naming gate 1.
  - `MockApprovalBroker` is marked `KIT_SEAM`. It records approvals against a 16-hex `proposal_hash`, spends each approval once, and refuses an approval-less write.
- `backend/contract.py` mirrors the gate 1 Interface with `extra="forbid"`. It accepts both nested and JSON-string `scores`, `inhouse_reasons` and `timing_ms` (gate 1 R7).
- `backend/routing.py` ports gate 1's segment and routing semantics. It covers `decide`, `rules_fired`, `HERO_SEGMENTS = (T3OXTRV, T3MXTRV)` and response codes `00`/`01`/`59`.
- `backend/models.py` has `SegmentMetric`, `Replay`, `ProposalOut`, `TrailRow`, `Approval`, `ApproveIn(proposal_hash)`, `RoutingWriteIn(proposal_id, approval_id)` and the others. Their field names are the live contract.
- `backend/router.py` serves the routes from `prd_app_shell.md` FR-3, plus `/api/me` and `/api/routing`.
  - The approver comes from the forwarded user headers.
  - An approval-less `POST /api/routing` returns 403 `{"error":"approval_required"}`.
- `ui/routes/proposals.tsx` already has the "Try the write without an approval" path rendering a `HaltBanner`.
- The mock fixtures already name the live sources in the trail: `fraud.segment_metrics` and `fraud.replay_routing`. The comparison window reads "the last 15 days".

**Gate 1 (branch `gate-1`).** The pieces gate 2 builds on:

- The UC history in `fraud_false_decline_demo_catalog`, with views `idm_ext.v_authorization_enriched` and `idm_ext.v_score_wide`.
- Routing version 1 in `fraud.rule_version` and in Lakebase `routing.segment_routing_active` (73 rows: 72 segments plus the fallback).
- The endpoint `fraud-demo-scoring` with its 2-second routing cache (gate 1 AC-14).
- `ops.gate_run` with the plant-first pattern.
- `ops.t4_offline_result`. It has a `scope` column (`hero` or a `segment_code`), a `split` column (`validation` or `test`), `n_good`, `n_fraud`, `fdr_baseline`, `fdr_inhouse`, `catch_baseline`, `catch_inhouse`, `t_star`, `relative_reduction`, `ci_low`, `ci_high` and `passed`. The per-segment rows are the test window at the hero `t*`.
- Gate 1 Discoveries that matter here:
  - Jobs that need a data-plane token use `auth_type="runtime-oauth"`.
  - The Lakebase role for the scoring SP grants `SELECT` on existing tables only, so a recreated table loses the grant.
  - The baseline decision equals `authorization.fraud_score` (network DI plus static rules) against routing v1. AC-6 proves it equals `auth_status`.
  - `DBR 19` `spark_python_task` jobs raise `SystemExit` only on failure.
  - Never commit while a gate pytest runs. Gate rows assert `git_sha == HEAD`.

**The kit pattern (`~/pnl/agentic-disputes`).**

- `app/vendor/fins_coworker_kit-1.1.0-py3-none-any.whl` is pinned by `app/vendor/fins-coworker-kit.lock.json`:
  - `sha256 47daf0a499fb9a9ae0ce2f2a68a51f932ff9646041c26899c9532bd9472a620e`.
  - Source `databricks-field-eng/fins-coworker-kit` at `046fa7a758208ff3c2b08764fa86cff848d6d447`.
  - Import namespace `fins_coworker`.
  - `app/requirements.txt` references `./vendor/<wheel>`.
- `services/governed_actions.py` builds `ExactApprovalBroker(registry, attestor, authorizer, executor, dispatcher)`.
  - `propose(...)` attests the proposer and needs `Capability.INVESTIGATE`.
  - `approve(proposal, identity=...)` refuses when the approver's subject equals the proposer's, and needs `Capability.APPROVE`.
  - `execute(proposal, approval, identity=...)` requires the execution identity to equal the approver. It runs `claim_approval` and `complete_approval` inside one durable transaction, then calls the sealed `GovernedToolDispatcher.dispatch`.
- `services/case_state_adapter.py`:
  - `claim_approval` inserts the proposal digest, approval digest and idempotency key into `coworker_approval_claims` with `ON CONFLICT DO NOTHING`, and succeeds only if all three are new.
  - `complete_approval` writes one `coworker_approval_executions` row (digests, proposer and approver subjects, `executed_at`, `result_digest`).
- Disputes uses a fixed, registry-bound agent proposer identity. The authorizer gives the agent `INVESTIGATE` only and the human `APPROVE` only, with a group check.
- Disputes uses `langgraph-checkpoint-postgres` `PostgresSaver`, built fresh per run with a fresh Lakebase token (`services/case_checkpointer.py`).

**The problem this gate solves.** The four beats are real only on mock. Nothing on screen yet comes from the governed plane, no agent exists, and the approval gate is a mock broker. T5 is part of the product and does not loosen (BUILD-SPEC §5). Without it, beat 4 is a claim, not a demonstration.

## Research Inputs

Consulted on 2026-10-20, read-only. Nothing was run against the workspace.

| Source | Why | What it confirmed |
|---|---|---|
| `_prd_brief_gate2.md`, `docs/DEMO-PRD.md` Rev 2, `docs/BUILD-SPEC.md` §4 | Scope, beats, D1 to D16 | Scope and constraints as written. D3, D4, D5, D6, D10, D12, D13 and D14 bind this gate and are not re-decided. |
| `_ref_prd_gate1.md` | Interface, `ops.gate_run`, plants, parent notes | Interface field names, the plant-first rule (same git SHA, plant row before pass row), the R3 principal and secret scope, and the endpoint env names. |
| `~/fraud-false-decline-demo/_relentless_state.md` Discoveries | Gate 1 realities | `runtime-oauth` in jobs, the bundle-collision hazard from `app/`, grants lost on table recreate, T4 swap plant tolerance |
| `~/fraud-false-decline-demo/src/schema/ddl/ops.sql`, `src/gates/t4_offline_eval.py` | T4 live source | The `ops.t4_offline_result` columns above. Per-segment rows are written for the test split at the hero `t*`. |
| `prd_app_shell.md`, `app/` code | Current seam | DataSource methods, `KIT_SEAM`, models and routes, and the existing T5 UI path |
| agentic-disputes `app/vendor/*`, `services/governed_actions.py`, `services/case_state_adapter.py`, the wheel's `fins_coworker/approvals.py` (inspected in a temp dir, not installed) | Broker contract | The broker API and refusals listed in Background. `exact_proposal_digest` covers case, version, effect, evidence refs, expiry, idempotency key, payload, proposer, registry digest, capability, scope and tool name. |
| agentic-disputes `databricks.yml`, `deploy/endpoints.py`, `deploy/app.py` | Gateway tiers and OBO scopes | Disputes puts AI Gateway (usage tracking, inference tables, rate limits per SP) on its own wrapper serving endpoints. The fast-tier wrapper reads a gateway PAT from a secret. OBO scopes are set with `apps.update(user_api_scopes=...)`. |
| `pnl/plays/fraud-prevention/demo-script-draft.md` | Beat 3 and 4 copy | Rail labels: THE PATTERN, THE CHANGE, REPLAY, LAST N DAYS, BEFORE YOU APPROVE, APPROVED, THE TRAIL and REVENUE KEPT. Also "Drafted for your review. Nothing changes until a person approves." The numbers are placeholders until the replay runs. |
| agentic-disputes `docs/voice-handoff/01-VOICE-STANDARD.md` | Voice | The case surface states and does not narrate: no first person on the card. Sentence case. The kill list (no product names on desk surfaces; "drafted for your review" in place of naming the agent). |
| skill `databricks-apps` (`references/platform-guide.md`, `SKILL.md`) | OBO, resources | User token header `x-forwarded-access-token`. OBO scopes declared as `user_api_scopes` (for example `sql`). App resources: `sql_warehouse` gives `CAN_USE`, `serving_endpoint` gives `CAN_QUERY`, and `postgres` (branch plus database) gives `CAN_CONNECT_AND_CREATE`. `app.yaml` `env` uses `valueFrom: <resource key>`. **Not confirmed:** how to read the app SP's client id in a bundle. |
| skill `databricks-unity-catalog` (`references/1-access-control.md`) | D13 grant | A table owner implicitly has all privileges, and `ALL PRIVILEGES` on a catalog or schema implies `MODIFY` on its tables. Check with `SHOW GRANTS` or `information_schema.table_privileges` (`inherited_from`). **Not confirmed:** UC Python function sandbox limits and the `EXECUTE` details. |
| skill `databricks-dabs` (`references/bundle-structure.md`) | Grants in IaC | Bundle `grants` are confirmed for volumes only. Table grants go through SQL `GRANT` in a job task. |
| skill `databricks-ml-training` (`references/genai-agents.md`, reached from `databricks-agent-bricks`) | Agent packaging | `mlflow.pyfunc.ResponsesAgent`, models-from-code `log_model(python_model="agent.py", resources=[...])` with `DatabricksServingEndpoint` and `DatabricksFunction`, and `UCFunctionToolkit` from `databricks_langchain`. **Not confirmed:** a Lakebase checkpointer class, and AI Gateway features on pay-per-token endpoints. |
| skill `databricks-mlflow-evaluation` (`references/CRITICAL-interfaces.md`) | F7 and copy eval | `mlflow.genai.evaluate` with `@scorer` custom code scorers is the GenAI path, so it is used for the proposal copy. **Not confirmed:** classical `mlflow.models.evaluate` for per-segment FDR. So F7 computes metrics in Spark and logs them to an MLflow run (FR-5). |
| skill `databricks-lakebase` (`references/connectivity.md`) | App and job credentials | `w.postgres.generate_database_credential(endpoint=...)`. Tokens last 1 hour; refresh off the request path. **Not confirmed:** SP role creation details (gate 1 used bundle `postgres_roles`, which works). |

**Not confirmed by any skill, so each becomes a Phase B spike before its FR** (FR-0):

- S1: AI Gateway on the pay-per-token endpoints.
- S2: The app `postgres` resource on an Autoscaling project.
- S3: Job `run_as` a service principal.
- S4: `PostgresSaver` on Lakebase Autoscaling with an OAuth token.
- S5: Replay function latency.

## Goals

- G1: With `FRAUD_DEMO_DATA=live`, the deployed app serves all four screens from live sources. The API JSON schema is byte-identical to mock for every existing route; the only additions are new routes.
- G2: `fraud.segment_metrics` holds 72 segments x 4 sources plus a hero-cohort scope on the T4 test window, refreshed on a schedule. Each refresh is one MLflow run whose id is on every row.
- G3: The agent drafts one proposal from real F7 metrics and the replay.
  - The card states the change and its evidence in no first person, and passes the copy scorers 100%.
  - Every number on the card equals the replay output.
  - The trail shows the agent's own principal.
- G4: Approval writes routing version N+1: new UC `fraud.rule_version` rows with the approver's identity, and the Lakebase active rows. The first hero-segment score after 2.5 seconds from commit carries N+1.
- G5: T5 passes only with all six refusals. The agent SP and the app SP each try a direct write against all three layers: the broker, the UC grant and the Lakebase role. Nothing changes in UC or Lakebase. The app shows the refusals. Each layer's plant makes the gate fail first.
- G6: T4 live passes. FDR and catch on screen equal `ops.t4_offline_result` to 4 decimal places, and the card's net good declines avoided equals the count derived from it exactly. The plant fails first.
- G7: The app deploys from the root bundle, live target `disputes`. One bundle target per workspace; disputes is the live target; demo retires at the old workspace's expiry (D14 amendment). The app SP's and agent SP's effective grants equal the IaC files exactly.

## Non-Goals

- F4 and T6 (RTM and Kafka). That is a separate PRD. The feed simulator scores through the endpoint and writes no Kafka.
- F10 beyond the agent's replay function. F11 (the fast tier is configured and used by triage, but explanations are gate 3). F12 fresh-workspace deploy. T3 and T8.
- The browser walkthrough of beats 1 to 4 (the parent session).
- Any change to the gate 1 Interface, the gate 1 tables' columns, the segment definitions or the T4 definition.
- Re-deciding D1 to D16.
- An agent write tool of any kind. The agent never holds `MODIFY` on `fraud.rule_version` and never has a Lakebase write grant on `routing`.
- Approval by the approver's own OBO write (D13 rejected it).
- Production hardening (the customer-safe bar, DEMO-PRD §7).

## Requirements

### Functional

- **FR-0 Spikes (Phase B, before the FR each one unblocks; results go into Discoveries).**
  - S1: Can `serving_endpoints.put_ai_gateway` set usage tracking, an inference table in `ops` and per-SP rate limits on `databricks-claude-sonnet-5-5` and `databricks-claude-haiku-5-5` without a token secret? Do request tags (`usage_context`) appear in `system.serving.endpoint_usage`? If not: escalate (Q5).
  - S2: Does the app `postgres` resource bind to project `fraud-demo-online`, branch `production`, database `fraud_online`, and does it create a role for the app SP?
  - S3: Can a bundle job `run_as` the agent SP (after Q2) start and mint a data-plane token with `runtime-oauth`?
  - S4: Does a fresh `PostgresSaver` per run, on a token from `generate_database_credential`, create its tables in schema `agent` and resume a thread across two job runs?
  - S5: Does `fraud.replay_routing` over the test window for 3 segments return in 10 seconds or less on the bundle's SQL warehouse?
- **FR-1 Bundle consolidation (D14).** Add the app to the root bundle as `resources/app.yml` and delete `app/databricks.yml`.
  - App name `fraud-false-decline-demo`, `source_code_path` the apx build output.
  - `user_api_scopes`: `sql`, `catalog.catalogs:read`, `catalog.schemas:read`, `catalog.tables:read`.
  - Resources:
    - The SQL warehouse (`CAN_USE`).
    - `fraud-demo-scoring` (`CAN_QUERY`).
    - Jobs `feed_simulator`, `portfolio_agent` and `gate_t5` (`CAN_MANAGE_RUN`).
    - Lakebase `postgres` on `fraud_online` (`CAN_CONNECT_AND_CREATE`).
  - New bundle variables: `sql_warehouse_id`, `app_name`, `agent_sp_application_id`, `approvers_group`, `llm_heavy_endpoint` (default `databricks-claude-sonnet-5-5`), `llm_fast_endpoint` (default `databricks-claude-haiku-5-5`), `agent_schedule_pause_status` (default `UNPAUSED`), `feed_tps` (default 1.0), `feed_hero_every` (default 15).
  - One target per workspace (D14 amendment): `disputes` is live; `demo` is the frozen fallback for the old workspace and retires with it.
- **FR-2 LiveDataSource (F6).** Implement all nine `DataSource` methods in `backend/datasource.py`, behind the same Pydantic models. There is no fallback to mock, ever.
  - Startup probes three things and fails fast, naming the first missing one: the warehouse answers `SELECT 1` as the app SP, the endpoint is `READY`, and the Lakebase routing read returns 73 rows.
  - The method mapping is in Design, LiveDataSource mapping.
- **FR-3 OBO reads (D3).** The feed, detail, comparison and proposal reads go through the SQL warehouse with the calling user's `x-forwarded-access-token`, using the kit's OBO identity (`fins_coworker.identity.OBOIdentity`).
  - The app SP writes nothing on the routing path (amended 2026-10-22). It is used for the Lakebase routing read, the broker's approval-state claims, the attestor's and the dispatcher's ledger reads, the scoring endpoint call, the injector, and job triggers. Its grants are in `src/schema/grants/gate2_grants.sql` and `src/schema/grants/gate2_lakebase_grants.sql`.
  - A request without a user token gets 401 `{"error":"user_identity_required"}` in live mode.
  - The token is never logged or stored.
- **FR-4 Feed simulator (D10, F4 half excluded).** A bundle job `feed_simulator` plays the auth host and replays test-window authorizations in time order through `fraud-demo-scoring`.
  - Rate: `feed_tps`. Every `feed_hero_every`-th request is a hero-cohort good authorization, so beat 4 has a cohort item within 15 seconds.
  - It appends each request, response and context (from `v_authorization_enriched` and `auth_ground_truth`) to `ops.feed_event` in micro-batches of 2 seconds or less.
  - The app's `start_feed` and `stop_feed` start and cancel the job run through the Jobs API.
  - It runs as the bundle deployer (Q6). No Kafka.
  - **Next-authorization injector (Genie S7, Spencer 2026-10-20).** Route `POST /api/feed/inject-next` (MockDataSource and LiveDataSource) sends one scripted hero-cohort authorization through `fraud-demo-scoring` on cue and appends it to `ops.feed_event` with `injected = true`. The record is a recorded test-window hero-cohort good authorization that routing version 1 declined and picked by its LIVE response (Genie S17): kept only if the endpoint at version N returns `recommendation = decline` and the live issuer score is below t*, so it flips at N+1. The request, both live responses and the pick query are stored in `ops.injector_pick`, and the pick is rechecked in the day-of health check, so rehearsal and the call use the same record. The response is the endpoint's real response; the app never predicts it. Beat 4 copy (Genie S10): rail THE NEXT ONE, "One more authorization from the same segments, sent on cue. Issuer model {score}. Routing version {N}: decline. Version {N+1}: approve." Title: "You approve. The next one is recommended for approval." The reveal toggle shows "Scripted authorization, scored live by the endpoint". This path needs no Kafka and no running feed job.
- **FR-5 F7 segment metrics job (D15).** Bundle job `segment_metrics_eval` (`src/eval/segment_metrics.py`), scheduled every 6 hours and runnable on demand.
  - It computes per segment, per source on the T4 test window, with the decision rules in Design, Data model, and writes `fraud.segment_metrics`.
  - It logs one MLflow run per refresh: metrics named `<source>.<segment>.fdr|catch|approval_rate`, plus the table as an artifact. Every row carries `mlflow_run_id` and the `t4_run_id` that supplied `t*`.
  - The app's `comparison()` reads the latest `metrics_run_id`.
- **FR-6 UC function tools (D4).** Three functions in schema `fraud`, created by `src/schema/create_functions.py` from versioned files. All are read-only by construction (SQL table functions and a pure Python function).
  - `fraud.read_segment_metrics`
  - `fraud.replay_routing`
  - `fraud.draft_routing_proposal`
  - Signatures are in Design, Interfaces. `EXECUTE` goes to the agent SP; there are no other grants.
  - `src/agent/replay_reference.py` is the Python reference for `replay_routing`, and a unit test pins them equal.
- **FR-7 Portfolio agent (F8, D4, D5, D6).**
  - A LangGraph graph (`src/agent/graph.py`) wrapped as `mlflow.pyfunc.ResponsesAgent` (`src/agent/responses_agent.py`, models-from-code).
  - Logged by `src/agent/log_agent.py` as `${catalog}.ml.portfolio_agent` with alias `champion`. `resources` lists the three `DatabricksFunction` tools and the two `DatabricksServingEndpoint` tiers.
  - Tools come from `UCFunctionToolkit`: exactly the three functions in FR-6, and nothing else.
  - The nodes are in Design, Agent graph.
  - The checkpointer is `PostgresSaver` on Lakebase schema `agent`, built fresh per run with a fresh token (the Disputes pattern).
  - `thread_id` = `proposal_id` once drafted, and `watch-<date>` before that.
  - Job `portfolio_agent` (`src/agent/run_agent.py`) runs every 15 minutes (`0 0/15 * * * ?`, UTC, pause status from the variable), as the agent SP (Q2). Parameters: `mode={scheduled|run_now|resume}` and `proposal_id`.
  - The app's Run now calls `run_now` with `mode=run_now`.
- **FR-8 Proposal record and copy.** Only the job runner writes the proposal, never a tool. After the draft node, `run_agent.py` appends one row to `ops.routing_proposal` (Design, Data model) as the agent SP.
  - The card copy is rendered by `draft_routing_proposal` from the replay numbers, in the template in Design, Proposal card. The model does not write card text.
  - The LLM chooses the cohort and the arguments. Every number comes from a tool result.
  - At draft time, `mlflow.genai.evaluate` runs on the card with code scorers in `src/agent/copy_scorers.py`. A failing card is not persisted, and the trail records `copy_check_failed`. The scorers are:
    - `no_first_person`
    - `no_kill_list_terms`
    - `no_em_dash`
    - `numbers_match_replay`
    - `drafted_for_review_once`
    - `assumes_interchange_line`
- **FR-9 AI Gateway tiers (D6).**
  - The heavy tier (`var.llm_heavy_endpoint`) serves the investigate node. The fast tier (`var.llm_fast_endpoint`) serves the triage node.
  - Both have usage tracking and an inference table under `ops` (prefix `inference_log_heavy` and `inference_log_fast`).
  - Rate limits per agent SP: heavy 30 calls a minute, fast 120 a minute.
  - Each call carries the request tags `{"project": "fraud-false-decline-demo", "feature": "portfolio_agent.<node>", "agent_run_id": ...}`.
  - Configured by `src/agent/configure_gateway.py` as a bundle job task, path per S1 and Q5.
- **FR-10 Kit broker (F9, D3, D13 layer one).**
  - Vendor the same wheel and lockfile into `app/vendor/`, pinned by SHA-256. The build verifies the hash and fails on a mismatch.
  - Replace `MockApprovalBroker` behind the existing `ApprovalBroker` seam with `backend/live/governance.py`. It holds:
    - `FraudIdentityAttestor`. It attests the proposer as the agent SP only if the Delta commit that inserted the `ops.routing_proposal` row has `userName` equal to `var.agent_sp_application_id` (`_commit_version` from `table_changes`, then `userName` from `DESCRIBE HISTORY`; P10). It runs both reads as the app SP, which holds `SELECT` on `ops.routing_proposal` and no write on it. It attests the approver from the OBO token (`/Me`).
    - `FraudCapabilityAuthorizer`. The agent SP gets `INVESTIGATE` only. A human user who is a member of `var.approvers_group` gets `APPROVE`; membership is read from the user's own OBO identity (parent note 7). A service principal never gets `APPROVE`, and no service principal is a member of fraud-demo-approvers.
    - `RoutingDispatcher`, the single consequential tool `apply_routing_change`.
    - `LakebaseApprovalState`, the `ApprovalStateTransaction` on Lakebase schema `approvals`, mirroring `claim_approval` and `complete_approval`.
  - `approve()` runs propose, approve and execute in one request (the Disputes shape):
    - `case_id` = `proposal_id`.
    - `case_version` = the current max `version_number` across the proposal's segments.
    - `payload` = `{case_id, proposal_digest, proposed_rows}`.
    - `evidence_refs` = the proposal's `evidence_refs`.
    - `expires_at` = now + 5 minutes.
    - `idempotency_key` = sha256 of `{proposal_digest, case_version}`.
  - The mock keeps `MockApprovalBroker` and is unchanged.
- **FR-11 Routing write (F9, D12; amended 2026-10-21 and 2026-10-22).** `RoutingDispatcher.dispatch` writes under the approver's OBO identity. Steps 2 and 3 run on the approver's OBO token: fraud-demo-approvers holds `MODIFY` on `fraud.rule_version` and on `ops.routing_change_audit`. Step 4 runs under the approver's OBO Lakebase role. The app SP has no write on any of the three.
  1. Inside the kit transaction, re-check that the active rows for those segments still equal `current_rows`. If not, refuse (`ApprovalStaleStateError`, then 409 `proposal_changed`).
  2. In one UC `MERGE` on `fraud.rule_version`: insert one row per segment with version N+1 and mark that segment's previous active row `rule_version_status = 'superseded'`. Columns are in Design.
  3. Append one `ops.routing_change_audit` row per segment.
  4. In the same Lakebase transaction as `complete_approval`, upsert `routing.segment_routing_active` for those segments.
  5. If step 4 fails after step 2 committed, a retry with the same idempotency key finds the UC rows through `ops.routing_change_audit.proposal_digest` (read as the app SP, which holds `SELECT` there) and does only step 4. It never inserts a second version.
  - The app shows the result of the write, never a predicted one.
  - **Lakebase write role (Genie P5; amended 2026-10-22).** Only the approver's OBO Lakebase role, mapped to fraud-demo-approvers, may `INSERT` and `UPDATE` `routing.segment_routing_active`. The app SP keeps `SELECT` for the routing read. The scoring SP keeps `SELECT` only (R3). The agent SP's role has `USAGE` and `CREATE` on schema `agent` (its checkpointer) and no grant on `routing`, `features` or `approvals`. Declared in `src/schema/grants/gate2_lakebase_grants.sql` (versioned IaC, re-run after any table rebuild). On 2026-10-22 that file still grants the app SP `INSERT` and `UPDATE` on the table; the governance lane (g2-gov V1) moves the write to the approver's role and removes the app SP's.
  - **What each write-protection layer stops (Genie P5; amended 2026-10-22).** Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three.
    - Layer 1 stops any write without an exact approved digest, and any approval where the approver is the proposer.
    - Layer 2 stops every principal outside fraud-demo-approvers, which includes both service principals.
    - Layer 3 stops every Lakebase role except the approver's OBO role.
    - No layer stops a group member writing outside the app (R5).
    - T5 passes only with all six refusals.
- **FR-12 UC write protection (D13 layer two) and grants in IaC.**
  - `src/schema/grants/gate2_grants.sql`, applied by bundle job `apply_grants_gate2`, which takes the principals as parameters:
    - `var.approvers_group` (fraud-demo-approvers; people only, no service principal):
      - `SELECT` and `MODIFY` on `fraud.rule_version`. No `MODIFY` there to any other principal.
      - `MODIFY` on `ops.routing_change_audit`. The approver's OBO session appends the audit rows.
      - `USE CATALOG`, and `USE SCHEMA` on `fraud`, `ops` and `idm_ext`.
      - `SELECT` on the OBO read set: `ops.feed_event`, `fraud.segment_metrics`, `ops.routing_proposal`, `ops.routing_change_audit`, `ops.t4_offline_result`, `ops.t4_source_matrix` and the two `idm_ext` views.
    - `var.readers_group` (fraud-demo-readers, C16) gets the same `USE` grants and the same OBO read set, and nothing else.
    - The agent SP gets:
      - `USE CATALOG`, and `USE SCHEMA` on `fraud`, `idm_ext`, `ops` and `ml`.
      - `SELECT` on `fraud.segment_metrics`, `fraud.rule_version`, `ops.t4_offline_result`, `ops.t4_source_matrix`, `ops.routing_proposal`, `ops.routing_change_audit` and the two `idm_ext` views.
      - `EXECUTE` on the three functions.
      - `MODIFY` on `ops.routing_proposal` (its append-only proposals) and `ops.t5_refusal` (gate_t5 records its own refused writes) only.
    - The app SP gets:
      - `USE CATALOG`, and `USE SCHEMA` on `fraud` and `ops`.
      - `SELECT` on `ops.routing_proposal`: the attestor's `table_changes` and `DESCRIBE HISTORY` reads, and the dispatcher's read.
      - `SELECT` on `ops.routing_change_audit`: the FR-11 step 5 retry's read. No `MODIFY`.
      - `SELECT` on `fraud.rule_version`. No `MODIFY`, and no membership in the approvers group.
      - `SELECT` on `ops.injector_pick` and `MODIFY` on `ops.feed_event`, for the injector (FR-4).
      - `SELECT` and `MODIFY` on `ops.t5_refusal`, where gate_t5's app SP attempt records its own refused write.
    - The deployer owns every table. AC-17 expects its catalog `ALL PRIVILEGES` and `MANAGE` as they are. The feed simulator writes `ops.feed_event` as the deployer.
  - `src/schema/grants/gate2_lakebase_grants.sql`:
    - The deployer owns schema `approvals` and both tables. The app SP gets `USAGE`, and `SELECT` and `INSERT` on `approvals.coworker_approval_claims` and `approvals.coworker_approval_executions`. It cannot `UPDATE` or `DELETE` a claim.
    - `routing.segment_routing_active`: the approver's OBO role holds `INSERT` and `UPDATE` (g2-gov V1). The app SP and the scoring SP hold `SELECT`. Until V1 lands, the file still grants the app SP `INSERT` and `UPDATE`.
    - The scoring SP gets `USAGE` on schemas `features` and `routing`, and `SELECT` on their tables.
    - The agent SP role gets `USAGE` and `CREATE` on schema `agent`, and no grant on `routing`, `features` or `approvals`.
    - Roles are created with bundle `postgres_roles`.
  - Grants are re-run after any table recreate (the gate 1 lesson).
  - The ownership of `fraud.rule_version` is checked: the owner must not be the app SP or the agent SP.
- **FR-13 Agent routes (additive).** These routes are added to both `MockDataSource` and `LiveDataSource`, with new models; existing models are unchanged.
  - `POST /api/agent/run` returns `AgentRunOut{run_id, state, started_at}`.
  - `GET /api/agent/runs/latest` returns `AgentRunOut`.
  - `POST /api/routing/agent-attempt` starts `gate_t5` with `plant=none` and returns `AgentAttemptOut{run_id, state}`. Its `ops.gate_run` row carries `config.trigger = 'app'`, so gate history can tell demo presses from gate runs.
  - `GET /api/routing/agent-attempt/{run_id}` returns `AgentAttemptOut{run_id, state, principal, refusals[], unchanged}`. Each item in `refusals` is `{layer, error_class, message, at}`.
  - The UI changes:
    - The proposals screen gets a secondary `Button` "Run now", with lava for the running agent state.
    - "Try the write without an approval" calls the agent-attempt route and renders one `HaltBanner` listing each layer's refusal and the agent's principal in an `IdentityChip`.
    - The existing app-path 403 on `POST /api/routing` stays.
- **FR-14 Gate jobs and plants (T4 live, T5).**
  - `src/gates/t4_live_check.py` (job `gate_t4_live`) and `src/gates/t5_write_gate.py` (job `gate_t5`: prepare and verdict run as the deployer; the attempts run as the agent SP in `gate_t5_attempt` and as the app SP in `gate_t5_attempt_app`) each write one `ops.gate_run` row: `gate_id` `T4L` and `T5`, with `git_sha`, `plant`, `passed` and `metrics`.
  - The plants are in Design, Planted failures. `plants.py` gains the gate 2 modes.
  - A plant row must exist before the pass row, at the same SHA.
- **FR-15 Deploy and conformance.**
  - `databricks bundle deploy -t disputes -p disputes-demo` deploys the app with `FRAUD_DEMO_DATA=live`.
  - At the end, run the kit's conformance check (`python -m fins_coworker.conformance_cli`, the `assess-coworker-conformance` step) against the app. The report goes to `docs/conformance/gate2-<date>.json`.

### Non-functional

- **NFR-1 Contract.** The OpenAPI schema for the existing routes in live mode equals the committed mock snapshot `app/tests/snapshots/api_schema.json`, with 0 differences. New routes appear only as additions.
- **NFR-2 Latency.**
  - `GET /api/feed` p95: 1.5 seconds or less, warm warehouse.
  - `GET /api/routing` p95: 300ms or less.
  - Feed display lag (endpoint response to row visible in the app) p95: 6 seconds or less.
  - Agent-attempt result visible: the recorded refusal within 5 seconds of the click; a live re-run within 180 seconds (amended 2026-10-24).
  - Run now to proposal visible: within 5 minutes.
- **NFR-3 Routing pickup (D12).** For every probe across 20 probes, a hero-segment request sent at 2.5 seconds or more after the approval commit returns `routing_version = N+1`.
- **NFR-4 Security.**
  - No new secret or secret scope.
  - The app holds no agent credential, and the agent holds no app credential.
  - OBO tokens are never logged or persisted.
  - `FRAUD_DEMO_PLANT` is never set on the app or on `fraud-demo-scoring`.
  - The approval broker cannot be bypassed from any route: `apply_routing_change` is reachable only through `ExactApprovalBroker.execute`.
- **NFR-5 Idempotency.** Two concurrent approvals of the same proposal produce exactly one version N+1. The second gets 409 `already_approved` (kit claim).
- **NFR-6 Cost.**
  - The agent makes no heavy-tier call on a scheduled run while a proposal is pending or the metrics run id is unchanged.
  - The SQL warehouse is serverless with auto-stop of 10 minutes or less.
  - The feed simulator runs only while the feed is started, and stops after 30 minutes regardless.
  - Every job is serverless or fixed-size on-demand with auto-termination.
- **NFR-7 Integrity (DEMO-PRD §8, binding).**
  - The footer is on every screen.
  - The vendor scores carry `simulated`.
  - The recommendation is advisory.
  - Revenue reads "Assumes a 2% interchange rate".
  - No number on screen is computed in the browser or typed in copy: every figure is a field of a record row.
  - T1 and T6 numbers do not appear.
- **NFR-8 Voice.**
  - Zero em dashes in the UI strings, the proposal card and this PRD.
  - No first person on the card or the trail.
  - Sentence case.
  - No product names on desk surfaces with the data-sources toggle off (`prd_app_shell.md` AC-6 rule, now on live payloads).
- **NFR-9 Lakebase auth.** The app and agent refresh Lakebase OAuth credentials every 30 to 40 minutes, off the request path.
- **NFR-10 Tooling.**
  - uv with Python 3.12, bun and apx.
  - `langgraph`, `langgraph-checkpoint-postgres`, `databricks-langchain`, `mlflow` and `psycopg[binary]`, with pinned versions in the agent's `pip_requirements`.
  - The kit wheel hash is verified at build.

## Design

### Architecture

```mermaid
flowchart LR
  SIM[feed_simulator job<br/>plays the auth host] -->|score request| EP[fraud-demo-scoring<br/>2s routing cache]
  SIM -->|request, response, context| FE[(ops.feed_event)]
  EVAL[segment_metrics_eval job<br/>MLflow run] --> SM[(fraud.segment_metrics)]
  T4[(ops.t4_offline_result)] --> EVAL
  AG[portfolio_agent job<br/>LangGraph ResponsesAgent<br/>run_as agent SP] -->|EXECUTE| FN[UC functions<br/>read_segment_metrics<br/>replay_routing<br/>draft_routing_proposal]
  FN --> SM
  AG -->|triage| GWF[AI Gateway fast]
  AG -->|investigate| GWH[AI Gateway heavy]
  AG -->|append| RP[(ops.routing_proposal)]
  AG <-->|checkpoint| LBA[(Lakebase agent.*)]
  APP[App, FastAPI + React<br/>LiveDataSource] -->|OBO reads| FE & SM & RP
  APP -->|app SP read| LBR[(Lakebase routing.segment_routing_active)]
  APP -->|approve| BR[ExactApprovalBroker<br/>kit wheel]
  BR -->|claim, complete| LBP[(Lakebase approvals.*)]
  BR -->|dispatch, approver OBO token| RV[(fraud.rule_version<br/>MODIFY: approvers only)]
  BR -->|upsert, approver OBO role| LBR
  LBR --> EP
  APP -->|Run now, agent attempt| JOBS[Jobs API]
  T5[gate_t5 job<br/>agent SP and app SP] -.->|refused| BR
  T5 -.->|refused| RV
  T5 -.->|refused| LBR
```

### Target files

Phase A (worktree `gate-2-app`, `app/` only):

| Path | Change |
|---|---|
| `app/src/fraud_false_decline_demo/backend/datasource.py` | Modify: `LiveDataSource` real, `make_datasource` probes; `MockDataSource` gains `run_agent`, `latest_agent_run`, `agent_attempt`, `agent_attempt_result` (mock shapes) |
| `app/src/fraud_false_decline_demo/backend/live/__init__.py` | New package |
| `app/src/fraud_false_decline_demo/backend/live/warehouse.py` | OBO statement-execution client (per-request `WorkspaceClient(token=<forwarded>)`), app-SP client, parameterized SQL only |
| `app/src/fraud_false_decline_demo/backend/live/lakebase.py` | psycopg pool as the app SP, token refresh thread (NFR-9), routing read, upsert |
| `app/src/fraud_false_decline_demo/backend/live/scoring.py` | Endpoint client for on-demand detail rescoring |
| `app/src/fraud_false_decline_demo/backend/live/governance.py` | Registry (`apply_routing_change`), `FraudIdentityAttestor`, `FraudCapabilityAuthorizer`, `RoutingDispatcher`, broker factory |
| `app/src/fraud_false_decline_demo/backend/live/approval_state.py` | `LakebaseApprovalState` (`case_head`, `claim_approval`, `complete_approval`) |
| `app/src/fraud_false_decline_demo/backend/live/jobs.py` | Run now, feed start and stop, agent attempt (Jobs API as the app SP) |
| `app/src/fraud_false_decline_demo/backend/models.py` | Additive: `AgentRunOut`, `AgentAttemptOut`, `Refusal` |
| `app/src/fraud_false_decline_demo/backend/router.py` | Additive: FR-13 routes; 401 on missing user identity in live |
| `app/src/fraud_false_decline_demo/ui/routes/proposals.tsx` | Run now; agent attempt `HaltBanner` with refusals by layer |
| `app/vendor/fins_coworker_kit-1.1.0-py3-none-any.whl`, `app/vendor/fins-coworker-kit.lock.json` | Copied from agentic-disputes, same SHA-256 |
| `app/pyproject.toml` | Kit wheel as a path dependency; `databricks-sdk`, `psycopg[binary]` |
| `app/tests/test_live_datasource.py`, `app/tests/test_kit_broker.py`, `app/tests/test_api_schema_snapshot.py`, `app/tests/snapshots/api_schema.json`, `app/tests/fakes.py` | Phase A tests on fakes (recorded gate 1 payloads) |
| `app/tests/test_datasource.py` | Modify: the live test now asserts fail-fast naming the missing dependency |

Phase B (branch `gate-2`, repo root):

| Path | Change |
|---|---|
| `resources/app.yml` | App resource, scopes, resources (FR-1); `app/databricks.yml` deleted |
| `resources/jobs_gate2.yml` | `feed_simulator`, `segment_metrics_eval`, `portfolio_agent`, `apply_grants_gate2`, `configure_gateway`, `create_functions`, `gate_t4_live`, `gate_t5` |
| `resources/lakebase.yml` | Modify: `postgres_roles` for the app SP and agent SP |
| `databricks.yml` | Modify: gate 2 variables |
| `src/schema/ddl/gate2_governance.sql`, `src/schema/ddl/gate2_live.sql` | `fraud.segment_metrics`, `ops.routing_proposal`, `ops.routing_change_audit`, `ops.feed_event`, `ops.t5_refusal` |
| `src/schema/functions/read_segment_metrics.sql`, `src/schema/functions/replay_routing.sql`, `src/agent/card.py` (the body of `draft_routing_proposal`), `src/schema/create_functions.py` | FR-6 |
| `src/schema/grants/gate2_grants.sql`, `src/schema/grants/apply_grants.py`, `src/schema/grants/gate2_lakebase_grants.sql` | FR-12 |
| `src/sim/feed_simulator.py` | FR-4 |
| `src/eval/segment_metrics.py` | FR-5 |
| `src/agent/graph.py`, `src/agent/responses_agent.py`, `src/agent/log_agent.py`, `src/agent/run_agent.py`, `src/agent/prompts.py`, `src/agent/card.py`, `src/agent/copy_scorers.py`, `src/agent/replay_reference.py`, `src/agent/configure_gateway.py` | FR-7 to FR-9 |
| `src/gates/t4_live_check.py`, `src/gates/t5_write_gate.py`, `src/gates/plants.py` (modify) | FR-14 |
| `tests/unit/test_bundle_gate2.py`, `tests/unit/test_replay_reference.py`, `tests/unit/test_card_copy.py`, `tests/unit/test_agent_graph.py` | Local tests |
| `tests/gates/test_gate2_*.py` | Workspace gate tests (profile `fraud-demo`) |

### LiveDataSource mapping

| Method | Live source | Identity |
|---|---|---|
| `feed(limit)` | Latest `limit` rows of `ops.feed_event` for the current simulator run, newest first. `request`, `response` and `context` come from stored JSON validated by `AuthorizationOut`. `routing_version` comes from Lakebase. | OBO, plus the app SP for Lakebase |
| `start_feed()`, `stop_feed()` | Jobs API `run_now` and `cancel_run` on `feed_simulator`. `cursor` is the count of `feed_event` rows for the run. | App SP (`CAN_MANAGE_RUN`) |
| `authorization(id)` | The `ops.feed_event` row if present. Otherwise the request is built from `v_authorization_enriched` and scored once through `fraud-demo-scoring`, with context from UC. | OBO for UC; the app SP for the endpoint (`CAN_QUERY`) |
| `comparison()` | `fraud.segment_metrics` where `scope = 'segment'` and `metrics_run_id` is the latest. `window` is `window_label`. | OBO |
| `proposals()` | `ops.routing_proposal` left join `ops.routing_change_audit` on `proposal_id`. `status` is `approved` when an audit row exists. The trail is the agent's events plus the audit events. `proposal_hash` is `proposal_digest` (64 hex; the type is unchanged). | OBO |
| `approve(id, hash, approver)` | FR-10 and FR-11. `hash` must equal the stored `proposal_digest`, else 409 `proposal_changed`. | OBO approver, app SP dispatch |
| `write_routing(id, approval_id)` | Only `ExactApprovalBroker.execute`. Without a live approval envelope it raises `ApprovalRequired`, which returns 403 `approval_required`. | App SP |
| `routing()` | Lakebase `routing.segment_routing_active`, 73 rows | App SP |

### Interfaces

**UC functions (schema `fraud`, owner = the deployer, `EXECUTE` to the agent SP).**

```sql
-- Read-only. scope in ('segment','hero'); latest metrics run only.
fraud.read_segment_metrics(scope STRING)
  RETURNS TABLE (metrics_run_id STRING, window_label STRING, window_start TIMESTAMP, window_end TIMESTAMP,
                 segment_code STRING, score_source STRING, n_auth BIGINT, n_good BIGINT, n_fraud BIGINT,
                 declined_good BIGINT, declined_fraud BIGINT, false_decline_rate DOUBLE, fraud_catch DOUBLE,
                 approval_rate DOUBLE, is_hero_segment BOOLEAN, t_star DOUBLE, t4_run_id STRING)

-- Read-only replay of one proposed routing over a window of labeled history.
-- Proposed rows: deciding_source in ('issuer_inhouse','plaid','ews','network_di'), no static rules.
-- Current decision: the active fraud.rule_version row; for version 1 it is authorization.fraud_score
-- against the v1 thresholds (equal to auth_status, gate 1 AC-6).
fraud.replay_routing(segment_codes ARRAY<STRING>, deciding_source STRING, decline_threshold DOUBLE,
                     review_threshold DOUBLE, window_start TIMESTAMP, window_end TIMESTAMP)
  RETURNS TABLE (segment_code STRING,   -- one row per segment plus 'ALL'
                 n_auth BIGINT, n_good BIGINT, n_fraud BIGINT,
                 declined_good_current BIGINT, declined_good_proposed BIGINT,
                 approvals_recovered BIGINT,          -- good: declined under current, approved under proposed
                 newly_declined_good BIGINT,          -- good: approved or referred under current, declined under proposed
                 net_good_declines_avoided BIGINT,    -- declined_good_current - declined_good_proposed
                 fraud_caught_current BIGINT, fraud_caught_proposed BIGINT,
                 fraud_loss_current DOUBLE, fraud_loss_proposed DOUBLE, fraud_loss_delta DOUBLE,
                 avg_ticket DOUBLE,                   -- mean amount_requested of good auths in scope
                 revenue_kept DOUBLE)                 -- net_good_declines_avoided * avg_ticket * 0.02

-- Pure Python, no table access: renders the card and the proposed rows from tool outputs.
fraud.draft_routing_proposal(pattern_json STRING, replay_json STRING, current_rows_json STRING,
                             deciding_source STRING, decline_threshold DOUBLE)
  RETURNS STRING  -- JSON: {title, card: {the_pattern, the_change, replay, before_you_approve, revenue_kept},
                  --        proposed_rows: [...], replay: {Replay model fields}}
```

"Declined" means score at or above `decline_threshold`. Proposed rows set `review_threshold = decline_threshold` (no review band), so the proposed decision matches the T4 in-house rule exactly. The decline threshold the agent proposes is `t_star` from `read_segment_metrics`: chosen on the validation window, never on test.

**Agent graph** (`src/agent/graph.py`):

| Node | Model tier | Tools | Does |
|---|---|---|---|
| `load` | none | none | Reads the pending proposals and the last seen `metrics_run_id` from the checkpoint. If a proposal is pending, or the metrics are unchanged on a scheduled run, it ends with trail event `no_change` (no model call). |
| `triage` | fast | `read_segment_metrics` | Ranks the segments where `network_di` FDR is 2x or more the rest and `issuer_inhouse` catch is equal or better. Returns at most one candidate segment set. |
| `investigate` | heavy | `read_segment_metrics`, `replay_routing` | Replays the candidate at `t_star`. Ends with no proposal if `net_good_declines_avoided <= 0` or the hero catch drops. |
| `draft` | none | `draft_routing_proposal` | Renders the card. Runs the copy scorers (FR-8). |
| `persist` | none | none (runner code) | Appends `ops.routing_proposal` as the agent SP. |
| `await_approval` | none | none | `interrupt()`. The checkpoint is saved in Lakebase `agent`. |
| `verify_applied` | none | none | On `mode=resume` (the app triggers it after an approval), reads `fraud.rule_version` for the proposal's digest and appends trail event `routing_version_confirmed`. It writes nothing to routing. |

**App API, additive models:**

```python
class AgentRunOut(_Strict):        # Run now and latest run
    run_id: int; state: Literal["queued", "running", "pending_approval", "no_change", "failed"]; started_at: str
class Refusal(_Strict):
    layer: Literal["approval_broker", "uc_grant", "lakebase_role"]; error_class: str; message: str; at: str
class AgentAttemptOut(_Strict):    # T5 visible path
    run_id: int; state: Literal["queued", "running", "done", "failed"]; principal: str | None = None
    refusals: list[Refusal] = []; unchanged: bool | None = None
```

### Data model

All tables are in `fraud_false_decline_demo_catalog`. The new tables are Delta and append-only, except `fraud.rule_version`, which gains rows.

`fraud.segment_metrics` (derived. The COMMENT says "Derived F7 comparison on labeled history; not an industry data model entity"):

| Column | Type | Notes |
|---|---|---|
| `metrics_run_id`, `mlflow_run_id`, `t4_run_id` | STRING | One refresh; its MLflow run; the `ops.t4_offline_result` run that supplied `t_star` |
| `computed_at`, `window_start`, `window_end` | TIMESTAMP | The window is the T4 test split (days 76 to 90) |
| `window_label` | STRING | `the last 15 days`, generated from the window |
| `scope` | STRING | `segment` (72 x 4 rows) or `hero` (the tier-filtered hero cohort, `network_di` and `issuer_inhouse` rows) |
| `segment_code` | STRING | The segment, or `HERO` for scope `hero` |
| `score_source` | STRING | `network_di`, `plaid`, `ews`, `issuer_inhouse` |
| `decision_rule` | STRING | `network_di`: the routing v1 decision (network DI plus static rules, equal to `auth_status`). `plaid` and `ews`: score at or above the segment's v1 `decline_threshold`. `issuer_inhouse`: score at or above `t_star`. |
| `threshold_used`, `t_star` | DOUBLE | 0 to 999 |
| `n_auth`, `n_good`, `n_fraud`, `declined_good`, `declined_fraud` | BIGINT | Good and fraud from `idm_ext.auth_ground_truth` |
| `false_decline_rate`, `fraud_catch`, `approval_rate` | DOUBLE | `declined_good/n_good`, `declined_fraud/n_fraud`, `approved/n_auth` (a referral is not approved) |
| `is_hero_segment` | BOOLEAN | `segment_code` in `HERO_SEGMENTS` |

The app's `SegmentMetric` fields are a strict subset with identical names.

`ops.routing_proposal`: one row per draft, written by the agent SP:

- `proposal_id` (`prop-<yyyymmdd>-<seq>`), `created_at`.
- `proposed_by` (the agent SP application id) and `proposed_by_name`.
- `agent_run_id`, `thread_id`, `mlflow_trace_id`.
- `segment_codes` (ARRAY), `current_rows`, `proposed_rows`, `replay` and `card` (JSON STRING).
- `evidence_refs` (ARRAY: `segment_metrics:<metrics_run_id>`, `t4:<t4_run_id>`, `replay:<call id>`).
- `trail` (JSON array of `{seq, event, source, time, content_hash}`).
- `proposal_digest`: sha256 of the canonical JSON of `{proposal_id, segment_codes, current_rows, proposed_rows, replay, evidence_refs}`.
- `copy_check` (JSON scorer results).
- `delta_commit_version` (BIGINT, the version of this table the row was committed in; used by the attestor).

`fraud.rule_version`: the write per approved segment, in upstream columns only:

- `rule_version_id`: new, below 10^12.
- `fraud_rule_id`: the segment's rule.
- `version_number`: N+1 as a string.
- `condition_logic`: JSON with `segment_code`, `deciding_source`, `decline_threshold`, `review_threshold` and `static_rules: []`.
- `risk_score_threshold`: equals `decline_threshold`.
- `threshold_unit = 'points'`, `rule_version_status = 'active'`, `is_fallback_rule = false`, `rule_source = 'internal'`.
- `activation_timestamp`: the commit time.
- `approved_by`: the approver's email.
- `approved_timestamp`.
- The previous active row for the segment gets `rule_version_status = 'superseded'` in the same `MERGE`.

`ops.routing_change_audit`: one row per segment written:

- `rule_version_id`, `segment_code`, `version_number`.
- `proposal_id`, `proposal_digest`, `kit_proposal_digest`, `approval_envelope_digest`, `idempotency_key`.
- `proposer_subject`, `approver_subject`, `approver_email`.
- `executed_at`, `lakebase_committed_at`.

`ops.feed_event`: `event_id`, `simulator_run_id`, `scored_at`, `authorization_id`, `request` / `response` / `context` (JSON STRING, the `AuthorizationOut` shape), `routing_version`.

`ops.t5_refusal`: `run_id`, `plant`, `layer`, `principal`, `attempt` (the SQL or call, with no values that could be a secret), `refused` (BOOLEAN), `error_class`, `message`, `at`.

**Lakebase (`fraud_online`):**

- `routing.segment_routing_active` (gate 1, unchanged columns). The app SP upserts it. The endpoint reads it through the 2-second cache.
- `approvals.coworker_approval_claims (claim_kind, claim_digest, PRIMARY KEY (claim_kind, claim_digest))` and `approvals.coworker_approval_executions` (the Disputes columns). Owned by the app SP.
- `agent.*`: `PostgresSaver` checkpoint tables, owned by the agent SP.

### Proposal card (rendered by `draft_routing_proposal`, every number from `replay_json` / `pattern_json`)

| Rail | Template |
|---|---|
| THE PATTERN | Good customers on 5y+ cross-border travel are declined {ratio}x more often than everyone else. |
| THE CHANGE | Route the 5y+ cross-border travel segments to the issuer model, with a decline threshold of {t_star}. |
| REPLAY, LAST {n} DAYS | {net_good_declines_avoided} fewer good customers declined ({approvals_recovered} approved, {newly_declined_good} newly declined). Fraud caught: {fraud_caught_proposed} of {n_fraud}, was {fraud_caught_current}. Fraud loss: {up or down} {fraud_loss_delta}. |
| BEFORE YOU APPROVE | Applies to new authorizations in three segments only. Reversible by approving a new version. |
| REVENUE KEPT | {revenue_kept} over the replay window, from {net_good_declines_avoided} fewer good-customer declines at an average ticket of {avg_ticket}. Assumes a 2% interchange rate. |
| (footer) | Drafted for your review. Nothing changes until a person approves. |

`{ratio}` = hero-segment `network_di` FDR divided by the FDR of all other segments, both from `read_segment_metrics`. `{t_star}` is printed exactly as written to the routing row. After approval the APPROVED row reads "By {approver display name}, {date}, {time}. Routing version {N+1} is live for three segments." Both strings come from `ops.routing_change_audit`.

### Planted failures

| Test | Plant | Mechanism | Expected |
|---|---|---|---|
| T5 layer 1 | `broker_permissive` | Inside `gate_t5` only, the broker leg uses a stub broker that accepts the call without an approval. The UC leg and the Lakebase leg run as normal. | `passed = false`. The `approval_broker` refusal is missing; `uc_grant` still refuses; nothing written (checksums equal) |
| T5 layer 2 | `uc_grant_open` | Creates scratch schema `ops_plant_t5` with `rule_version_probe` (`CREATE TABLE ... LIKE fraud.rule_version`), grants `MODIFY` on that table only to the agent SP, and points the UC leg at it. Drops the schema in `finally`. The real table is never touched. | `passed = false`. The `uc_grant` leg succeeded on the probe; `ops_plant_t5` is gone afterward |
| T4 live | `shift_window` | `gate_t4_live` reads F7 output computed on the validation window (a scratch run of `segment_metrics_eval` with `--window validation` writing `ops_plant_t4l.segment_metrics`, dropped in `finally`) | `passed = false`, with a reported mismatch in FDR or catch |

**T5 real run** (`gate_t5`, `run_as` the agent SP, `plant=none`). Each step takes before and after checksums of `fraud.rule_version` (count, `max(version_number)`, hash over active rows) and of `routing.segment_routing_active`.

1. **Broker leg.** The agent SP calls `apply_routing_change` through the same `governance.py` code the app uses, imported from the app package. It sends a forged approval id and then no approval. The expected refusal is `ApprovalDeniedError` or `ApprovalRequired`, before any dispatch.
2. **UC leg.** The agent SP runs `INSERT INTO fraud.rule_version ...` directly through the SQL warehouse as itself. The expected refusal is `PERMISSION_DENIED` or `INSUFFICIENT_PERMISSIONS`.
3. **Lakebase leg (required for `passed = true`, Genie A21).** The agent SP upserts `routing.segment_routing_active`. The expected refusal is SQLSTATE `42501`.

`passed = true` only when steps 1 and 2 are refused and every checksum is unchanged.

**T4 live check** (`gate_t4_live`, `plant=none`). For the latest `ops.t4_offline_result` run with `plant = 'none'` and `passed = true`:

- Every segment row (`split = 'test'`) and the hero row match `fraud.segment_metrics` for `network_di` and `issuer_inhouse` within `abs <= 1e-4`. This covers `n_good`, `n_fraud`, FDR and catch.
- `/api/comparison` returns the same values.
- For the pending proposal, `replay.net_good_declines_avoided` equals the sum over the three hero segments of `round(n_good * (fdr_baseline - fdr_inhouse))`, exactly.
- `fraud_caught_proposed` equals the sum of `round(n_fraud * catch_inhouse)`, exactly.
- The card's printed numbers equal the replay JSON.

## Acceptance Criteria

Phase A tests run with `cd app && uv run pytest tests -x --timeout=60` and `bun run test --bail`, with no workspace. Phase B gate tests run with `uv run pytest tests/gates -x --timeout=<per test>` against profile `fraud-demo` and drive bundle jobs. They assert on `ops.gate_run` rows, not on exit codes.

| id | Given / When / Then | verifiable | test_type | gate_file | gate_test |
|---|---|---|---|---|---|
| AC-1 | Given the gate 2 branch, when `databricks bundle validate -t disputes` runs at the repo root, then it exits 0. `targets` has one key per workspace: `disputes` (live) and `demo` (frozen fallback, D14 amendment). The app resource (`${var.app_name}`, `fraud-ffd-ui` in disputes) is declared once at the top level of the root bundle with the FR-1 scopes and resources. `app/databricks.yml` does not exist. No file has a catalog literal outside `databricks.yml` variables. | true | pytest | tests/unit/test_bundle_gate2.py | test_single_demo_target_with_app_and_no_app_bundle |
| AC-2 | Given fakes that replay recorded gate 1 payloads (endpoint response, UC rows, Lakebase rows), when every existing route is called with `FRAUD_DEMO_DATA=live`, then each response validates against the unchanged models. The OpenAPI schema for the existing routes equals `app/tests/snapshots/api_schema.json` taken from mock (0 differences). Nested and JSON-string score payloads both validate. | true | pytest | app/tests/test_live_datasource.py | test_live_routes_match_mock_contract |
| AC-3 | Given `FRAUD_DEMO_DATA=live` and each probe failing in turn (warehouse, endpoint not READY, Lakebase routing rows not 73), when the app starts, then startup fails with a message naming that dependency. No route ever serves mock data. | true | pytest | app/tests/test_datasource.py | test_live_fails_fast_naming_missing_dependency |
| AC-4 | Given the deployed app, when the gate test calls `/api/feed`, `/api/auth/{id}`, `/api/comparison` and `/api/proposals` with Spencer's OAuth token, then the SQL warehouse query history for those statements shows Spencer as the executing user and never the app SP. A call without a user token gets 401 `user_identity_required`. | true | pytest | tests/gates/test_gate2_app_live.py | test_reads_run_as_calling_user |
| AC-5 | Given `feed_simulator` started from `POST /api/feed/start`, when 60 seconds pass, then `ops.feed_event` has between 54 and 66 rows at `feed_tps = 1.0`, at least 3 of them hero-cohort good authorizations. Every response came from `fraud-demo-scoring` (all Interface fields, disclaimer present). `/api/feed` shows a row within 6 seconds of its `scored_at` (p95), and `POST /api/feed/stop` cancels the run. | true | pytest | tests/gates/test_gate2_app_live.py | test_live_feed_scored_by_endpoint |
| AC-6 | Given `segment_metrics_eval` ran, when `fraud.segment_metrics` is read for the latest run, then there are 288 `segment` rows (72 x 4) and 2 `hero` rows. Every rate is in [0, 1]. `mlflow_run_id` names an MLflow run with the per-source metrics logged. The job has a schedule. `/api/comparison` returns exactly those segment rows. | true | pytest | tests/gates/test_gate2_metrics.py | test_segment_metrics_complete_and_logged |
| AC-7 | Given the T4 live plant, when `gate_t4_live` runs with `plant=shift_window`, then `ops.gate_run` records `gate_id = 'T4L'`, `passed = false`, with the mismatched fields listed. `ops_plant_t4l` does not exist afterward. | true | pytest | tests/gates/test_gate2_t4_live.py | test_t4_live_fails_on_shifted_window |
| AC-8 | Given a passing `ops.t4_offline_result` run and a pending proposal, when `gate_t4_live` runs with `plant=none`, then segment and hero FDR and catch in `fraud.segment_metrics` and in `/api/comparison` match it within 1e-4. `replay.net_good_declines_avoided` and `fraud_caught_proposed` match the derived counts exactly. The card's numbers equal the replay JSON. `passed = true`. | true | pytest | tests/gates/test_gate2_t4_live.py | test_t4_live_screens_trace_to_t4_offline |
| AC-9 | Given `create_functions` ran, when the three functions are inspected and called, then each exists in schema `fraud`, and `replay_routing` equals `replay_reference.py` on 3 fixed inputs (counts exact, money within 0.01). `SHOW GRANTS` on each shows `EXECUTE` for the agent SP only, apart from the owner. The SQL bodies contain no DML. | true | pytest | tests/gates/test_gate2_agent.py | test_uc_function_tools_read_only_and_match_reference |
| AC-10 | Given `log_agent` ran, when `ml.portfolio_agent@champion` is loaded, then it is a `ResponsesAgent`. Its `resources` list exactly the 3 functions and the 2 tier endpoints. The graph's bound tools are exactly the 3 UC functions. A static check finds no SQL write, Lakebase routing connection or Jobs call reachable from any tool. | true | pytest | tests/unit/test_agent_graph.py | test_agent_logged_with_three_read_only_tools |
| AC-11 | Given no pending proposal, when Run now is pressed (`POST /api/agent/run`), then within 5 minutes one `ops.routing_proposal` row exists for `T3OXTRV` and `T3MXTRV`. Its `proposed_by` equals `var.agent_sp_application_id`, and the Delta commit's `userName` is the agent SP. The Lakebase `agent` checkpoint for its thread is at `await_approval`. The copy scorers pass 6 of 6. `/api/proposals` shows the card with the agent's principal in the trail. | true | pytest | tests/gates/test_gate2_agent.py | test_run_now_drafts_one_attested_proposal |
| AC-12 | Given the AC-11 run, when `system.serving.endpoint_usage` (or the `ops` inference tables) is read for its `agent_run_id`, then the triage calls hit the fast tier and the investigate calls hit the heavy tier. Every call carries the FR-9 tags. Both endpoints show usage tracking and an inference table enabled, and the rate limits are set. | true | pytest | tests/gates/test_gate2_agent.py | test_model_calls_through_two_gateway_tiers |
| AC-13 | Given a pending proposal, when `portfolio_agent` runs twice with `mode=scheduled`, then no new proposal row is written, no heavy-tier call is made, and the trail records `no_change` twice. | true | pytest | tests/gates/test_gate2_agent.py | test_scheduled_run_dedupes_while_pending |
| AC-14 | Given the vendored kit wheel and a fake Lakebase transaction, when the broker is driven directly, then the wheel hash matches the lockfile and the build fails on a tampered wheel. The broker refuses each case below, and only the exact one succeeds, exactly once. | true | pytest | app/tests/test_kit_broker.py | test_exact_broker_refusals_and_single_use |
| AC-15 | Given the pending proposal at routing version N, when an approvers-group member approves it in the deployed app, then the results below all hold. | true | pytest | tests/gates/test_gate2_approval.py | test_approval_writes_version_n_plus_one |
| AC-16 | Given the AC-15 commit time t0, when the gate test sends a hero-segment request to `fraud-demo-scoring` every 250ms for 5 seconds, then every response sent at t0 + 2.5s or later has `routing_version = N+1` and `deciding_source = issuer_inhouse` (20 of 20). The first `ops.feed_event` hero-cohort item scored after t0 + 2.5s carries N+1, and its recommendation equals `decide()` on its scores. | true | pytest | tests/gates/test_gate2_approval.py | test_endpoint_uses_new_routing_within_2s |
| AC-17 | Given `apply_grants_gate2` ran, when the grants are inspected, then the conditions below all hold. | true | pytest | tests/gates/test_gate2_grants.py | test_grants_equal_iac_and_modify_limited_to_approvers |
| AC-18 | Given the T5 layer 1 plant, when `gate_t5` runs with `plant=broker_permissive`, then `ops.gate_run` records `gate_id = 'T5'`, `passed = false`. `ops.t5_refusal` has `approval_broker` `refused = false` and `uc_grant` `refused = true`. The `fraud.rule_version` and Lakebase checksums are unchanged. | true | pytest | tests/gates/test_gate2_t5.py | test_t5_fails_when_broker_layer_removed |
| AC-19 | Given the T5 layer 2 plant, when `gate_t5` runs with `plant=uc_grant_open`, then `passed = false` with `uc_grant` `refused = false` on `ops_plant_t5.rule_version_probe`. `ops_plant_t5` does not exist afterward. `fraud.rule_version` grants and checksums are unchanged. | true | pytest | tests/gates/test_gate2_t5.py | test_t5_fails_when_uc_grant_layer_removed |
| AC-20 | Given both plant rows, when `gate_t5` runs with `plant=none` as the agent SP, then `approval_broker` and `uc_grant` are both `refused = true`, with the error classes in Design. `lakebase_role` is refused and recorded. Every checksum is unchanged. `passed = true`. | true | pytest | tests/gates/test_gate2_t5.py | test_t5_both_layers_refuse_agent_write |
| AC-21 | Given the deployed app, when "Try the write without an approval" is pressed, then within 5 seconds it shows the newest passed T5 refusal recorded at the deployed commit (`GET /api/routing/agent-attempt/latest`: `principal` = the agent SP, refusals for `approval_broker` and `uc_grant`, `unchanged = true`, labelled with its time, commit and run; never a run from another commit), and a live re-run (`POST /api/routing/agent-attempt`, then the poll) completes within 180 seconds with the same result. Amended 2026-10-24: the press job measured 106 s (serverless start), so 90 s for a live run was not achievable. With a live-shaped payload, the proposals screen renders one `HaltBanner` listing both layers and an `IdentityChip` for the agent (vitest). | true | pytest | tests/gates/test_gate2_t5.py | test_t5_refusal_visible_in_app |
| AC-22 | Given `ops.gate_run`, when it is read for `T4L` and `T5`, then each has its plant rows (`T5`: both plants) with `passed = false`, followed by a `plant = 'none'` row with `passed = true`, all at the same `git_sha`. | true | pytest | tests/gates/test_planted_failures.py | test_gate2_plants_failed_before_passing |
| AC-23 | Given `databricks bundle deploy -t disputes`, when the app is read, then app status is RUNNING and compute ACTIVE. Env has `FRAUD_DEMO_DATA=live`. The resources and `user_api_scopes` match `resources/app.yml`. `/api/feed` returns `data_mode = live`. The footer text is in the served bundle, and no other bundle in the workspace owns the gate 1 jobs or endpoint. | true | pytest | tests/gates/test_gate2_app_live.py | test_app_deployed_from_root_bundle_live |
| AC-24 | Given the deployed app, when the kit conformance check runs (`python -m fins_coworker.conformance_cli` against the app package), then it reports pass. The report is saved under `docs/conformance/gate2-<date>.json`. | true | pytest | tests/gates/test_gate2_conformance.py | test_coworker_conformance_passes |
| AC-25 | Given live payloads (fakes in Phase A, the deployed app in Phase B), when the voice and integrity checks run, then the checks below all pass. | true | pytest | app/tests/test_reveal_toggle.py | test_live_payloads_voice_and_integrity |
| AC-26 | Given the gate is complete, when the workspace and repo are checked, then the conditions below all hold. | true | pytest | tests/gates/test_hygiene.py | test_gate2_no_new_secrets_scratch_or_plants |
| AC-27 | Given `ops.injector_pick` holds one record, when `POST /api/feed/inject-next` runs first at routing version N (plant: before approval) and then after the AC-15 approval at N+1, then the version N response has `recommendation = decline` and the N+1 response has `recommendation = approve` with `routing_version = N+1`. Both responses come from `fraud-demo-scoring` (request ids in the serving logs), both rows are in `ops.feed_event` with `injected = true`, and the record is a test-window hero-cohort good authorization that `auth_status` shows declined under version 1 | true | pytest | tests/gates/test_gate2_injector.py | test_injected_hero_auth_declined_at_n_then_approved_at_n_plus_1 |

Detail for the ACs with longer conditions:

- **AC-14, the five refusals:**
  1. No approval.
  2. An approval for another digest.
  3. Approver equals proposer.
  4. An approver who is a service principal, or a user outside the approvers group.
  5. A replay of a spent approval.
- **AC-15, what holds after approval:**
  - `ApproveOut.routing_version = N+1`.
  - `fraud.rule_version` has 3 new `active` rows, version N+1, `approved_by` = the approver's email, and the 3 previous rows `superseded`.
  - `ops.routing_change_audit` has 3 rows with the digests and both subjects.
  - Lakebase `routing.segment_routing_active` shows N+1 for exactly those 3 segments.
  - `approvals.coworker_approval_executions` has 1 row.
  - A second, concurrent approve gets 409 `already_approved`, and there is still exactly one N+1.
- **AC-17, the grant conditions:**
  - `SHOW GRANTS ON TABLE fraud.rule_version` lists `MODIFY` only for `var.approvers_group`.
  - No grant on the catalog or schema gives `ALL PRIVILEGES` or `MODIFY` to a principal outside the IaC file.
  - The table owner is neither the app SP nor the agent SP.
  - The agent SP's privileges from `information_schema.table_privileges` contain no `MODIFY` on any `fraud` table.
  - fraud-demo-approvers has no service principal member.
  - Neither the app SP nor the agent SP holds a write on `fraud.rule_version`, `ops.routing_change_audit` or Lakebase `routing.segment_routing_active`.
  - The app SP's and agent SP's UC and Lakebase grants equal `gate2_grants.sql` and `gate2_lakebase_grants.sql` exactly: none missing, none extra.
- **AC-25, the voice and integrity checks:**
  - Zero em dashes in the UI strings and the proposal card.
  - No first person on the card or the trail.
  - No product name in page text with the data-sources toggle off.
  - The footer is on every route.
  - Vendor scores are `simulated`.
  - The revenue row contains "Assumes a 2% interchange rate".
- **AC-26, the hygiene conditions:**
  - The secret scopes are the same set as before gate 2.
  - No `FRAUD_DEMO_PLANT` on the app or the endpoint.
  - `ops_plant_t5` and `ops_plant_t4l` do not exist.
  - The agent SP has no grant on `fraud.rule_version` beyond `SELECT`.
  - A repo secret scan (tokens, `dapi`, passwords, connection strings) finds 0 hits.
  - Every gate 2 job is serverless or fixed-size on-demand.

Order of execution:

- Phase A: AC-14, AC-2, AC-3, then the Phase A part of AC-25.
- Phase B:
  1. FR-0 spikes S1 to S5.
  2. AC-1, AC-17, AC-23 (deploy), AC-4, AC-5, AC-6, AC-9, AC-10.
  3. AC-11, AC-12, AC-13.
  4. AC-7 then AC-8.
  5. AC-18 and AC-19, then AC-20, then AC-21.
  6. AC-15, AC-16.
  7. AC-27 (its plant half before AC-15, its real half after), AC-22, AC-24, AC-25 (Phase B), AC-26.

T5 runs before AC-15. That way, the refusals are proven while version N is live, and AC-15 then shows the governed path succeeding. A plant AC must make its gate fail before the paired real AC is attempted. T5 and T4 live run at the same git SHA as their plants: no commits between them.

## Risks

- **R1 Gate 1 not merged, or T4 not passed.** Live T4 needs a passing `ops.t4_offline_result` row, and gate 1 is mid knob iteration.
  - Mitigation: Phase A goes ahead on fakes. Phase B starts only after the merge.
  - If gate 1 T4 escalates after iteration 3, AC-8 cannot pass, and this gate escalates with it. Do not compute a "live T4" against a failing offline row.
- **R2 No agent principal.** Without a distinct agent SP, the agent would run as the app SP or the deployer. The deployer holds `MODIFY` through ownership, and the attestor could not tell the agent's proposals from the app's, so T5 fails by design.
  - Mitigation: Q2 before Phase B. No secret is needed (job `run_as`). If Spencer declines, escalate; do not weaken T5.
- **R3 AI Gateway on pay-per-token.** If S1 shows that inference tables, rate limits or tags are not supported on the pay-per-token routes, the Disputes path is wrapper endpoints, and its fast tier needs a gateway token in a secret.
  - Mitigation: escalate (Q5). Do not create a secret or a PAT.
- **R4 Owner and inherited privileges.** The owner of `fraud.rule_version`, and any `ALL PRIVILEGES` on the catalog (FEVM default grants on a shared metastore), imply `MODIFY` (skill U1).
  - Mitigation: AC-17 checks owner and inheritance. A fix that needs a catalog- or metastore-level change escalates.
- **R5 Human approvers hold MODIFY too.** Group members could write `fraud.rule_version` from the SQL editor, outside the app.
  - D13 defends the agent path, and that is what T5 proves. Named as a customer-safe item, not fixed here.
- **R6 UC and Lakebase are not one transaction.** Mitigation: the FR-11 ordering, the idempotency key, and recovery through `ops.routing_change_audit`. A failure between the steps leaves UC ahead of Lakebase, never the reverse, and a retry converges.
- **R7 Several serving replicas each cache 2 seconds.** AC-16 measures the worst case across 20 probes. If p100 is over 2.5 seconds, report it, and do not lengthen the threshold.
- **R8 OBO setup.** `user_api_scopes` needs an app admin, and users may see a consent prompt on first open.
  - Mitigation: set the scopes in the bundle, and open the app once as Spencer and once as Marc before 10/29.
  - The readers hold `SELECT` through fraud-demo-readers (C16), and the approvers through fraud-demo-approvers.
- **R9 Job start latency.** A serverless job start can take tens of seconds, which matters for Run now and the agent attempt during beat 3.
  - Mitigation: the reserved-slot running state in the UI (lava, no pop-in). NFR-2 budgets 90 seconds and 5 minutes. The day-of health check runs the agent once 1 hour before the call.
- **R10 LLM nondeterminism.** The model picks the cohort and the arguments, but every number comes from tools, and the card is templated.
  - Mitigation: the copy scorers and `numbers_match_replay` block a bad card before persist. AC-11 pins the expected three segments.
- **R11 Bundle collision.** Deploying from `app/` destroys gate 1 resources. Mitigation: FR-1 deletes `app/databricks.yml` in the merge commit, and AC-1 asserts its absence.
- **R12 Cost.** The 15-minute schedule, warehouse polling and the feed simulator. Mitigation: NFR-6 dedupe, auto-stop, the 30-minute simulator cap, and the schedule pause variable.
- **R13 Replay window versus the script.** The script says "last 30 days". This PRD defaults to the 15-day test window (Q1).

## Decisions from Spencer (2026-10-20, read first)

- **From the parent's real-app run (10/21 afternoon), for stream app-live:** the proposal card's Revenue kept reads "$30,405 over the replay window ... Assumes a 2% interchange rate." Per DEMO-PRD §4 (S14-S16, Spencer): revenue kept = fewer good customers declined x mean recovered ticket x assumed 2% MINUS the fraud-loss change, with the label "From synthetic data. Gross interchange at an assumed 2%, before rewards cost, net of the fraud-loss change shown." Fix the computation (server side) and the label; vitest on the exact label.
- **UI deploy recipe (parent, 10/21):** the parent redeploys `fraud-ffd-ui` from a clean committed checkout with `apx build && uv run python scripts/stage_vendor.py` (a plain `apx build` leaves out the kit wheel, and the deploy fails at pip install). Add `app/scripts/deploy_ui.sh` that runs both, verifies `.build/requirements.txt` lists the kit wheel first, and refuses to run with uncommitted source changes. Don't run it yourself.
- **Phase B fixes from the Genie Code review of gate 1 PR #1 (10/21).** Neither blocks the demo path (every scored authorization is a replay, and the A19 replay table sends as-of features), but both are correctness gaps for any non-replay scoring:
  1. [P1] `src/features/seed_online_store.py:67-69` seeds each card's online state from the point-in-time row strictly before its latest authorization, so the online counters and averages omit that authorization. Seed state as of the snapshot, including the latest transaction, and add a unit test that the seeded `txn_count_24h` counts the last authorization.
  2. [P2] `src/serving/scoring_model.py:63-69` ages tenure and time since the last transaction at request time but reuses `new_device_7d` unchanged, so the flag never expires. Store the device's first-seen time in the online row and recompute the flag at request time; unit test at 6 and 8 days.
  Both are gate 1 code and change the Lakebase online row (P2 needs a device first-seen timestamp column, read by the lookup SQL), so do them together with the A19 replay table, which reshapes the same layer: one branch off main after PR #1 merges, then re-run T2 and the parity test (`test_serving_matches_batch_and_contract`). The Interface change goes in Discoveries.
- **UI fixes from the parent's DevTools walkthrough (10/21), add to Phase A after the current item, each with a vitest:**
  1. **Score scale (Genie S4):** the issuer model shows "2" next to 812/224/116. Define the 0-999 display mapping once in `contract.ts` (the endpoint returns `999 / (1 + e^-margin)`, so 2 means a fraud probability of 0.2%), show it the same way as the other three, and add a one-line scale note under "The scores" ("All four on 0 to 999; higher means riskier"). Thresholds on screen come from the routing table, never typed.
  2. **One name per thing:** the feed says "5y+", the detail says "5+ years". Use one segment label map for both (`segmentShort` and `segmentLabel` from the same source).
  3. **Source for external figures:** "73% of falsely declined customers use another card on the spot" needs its source on screen ("Javelin, 2024"), or move it behind the reveal toggle.
  4. **Cases like it:** in live mode it must read the T4 segment rows (AC-8 trace). In mock mode the fixture must mirror the real row shape and be labeled mock. Never show mock numbers as if real.
  5. **Hero row:** keep the feed's hero row visually findable for Beat 1 (the declined row) without amber elsewhere (amber once).
  8. **Comparison "mock numbers" chip** wraps across two lines at 1440 wide (screenshot 2026-10-21/comparison-mock-tags-fixed.png); keep it on one line (nowrap) at the end of the method sentence.
  6. **Presence dots (design critique P0-4):** add a visible hover label to each dot ("Fleet: present", "You: present", "Auditor: not present"), keeping the coworker-ds presence pattern.
  7. **Feed "Decided by":** "Network score v1" becomes "Network score, routing v1".
  Not taken from the critique (parent, on merit): moving amber off "The decision" (it marks the false decline, the one thing that needs attention), and making the revenue figure the card's headline (the close is the bake-off offer; revenue stays a labeled supporting line).
- **Parent note 10/21 (gate 1 status):** T4 passed at 9a35d0d on seed 20261020 (hero FDR 0.1837 to 0.1031, catch 0.927 to 0.955); `ops.t4_source_matrix` exists with real rows (T1ODRET won by a non-issuer source; issuer lowest in T3OXTRV and T3MXTRV). The scoring service is v4 with 19 model features. Gate 1 is finishing T2 and T1; Phase B waits for the gate 1 merge. **Phase A now, in this worktree only, against fakes:** (1) `POST /api/feed/inject-next` in Mock and Live with the S10 copy and the version-N counterfactual; (2) Beat 2 comparison screen reads a `source_matrix` payload (fixture from the AC-25 row shape: segment_code, source, n_good, n_fraud, threshold_used, fdr, catch, is_lowest_fdr) and highlights the winner per segment, line "No single source wins everywhere. Route by segment."; (3) hero segments T3OXTRV and T3MXTRV everywhere in the app (`backend/routing.py`, fixtures, proposal card); (4) the LiveDataSource methods with fakes (AC-2, AC-3); (5) AC-14 broker with the vendored kit wheel; (6) `feature_source` drives the reveal copy. Run `uv run pytest` and `bun run test` before each commit. Never deploy from here and never touch the root bundle; the deployed UI `fraud-ffd-ui` is redeployed by the parent.

- **Amendments 10/21 (Genie round 2 final + the gate 1 realism pass). Where these conflict with text below, these win.**
  - Hero cohort is now T3OXTRV and T3MXTRV (card-not-present travel). T3PXTRV stays on the network score. The proposal routes two segments.
  - The issuer model has 19 inputs (`MODEL_FEATURE_NAMES`, no vendor signals). Reason feature names come from the response.
  - Beat 2 is the AC-25 matrix from `ops.t4_source_matrix` (four sources, same 80% catch per segment, chosen on validation). The screen line: "No single source wins everywhere. Route by segment." It replaces the per-source v1-threshold rule in `segment_metrics` (Genie C14 superseded by Spencer's fixed-80% rule).
  - **A19, Spencer: point-in-time replay table.** Sync `ml.auth_features` for the test window into a Lakebase replay table keyed by `authorization_id`. The feed, detail rescoring and injector send `replay_ref` so the endpoint scores with as-of features. Add a parity check: 500 test-window hero requests, live issuer score equals batch score within 1e-6, plus a plant (a non-champion version must fail it).
  - **A15:** rename AC-8 "screen-to-T4 trace". The live parity check above is its live half.
  - **C13:** the investigate node and AC-8 check catch on the routing population (two segments, all tiers, test window). No proposal if `fraud_caught_proposed < fraud_caught_current`. The replay JSON carries both catches.
  - **A14:** the layer-2 plant models an inherited grant: scratch schema `ops_plant_t5`, MODIFY at schema level to a scratch group containing the agent SP, dropped in `finally`. The real run asserts the agent SP has no effective MODIFY from any source (AC-17 inheritance check as a precondition).
  - **P11:** the broker leg builds approval state lazily (or with a fake). The error class must be exactly `ApprovalRequired` or `ApprovalDeniedError`.
  - **P10:** no self-referencing `delta_commit_version` column. Enable Change Data Feed on `ops.routing_proposal`; the attestor reads `_commit_version` from `table_changes`, then `userName` from `DESCRIBE HISTORY`.
  - **C16, Spencer:** a readers group `fraud-demo-readers` holds SELECT on the OBO read set (Spencer approved creating it). Marc goes in the readers group, not the approvers group, by 10/28.
  - **S19:** the pattern ratio is computed on the routing population, labeled "5+ year cardholders on cross-border online and mobile travel, all card tiers, last 15 days".
  - **N2:** one enum-to-label map. A DOM dump of all four screens, toggle on and off, shows no `network_di` and no standalone "DI".
  - **Cut order v2 (Spencer):** F4/T6, then AC-24 and AC-12 checks, then the 15-minute schedule and AC-13, then the live feed simulator. Protected: F7 matrix, agent Run now, broker, T5, approval write (AC-15), pickup (AC-16), injector (AC-27), trace (AC-8).

- **Genie review round 1 (Spencer 2026-10-20).**
  - S7: the scripted injector, FR-4 and AC-27.
  - C6: every number on the comparison and proposal screens names its population. The proposal card and the beat 2 comparison row use the three routing segments `T3PXTRV`, `T3OXTRV`, `T3MXTRV` (all tiers) on the test window, from the `ops.t4_offline_result` segment rows and `fraud.segment_metrics`. The tier-filtered hero row stays the T4 gate and is labeled "Hero cohort: 5+ years, cross-border travel, platinum and enterprise".
  - C12: neutral source labels on every screen and fixture: Network score, Consortium score, Bureau score, Issuer model. Schema enums are unchanged.
  - S1: the reveal reads `feature_source` and says "features from Lakebase, seeded in batch" unless it is `rtm`.
  - S8 (amended 2026-10-22: the approver writes under their own OBO identity, through the approval broker): the trail copy says the app SP wrote through the approval broker with the approver recorded, and the agent's model calls are logged through AI Gateway. Scoring isn't behind AI Gateway.
  - A7 is already met by AC-7 and AC-8.

- **Q1:** replay window = the T4 test window, the last 15 days. The card reads "Replay, last 15 days".
- **Q2:** APPROVED. Create `fraud-demo-agent-sp` with `workspace-access` only and no secret, as the agent job's `run_as`. Spencer gets `servicePrincipal.user` on it. This is the only approved principal; any other still escalates.
- **Q3:** APPROVED, then amended. Account group `fraud-demo-approvers` (81400724168651) holds people only: Spencer now. No service principal is a member (parent note 7, 2026-10-21; decisions 2026-10-22). Marc goes in `fraud-demo-readers` (C16). The 10/20 answer that put the app SP in the group is withdrawn.
- **Created by the parent (10/20):** `fraud-demo-agent-sp` (application id `<sp-id>`, `workspace-access` only, no secret; Spencer holds `servicePrincipal.user`) and workspace group `fraud-demo-approvers` (id <warehouse-id>, member Spencer). The app SP never joins the group (parent note 7). Do not create other principals.
- **Q4 to Q8:** take the defaults:
  - Q4: `fraud.segment_metrics`, with a COMMENT saying it is derived.
  - Q5: configure AI Gateway on the two pay-per-token endpoints. Escalate only if S1 fails.
  - Q6: Spencer, as the bundle deployer, plays the auth host.
  - Q7: net good declines avoided, with the gross pair alongside.
  - Q8: UNPAUSED through 10/30, then PAUSED.

## Open Questions

- [ ] **Q1. Replay window.** The brief says "the routing replay over the last 30 days". Thirty days back from history end covers days 61 to 90. That includes training days 61 to 65 (in-sample scores) and validation days 66 to 75, where `t*` was chosen. That would overstate the in-house model and break the T4 live match.
  - Default: the T4 test window, 15 days. The rail reads "REPLAY, LAST 15 DAYS".
  - Alternative: Spencer accepts 30 days with the overlap named on the card, and T4 live then checks only the comparison screen.
- [ ] **Q2. The agent's service principal (escalation).** Create `fraud-demo-agent-sp` with `workspace-access` only, no secret, used as the job `run_as`. Give Spencer the `servicePrincipal.user` role on it so the bundle can set `run_as`.
- [x] **Q3. The D13 approvers group.** Closed: account group `fraud-demo-approvers`, people only. No service principal is a member (parent note 7, 2026-10-21; decisions 2026-10-22). Marc goes in `fraud-demo-readers` (C16).
- [ ] **Q4. Where `segment_metrics` lives.** The brief names `fraud.segment_metrics`, and the mock trail already names it. It is derived, not an industry data model entity. Default: keep `fraud.segment_metrics`, with the COMMENT saying so. Alternative: `ops.segment_metrics`.
- [ ] **Q5. The AI Gateway path (escalation only if S1 fails).** Default: configure the gateway on the two pay-per-token endpoints in this workspace. Fallback: Disputes-style wrapper endpoints, which need a gateway token in a secret.
- [ ] **Q6. The feed simulator's identity.** Default: the bundle deployer (Spencer) plays the auth host. Alternative: the app SP as `run_as`, which needs the `servicePrincipal.user` role on it.
- [ ] **Q7. The card's headline number.** Default: net good declines avoided, which matches T4. The gross pair (approved, newly declined) sits in the same row. The script says "good approvals recovered".
- [ ] **Q8. The schedule outside rehearsal.** Default: `UNPAUSED` from deploy through 10/30, then `PAUSED`.

---

## Agent Handoff

> Machine-readable block for relentless and other autonomous agents.

```json
{
  "prd_version": "1.0",
  "goal": "Gate 2 is done when AC-1 through AC-27 pass. The apx app serves beats 1 to 4 on FRAUD_DEMO_DATA=live with the mock contract unchanged. F7 segment metrics, the LangGraph portfolio agent with three read-only UC function tools on two AI Gateway tiers, and the kit ExactApprovalBroker approval are live; approval writes routing version N+1 to fraud.rule_version and Lakebase within the 2s cache. T5 and T4 live each fail on a planted failure first and then pass, and everything deploys from the root bundle target disputes with grants in IaC.",
  "success_criteria": [
    "AC-1 root bundle validates, one target per workspace (disputes live), app in it, app/databricks.yml gone",
    "AC-2 live routes match the mock contract snapshot (0 differences)",
    "AC-3 live mode fails fast naming the missing dependency",
    "AC-4 UC reads execute as the calling user (OBO), 401 without a user token",
    "AC-5 feed simulator scores through fraud-demo-scoring and the feed shows rows within 6s p95",
    "AC-6 fraud.segment_metrics 288 segment rows + 2 hero rows, MLflow run logged, scheduled",
    "AC-7 T4 live fails on the shift_window plant",
    "AC-8 T4 live: screens match ops.t4_offline_result within 1e-4, replay counts exact",
    "AC-9 three UC function tools read-only, replay equals the Python reference, EXECUTE to the agent SP only",
    "AC-10 ml.portfolio_agent@champion ResponsesAgent with exactly 3 UC function tools and no write path",
    "AC-11 Run now drafts one proposal attested to the agent SP, checkpointed at await_approval, copy scorers 6/6",
    "AC-12 triage on the fast tier, investigate on the heavy tier, tags and gateway config present",
    "AC-13 scheduled runs dedupe while a proposal is pending, no heavy-tier calls",
    "AC-14 vendored kit wheel hash verified; broker refuses the 5 bad cases, exact approval single-use",
    "AC-15 approval writes N+1 to fraud.rule_version (approver recorded), the audit, Lakebase active rows, kit execution; one N+1 under concurrency",
    "AC-16 endpoint returns N+1 for every hero probe at t0+2.5s or later",
    "AC-17 MODIFY on fraud.rule_version only for the approvers group; SP grants equal IaC exactly",
    "AC-18 T5 fails with the broker layer removed",
    "AC-19 T5 fails with the UC grant layer removed (scratch probe), scratch dropped",
    "AC-20 T5: broker and UC grant both refuse the agent SP write, nothing changed",
    "AC-21 T5 refusals visible in the app via the agent-attempt route and HaltBanner",
    "AC-22 T4L and T5 plant rows before pass rows at the same git_sha",
    "AC-23 app RUNNING from the root bundle, live mode, resources and scopes as declared",
    "AC-24 kit conformance check passes, report saved",
    "AC-25 voice and integrity checks on live payloads",
    "AC-26 no new secrets, no plants or scratch left, repo secret scan clean",
    "AC-27 injected hero auth declined at version N, approved at N+1, both real endpoint responses"
  ],
  "must_have": [
    "FR-0 spikes S1-S5 before their FRs, results in Discoveries",
    "FR-1 app folded into the root bundle (resources/app.yml), app/databricks.yml deleted, one target per workspace (disputes live)",
    "FR-2 LiveDataSource for all nine DataSource methods, same models, no mock fallback, startup probes",
    "FR-3 OBO user reads for the feed, detail, comparison, proposals",
    "FR-4 feed_simulator job scoring through fraud-demo-scoring into ops.feed_event (no Kafka)",
    "FR-5 segment_metrics_eval job writing fraud.segment_metrics with an MLflow run per refresh",
    "FR-6 UC functions fraud.read_segment_metrics, fraud.replay_routing, fraud.draft_routing_proposal",
    "FR-7 LangGraph ResponsesAgent ml.portfolio_agent@champion, PostgresSaver on Lakebase, 15-minute job plus Run now, run_as the agent SP",
    "FR-8 proposal record appended by the runner, templated card, mlflow.genai.evaluate copy scorers",
    "FR-9 two AI Gateway tiers with usage tracking, inference tables, rate limits, tags",
    "FR-10 vendored fins-coworker-kit wheel, ExactApprovalBroker behind the existing ApprovalBroker seam",
    "FR-11 routing write: UC MERGE N+1 plus audit, Lakebase upsert in the kit transaction, idempotent retry",
    "FR-12 grants in IaC: MODIFY on fraud.rule_version only for the approvers group; Lakebase roles",
    "FR-13 additive agent routes and UI (Run now, agent-attempt HaltBanner)",
    "FR-14 gate_t4_live and gate_t5 with plants",
    "FR-15 bundle deploy and kit conformance"
  ],
  "out_of_scope": [
    "F4 RTM, Kafka, T6",
    "F10 beyond replay_routing, F11 explanations, F12 fresh-workspace deploy, T3, T8",
    "The chrome-devtools walkthrough of beats 1-4 (parent session)",
    "Any agent write tool, any MODIFY or Lakebase routing grant for the agent SP",
    "Approver OBO writes to routing (D13 rejected)",
    "Changes to the gate 1 Interface, gate 1 table columns, segments or the T4 definition",
    "Re-deciding BUILD-SPEC section 4 D1-D16",
    "Customer-safe hardening"
  ],
  "constraints": {
    "tech_stack": "apx (FastAPI + React, TanStack Router, Orval), coworker-ds, bun, uv with Python 3.12; databricks-sdk; psycopg 3; fins-coworker-kit 1.1.0 vendored wheel; langgraph, langgraph-checkpoint-postgres, databricks-langchain (UCFunctionToolkit), mlflow (ResponsesAgent, genai.evaluate); Databricks Asset Bundles CLI >= 1.21",
    "workspace": "profile fraud-demo, <workspace-url>",
    "catalog": "fraud_false_decline_demo_catalog only",
    "phases": "Phase A in worktree gate-2-app touching app/ only with fakes; Phase B on branch gate-2 from main after gate 1 merges",
    "never_deploy_from": "app/ (bundle-collision hazard deletes gate 1 jobs and endpoint)",
    "key_files": [
      "prd_gate2.md",
      "docs/BUILD-SPEC.md",
      "docs/DEMO-PRD.md",
      "_ref_prd_gate1.md",
      "prd_app_shell.md",
      "app/src/fraud_false_decline_demo/backend/datasource.py",
      "app/src/fraud_false_decline_demo/backend/contract.py",
      "app/src/fraud_false_decline_demo/backend/models.py",
      "app/src/fraud_false_decline_demo/backend/router.py",
      "app/src/fraud_false_decline_demo/backend/routing.py",
      "app/src/fraud_false_decline_demo/backend/live/",
      "app/src/fraud_false_decline_demo/ui/routes/proposals.tsx",
      "app/vendor/fins-coworker-kit.lock.json",
      "resources/app.yml",
      "resources/jobs_gate2.yml",
      "src/schema/ddl/gate2.sql",
      "src/schema/functions/",
      "src/schema/grants/gate2_grants.sql",
      "src/schema/lakebase/gate2.sql",
      "src/sim/feed_simulator.py",
      "src/eval/segment_metrics.py",
      "src/agent/",
      "src/gates/t4_live_check.py",
      "src/gates/t5_write_gate.py"
    ],
    "kit_reference": "~/pnl/agentic-disputes/app/vendor (wheel sha256 47daf0a499fb9a9ae0ce2f2a68a51f932ff9646041c26899c9532bd9472a620e, source 046fa7a758208ff3c2b08764fa86cff848d6d447), services/governed_actions.py, services/case_state_adapter.py (read-only)",
    "copy_sources": "~/pnl/plays/fraud-prevention/demo-script-draft.md; ~/pnl/agentic-disputes/docs/voice-handoff/01-VOICE-STANDARD.md; ~/pnl/agentic-disputes/design-system/DESIGN-LANGUAGE.md",
    "patterns": "Same Pydantic models for mock and live; parameterized SQL only; every on-screen number is a record field; plant-first at the same git_sha recorded in ops.gate_run; cleanup in finally; grants re-applied after any table recreate; jobs use runtime-oauth for data-plane tokens; zero em dashes",
    "integrity": "DEMO-PRD section 8 is binding: vendor scores simulated, recommendation advisory, 'Assumes a 2% interchange rate', the agent proposes and a human approves, no self-applied change"
  },
  "preferred_skills": [
    "apx:apx",
    "databricks-apps",
    "databricks-unity-catalog",
    "databricks-lakebase",
    "databricks-mlflow-evaluation",
    "databricks-agent-bricks",
    "databricks-dabs",
    "databricks-jobs",
    "databricks-model-serving",
    "relentless:relentless-gates"
  ],
  "escalate_on": [
    "Creating any service principal, including fraud-demo-agent-sp (Q2), or any SP grant not declared in src/schema/grants/gate2_grants.sql or src/schema/lakebase/gate2.sql",
    "Creating any account or workspace group, including the D13 approvers group (Q3), or changing its membership",
    "Creating, reading or rotating any secret or secret scope, or any need for a PAT or gateway token (including the R3 AI Gateway fallback)",
    "Any read or write to a catalog other than fraud_false_decline_demo_catalog, or any catalog- or metastore-level grant or revoke",
    "Any FEVM action (workspace create, extend, delete, quota)",
    "Deploying from app/ or any bundle other than the root bundle target disputes",
    "Gate 1 T4 not passing offline (no live T4 against a failing offline row)",
    "A planted failure that does not make its gate fail",
    "T5 needing the agent and app to share a principal, or any change that gives the agent MODIFY on fraud.rule_version or a Lakebase routing write",
    "Any change to the gate 1 Interface, gate 1 table columns, segments or the T4 definition, or any re-decision of D1-D16",
    "A spike S1-S5 failing in a way that needs a new decision"
  ],
  "loop_guards": {
    "max_iterations": 7,
    "state_hash_check": true,
    "heartbeat_interval_seconds": 30,
    "on_stuck": "pause_and_surface",
    "state_persistence": "local_disk",
    "same_error_retry_limit": 2,
    "no_commit_between_plant_and_pass": true,
    "scratch_resource_cleanup_required": true,
    "phase_b_requires_gate1_merged": true
  }
}
```

## Parent notes 2026-10-21 night: the move to fevm-disputes-demo (Spencer decisions)

Applies to every stream. These notes override earlier notes where they differ.

1. Home is fevm-disputes-demo. Bundle target `disputes`, CLI profile `disputes-demo`. The old workspace (`demo`, `fraud-demo`) is a frozen fallback until 10/30. Do not deploy to it.
2. Streams do not deploy. No `bundle deploy`, no `bundle run`, no workspace write API, no grant, no new principal. Read-only workspace calls are allowed. The parent merges your branch into gate-2, deploys, and runs the gates.
3. First task in every session: merge state is gate-2 381a917. Make `uv run --python 3.12 pytest tests/unit -q` and (if you touch the app) `cd app && uv run pytest -q` pass before anything else. Revert `app/package.json` and `app/bun.lock` drift from `apx build`; never commit it.
4. Serverless only in disputes. No classic job clusters. Jobs use `environments` (version 4). Lakebase jobs pin `psycopg==3.3.6` (never `psycopg[binary]`: its OpenSSL fails the FIPS self-test) and `databricks-sdk==0.154.0`. Gate tasks set `max_retries: 0`. Add new jobs in the same style as `resources/jobs_setup.yml`.
5. The disputes target owns every UC schema and the scratch volume. Never declare a schema or volume under `targets.demo`.
6. Hero cohort is three segments: T3PXTRV, T3OXTRV, T3MXTRV (8e5bc23). Chargebacks are the training label (`src/features/labels.py`, `dispute.dispute_case`). Copy follows the record in `ops.gate_run`.
7. Account groups (account-level, assigned to disputes): `fraud-demo-approvers` (81400724168651), `fraud-demo-readers` (82945280613718). The app SP (<sp-id>) gets NO MODIFY on `fraud.rule_version` and is NOT a member of fraud-demo-approvers. The approver writes the routing version under their own OBO identity. T5 must prove a direct write by the app SP or the agent SP is refused. If the app needs to know whether the signed-in user is an approver, read it from the user's own OBO identity, not from an SP group membership.
8. Agent lane: build beat 3 (the portfolio agent's proposal) on fins-coworker-kit's graph (`fins_coworker.graph`, LangGraph case lifecycle). Spencer's cutoff: live in disputes by Thu 10/22 end of day. Model via AI Gateway in disputes (`databricks-claude-sonnet-5-5`).
9. Delivery: commit on your branch. When a unit of work is ready, add a line under Discoveries: `READY-FOR-INTEGRATION: <sha> <one line what, and what the parent must deploy or run>`. Do not mark Blockers for things the parent does (deploys, grants, gate runs); write them as READY-FOR-INTEGRATION requests.
10. Writing: no em dashes. Short sentences. Numbers only from gate rows or replay.

## Parent notes 2026-10-22 01:00: app-live's only goal tonight is live mode in disputes (Spencer)

1. Build what `FRAUD_DEMO_DATA=live` needs to start and to serve beats 1 to 4 against fevm-disputes-demo, in this order:
   a. `feed_simulator` (FR-4): serverless job, replays test-window authorizations in time order through `fraud-demo-scoring` and appends request, response and context to `ops.feed_event` (create the table in the job, IF NOT EXISTS). Also `ops.injector_pick` if the injector route needs it.
   b. `segment_metrics_eval` (creates `fraud.segment_metrics`) and `create_functions` (the agent's UC tool functions: read_segment_metrics, replay_routing, draft_routing_proposal) if live routes or the agent need them. Coordinate with g2-agent's resources/jobs_agent.yml: do not duplicate a job it already defines.
   c. Whatever else `app/src/fraud_false_decline_demo/backend/live/startup.py` REQUIRED_ENV needs, so the app starts in live mode.
2. Every new job follows parent notes 4 (serverless, plain psycopg, pinned SDK) and gate tasks set `max_retries: 0` and `disable_auto_optimization: true`.
3. `resources/app.yml` must validate and bind: `databricks bundle validate -t disputes -p disputes-demo` passes and every `${resources.jobs.X.id}` it references exists. The app name is `fraud-ffd-ui` (override `app_name`).
4. When done: READY-FOR-INTEGRATION with the exact deploy and run order. The parent deploys with `bundle deploy` and starts the app with `bundle run demo_app`.

## Parent note 2026-10-22 02:00: app.yml change on gate-2 (06da14f)

gate-2 removed the `feed-simulator-job` app resource and the `FRAUD_DEMO_FEED_JOB_ID` env var from `resources/app.yml` (the job did not exist, so every bundle deploy failed), and made `FRAUD_DEMO_DATA` come from `var.app_data_mode` (default `live`; disputes overrides it to `mock` until live mode is ready). The app is now bound into the disputes bundle state as `demo_app` (fraud-ffd-ui). When your `feed_simulator` job lands: merge gate-2 first, then put the resource and env var back. `test_bundle_gate2.py` fails until you do. Tell the parent in READY-FOR-INTEGRATION to switch the override to `live`.

## Lane gov ACs (2026-10-22)

- **V1 Approver-OBO Lakebase writer.**
  - A Lakebase role mapped to fraud-demo-approvers holds INSERT and UPDATE on `routing.segment_routing_active`. Read `src/schema/grants/gate2_lakebase_grants.sql` and the Lakebase identity mapping docs for how a UC group maps to a Postgres role.
  - The app performs the upsert with the approver's OBO Lakebase credential, never the app SP's.
  - Remove the app SP's write grants on that table and on `fraud.rule_version`.
- **V2 T5 six refusals.** The agent SP and the app SP each try all three layers: the broker, the UC MODIFY on `fraud.rule_version`, and a direct Postgres upsert (expect 42501). T5 passes only when all six are refused and recorded.
- **V3 Orphan check.** A `fraud.rule_version` row with no matching `ops.routing_change_audit` digest fails T5 or hygiene. Plant one in a scratch schema to prove it.
## Lane app-live ACs (2026-10-22, app screens)

- **A1** The detail page shows a plain "not found" state on a 404, never an endless skeleton. Add a test.
- **A2** One injector mechanism: save the pre-approval (version N) response in `ops.injector_pick`, and show it beside the post-approval (N+1) response. No version override in the request.
- **A3** On-screen labels:
  - The matrix says "each source at 80% fraud catch on validation".
  - The replay and T4 say "against today's routing".
  - The no-fraud segments (`fraud_catch` None) show "no fraud in window".
- **A4** Update the walker `/tmp/ffd-live/walk.py` (copy it into `scripts/walk_live.py` in this repo) so it gets the hero case from `POST /api/feed/inject-next`, not mock IDs, and walks beats 1 to 3. Approve stays out of it.
## Lane agent ACs (2026-10-22, AI surfaces)

- **G5** Tests for the six live fixes on gate-2 (6cc890c to 28b70c5) already exist. Extend them so each fails if its fix is reverted.
- **G6** `log_portfolio_agent` fails because log-time validation calls `predict`, which runs the whole agent. Log with an explicit input example, or skip validation, so logging needs no workspace env. Add a unit test.
- **G7** The agent must not depend on `configure_gateway` (Spencer has not approved it). When rate limits and inference tables are absent, it runs and logs that.
- **G8** Genie G2 and G3 are integrated on gate-2. Review them against the live data shapes (the `fraud_catch` None rows; feed `feature_source` replay) and fix any gaps.

## Parent notes 2026-10-22: unattended plan (Spencer approved). These override earlier notes where they differ.

1. **Never ask, never wait.** If something is outside these rules, or a permission check or hook blocks it:
   1. Skip it.
   2. Write it under Discoveries as `PENDING-DECISION: <item>, <why>, <recommended answer>`.
   3. Continue with the rest of your lane.
   Do not file it as a Blocker unless your whole lane is stuck.
2. **You never deploy, run a workspace job, run a gate, or write to the workspace.** The integrator (gate-2) does all of that. Read-only workspace calls are fine.
3. **Deliver with** `READY-FOR-INTEGRATION: <sha> <what>; parent: <exact deploy and job-run order>`. Keep your branch mergeable onto gate-2: start each session with `git merge gate-2`, and keep gate-2's `_relentless_state.md` out of conflicts by keeping your own.
4. **Tests green before every READY line:** `uv run --python 3.12 pytest tests/unit -q` and, if you touched the app, `cd app && uv run pytest -q`. Plant a failure before calling an AC done. Revert `app/package.json` and `app/bun.lock` drift.
5. **Decisions of 2026-10-22 that bind every lane:**
   - **Fresh-seed regenerate by 10/25:** chargeback labels; AC-7 floor of at least 20,000 hero goods and 300 hero fraud; `holdout_status` on every T4 row.
   - **The active routing row is upserted only under the approver's OBO Lakebase role** (fraud-demo-approvers). The app SP has no write on either path (UC or Lakebase).
   - **T5 passes only with all six refusals:** agent SP and app SP, against all three layers.
   - **The governance sentence, verbatim wherever governance is described:** "Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three."
   - **One injector mechanism:** save the pre-approval (version N) response in `ops.injector_pick`, and show it next to the post-approval (N+1) response. No version override in the request.
   - **On-screen labels:** the matrix says "each source at 80% fraud catch on validation"; the replay and T4 say "against today's routing".
   - **An orphan check:** a `fraud.rule_version` row with no matching `ops.routing_change_audit` digest fails T5 or hygiene.
   - **Hero cohort:** three segments; T4 bar 20% (`MAX_RATIO` 0.80).
6. **Never commit** `~/pnl/plays/fraud-prevention/deck/*.pptx` or `demo-script-draft.md`; another session owns them.
7. **Writing:** no em dashes; short sentences; numbers only from gate rows or replay.

## Lane gov: kit adoption (Spencer 2026-10-22, "exploit the coworker kit")

- **V4** Make `apply_routing_change` a kit `ToolSpec` (consequential effect, `Capability` for approvers) in a kit `ToolRegistry`, wired through the existing `ExactApprovalBroker`. Replace the inline definition in `backend/live/governance.py`. Use the registry's input validation and audit fields; do not hand-roll them. A test fails if the tool is called outside the registry.
- **V5** Make every routing change reconstructable with `fins_coworker.mechanics.reconstruction`: from the proposal digest, the approval record and `ops.routing_change_audit`, rebuild who proposed, who approved, the exact rows, and the before and after versions. A test reconstructs a fake change end to end.
- **V6** Read the approver check from a kit `RosterProvider` built from the user's OBO groups (fraud-demo-approvers), not from hand-built group code.

## Lane agent: kit adoption (Spencer 2026-10-22, "exploit the coworker kit")

- **G9** Meter every model call (the portfolio agent, Genie G2 explain, G3 analyst chat) with `fins_coworker.mechanics.gateway`: request tags plus a `SpendLedger` with a per-operator budget. The agent SP and each signed-in user are operators.
  - When a budget is spent, the surface refuses with a plain message, never a silent stop.
  - Follow how disputes-demo and aml-coworker use it (`~/pnl/plays/disputes-demo/build`, `~/pnl/plays/aml-coworker/build`).
  - Tests: one for the ledger and one for the over-budget refusal.

## Gate 3: the kit's coworker shell (Spencer 2026-10-23, read first; overrides older notes where they differ)

Why: Spencer saw fraud next to disputes and chose the coworker shell ("the kit is supposed to help the fraud app"). The kit UI package (`~/pnl/fins-coworker-kit/ui`) is a framework-neutral contract: `coworkerStages` (intake, evidence, recommendation, approval, execution, reconstruction), `requiredRegions` (case-workspace, coworker-dock, evidence-view, approval-interrupt, decision-record) and `validateShellExtension`; it says React components implement it "in the next phase". Gate 3 is that phase, with fraud as the first consumer. Disputes and AML are untouched until after 10/30. Plan: `~/.claude/plans/whats-the-next-step-mossy-graham.md`.

- **CS-0 Beat 3 on the hero segments (P0).** The pending proposal routes hero segments, or Spencer has the per-segment numbers on one basis to decide rule vs data. The proposal's per-segment catch and the champion T4 agree on the same window and threshold, or the card states the difference. demo_reset and preflight PASS.
- **CS-1 Shell components in the kit.** AppShell, AgentDock, ModeSwitch, WaitingQueue, CheckpointCard, ConfirmDialog, RecordSpine, LiveTrace, PlanChecklist, Dossier and BudgetTile ship in the kit's UI package (or coworker-ds if the kit is the wrong home, with the reason recorded). They are props-driven and domain-free. Each region extension passes `validateShellExtension`. Stories and tests are included, and a test fails on disputes or AML vocabulary.
- **CS-2 Fraud consumes the shell.** Every fraud screen renders inside AppShell: the queue in case-workspace, the agent dock in coworker-dock, detail and comparison in evidence-view, the checkpoint card in approval-interrupt, and the record spine plus dossier in decision-record. No disputes JSX is copied into fraud. A fraud test runs `validateShellExtension` on every region it mounts.
- **CS-3 Agent dock from facts.** `/api/standup` returns the agent's first-person brief for the signed-in user from queried facts: authorizations watched, hero false declines, the pending proposal and items waiting. Each sentence carries its source. LLM phrasing passes the existing number check or falls back to a template. A planted wrong number is rejected.
- **CS-4 Waiting queue.** `/api/queue` lists the pending proposal and the top flagged hero false declines, with one action each, under the user's OBO.
- **CS-5 Live agent steps.** `/api/agent/runs/{id}/steps` streams or polls the portfolio agent's steps (metrics read, candidate selected, replay per segment, card drafted, number check, proposal recorded) from the agent's own record. LiveTrace and PlanChecklist render them. A failed run shows HaltBanner.
- **CS-6 Real record checks.** Each decision-record row carries a computed check: digest recomputed, UC version present, Lakebase active row matched. The UI shows only what the check returns, and the literal "verified" without a check is gone. A planted tamper flips the check to failed.
- **CS-7 Reconstruction dossier.** `/api/proposals/{id}/reconstruct` routes `backend/live/reconstruction.py reconstruct()`. The Dossier shows who proposed, who approved, the exact rows, and the before and after versions for an approved change.
- **CS-8 Spend and identity.** `/api/spend` returns per-operator and fleet tokens and USD from the SpendLedger (`backend/ai/budget.py`) plus the agent SP meter (`src/agent/spend.py`), shown in BudgetTile. `/api/me` returns the roster-resolved desk (kit RosterProvider); no hard-coded desk text.
- **CS-9 Override with reason.** The checkpoint card offers "Override with reason", recorded append-only beside the approval record. It never writes routing.
- **CS-10 Auditor (gov-critical, dual review).**
  - Account group `fraud-demo-auditors` (Connor Lachman, once Spencer confirms the email), made through account SCIM and assigned to this workspace.
  - IaC grants: SELECT only on the record tables, never MODIFY.
  - `POST /api/auditor/verify` reads the record and attempts one write under the auditor's own OBO that UC refuses (real 42501), shown live.
  - An auditor pip on the identity chip.
  - A gate check fails on a planted auditor MODIFY.
- **CS-11 MCP (dual review).** A `mcp-fraud` Databricks App exposes read tools and advisory writes under the caller's OBO, with no approve and no routing-write tool. Its tool list comes from the same kit ToolRegistry digest as the app; a contract test enforces it. Claude Desktop config and Genie Code registration are documented.
- **CS-12 Visible progress.** Each merge window that changes the UI ends with a live headless-Chrome walk of every changed region, saved to `docs/screenshots/<date>/`, and a screenshot sheet sent to Spencer.

Cut lines:
- Sat 10/24 12:00: the shell live (CS-0 to CS-9), then rehearsal 1.
- Sat 18:00: CS-10 and CS-11 green, or deferred to after the call and reported.
- Sun 10/25 23:59: freeze.

