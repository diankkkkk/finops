# PRD: Gate 1, fraud false-decline demo (data, model, scoring)

**Version**: 1.0 | **Status**: Draft | **Date**: 2026-10-19 | **Slug**: gate1

## Parent session notes (2026-10-19, read first)

- **FR-0 is done by the parent session. Do not rerun the preflight.** `preflight/results-2026-10-19.json`: RTM pass on DBR 19.9 (`19.x-scala2.13`, Spark 4.2.0, 14,175 rows under the real-time trigger; plan check unavailable under Spark Connect), Ray pass on DBR 19.9 ML (`19.x-cpu-ml-scala2.13`, Ray 2.37.0). Serving passed on the 10/19 rerun (`serving.pass = true`, Genie C1); AC-1 is met.
- `18.x-scala2.13` is DBR 18.3 (Spark 4.1.0). Its RTM probe saw 0 rows in last progress. Informational only. Gate 1 runtimes: `19.x-scala2.13` for Spark jobs and `19.x-cpu-ml-scala2.13` for Ray (bundle variables `dbr_spark_version`, `dbr_ml_version`).
- Workspace facts: node type `c5d.xlarge` works; the public DBFS root is **disabled** (use UC Volumes for checkpoints and scratch); MLflow experiments must not reuse a workspace folder name; the metastore is shared (stay in `fraud_false_decline_demo_catalog`). Pay-per-token routes exist for `databricks-claude-sonnet-5-5` and `databricks-claude-haiku-5-5` (D6, gate 2).
- Python locally: `uv run --python 3.12`; `mlflow[databricks]` fails to resolve on 3.14 (`whenever` needs Rust), so use plain `mlflow` plus `databricks-sdk`.
- Gates are loosened (BUILD-SPEC §5): don't wait for review between ACs. Commit to a `gate-1` branch, open one PR to main at the end. Don't merge (the merge rule isn't in place yet).
- Pace target: data and T7 tonight 10/19, model and T4-offline 10/20, endpoint with T1/T2 10/21.
- **Parent directive 10/20 (we are behind): T4 fast loop at 10% scale.** Add a `scale` job parameter to `generate_history` (default 1.0; it scales `n_cardholders` and `target_authorizations` together and keeps prevalence and segment mix). Write scaled runs to schemas with an `_s10` suffix so they never mix with full history. Iterate generator knobs + training + T4 at `scale=0.1` until T4 passes on the in-training proxy split (days 31-55 train / 56-65 eval, never the test window). Then generate the full 5M once and run the real AC-4..AC-12 on it. Each knob change is still logged in Discoveries and still counts toward the 3-iteration T4 limit. NFR-4 power checks run at full scale only. If a full 5M generation is already running when you read this, let it finish, then switch to the fast loop for tuning.
- **R3 RESOLVED by the parent session (2026-10-20, approved by Spencer). Use it; do not create other principals or secrets.**
  - Service principal `fraud-demo-scoring-sp`, application id `<sp-id>`. Entitlement: `workspace-access` only.
  - Secret scope `fraud-demo` holds keys `scoring-sp-client-id` and `scoring-sp-client-secret` (30-day lifetime).
  - Lakebase project `fraud-demo-online`, branch `production`, Postgres database `fraud_online`. Role for the principal: OAuth (`LAKEBASE_OAUTH_V1`), USAGE + SELECT on schemas `features` and `routing`. Verified: a read as the principal works; an INSERT into routing is refused.
  - Serving endpoint env vars, declared in the bundle as secret references only: `DATABRICKS_HOST` (the workspace URL), `DATABRICKS_CLIENT_ID={{secrets/fraud-demo/scoring-sp-client-id}}`, `DATABRICKS_CLIENT_SECRET={{secrets/fraud-demo/scoring-sp-client-secret}}`.
  - In the container: `WorkspaceClient(auth_type="oauth-m2m")` from those env vars, then `postgres.generate_database_credential(endpoint=...)`, connecting as `user=<application id>`.
  - Refresh the token every 30 to 40 minutes on a background thread, never on the request path (NFR-9).
  - AC-15 and AC-17 to AC-20 are unblocked.
- **Endpoint deploy failure, diagnosed by the parent (10/20).** `fraud-demo-scoring` v1 failed with `DEPLOYMENT_FAILED`: `[mlflow_parse] ValueError: default auth: cannot configure default credentials`.
  - The deployed `environment_vars` contain every key from `resources/serving.yml` **except `DATABRICKS_HOST`**. Model Serving drops or overrides the `DATABRICKS_*` host variable, so `WorkspaceClient(auth_type="oauth-m2m")` has no host.
  - Fix:
    - Use app-owned names: `FRAUD_DEMO_HOST`, `FRAUD_DEMO_SP_CLIENT_ID` and `FRAUD_DEMO_SP_CLIENT_SECRET` (the same secret references).
    - In `src/serving/feature_provider.py`, build `WorkspaceClient(host=..., client_id=..., client_secret=..., auth_type="oauth-m2m")` explicitly from them.
    - Never create the client at import or model-parse time. Create it lazily in `load_context`, or on first use.
  - Then redeploy, read the endpoint's server logs, and continue with AC-15.
- **T4: only the plant row exists** (`swap_scores`, passed=false, relative reduction 0.031, SHA 27599f1). Run the real T4 (`plant=none`) next. The local pytest wrapper died with the previous session; the job result is in `ops.gate_run`.
- **T4 iteration 1 is built by the parent (10/20 night), Spencer-approved: "knob + catch margin". One full regenerate, one honest test.** Branch `t4-knob`, worktree `~/fraud-false-decline-demo-t4`. Do NOT implement either change here, and do not run a 10% loop; the fast loop is dropped.
  - **GO (parent, 10/21 early): merge the `t4-knob` tip (220b120) into `gate-1` now (`git merge --no-ff t4-knob`), then run `create_tables` (new `ops.t4_source_matrix`) and the full sequence below. Genie Code reviewed the realism pass; its one finding is fixed.** After the merge, `t1_run.py` must read the pool size from the live endpoint's `LAKEBASE_POOL_MIN/MAX` environment vars (the provider defaults are now None), and set the Lakebase endpoint min CU to 4 for the run and restore it after, alongside `no_suspension`. Deploy for T1 with `--var scoring_workload_size=Large --var lakebase_pool_min=16 --var lakebase_pool_max=16`.
  - **T1 is a stated limit, not a blocker (parent, 10/21, per Spencer's 10/20 rule).** AC-20 failed at 0285671 with the full R2 mitigation (Large, pool 16/16, Lakebase min and max CU 4, no suspension, scale-to-zero off): e2e p50 82.4 / p95 197.9 / p99 288.0 ms; server_total 59.8 / 155.2 / 247.2; feature_lookup 40.0 / 119.0 / 182.4; serving_overhead 18.2 / 58.7 / 91.2; 514.7 QPS, 0 failures, load-generator CPU mean 16%. Do not tune further and do not escalate. Record AC-20 as `LIMIT` (not PASS) in the state file with these numbers, restore Small and scale-to-zero and suspension (R9), then do AC-23 and AC-24 and stop for the gate 1 PR. The root cause (the Lakebase lookup queues under load: 13 ms sequential, 40 ms p50 at 50 clients) is post-call work.
  - **T1 is a stated limit (parent, 10/21, per Spencer's 10/20 decision).** AC-20 at 0285671 with full R2 mitigation: e2e p50 82.4 / p95 197.9 / p99 288.0 ms; feature_lookup p50 40.0 / p99 182.4; serving_overhead p99 91.2; 0 failures; 515 QPS. Nearly identical to the Small / pool 2-8 run, so capacity is not the bottleneck. Record AC-20 as `stated_limit` in Discoveries (not an ESCALATION, not a blocker) and continue to AC-23, AC-24 and the gate 1 PR. One read-only diagnostic before the PR: run `EXPLAIN (ANALYZE, BUFFERS)` on `feature_provider.LOOKUP_SQL` against the Lakebase online store and list the indexes on the card and account feature tables (`pg_indexes`). Record the plan in Discoveries. Do not change tables, indexes or the lookup; if the plan shows a sequential scan, write it up for the parent. Restore Small, scale-to-zero on and suspension after (R9).
  - **AC-23 with T1 as a stated limit (parent, 10/21):** for T1, AC-23 requires the plant row (`delay_60ms`, passed=false) and the real row at the same SHA, with the real row recorded and named in `tests/gates/test_plant_pairs.py` (or wherever AC-23 lives) as a stated limit, with its four latency parts. The other gates keep plant-fail then real-pass. Amend the test that way, commit, re-run AC-23, then open the gate 1 PR (do not merge).
  - **Blockers section convention (parent, 10/21):** put a line under `## Blockers` only for a real stop, and start it with `BLOCKED:` or `ESCALATION:`. Informational notes go under Discoveries. The watcher stops only on those two words.
  - **AC-7 floor amended (parent, 10/21, Spencer):** NFR-4 goods floor 20,000 to 10,000 (fraud floor 60 unchanged). Session 19 measured 11,592 goods and 493 fraud in the two-segment hero cohort; keep the current history, no regenerate. `tests/gates/test_generator_targets.py` asserts `>= 10_000`. Re-run AC-7, then continue (gate_t4 after the training run).
  - **Realism pass = T4 knob iteration 2 (Spencer 2026-10-20, all decided; on `t4-knob`).** Workspace check on the 10/20 data: at equal 90% catch the issuer model won all 12 measurable segments at about 0% false declines (vendor signals were model inputs, fraud amounts and new devices were near-labels). Changes:
    - Generator: `device_switch_rate` 0.10 to 0.25, new `browser_switch_rate` 0.30, `new_device_cnp` 0.9 to 0.6; new fraud type `synthetic_identity` on accounts under a year old (own devices, domestic, ordinary amounts; industry data model case type `synthetic_identity`); network signal on it x0.15; bureau `synth_lift` 0.8, consortium 0.15; bureau `new_account_points` 380 to 220. Prevalence 0.174% (AC-4).
    - Issuer model inputs: `definitions.MODEL_FEATURE_NAMES` = the feature vector minus `plaid_signal`, `ews_signal`. The vector and `ml.auth_features` are unchanged (the endpoint still recomputes the consortium and bureau scores from them). Train, explain, batch score, serving and T2 use the model list. This changes the Interface's reason feature list (19 names); the app track reads names from the response.
    - Hero cohort: `HERO_SEGMENTS` = T3OXTRV, T3MXTRV (card-not-present travel). Card-present travel stays on the network score: it is a narrow network win on this data. This is a T4 definition change Spencer made.
    - AC-25 source matrix in `gate_t4`, table `ops.t4_source_matrix` (new DDL in `ops.sql`: run `create_tables` first). Rule: each source at the same 80% catch per segment, chosen on validation (Spencer chose this over C14's baseline-catch rule, which is degenerate where the baseline catches almost nothing).
    - Local proxy matrix (days 31-50 train, 51-65 eval, at 80% catch): bureau wins T1ODRET (7.6% vs issuer 55%), network wins T3PXTRV narrowly, issuer wins the hero segments and the rest. `scripts/matrix_check.py` reproduces it.
    - The scoring unit-test fixture booster is a stand-in until the retrain; after `log_scoring_model`, run `scripts/make_scoring_fixture.py` and commit the fixture, which re-arms `test_serving_matches_batch_and_contract`.
    - T1 after the regenerate (Spencer, R2 mitigation): deploy with `--var scoring_workload_size=Large`, set the Lakebase endpoint min CU 4 for the run, and pool `min_size=max_size=16` in `feature_provider.py`; then the AC-19/AC-20 pair once. If p99 is still at or above 50ms, record the four parts and stop (a stated limit, not a blocker).
  - ~~MERGE NOTE (parent, 10/20 night): merge the `t4-knob` branch tip (501f7a2 plus later parent commits), 19/19 unit tests pass. It also switches the generator to a fresh seed, 20261020 (Genie A10, Spencer 2026-10-20), so the regenerate writes a new history whose test window nobody has seen.** As soon as the T1 pair (AC-19, AC-20) finishes and no gate job or gate pytest is running, run `git merge --no-ff t4-knob` on `gate-1` and start the sequence below. The merge touches no file `gate-1` changed since c98339f. Never merge while a gate test is running: gate tests assert `git_sha == HEAD`.
  - Earlier result: the real T4 run at 27599f1 cut FDR to 0.011 against 0.123, but caught 0.895 against 0.940 (hero test: 27,094 good, 248 fraud). t* matched baseline catch exactly on validation, so the test comparison was a coin flip.
  - **Knob (generator, `src/data/generator/authorizations.py::fraud()`):** `fraud.hero_fraud_mult: 2.7` adds cross-border cash-out incidents on 5y+ premium cards (`is_t3_premium` pool), with start times uniform over all 90 days, so validation and test keep the same fraud mix. `card_testing.rate` 0.0056 to 0.00196 and `account_takeover.rate` 0.0180 to 0.0063 (0.35x) keep overall prevalence inside AC-4. Measured on 8 chunks: hero cash-out fraud 224 to 538 (2.4x), prevalence 0.168%. Unit test `tests/unit/test_hero_fraud_knob.py` (plant: knob off leaves hero fraud unchanged).
  - **Catch margin (evaluator, `src/gates/t4_offline_eval.py`), a T4 method amendment approved by Spencer 2026-10-20:** t* = highest threshold whose validation hero catch is at least the baseline's validation catch plus 2 binomial standard errors, `sqrt(p(1-p)/n_val_fraud)`, capped at 1. `CATCH_MARGIN_Z = 2.0` is fixed before the rerun and recorded in metrics and run config. The pass rule on test is unchanged.
  - **AC-11 amended (Genie C3, Spencer 2026-10-20):** the swap plant records `passed = false` and a relative reduction below 5% (no material gain). With the margin, the network score has to catch more than the baseline, so the reduction goes negative.
  - **Sequence after the merge note:** full regenerate (`generate_history`), re-run grants if tables were recreated, features + Ray retrain, batch score, re-seed Lakebase; then AC-3 to AC-12, AC-16, AC-22 (AC-11 plant before AC-12 real); then redeploy the endpoint on the new champion and re-run T2 (and T1 if the model changed size). Each long job: record the run id and end the session.
  - This is knob iteration 1 of 3. If T4 fails, escalate with the numbers; do not start iteration 2.
- **T1 AC-20 diagnosis by the parent (10/20 night, session 15 result at 7caf8d6: e2e p99 901ms, p50 444ms, 20,080/25,571 failures, server_total p99 590ms, feature_lookup p50 127ms).** The endpoint ran at the default `scoring_workload_size: Small` (about 4 concurrent) against 50 clients with no think time. The session 13 deploy set only `scoring_scale_to_zero=false` and `lakebase_no_suspension=true`. The failures and the queueing come from that, so do not change the measurement point or the feature lookup (Genie section 7).
  - Fix (Genie P1): the T1 deploy adds `--var scoring_workload_size=Large`. `t1_run.py` records `workload_size` and the Lakebase min CU and pool size (`min_size=2, max_size=8` per worker, Genie P3) in the run settings, and fails fast if the live endpoint is not Large, the same way it already fails on scale-to-zero. It also records load-generator CPU (Genie P9) and marks QPS informational (Genie A2).
  - **Order: do the T4 merge and full regenerate FIRST** (see the merge note). It redeploys the endpoint on a new champion, so T1 runs once, on the final model: re-run AC-19 (plant) then AC-20 at the same SHA, both on Large. Afterwards set Small, scale-to-zero on and suspension back (R9).
  - If p99 is still at or above 50ms on Large, record the four latency parts and escalate. Do not tune further without the parent.
- **Genie review round 1 (10/20 doc snapshots), dispositions.** Cite the finding ID when acting on one. Resolved in repo: C1, A1 (`explain=full`), A6, C11, P7, the §6 lock. Spencer decided: C3 (above), C12 (neutral source labels), S7 (gate 2 scripted injector), C6 (screen numbers on the routing population), C7, C8, P4, S6, C4, A4; these land in DEMO-PRD and prd_gate2, not in gate 1 code. Gate 1 items to fix in this loop: A2 (state in the T1 row that QPS is informational), A5 (AC-6 recompute in SQL against `condition_logic`, independent of the Python routing function), P1 (record the endpoint workload size in the T1 row), P3 (record the Lakebase min CU and pool size in the T1 row), P9 (record load-generator CPU in the T1 row).
- **If the routing tables are rebuilt, re-run the grants:** `GRANT SELECT ON ALL TABLES IN SCHEMA features|routing TO "<app id>"`. The SELECT grant is on existing tables only. A recreated table loses it, and AC-15 then fails with 42501.
- **Parallel work exists:** an app track runs in a separate worktree (`~/fraud-false-decline-demo-app`, branch `gate-2-app`) against a mock of the Interface contract in this PRD. Don't change Interface field names or types without writing the change into Discoveries, because the app depends on them.

## Summary

Gate 1 builds the substrate the whole demo stands on: synthetic card authorizations in the Databricks Payments & Fintech industry data model shape with four score sources per authorization (F1, F2), the issuer in-house XGBoost model trained on Ray with TreeSHAP reasons and registered in Unity Catalog with a `champion` alias (F3), and one synchronous serverless scoring endpoint that reads features, vendor signals and segment routing from Lakebase (F5). It matters because every later beat (the decline, the compare, the agent, the approval) reads these tables and calls this endpoint. The primary success metric is T4 offline: in the hero cohort, on held-out labeled history, the in-house model's false-decline rate is at least 30% lower than network score plus rules at equal or better fraud catch. Gate 1 also passes T1 (p99 under 50ms end to end), T2 (TreeSHAP reasons on every in-house score) and T7 (no PAN-shaped values), and each of those four tests is first shown to fail on a planted failure. F4 and T6 wait for the Confluent keys.

## Background

**What exists today (repo at `38cda15`, 2026-10-19).**
- `README.md`: target layout (`databricks.yml`, `src/data/`, `src/model/`, `src/features/`, `src/serving/`, `app/`, `src/agent/`, `docs/`). No `databricks.yml` and no `src/` yet.
- `docs/DEMO-PRD.md` Rev 2: F1 to F12, T1 to T8, integrity rules §8 (binding), gates §10.
- `docs/BUILD-SPEC.md`: §1 data model mapping and extensions E1 to E3, §2 generator spec, §3 architecture, §4 decision log D1 to D16 (settled, not re-decided here), §5 build process.
- `preflight/run_preflight.py`, `preflight/rtm_hello.py`, `preflight/ray_hello.py`: gate 0 compute preflight, self-cleaning. Uses `uv run` with an inline script header (`requires-python = ">=3.11,<3.14"`), the Databricks SDK, `jobs.submit` with `SINGLE_USER` on-demand clusters, and prints `PREFLIGHT_<NAME> {json}` lines that the driver parses.
- `preflight/results-2026-10-19.json`: **`pass: false`**, `rtm_runtime: null`, `ray_runtime: 18.2.x-cpu-ml-scala2.13`, `fatal: "required runtime not available (RTM needs 18.3+)"`.

**Preflight finding.** `pick_versions` in `preflight/run_preflight.py` matches only `\d+\.\d+\.x-...` keys. A major-only key such as `19.x-scala2.13` or `19.x-cpu-ml-scala2.13` (the form the script's own `--rtm-runtime` help text uses) never matches, so the "no 18.3+" result is likely a false negative and the Ray pick (18.2 ML) is not the DBR 19 ML the brief asks for. Gate 1 starts by fixing the picker and rerunning preflight (FR-0). The serving check never ran because the script exits on `fatal` before submitting jobs.

**Problem this gate solves.** There is no data, no model and no endpoint. Without them nothing on screen is real, and T4, the story's proof, cannot be checked.

**Prior art.** Ed Bullen's EMEA bank-fraud demo (pattern only, no code copied). The Disputes build's model-native extension pattern for industry data model gaps.

## Research Inputs

Skills and sources consulted on 2026-10-19 (read-only; nothing was run against the workspace):

| Source | Why | What it confirmed |
|---|---|---|
| Industry data model DDL via `gh api`, `databricks-industry-solutions/databricks-industry-data-models`, `data-models/payments_fintech/v1/mvm/schemas/`, latest commit on that path `ce365f109d3d7050c7000ab2cdaa6f08dd682fb1` (2026-06-08) | Exact column names | Column lists in Design, Data model. Gaps listed below. |
| `databricks-ml-training` (SKILL.md, `references/custom-pyfunc.md`, `references/genai-agents.md`) | pyfunc packaging, UC registry, passthrough auth | Models-from-code (`python_model="<file>.py"`, `mlflow.models.set_model`), pinned `pip_requirements`, `code_paths` for shared modules, `mlflow.models.predict(..., env_manager="uv")` as a pre-deploy check, `mlflow.set_registry_uri("databricks-uc")`, aliases not stages, experiment parent folder must pre-exist. Passthrough auth needs `resources=[...]` at log time; the listed Lakebase resource is `DatabricksLakebase(database_instance_name=...)`, which is Provisioned-era naming. Autoscaling support for that passthrough is **not confirmed** (Risk R3). |
| `databricks-model-serving` | Endpoint lifecycle | Readiness is `state.ready == READY` plus `state.config_update == NOT_UPDATING`; version swap needs alias repoint **and** `update_endpoint`; endpoints created by a deploy SP are hidden by the UI "Owned by me" filter. |
| `databricks-lakebase` (SKILL.md, `references/connectivity.md`, `references/computes-and-scaling.md`) | Online store from a serving container | Autoscaling only (Provisioned is retired; use `w.postgres`, not `w.database`). OAuth DB credentials last 1 hour, refresh every 30 to 40 minutes, inject at connect time into a pool. Scale-to-zero default 5 minutes, wake about 100ms at min CU; HA disallows scale-to-zero. 0.5 to 32 CU autoscale. |
| `databricks-dabs` plus local `databricks bundle schema` (CLI v1.21.0) | Bundle-created Lakebase and serving | Resource types exist: `postgres_projects`, `postgres_branches`, `postgres_endpoints` (`autoscaling_limit_min_cu`, `autoscaling_limit_max_cu`, `no_suspension`, `suspend_timeout_duration`), `postgres_databases`, `postgres_roles`, `model_serving_endpoints` (`route_optimized`, `ai_gateway`, `tags`). Confirms D14 is buildable. |
| `databricks-synthetic-data-gen` | Spark generation at 5M rows | Spark plus Faker inside `pandas_udf`, `spark.range(N, numPartitions=64+)` for 1M+ rows, no driver loops or `.collect()`, write parents first then children with valid FKs. Faker's phone and credit-card providers are T7 hazards and are banned here. |

**DDL gaps found (no new decisions; handled inside BUILD-SPEC §1 and §4):**
1. `transaction.authorization` has no `response_code` or `decline_reason` (E1 confirmed). `payment_txn` does have `decline_reason`.
2. `fraud.score_event.event_source` allows only `scoring_engine|rule_engine|ml_model` (E2 confirmed).
3. `cardholder.segment` is a segment **definition** table. No table carries a `segment_id` FK (checked across transaction, fraud, cardholder). `segment_code` must match `^[A-Z0-9]{3,10}$`, so codes cannot contain underscores. Segment membership is per authorization (channel, cross-border and MCC vary by auth), so it is derived, not stored (see Data model).
4. Channel enums differ: `authorization.payment_channel` is `online|mobile|pos|mpos|api`, `score_event.channel` is `web|mobile|pos|atm|api`. Map `online` to `web`.
5. `score_event.fraud_score` and `authorization.fraud_score` are `DECIMAL(18,2)`. A probability such as 0.0015 rounds to 0.00, so all scores are written on a 0 to 999 scale.
6. `score_event.latency_ms` is `STRING`.
7. T7 hazards in the DDL: `cardholder_profile.primary_phone` allows up to 15 digits; any `BIGINT` id of 10^12 or more renders as a 13+ digit value; `pan_token`, `dpan_token`, `auth_reference_number`, `external_customer_code` are free strings.

## Goals

- G1: History in UC in the industry data model shape: 50,000 cardholders (plus or minus 1%), 5,000,000 authorizations (plus or minus 5%) across exactly 90 days, fraud prevalence 0.15% (plus or minus 0.03 percentage points), four `score_event` rows per authorization.
- G2: T4 offline passes: hero-cohort false-decline rate of the in-house model at most 0.70 times the baseline's, with fraud catch at least the baseline's, on the held-out test window.
- G3: T1 passes: end-to-end p99 under 50.0ms over a 60-second burst from 50 concurrent clients, zero failed requests, with serving overhead and end-to-end reported separately and QPS reported next to 5,000 TPS.
- G4: T2 passes: 100% of in-house scores returned by the endpoint carry TreeSHAP reasons that satisfy additivity.
- G5: T7 passes: zero PAN-shaped values across every table in `fraud_false_decline_demo_catalog`.
- G6: Each of T1, T2, T4, T7 has a recorded failing run on a planted failure before its passing run, at the same git SHA.
- G7: Everything deploys from `databricks.yml` with one target `demo`; all compute auto-terminates; no scratch endpoint survives the gate.

## Non-Goals

- F4 (RTM features) and T6 (freshness) until Spencer supplies the Confluent bootstrap URL and API key. The online feature write path is a stub interface plus a batch seed. Do not fake RTM, do not label batch-seeded features as real-time, do not create a Kafka stand-in.
- The live simulator job (D10) beyond what T1 needs. The Locust burst is the gate 1 caller.
- F6 to F12: the app, comparison view, MLflow evaluation job (F7), agent, approval broker and UC approvers grant (D13), rules replay, explain-on-demand, `fraud.alert` population. The `fraud.alert` table is created empty.
- Routing changes. Gate 1 seeds routing version 1 only. No code path in gate 1 writes a new `rule_version` row or changes the Lakebase active routing row after seeding.
- Real vendor data, real PAN, BIN or IIN values, Faker credit-card or phone providers.
- New design decisions. BUILD-SPEC §4 D1 to D16 stand as written.
- Any catalog other than `fraud_false_decline_demo_catalog`, any workspace other than profile `fraud-demo`.
- The T3, T5 and T8 tests, and the live T4 check (gate 2).

## Requirements

### Functional

- **FR-0 Preflight rerun.** Fix `pick_versions` in `preflight/run_preflight.py` to accept major-only keys (`19.x-...`) and to prefer DBR 19 ML for Ray. Rerun preflight and write `preflight/results-<date>.json`. Gate 1 compute uses the runtimes that pass: Ray and serving must pass before FR-6 and FR-9 run. RTM may stay failing at gate 1 (F4 is out), and the result is recorded, not hidden.
- **FR-1 Bundle.** `databricks.yml` with one target `demo` (D14), variables at least `catalog` (default `fraud_false_decline_demo_catalog`), `dbr_spark_version`, `dbr_ml_version`, `node_type_id`, `lakebase_project_id`, `scoring_endpoint_name`, `scoring_scale_to_zero`, `lakebase_no_suspension`, `confluent_secret_scope` (declared, unused at gate 1). Resources: UC schemas, jobs, the Lakebase project and endpoint, the serving endpoint.
- **FR-2 UC schemas and tables.** Create schemas `transaction`, `cardholder`, `fraud`, `idm_ext`, `ml`, `ops` in the catalog. Base tables are created from DDL vendored from the upstream commit pinned in FR-2a, with only the catalog name rewritten, so every column, type, comment and tag matches upstream. Tables: `transaction.payment_txn`, `transaction.authorization`, `cardholder.cardholder_profile`, `cardholder.cardholder_account`, `cardholder.pan_record`, `cardholder.segment`, `fraud.score_event`, `fraud.fraud_rule`, `fraud.rule_version`, `fraud.fraud_case`, `fraud.alert`.
  - **FR-2a** `src/schema/vendor_ddl.py` fetches the three DDL files at a pinned commit SHA (initially `ce365f109d3d7050c7000ab2cdaa6f08dd682fb1`), keeps only the tables above, rewrites `payments_fintech_ecm` to `${catalog}`, and writes `src/schema/ddl/*.sql` plus `src/schema/ddl/UPSTREAM.json` (repo, path, SHA, fetch date, table list).
  - **FR-2b** Extensions E1 to E3 in `idm_ext` (DDL in `src/schema/ddl/idm_ext.sql`), each with a table COMMENT naming the gap and "routed upstream".
- **FR-3 Segments.** 72 segment definitions (tenure band 3 x channel 3 x cross-border 2 x MCC group 4) in `cardholder.segment`, `assignment_method = 'rule_based'`, `criteria_version = 'v1'`, codes per Data model. One pure function `src/common/segments.py::segment_code(...)` assigns a segment to an authorization and is imported by the generator, training, batch scoring and the endpoint.
- **FR-4 Generator (F1, F2).** A Spark job (`src/data/generate_history.py`, config `src/data/config/generator.yml`, fixed seed) writes cardholders, accounts, PAN records, payment transactions, authorizations, score events (four sources), routing version 1, fraud cases and ground truth, per BUILD-SPEC §2:
  - Tenure bands, channels, cross-border and MCC groups skewed, not uniform. Amounts log-normal by MCC group.
  - Hero cohort: segments `T3?XTRV` (any channel) where the account tier is `platinum` or `enterprise`. 5y+ cross-border travelers are at least 80% premium tier and travel often.
  - Fraud patterns: card testing (small online bursts), account takeover (new device plus high-value digital goods), cross-border cash-out. Fraud is spread so the hero cohort has fraud to catch (see NFR-4).
  - `network_di` score carries the planted cross-border travel penalty that does not depend on tenure. `plaid` carries the account-linkage freshness bias, `ews` the new-account bias. All three are produced by one deterministic module `src/common/vendor_sim.py` so history and live scores come from the same code.
  - `authorization.auth_status` is the historical decision under routing version 1 (network score plus static rules) for every authorization.
  - Ground truth for every authorization in `idm_ext.auth_ground_truth` with `label_source = 'simulator'`. `fraud.fraud_case` rows only for fraud that routing version 1 approved (the chargeback-visible subset).
  - Table and column COMMENTs on every simulated-score table state "SIMULATED, not vendor output"; UC tag `simulated = true` on `fraud.score_event` and `idm_ext.score_event_ext`.
- **FR-5 Training features.** `src/features/definitions.py` is the single definition of the model feature vector (names, order, dtypes). `src/features/build_training_features.py` computes point-in-time features on Spark (strictly before `request_timestamp`) into `ml.auth_features`.
- **FR-6 Model (F3).** `src/model/train_xgb_ray.py` on DBR 19 ML classic (or the FR-0 passing ML runtime): `ray.util.spark.setup_ray_cluster`, distributed XGBoost training on Ray, time-based split (Data model, Splits), class imbalance handled with `scale_pos_weight`, MLflow tracking. Registers `${catalog}.ml.issuer_inhouse_xgb` and sets alias `champion`. Run tags record `trainer=ray`, Ray version, DBR version and the git SHA.
- **FR-7 TreeSHAP.** Reasons are exact TreeSHAP from XGBoost (`pred_contribs`). `src/model/explain.py` turns contributions into the top 5 reasons by absolute contribution, each with feature name, feature value, signed contribution and direction. One code path for batch and serving.
- **FR-8 Batch scoring.** `src/model/batch_score.py` writes the `issuer_inhouse` `score_event` row for every authorization (`model_version` = the champion version, `reason_code` = top reason feature, `feature_set_hash` from FR-5). Rows in the training window are in-sample; T4 and later F7 read only the test window.
- **FR-9 Scoring endpoint (F5, D11, D12).** One serverless pyfunc `${catalog}.ml.fraud_scoring_service` (models-from-code, `src/serving/scoring_model.py`, alias `champion`, packages the champion booster as an artifact and records its version), served as `${var.scoring_endpoint_name}` (default `fraud-demo-scoring`), `route_optimized: true`. Per request it: assigns the segment, does one Lakebase lookup for card features and vendor signals, computes `plaid` and `ews` scores with `vendor_sim.py`, takes `network_di` from the request, scores XGBoost with TreeSHAP, applies the active routing row (cached 2 seconds per process), and returns the response in Design, Interface. It never executes a decision; `recommendation` is advisory.
- **FR-10 Online store seed (F4 stub).** Lakebase Autoscaling project created by the bundle. `src/features/seed_online_store.py` batch-loads the latest feature row per card, the vendor signals per account, and routing version 1 into Lakebase (Postgres DDL in `src/schema/lakebase/online_store.sql`). Every feature row carries `feature_source = 'batch_seed'`. `src/features/online_writer.py` defines the write interface F4 will implement; its RTM implementation raises `NotImplementedError` naming the Confluent dependency.
- **FR-11 Gate tests and planted failures.** Gate jobs in `src/gates/` write one row per run to `ops.gate_run` (Data model). Pytest gate files in `tests/gates/` trigger the bundle jobs with the `fraud-demo` profile, read `ops.gate_run`, and assert. Each of T1, T2, T4, T7 has a plant mode (Design, Planted failures) that must produce `passed = false`, and the real run must produce `passed = true`, at the same git SHA, plant first.
- **FR-12 T1 load test.** `src/gates/t1_locustfile.py` and `src/gates/t1_run.py` run as a job on a DBR 19 classic single-node cluster in the workspace region against the route-optimized endpoint URL, with an OAuth token minted at job start (never written to a file). 30-second warm-up at 10 users (excluded), then 60 seconds at 50 users, no think time. Request bodies are sampled from test-window authorizations.
- **FR-13 T2 check.** `src/gates/t2_explain_check.py` sends 2,000 test-window authorizations through the endpoint and checks every `issuer_inhouse` score has reasons and passes additivity.
- **FR-14 T4 offline.** `src/gates/t4_offline_eval.py` computes the metrics in Design, T4 method, writes `ops.t4_offline_result` and `ops.gate_run`.
- **FR-15 T7 scan.** `src/gates/t7_pan_scan.py` scans every column of every table in every schema of the catalog (strings directly, numerics cast to string) for PAN-shaped values and writes counts per column to `ops.t7_scan_result`.

### Non-functional

- **NFR-1 Latency (T1).** End-to-end client-observed p99 under 50.0ms; p50 and p95 reported. Server compute p99 (feature lookup plus scoring plus routing, measured inside `predict`) reported separately. Serving overhead = end-to-end minus server compute, reported separately. Zero non-2xx responses. Achieved QPS reported as a number and as a percentage of 5,000 TPS. The endpoint runs with scale-to-zero off and the Lakebase endpoint with `no_suspension: true` for the T1 run; the run row records both settings.
- **NFR-2 Determinism.** With the same seed and config, two generator runs produce identical row counts per table and an identical T4 result to 4 decimal places.
- **NFR-3 Generation runtime.** Full history generation completes in 45 minutes or less on the bundle's fixed-size job cluster (8 workers or fewer), 64 or more partitions, no `.collect()` of more than 10,000 rows on the driver.
- **NFR-4 T4 statistical floor.** The hero cohort in the test window has at least 10,000 good authorizations and at least 60 fraud authorizations (amended from 20,000 goods by Spencer 2026-10-21, after the hero cohort narrowed to card-not-present travel; T4 precision is driven by the fraud count, and 10,000 goods keeps the FDR standard error under half a point). The T4 job also reports a 1,000-resample bootstrap 95% interval for the relative reduction; the pass rule is the point estimate per DEMO-PRD §6, and the interval is shown, not hidden.
- **NFR-5 Id ranges (T7).** Every `BIGINT` id is below 10^12. `primary_phone` is NULL. Tokens (`pan_token`, `dpan_token`, `auth_reference_number`, `external_customer_code`) are non-numeric (prefix plus base32). `bin`, `iin`, `masked_pan`, `last_four` are NULL.
- **NFR-6 Cost and hygiene.** Every job cluster is fixed-size with on-demand nodes and terminates with the job; any interactive cluster used has auto-termination of 30 minutes or less. Scratch endpoints and scratch schemas are deleted in a `finally` block and verified gone. No secret, token or password appears in any repo file or job parameter.
- **NFR-7 Tooling.** uv, Python 3.12 locally (`requires-python = ">=3.11,<3.14"`, matching `preflight/run_preflight.py`). Pinned `pip_requirements` on both logged models; `mlflow.models.predict(..., env_manager="uv")` passes before each endpoint deploy.
- **NFR-8 Integrity (DEMO-PRD §8, binding).** Every vendor score is labeled simulated in UC comments and tags and in the endpoint response. No response or table claims a decision was executed. T1 and T6 numbers are never merged; T6 is not reported at gate 1.
- **NFR-9 Lakebase auth.** The serving container refreshes its Lakebase OAuth credential at least every 40 minutes and never on the request path.

## Design

### Architecture

```mermaid
flowchart LR
  GEN[generate_history job<br/>DBR 19 classic Spark] --> UC[(UC: transaction, cardholder,<br/>fraud, idm_ext)]
  UC --> FEAT[build_training_features] --> MLT[(ml.auth_features)]
  MLT --> TRN[train_xgb_ray<br/>DBR 19 ML, Ray] --> REG[(ml.issuer_inhouse_xgb<br/>@champion)]
  REG --> BS[batch_score] --> UC
  REG --> SVC[(ml.fraud_scoring_service<br/>@champion)]
  MLT --> SEED[seed_online_store<br/>F4 stub: batch_seed] --> LB[(Lakebase Autoscaling<br/>features, signals, routing)]
  UC -->|routing v1| SEED
  LOC[t1 Locust job<br/>plays the auth host] -->|request with network DI score| EP[fraud-demo-scoring<br/>serverless, route-optimized]
  SVC --> EP
  LB --> EP
  GATES[gate jobs T1 T2 T4 T7] --> OPS[(ops.gate_run)]
```

Target files (all new unless noted):

| Path | Purpose |
|---|---|
| `databricks.yml` | Bundle, target `demo`, variables, all resources (schemas, jobs, `postgres_projects`, `postgres_endpoints`, `model_serving_endpoints`) |
| `pyproject.toml`, `uv.lock` | uv project, Python 3.12, dev deps (pytest, locust, databricks-sdk, mlflow) |
| `preflight/run_preflight.py` (modify) | FR-0 version picker fix |
| `src/common/config.py` | Reads bundle job parameters (catalog, split dates, thresholds); no hard-coded catalog |
| `src/common/segments.py` | `segment_code()`, tenure bands, MCC group map, hero cohort predicate |
| `src/common/vendor_sim.py` | Deterministic `network_di`, `plaid`, `ews` scoring with the documented biases |
| `src/common/ids.py` | Id ranges below 10^12, non-numeric token minting |
| `src/schema/vendor_ddl.py`, `src/schema/ddl/{transaction,cardholder,fraud,idm_ext}.sql`, `src/schema/ddl/UPSTREAM.json` | FR-2, FR-2a, FR-2b |
| `src/schema/create_tables.py` | Job task: create schemas, tables, comments, tags, views |
| `src/schema/lakebase/online_store.sql` | Postgres DDL for the online store |
| `src/data/generate_history.py`, `src/data/generator/{cardholders,authorizations,scores,labels,routing}.py`, `src/data/config/generator.yml` | FR-4 |
| `src/features/definitions.py`, `src/features/build_training_features.py` | FR-5 |
| `src/features/seed_online_store.py`, `src/features/online_writer.py` | FR-10 |
| `src/model/train_xgb_ray.py`, `src/model/explain.py`, `src/model/batch_score.py` | FR-6 to FR-8 |
| `src/serving/scoring_model.py` | Models-from-code pyfunc (`mlflow.models.set_model`) |
| `src/serving/feature_provider.py` | `FeatureProvider` interface; `LakebaseFeatureProvider` (psycopg pool, token refresh thread); `StaticFeatureProvider` for tests |
| `src/serving/routing_cache.py` | 2-second TTL cache of the active routing table, injectable clock |
| `src/serving/contract.py` | Request and response field definitions and the MLflow signature |
| `src/serving/log_scoring_model.py` | Logs and registers `fraud_scoring_service`, runs `mlflow.models.predict` with uv, sets `champion` |
| `src/gates/t1_locustfile.py`, `src/gates/t1_run.py`, `src/gates/t2_explain_check.py`, `src/gates/t4_offline_eval.py`, `src/gates/t7_pan_scan.py`, `src/gates/gate_record.py`, `src/gates/plants.py` | FR-11 to FR-15 |
| `tests/unit/*.py`, `tests/gates/*.py` | pytest (local unit tests, and gate tests that drive the workspace through the bundle) |

Bundle jobs (resource keys): `create_tables`, `generate_history`, `build_features_and_train` (tasks: `build_training_features` then `train_xgb_ray` then `batch_score` then `log_scoring_model`), `seed_online_store`, `gate_t1`, `gate_t2`, `gate_t4`, `gate_t7`. Each gate job takes a `plant` parameter (default `none`).

Conventions carried over from `preflight/`: SDK `WorkspaceClient(profile=...)` for local drivers, structured result lines and JSON result records, cleanup in `finally`, results reported even on failure ("report, don't hide").

### Interface

**Scoring request** (Model Serving `dataframe_records`, one or more records; T1 sends one record per call):

| Field | Type | Notes |
|---|---|---|
| `authorization_id` | long | Below 10^12 |
| `pan_record_id` | long | Online store key for card features |
| `cardholder_account_id` | long | Online store key for vendor signals |
| `request_timestamp` | string | ISO 8601 UTC |
| `amount_requested` | double | Transaction currency |
| `currency_code` | string | `^[A-Z]{3}$` |
| `merchant_category_code` | string | 4 digits |
| `payment_channel` | string | `pos`, `online`, `mobile` |
| `is_card_present` | boolean | |
| `is_cross_border` | boolean | |
| `card_type` | string | `credit`, `debit`, `prepaid`, `commercial`, `corporate` |
| `network_di_score` | double | 0 to 999, simulated, arrives on the auth message (D11) |
| `network_di_reason_code` | string | Simulated network reason |
| `replay_ref` | string, optional | Gate 2 (A19, Spencer 2026-10-21). Absent, null or blank: the online store path, unchanged. Set to the `authorization_id` of a recorded test-window authorization (the feed, detail rescoring, the injector): the endpoint scores with that authorization's point-in-time features from Lakebase `features.replay_features` and does not age them, so the score equals batch. A `replay_ref` that does not resolve for the request's card and account, or a replay row from another `feature_set_hash`, is an error, never a fallback. Send the original `request_timestamp` (hour of day is derived from it). |

Example:

```json
{"dataframe_records": [{"authorization_id": 4100231, "pan_record_id": 210044, "cardholder_account_id": 110044,
  "request_timestamp": "2026-10-21T14:03:11Z", "amount_requested": 842.10, "currency_code": "EUR",
  "merchant_category_code": "3001", "payment_channel": "online", "is_card_present": false,
  "is_cross_border": true, "card_type": "credit", "network_di_score": 812.0, "network_di_reason_code": "XB_TRAVEL"}]}
```

Gate 2 changes to the online row (Genie P1, P2, 2026-10-21): `features.card_features` is the card state as of the snapshot, counting each card's latest authorization, and gains `device_first_seen_ts`; the endpoint derives `new_device_7d` from it at request time instead of serving the seeded flag.

**Scoring response** (`predictions`, one object per record):

| Field | Type | Notes |
|---|---|---|
| `authorization_id` | long | Echo |
| `segment_code` | string | From `segments.py` |
| `scores` | array of objects | Exactly 4: `{source, score, score_band, reason_code, simulated}`; `source` in `network_di`, `plaid`, `ews`, `issuer_inhouse`; `simulated` true for the first three, false for `issuer_inhouse` |
| `inhouse_reasons` | array of objects | Top 5 TreeSHAP: `{feature, value, contribution, direction}`; `direction` in `raises_risk`, `lowers_risk` |
| `inhouse_base_value` | double | TreeSHAP expected value (log-odds) for the additivity check |
| `inhouse_contributions` | array of `{feature, contribution}` | Every feature's TreeSHAP contribution. Returned only when the request sets `explain=full` (`src/serving/contract.py`, `EXPLAIN_FULL`); the default `top5` response leaves it out. T2 (AC-18) uses it for additivity (Genie A1/A20) |
| `inhouse_margin` | double | Model raw margin (log-odds) |
| `deciding_source` | string | From the active routing row |
| `decline_threshold`, `review_threshold` | double | 0 to 999 |
| `recommendation` | string | `approve`, `decline`, `review` (subset of `score_event.recommended_action`); advisory only |
| `rule_version_id`, `routing_version` | long, string | Active routing row |
| `model_version` | string | `issuer_inhouse_xgb` version inside the service |
| `feature_set_hash` | string | Hash of the feature vector |
| `feature_source` | string | `batch_seed` at gate 1; `missing` for a card with no row; `replay` for a request with `replay_ref` (gate 2, A19) |
| `feature_age_ms` | long | `request_timestamp` minus the feature row timestamp (the snapshot for `batch_seed` rows since gate 2 P1; the recorded authorization's time for `replay`) |
| `timing_ms` | object | `{feature_lookup, model, routing, server_total}` measured inside `predict` |
| `disclaimer` | string | `"All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."` |

The MLflow signature uses `Object` and `Array` column types. If the serving runtime rejects nested types, `scores`, `inhouse_reasons` and `timing_ms` become JSON-encoded strings with the same field names (escalate before choosing a third shape). Missing card features: score with defaults, set `feature_source = 'missing'`, still return all four scores and reasons. Missing routing row for a segment: use the `is_fallback_rule` row. Lakebase unreachable: HTTP error, never a silent default decision.

**Routing semantics.** For the active row of the segment: take the deciding source's score; if `deciding_source = network_di_rules`, apply the static rules from `condition_logic.static_rules` first (each adds points to the network score, capped at 999). Score at or above `decline_threshold` gives `decline`, at or above `review_threshold` gives `review`, else `approve`. Routing version 1 sets `network_di_rules` for all 72 segments with the same thresholds that produced `auth_status` in history.

**Gate job parameters.** `--plant {none|<mode>}`, `--git-sha`, `--catalog`. Each job writes one `ops.gate_run` row and exits non-zero when `passed = false` (plant runs are expected to exit non-zero; the pytest wrapper asserts on the row, not the exit code).

### Data model

Catalog `fraud_false_decline_demo_catalog` (bundle variable `catalog`). The schema name `transaction` is a SQL keyword and is always backtick-quoted.

**Base tables (upstream DDL verbatim, columns populated at gate 1):**

| Table | Populated columns (exact upstream names) |
|---|---|
| `cardholder.cardholder_profile` | `cardholder_profile_id`, `cardholder_type`, `lifecycle_status`, `risk_level`, `is_test_account`, `time_zone`, `record_audit_created` (`primary_phone` NULL) |
| `cardholder.cardholder_account` | `cardholder_account_id`, `cardholder_profile_id`, `account_status`, `account_tier` (`standard|gold|platinum|enterprise`), `account_type`, `open_date`, `currency_conversion_flag`, `created_timestamp` |
| `cardholder.pan_record` | `pan_record_id`, `cardholder_profile_id`, `pan_token` (non-numeric), `pan_type`, `pan_status`, `is_primary`, `currency_code`, `record_audit_created` (`bin`, `iin`, `masked_pan`, `last_four` NULL) |
| `cardholder.segment` | `segment_id`, `segment_code`, `segment_name`, `segment_description`, `criteria_definition`, `criteria_version`, `assignment_method`, `segment_type = 'risk'`, `segment_tier`, `segment_status`, `is_default`, `effective_start_date` |
| `transaction.payment_txn` | `payment_txn_id`, `cardholder_account_id`, `cardholder_profile_id`, `pan_record_id`, `merchant_id`, `channel_type`, `mcc`, `is_cross_border`, `transaction_amount`, `original_currency_code`, `transaction_timestamp`, `payment_txn_status`, `decline_reason`, `tokenization_flag = true`, `network` |
| `transaction.authorization` | `authorization_id`, `payment_txn_id`, `cardholder_account_id`, `cardholder_profile_id`, `pan_record_id`, `merchant_id`, `amount_requested`, `amount_authorized`, `auth_status`, `merchant_category_code`, `payment_channel`, `is_card_present`, `card_type`, `currency_code`, `request_timestamp`, `response_timestamp`, `token_used = true`, `auth_source = 'real_time'`, `fraud_score` (network DI after rules, 0 to 999), `fraud_flag` |
| `fraud.score_event` | `score_event_id`, `authorization_id`, `payment_txn_id`, `cardholder_profile_id`, `merchant_id`, `fraud_rule_id`, `fraud_score` (0 to 999), `score_band`, `recommended_action`, `decision`, `reason_code`, `model_version`, `latency_ms`, `feature_set_hash`, `event_source`, `event_timestamp`, `channel` (`online` mapped to `web`), `transaction_amount`, `is_high_risk` |
| `fraud.fraud_rule` | One row per segment plus one fallback: `fraud_rule_id`, `rule_code` (= `segment_code`), `rule_name`, `rule_type = 'threshold'`, `action`, `risk_score_threshold`, `fraud_rule_status`, `version_number`, `effective_from` |
| `fraud.rule_version` | Version 1 per rule: `rule_version_id`, `fraud_rule_id`, `version_number = '1'`, `condition_logic` (JSON: `segment_code`, `deciding_source`, `decline_threshold`, `review_threshold`, `static_rules`), `risk_score_threshold`, `threshold_unit = 'points'`, `rule_version_status = 'active'`, `is_fallback_rule`, `rule_source = 'internal'`, `activation_timestamp`, `approved_by = 'seed:gate1'`, `approved_timestamp` |
| `fraud.fraud_case` | `fraud_case_id`, `authorization_id`, `payment_txn_id`, `is_fraudulent = true`, `case_type`, `fraud_category`, `case_status`, `detection_source`, `detection_timestamp`, `exposure_amount` |
| `fraud.alert` | Created, empty (F11 is gate 3) |

`fraud.score_event.model_version` for simulated sources is `sim-<source>-v1`; `event_source` is `scoring_engine` for simulated vendors and `ml_model` for in-house. The source itself is in E2.

**Extensions (`idm_ext`):**

| Table | Columns | Key |
|---|---|---|
| `idm_ext.authorization_ext` (E1) | `authorization_id`, `response_code` (ISO 8583, enum from `fraud.alert.auth_response_code`; `00` approve, `05` decline, `59` suspected fraud), `decline_reason` (enum from `fraud.alert.decline_reason`) | 1:1 with `transaction.authorization` |
| `idm_ext.score_event_ext` (E2) | `score_event_id`, `score_source` (`network_di`, `plaid`, `ews`, `issuer_inhouse`) | 1:1 with `fraud.score_event` |
| `idm_ext.auth_ground_truth` (E3) | `authorization_id`, `is_fraud`, `label_source = 'simulator'` | 1:1 with `transaction.authorization` |

E1 and E2 are side tables keyed 1:1 so the base tables stay byte-identical to upstream DDL and the extensions can be dropped when upstream adds the columns (see Open Questions, Q1).

**Views (`idm_ext`, no new stored data):** `v_authorization_enriched` (authorization + payment_txn `is_cross_border` + account `open_date`, `account_tier` + derived `tenure_band`, `mcc_group`, `segment_code`, `is_hero_cohort` + E1 + E3) and `v_score_wide` (one row per authorization with the four scores pivoted by `score_source`).

**Segment codes.** `T{1|2|3}{P|O|M}{X|D}{TRV|GRO|DIG|RET}`: tenure `<1y`, `1-5y`, `5y+`; channel `pos`, `online`, `mobile`; cross-border or domestic; MCC group travel, grocery, digital goods, general retail. Example `T3OXTRV`. Seven characters, matches `^[A-Z0-9]{3,10}$`. Tenure is measured at `request_timestamp` from `open_date`. Hero cohort = `segment_code` in (`T3PXTRV`, `T3OXTRV`, `T3MXTRV`) and `account_tier in ('platinum','enterprise')`.

**MCC groups** (in `segments.py`): travel 3000 to 3299, 3501 to 3999, 4411, 4511, 4722, 7011; grocery 5411, 5422, 5441, 5451; digital goods 5815 to 5818; general retail everything else.

**Splits** (by `request_timestamp`, day 1 = first generated day): days 1 to 30 feature warm-up only; days 31 to 65 train; days 66 to 75 validation (early stopping and threshold calibration); days 76 to 90 test (T4, T1 and T2 request samples). Split boundaries are job parameters recorded in every result row.

**Model features** (`definitions.py`, point-in-time): `tenure_days`, `account_tier_ord`, `amount_requested`, `log_amount`, `mcc_group`, `payment_channel`, `is_card_present`, `is_cross_border`, `hour_of_day_local`, `txn_count_10m`, `txn_count_1h`, `txn_count_24h`, `amount_sum_24h`, `distinct_mcc_24h`, `xb_travel_count_30d`, `avg_amount_30d`, `amount_to_avg_30d`, `seconds_since_last_txn`, `new_device_7d`, `plaid_signal`, `ews_signal`. The network DI score is **not** a model feature, so the in-house model cannot inherit the planted bias. The final list may change during FR-5; any change is logged in the state file Discoveries.

**ML (`ml`):** `ml.auth_features` (Delta, one row per authorization, keyed by `authorization_id`), registered models `ml.issuer_inhouse_xgb` and `ml.fraud_scoring_service`, each with alias `champion`.

**Ops (`ops`):** `ops.gate_run` (`gate_id`, `run_id`, `run_ts`, `git_sha`, `plant`, `passed`, `metrics` JSON, `config` JSON), `ops.t4_offline_result`, `ops.t1_result` (per-percentile rows for `e2e`, `server_total`, `serving_overhead`, `feature_lookup`), `ops.t7_scan_result` (`schema`, `table`, `column`, `match_count`, `sample_hash`; never the matched value).

**Lakebase online store** (project `${var.lakebase_project_id}`, default `fraud-demo-online`; branch `production`; database `fraud_online`):

| Postgres table | Key | Columns |
|---|---|---|
| `features.card_features` | `pan_record_id` | the card-level features above, `last_txn_ts`, `feature_ts`, `feature_source` (`batch_seed` at gate 1, `rtm` after F4) |
| `features.vendor_signals` | `cardholder_account_id` | `tenure_days`, `account_tier_ord`, `plaid_signal`, `plaid_link_age_days`, `ews_signal`, `ews_account_age_days`, `signal_ts` |
| `routing.segment_routing_active` | `segment_code` | `deciding_source`, `decline_threshold`, `review_threshold`, `static_rules` (jsonb), `fraud_rule_id`, `rule_version_id`, `version_number`, `updated_at` |

The endpoint reads card features and vendor signals in one query per request (join on the request keys) and reads routing through the 2-second cache.

### T4 method

On the test window, hero cohort only:
- Baseline decline = `auth_status = 'declined'` (routing version 1, network DI plus static rules).
- In-house decline = `issuer_inhouse` score at or above threshold `t*`. `t*` is chosen on the **validation** window as the highest threshold whose hero-cohort fraud catch is at least the baseline's validation catch plus 2 binomial standard errors: margin = 2 × sqrt(p(1−p)/n), where p is the baseline's validation hero catch and n is the validation hero fraud count (validation is 10 days), capped at 1 (amended by Spencer 2026-10-20, fixed before the rerun; Genie A11). The result row reports `n_val_hero_fraud`, `n_test_hero_fraud`, `target_catch`, the paired bootstrap interval on the catch difference, `hero_fraud_rate`, `portfolio_fraud_rate`, the seed and `holdout.status` (A10, A12). Picking the highest threshold on a grid adds a small optimism bias; it is reported, not padded with more margin. `t*` is never tuned on the test window.
- False-decline rate (FDR) = declined good / all good. Fraud catch = declined fraud / all fraud. Good and fraud come from `idm_ext.auth_ground_truth`.
- Pass when `FDR_inhouse <= 0.70 * FDR_baseline` and `catch_inhouse >= catch_baseline`, both on test. Result row also carries counts, `t*`, the relative reduction, the bootstrap interval, and the same metrics for every segment (input for F7 at gate 2).

### T7 method

Regex `(?<![0-9])[0-9]{13,19}(?![0-9])` on every `STRING` column, plus the same regex on 4-4-4-1..7 digit groups separated by space or hyphen, plus `BIGINT`, `INT`, `DECIMAL` columns cast to string. Every schema in the catalog including `ops` and any table created later. Zero matches allowed; Luhn validity is not required to fail (stricter than PAN detection). The Lakebase online store is scanned with the same rules through the Postgres connection and reported in the same result.

### Planted failures

| Test | Plant mode | Mechanism | Expected |
|---|---|---|---|
| T1 | `delay_60ms` | A scratch endpoint `fraud-demo-scoring-plant` serving the same model version with env var `FRAUD_DEMO_PLANT=delay_60ms`, which sleeps 60ms inside `predict`. Deleted in `finally`. | `passed = false`, p99 at least 60ms |
| T2 | `drop_reasons` | Same scratch endpoint with `FRAUD_DEMO_PLANT=drop_reasons`, which empties `inhouse_reasons` on every 10th record. | `passed = false`, missing count reported |
| T4 | `swap_scores` | The evaluator substitutes the network DI score for the in-house score. | `passed = false`, relative reduction below 5% (no material gain; negative under the catch margin), `failed_clause` recorded |
| T4 | `inhouse_shuffled` | The evaluator permutes the in-house scores within the hero cohort of each split (signal gone, shape kept; Genie A13). Segment rows are not written for this plant. | `passed = false`, `failed_clause` is `fdr` or `both` |
| T7 | `pan_row` | Creates `ops_plant_t7.pan_probe` with one row holding the test number `4111111111111111`, scans, then drops the schema in `finally`. | `passed = false`, exactly 1 match in `ops_plant_t7` |

`FRAUD_DEMO_PLANT` is never set on `fraud-demo-scoring`; a gate test checks the endpoint config. One scratch endpoint may serve both T1 and T2 plants sequentially (reconfigured by env var), then it is deleted.

## Acceptance Criteria

Gate tests in `tests/gates/` run locally with `uv run pytest tests/gates -x --timeout=<per test>` against profile `fraud-demo` and drive bundle jobs. Unit tests in `tests/unit/` run without a workspace.

| id | Given / When / Then | verifiable | test_type | gate_file | gate_test |
|---|---|---|---|---|---|
| AC-1 | Given the fixed version picker, when `uv run preflight/run_preflight.py --profile fraud-demo` runs, then the new `preflight/results-<date>.json` has `ray.pass = true` on a DBR 19 ML runtime (or the newest ML runtime, recorded), `serving.pass = true`, `serving.endpoint_deleted = true`, and the RTM result recorded either way | true | pytest | tests/gates/test_preflight.py | test_preflight_ray_and_serving_pass |
| AC-2 | Given the repo, when `databricks bundle validate -t demo` runs, then it exits 0, `targets` has exactly one key `demo`, and no file under `src/` or `databricks.yml` contains a catalog name other than via `${var.catalog}` or the `catalog` job parameter | true | pytest | tests/unit/test_bundle.py | test_bundle_single_demo_target_no_hardcoded_catalog |
| AC-3 | Given `create_tables` ran, when the test compares `information_schema.columns` for the 11 base tables with `src/schema/ddl/*.sql` at the SHA in `UPSTREAM.json`, then column names, order and types are identical, and E1 to E3 exist in `idm_ext` with comments | true | pytest | tests/gates/test_schema_conformance.py | test_tables_match_pinned_upstream_ddl |
| AC-4 | Given `generate_history` ran with the committed seed, when counts are read, then cardholder accounts are 50,000 plus or minus 1%, authorizations 5,000,000 plus or minus 5%, `max(request_timestamp) - min(request_timestamp)` spans 90 days, fraud prevalence in `auth_ground_truth` is 0.12% to 0.18%, `cardholder.segment` has exactly 72 rows with unique `segment_code`, and every `authorization_id` has exactly one ground-truth row | true | pytest | tests/gates/test_generator_targets.py | test_volume_prevalence_and_coverage_targets |
| AC-5 | Given history, when `score_event` is joined to `score_event_ext`, then every authorization has exactly 4 rows, one per `score_source`, all `fraud_score` values are within 0 to 999, simulated-source tables carry the `simulated = true` tag and a "SIMULATED" comment | true | pytest | tests/gates/test_generator_targets.py | test_four_labeled_sources_per_authorization |
| AC-6 | Given history, when routing version 1 is re-applied in SQL built from the stored `fraud.rule_version.condition_logic` (independent of the Python routing function, Genie A5/A18) to the stored network scores, then the recomputed decision equals `auth_status` for 100% of authorizations. This is a sanity check, not evidence for the story | true | pytest | tests/gates/test_generator_targets.py | test_auth_status_reproduces_routing_v1 |
| AC-7 | Given history, when baseline FDR is computed on the test window, then hero-cohort FDR is at least 3 times the FDR of all other authorizations (the planted bias is visible), and the hero cohort meets NFR-4 (at least 10,000 good, at least 60 fraud) | true | pytest | tests/gates/test_generator_targets.py | test_planted_network_bias_visible_and_powered |
| AC-8 | Given NFR-2, when the generator runs twice locally on the same seed on a 1% sample (in-memory, no workspace writes), then per-table counts and a checksum over `(authorization_id, auth_status, network_di score)` are identical | true | pytest | tests/unit/test_generator_determinism.py | test_same_seed_same_output |
| AC-9 | Given training ran, when the UC registry is read, then `ml.issuer_inhouse_xgb@champion` and `ml.fraud_scoring_service@champion` exist, the training run has tags `trainer=ray`, a Ray version and a DBR ML version, and its train, validation and test date bounds match the Splits | true | pytest | tests/gates/test_model_registration.py | test_champion_aliases_and_ray_training_tags |
| AC-10 | Given batch scoring ran, when `issuer_inhouse` score events are counted, then there is one per authorization with non-null `reason_code` and `model_version` equal to the champion version | true | pytest | tests/gates/test_model_registration.py | test_batch_inhouse_scores_complete |
| AC-11 | Given the T4 plant, when `gate_t4` runs with `plant=swap_scores`, then `ops.gate_run` records `passed = false` with relative reduction below 5% and `catch_margin_z = 2.0` recorded; and with `plant=inhouse_shuffled`, `passed = false` with `failed_clause` in (`fdr`, `both`). Both plant rows share the SHA of the passing AC-12 row | true | pytest | tests/gates/test_t4_offline.py | test_t4_fails_on_planted_score_swap |
| AC-12 | Given the champion model, when `gate_t4` runs with `plant=none`, then on the test-window hero cohort `FDR_inhouse <= 0.70 * FDR_baseline` and `catch_inhouse >= catch_baseline`, `t*` came from the validation window, and the bootstrap interval is recorded | true | pytest | tests/gates/test_t4_offline.py | test_t4_hero_fdr_30pct_lower_at_equal_catch |
| AC-13 | Given `StaticFeatureProvider` loaded with the features of 500 test-window authorizations, when `scoring_model.predict` runs locally, then the in-house score equals `batch_score` output within 1e-6 and the response matches the Interface field list exactly | true | pytest | tests/unit/test_scoring_model.py | test_serving_matches_batch_and_contract |
| AC-14 | Given `routing_cache` with an injected clock, when the backing row changes at t=0, then reads at t below 2.0s return the old row and reads at t of 2.0s or more return the new row, with one backing query per 2s window per process | true | pytest | tests/unit/test_routing_cache.py | test_two_second_ttl |
| AC-15 | Given the deployed `fraud-demo-scoring`, when one test-window authorization is posted, then the response has all Interface fields, 4 scores with `simulated` true for exactly the 3 vendor sources, `feature_source = 'batch_seed'`, `routing_version` equal to the Lakebase active row, `recommendation` in `approve|decline|review`, the disclaimer text, and the endpoint config has `route_optimized = true` and no `FRAUD_DEMO_PLANT` env var | true | pytest | tests/gates/test_scoring_contract.py | test_live_response_contract_and_clean_config |
| AC-16 | Given the online store seed, when Lakebase is queried, then `card_features` has one row per PAN record, `vendor_signals` one row per account, `segment_routing_active` 73 rows (72 plus fallback) matching `rule_version` version 1, every feature row has `feature_source = 'batch_seed'`, and the bundle contains no RTM or Kafka job | true | pytest | tests/gates/test_online_store_seed.py | test_seed_complete_and_labeled_batch |
| AC-17 | Given the T2 plant, when `gate_t2` runs with `plant=drop_reasons` against the scratch endpoint, then `passed = false` and the missing-reason count is 200 of 2,000 | true | pytest | tests/gates/test_t2_explainability.py | test_t2_fails_on_planted_missing_reasons |
| AC-18 | Given `fraud-demo-scoring`, when `gate_t2` runs with `plant=none` on 2,000 test-window authorizations sent with `explain=full`, then 100% of `issuer_inhouse` scores have 5 reasons with feature names from `definitions.py`, and for every record `inhouse_base_value + sum(all contributions)` equals `inhouse_margin` within 1e-3 | true | pytest | tests/gates/test_t2_explainability.py | test_t2_treeshap_reasons_on_every_inhouse_score |
| AC-19 | Given the T1 plant, when `gate_t1` runs with `plant=delay_60ms` against the scratch endpoint, then `passed = false`, e2e p99 is at least 60ms, and the scratch endpoint no longer exists afterward | true | pytest | tests/gates/test_t1_latency.py | test_t1_fails_on_planted_delay_and_cleans_up |
| AC-20 | Given `fraud-demo-scoring` with scale-to-zero off and Lakebase `no_suspension: true`, when `gate_t1` runs (30s warm-up at 10 users excluded, then 60s at 50 users), then e2e p99 is below 50.0ms, failed requests are 0, and `ops.t1_result` holds separate p50, p95, p99 rows for `e2e`, `server_total`, `serving_overhead` and `feature_lookup`, plus achieved QPS and QPS as a percentage of 5,000. The run row records `qps_informational = true` (QPS is not a pass criterion, A2), the endpoint `workload_size`, the Lakebase min and max CU, the pool min and max size (P1, P3), failures by HTTP status, and load-generator CPU (P9); the test asserts these fields exist (A18) | true | pytest | tests/gates/test_t1_latency.py | test_t1_p99_under_50ms_end_to_end |
| AC-21 | Given the T7 plant, when `gate_t7` runs with `plant=pan_row`, then `passed = false` with exactly 1 match in `ops_plant_t7.pan_probe`, and the `ops_plant_t7` schema does not exist afterward | true | pytest | tests/gates/test_t7_pan_scan.py | test_t7_fails_on_planted_pan_and_cleans_up |
| AC-22 | Given all gate 1 tables, when `gate_t7` runs with `plant=none`, then every column of every table in every schema of the catalog and every Lakebase online store table has 0 matches, and `ops.t7_scan_result` lists every scanned column | true | pytest | tests/gates/test_t7_pan_scan.py | test_t7_no_pan_shaped_values_in_catalog |
| AC-23 | Given `ops.gate_run`, when it is read for T1, T2, T4 and T7, then each test has a `passed = false` plant row followed later by a `plant = 'none'` row at the same `git_sha`, which is `passed = true` for T2, T4 and T7. T1 is a stated limit (Spencer, 2026-10-21): its real row is recorded with the four latency parts and may be `passed = false` | true | pytest | tests/gates/test_planted_failures.py | test_each_gate_failed_on_plant_before_passing |
| AC-24 | Given the gate is complete, when the workspace and repo are checked, then no serving endpoint other than `fraud-demo-scoring` exists from this bundle, no running cluster is left without auto-termination, every job cluster is fixed-size on-demand, and a secret scan of the repo (tokens, `dapi`, passwords, connection strings) finds 0 hits | true | pytest | tests/gates/test_hygiene.py | test_no_scratch_endpoints_clusters_or_secrets |
| AC-25 | Given the champion on the test window, when `gate_t4` runs with `plant=none`, then `ops.t4_source_matrix` has one row per segment with at least 30 test fraud and per source (network, consortium, bureau, issuer) with `fdr`, `catch` and `threshold_used`. Each source's threshold is chosen on validation in that segment as the highest threshold whose catch is at least the baseline's validation catch (Genie C14). At least one segment has a source other than the issuer model with the lowest test FDR, and in the hero segments the issuer model has the lowest FDR (Genie N6, Spencer 2026-10-20). Plant: `inhouse_shuffled` leaves no hero segment where the issuer is lowest | true | pytest | tests/gates/test_t4_offline.py | test_t4_source_matrix_has_a_non_issuer_winner |

Order of execution: AC-1, AC-2, AC-3, AC-4 to AC-8, AC-9, AC-10, AC-11 then AC-12, AC-13, AC-14, AC-16, AC-15, AC-17 then AC-18, AC-19 then AC-20, AC-21 then AC-22, AC-23, AC-24. A plant AC must pass (that is, the gate must fail) before its paired real AC is attempted.

## Risks

- **R1 Preflight is red.** `results-2026-10-19.json` is `pass: false`. If DBR 19 ML or Ray on it is unavailable after the picker fix, use the newest ML runtime that passes the Ray hello, record it in Discoveries, and continue; F4 stays blocked on DBR 18.3+ regardless.
- **R2 T1 budget.** 50ms p99 end to end includes the client hop, Model Serving routing, a Postgres round trip and TreeSHAP. Mitigation: route-optimized endpoint, Locust in the same region, one Lakebase query per request with a warm pool (min 2 connections per worker), prepared statement, routing cached 2s, XGBoost depth and tree count capped so `pred_contribs` stays under 5ms, scale-to-zero off and Lakebase `no_suspension` during the run. If p99 still misses, report the breakdown and escalate; do not move the measurement point or drop the feature lookup.
- **R3 Lakebase auth from the serving container.** Passthrough via `DatabricksLakebase(database_instance_name=...)` is documented with Provisioned naming; support for Autoscaling projects is unconfirmed. First task of FR-9 is a spike that logs a minimal model with the resource and queries Lakebase. If it fails, the fallback is an SP OAuth credential injected through an endpoint env var secret reference, which needs a secret: escalate.
- **R4 T4 not reached honestly.** The bias is planted, but the margin depends on the generator knobs and the model. Mitigation: AC-7 checks the bias and the statistical floor before training. Allowed knobs are the ones in `generator.yml`, each change logged in Discoveries. Never tune on the test window, never add the network DI score as a feature, never change the T4 definition. If T4 fails after 3 documented knob iterations, escalate.
- **R5 Small fraud counts.** 0.15% prevalence gives about 7,500 fraud in total; the hero cohort test window may be thin. NFR-4 and AC-7 gate this; the generator raises hero-cohort fraud share within the documented patterns, not prevalence overall.
- **R6 Train and serve skew.** Point-in-time training features vs a batch-seeded snapshot at serving. AC-13 pins scoring parity; live features are labeled `batch_seed` and `feature_age_ms` is returned so stale features are visible, not hidden.
- **R7 Nested signature types.** If Model Serving rejects `Object`/`Array` outputs, fall back to JSON strings (Interface). Contract tests cover both.
- **R8 Shared metastore.** A wrong catalog variable could write elsewhere. Every job asserts `catalog == 'fraud_false_decline_demo_catalog'` unless an override flag is set, and gate tests fail on any other catalog.
- **R9 Cost.** Serving with scale-to-zero off and Lakebase with no suspension cost money while idle. Both are bundle variables; set back to scale-to-zero on and suspension on after T1 and record it.

## Open Questions

- [ ] Q1. E1 and E2 as 1:1 side tables in `idm_ext` (this PRD's default, keeps base DDL identical to upstream) or as added columns on the base tables? BUILD-SPEC §1 names the schema `idm_ext` but writes the columns as `authorization.response_code`. Default stands unless Spencer says otherwise.
- [ ] Q2. Hero cohort includes tier (`platinum`/`enterprise`), but segments are tenure x channel x cross-border x MCC, so the routing change at gate 2 applies to the three `T3?XTRV` segments for all tiers in them. Default: keep 72 segments per BUILD-SPEC §2, make 5y+ cross-border travelers at least 80% premium, measure T4 on the tier-filtered cohort. Alternative: add tier as a fifth dimension (144 segments).
- [ ] Q3. Lakebase auth path for the serving container (R3). Needs Spencer only if the passthrough spike fails and a secret is required.
- [ ] Q4. The final runtime pair after the FR-0 rerun (DBR 19 ML for Ray; DBR 19 for Spark jobs). Recorded, not blocking, unless no ML runtime runs Ray.
- [ ] Q5. Confluent bootstrap URL and API key for F4 and T6 (Spencer). Out of gate 1 until supplied.

---

## Agent Handoff

> Machine-readable block for relentless and other autonomous agents.

```json
{
  "prd_version": "1.0",
  "goal": "Gate 1 is done when AC-1 through AC-24 pass: industry-data-model history with four labeled score sources, the Ray-trained XGBoost champion with TreeSHAP, the serverless scoring endpoint reading Lakebase, and T1, T2, T4-offline and T7 each failing on a planted failure first and then passing, all deployed from databricks.yml target demo into fraud_false_decline_demo_catalog.",
  "success_criteria": [
    "AC-1 preflight rerun: Ray on DBR 19 ML and serverless serving pass, RTM result recorded",
    "AC-2 bundle validates with one target demo and no hard-coded catalog",
    "AC-3 base tables match pinned upstream DDL; E1-E3 in idm_ext",
    "AC-4 50K accounts, 5M auths, 90 days, 0.12-0.18% fraud, 72 segments, full ground truth",
    "AC-5 four score_event rows per auth, 0-999, vendor sources tagged simulated",
    "AC-6 auth_status reproduces routing v1 for 100% of auths",
    "AC-7 hero baseline FDR >= 3x rest; hero test cohort >= 10,000 good and >= 60 fraud",
    "AC-8 same seed gives identical output",
    "AC-9 issuer_inhouse_xgb and fraud_scoring_service @champion, trained on Ray",
    "AC-10 one in-house score_event per auth with reason_code",
    "AC-11 T4 fails on swap_scores plant",
    "AC-12 T4 offline: hero FDR_inhouse <= 0.70 x baseline at catch >= baseline, t* from validation",
    "AC-13 local pyfunc equals batch score within 1e-6 and matches contract",
    "AC-14 routing cache TTL 2s",
    "AC-15 live response contract, route_optimized, no plant env var",
    "AC-16 Lakebase seeded, feature_source batch_seed, no RTM job",
    "AC-17 T2 fails on drop_reasons plant",
    "AC-18 T2: 100% in-house scores have 5 TreeSHAP reasons passing additivity within 1e-3",
    "AC-19 T1 fails on delay_60ms plant and scratch endpoint deleted",
    "AC-20 T1: e2e p99 < 50.0ms, 0 failures, e2e and serving overhead reported separately, QPS vs 5,000 TPS",
    "AC-21 T7 fails on planted 4111111111111111 and plant schema dropped",
    "AC-22 T7: 0 PAN-shaped values in catalog and online store",
    "AC-23 each of T1 T2 T4 T7 has plant fail before pass at same git_sha",
    "AC-25 T4 source matrix: >= 1 segment where a non-issuer source has the lowest test FDR; issuer lowest in hero segments",
    "AC-24 no scratch endpoints, idle clusters, or secrets left"
  ],
  "must_have": [
    "FR-0 preflight version picker fix and rerun",
    "FR-1 databricks.yml one target demo with variables",
    "FR-2 UC schemas and base tables from pinned upstream DDL; FR-2a vendor_ddl.py; FR-2b E1-E3",
    "FR-3 72 segments, single segment_code() function",
    "FR-4 Spark generator with planted network_di bias, Plaid and EWS biases, ground truth",
    "FR-5 point-in-time training features from one definitions module",
    "FR-6 XGBoost on Ray, UC registration, champion alias",
    "FR-7 exact TreeSHAP via pred_contribs, top 5 reasons",
    "FR-8 batch in-house scores into score_event",
    "FR-9 serverless route-optimized pyfunc endpoint with Lakebase lookup and 2s routing cache",
    "FR-10 Lakebase Autoscaling via bundle, batch seed labeled batch_seed, F4 writer stub",
    "FR-11 ops.gate_run and plant modes for T1 T2 T4 T7",
    "FR-12 Locust T1 job in-region",
    "FR-13 T2 check",
    "FR-14 T4 offline evaluator",
    "FR-15 T7 scanner incl. numeric columns and Lakebase"
  ],
  "out_of_scope": [
    "F4 RTM features and T6 freshness until Spencer provides Confluent keys; do not fake RTM or create a Kafka stand-in",
    "Live simulator job beyond the T1 Locust caller",
    "F6-F12: app, F7 evaluation job, agent, approval broker, D13 approvers grant, rules replay, explain-on-demand, fraud.alert population",
    "Any routing change after seeding version 1",
    "T3, T5, T8 and the live T4 check",
    "Real vendor data, real PAN/BIN/IIN, Faker credit_card or phone providers",
    "Re-deciding BUILD-SPEC section 4 D1-D16"
  ],
  "constraints": {
    "tech_stack": "Python 3.12 via uv; PySpark on DBR 19 classic job clusters; Ray on DBR 19 ML; xgboost; mlflow (UC registry, models-from-code pyfunc); databricks-sdk; psycopg 3 for Lakebase Autoscaling; locust; pytest; Databricks Asset Bundles (CLI >= 1.21 for postgres_projects/postgres_endpoints)",
    "workspace": "profile fraud-demo, <workspace-url>",
    "catalog": "fraud_false_decline_demo_catalog only",
    "key_files": [
      "docs/DEMO-PRD.md",
      "docs/BUILD-SPEC.md",
      "preflight/run_preflight.py",
      "preflight/results-2026-10-19.json",
      "databricks.yml",
      "pyproject.toml",
      "src/common/segments.py",
      "src/common/vendor_sim.py",
      "src/common/ids.py",
      "src/schema/vendor_ddl.py",
      "src/schema/ddl/UPSTREAM.json",
      "src/schema/lakebase/online_store.sql",
      "src/data/generate_history.py",
      "src/data/config/generator.yml",
      "src/features/definitions.py",
      "src/features/seed_online_store.py",
      "src/features/online_writer.py",
      "src/model/train_xgb_ray.py",
      "src/model/explain.py",
      "src/model/batch_score.py",
      "src/serving/scoring_model.py",
      "src/serving/feature_provider.py",
      "src/serving/routing_cache.py",
      "src/serving/contract.py",
      "src/serving/log_scoring_model.py",
      "src/gates/t1_locustfile.py",
      "src/gates/t1_run.py",
      "src/gates/t2_explain_check.py",
      "src/gates/t4_offline_eval.py",
      "src/gates/t7_pan_scan.py",
      "src/gates/plants.py",
      "tests/unit/",
      "tests/gates/"
    ],
    "upstream_ddl": "databricks-industry-solutions/databricks-industry-data-models data-models/payments_fintech/v1/mvm/schemas at ce365f109d3d7050c7000ab2cdaa6f08dd682fb1",
    "patterns": "Base tables byte-identical to upstream DDL with only the catalog rewritten; extensions only in idm_ext; one shared module each for segments, vendor simulation, features, explanations; all scores on 0-999; all ids below 1e12; tokens non-numeric; jobs read catalog from bundle variables; results recorded to ops tables even on failure; cleanup in finally; preflight-style WorkspaceClient(profile=...) drivers; zero em dashes in docs",
    "integrity": "DEMO-PRD section 8 is binding: vendor scores simulated and labeled in UC and in responses; recommendation is advisory; T1 and T6 never merged; no PAN"
  },
  "preferred_skills": [
    "databricks-synthetic-data-gen",
    "databricks-unity-catalog",
    "databricks-ml-training",
    "databricks-model-serving",
    "databricks-lakebase",
    "databricks-dabs",
    "databricks-mlflow-evaluation",
    "databricks-jobs",
    "relentless:relentless-gates"
  ],
  "escalate_on": [
    "Any FEVM or workspace create, extend, or delete action",
    "Creating, reading, or rotating any secret or secret scope, or any need for a PAT, SP client secret, or Postgres password (including the R3 Lakebase auth fallback)",
    "Any read or write to a catalog other than fraud_false_decline_demo_catalog, or any metastore-level grant",
    "Deleting the Lakebase project, its production branch, or any UC schema holding generated history",
    "T4 still failing after 3 documented generator-knob iterations, or any temptation to tune on the test window, add network_di as a feature, or change the T4 definition",
    "T1 p99 at or above 50ms after the R2 mitigations, or any proposal to move the measurement point or skip the feature lookup",
    "Model Serving rejecting both nested and JSON-string response shapes",
    "No ML runtime that runs Ray after the FR-0 rerun",
    "A planted failure that does not make its gate fail (the gate is not trustworthy)",
    "Any need to re-decide a BUILD-SPEC section 4 decision (D1-D16) or to add an extension beyond E1-E3",
    "Upstream DDL at the pinned SHA no longer matching the columns in this PRD",
    "Anything that would put F4/T6 work in scope before Confluent keys exist"
  ],
  "loop_guards": {
    "max_iterations": 7,
    "state_hash_check": true,
    "heartbeat_interval_seconds": 30,
    "on_stuck": "pause_and_surface",
    "state_persistence": "local_disk",
    "same_error_retry_limit": 2,
    "t4_generator_iterations_max": 3,
    "scratch_resource_cleanup_required": true
  }
}
```
