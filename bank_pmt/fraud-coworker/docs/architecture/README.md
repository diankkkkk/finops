# Architecture

Diagrams of the fraud false-decline demo as built in fevm-disputes-demo. Status as of 2026-10-22. Render all of them with `./render.sh` (mmdc, Databricks-brand `theme.json`). Solid lines are live in the workspace. Dashed lines are in git but not live yet, or outside Databricks.

| Figure | Shows |
|---|---|
| [as-built](as-built.png) | Sources, Unity Catalog, serverless build and gates, the live jobs, the scoring path, the app in live mode, the agent, Genie, and the issuer host |
| [governed-routing-change](governed-routing-change.png) | Beat 3 to beat 4: proposal, exact approval, new routing version under the approver's identity, next authorization recommended for approval |
| [label-clocks](label-clocks.png) | Chargeback labels: what training sees at its cutoff, and what T4 sees in the backtest |
| [as-built-16x9](as-built-16x9.png) | Slide figure (hand-built SVG, 1920x1080): zones, beats 1 to 4, live and simulated marked. Render with `./render-16x9.sh` (headless Chrome) |

## Governance

Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three.

- Layer 1 is the fins-coworker-kit `ExactApprovalBroker` in the app.
- Layer 2 is in `src/schema/grants/gate2_grants.sql`. The approver's OBO token runs the `fraud.rule_version` MERGE and the `fraud_ops.routing_change_audit` rows.
- Layer 3 is in `src/schema/grants/gate2_lakebase_grants.sql`. Moving the active-row upsert to the approver's OBO Lakebase role is the governance lane's V1, not live yet.

### What binds an approval, and the exceptions (adversarial review, 2026-10-23)

- An approval binds the proposal's content, not its digest column: the app recomputes the agent's digest from the stored row (segments, current rows, proposed rows, replay, evidence) at approve time and in the dispatcher, and refuses a mismatch with 409 `proposal_changed`.
- `fraud_ops.routing_proposal` and `fraud_ops.routing_change_audit` are append-only in Delta (`delta.appendOnly = true`, set in the DDL and checked by `apply_grants_gate2`), so no grant can update or delete a proposal or an audit row.
- A draft that a newer draft replaces, or that was drafted on routing that has since moved, shows as Superseded and is refused. The app does not re-run the replay itself; the agent and `demo_reset` re-draft when it moves.
- `demo_reset` locks the active routing table before it reads UC and deletes only the planned, audited versions.

Exceptions, stated plainly:

- Approvers hold MODIFY on `fraud.rule_version`. A person in fraud-demo-approvers can change routing with SQL outside the broker. T5's orphan check flags such a row at the next gate run; nothing blocks it at write time.
- `demo_reset` writes routing as the deployer, without an approval and without an audit row for the rewind. It is a rehearsal tool; run it before the call so the call's own approval is the one on record.
- The Lakebase refusal leg counts a failed sign-in (SQLSTATE 28000 or 28P01) as a refusal, so a broken agent Lakebase login would read as refused. The app SP's leg is pinned to 42501.
- The agent SP can append to `fraud_ops.routing_proposal` and both SPs can append to `fraud_ops.t5_refusal`; they cannot change rows already written. The app SP reads routing and the T5 refusal rows as itself, not on the analyst's token.
- Cached reads are bounded to a minute: a revoked token gets at most one more stale answer.

### Identity: reads that run as the app SP by design, and known limits (gate-3 review, 2026-10-24)

Every screen read of governed data runs on the signed-in user's own OBO session. These reads run as the app SP, on purpose, and say what they can and cannot reveal:

- **Agent steps** (`GET /api/agent/runs/{id}/steps`): the portfolio_agent job's run output. Job run output is readable through the Jobs API only, which the app reaches as the app SP; it holds the agent's own step list, no governed rows.
- **The recorded T5 refusal** (`GET /api/routing/agent-attempt/latest`, AC-21 amended 2026-10-24): the newest passed T5 row at the deployed commit is read from `fraud_ops.gate_run` on the caller's own token (readers and approvers hold SELECT); its refusal rows come from `fraud_ops.t5_refusal` as the app SP, the same read as the press result below. A row from another commit is never returned.
- **The in-app T5 press result** (`GET /api/routing/agent-attempt/{run_id}`): rows of `fraud_ops.t5_refusal` for that press run. Readers hold no SELECT on that table by design (it is gate bookkeeping), so the app SP reads it and returns only the rows for the requested press run: the principal, layer, error class and message of a refused write.
- **Reconstruct pre-check**: `fraud_ops.routing_proposal` and `fraud_ops.routing_change_audit`, read as the app SP before the approvers-only Lakebase read. Readers already hold SELECT on both, so this reveals nothing they cannot read.
- **Rule-version existence** for the record checks: `fraud.rule_version`, which readers cannot read. It now runs only for a viewer who can read the kit's approval record (the approvers group); for anyone else the approval rows read "not checked", so the read is not a per-id existence oracle.

Known limits, stated plainly:

- **L5:** the grants verifier checks MODIFY on the fraud tables and on every declared securable. An undeclared MODIFY for the app SP on some other table would not be flagged.
- **L7:** any signed-in app user can start a portfolio_agent run ("Run now") and the T5 press, both as the app SP. A run drafts a proposal into the queue; it never writes routing. `/api/spend` shows process-wide token totals to every user. There is no per-role gate or rate limit on these.
- **L8:** `resources/app.yml` names the `fraud-demo-auditors` group in the app's CAN_USE list directly, while the grants variable `auditors_group` defaults to empty. A deploy to a workspace where that group does not exist fails at `bundle deploy`.
- **Override with reason** is not recorded yet (it needs a table and an approvers INSERT grant, Spencer's call), so the app does not offer it.

### T7 PAN scan: what it skips and why (2026-10-23; integrator decision, for Spencer to confirm)

T7 flags any run of 13 to 19 digits, Luhn-valid or not, in every catalog table (VARIANT included) and the Lakebase online store. Writers keep ids and floats clear of it (`src/common/t7safe.py`: Jobs run ids and long user ids digit-grouped, floats in JSON rounded). Everything T7 skips is in `src/gates/t7_pan_scan.py` and recorded in each `fraud_ops.gate_run` config:

- Exempt columns, typed BIGINT only, in the platform-owned Model Serving log table: `fraud_ops.fraud-demo-scoring_otel_logs.time_unix_nano` and `.observed_time_unix_nano` (nanosecond epochs). The exemption ends if the column type changes. No STRING or JSON column is exempt.
- One stripped JSON key: `"request_time"` (a millisecond epoch the platform writes) in `fraud_ops.fraud-demo-scoring_otel_logs.attributes`. The rest of that column is scanned.
- Legacy rows, only those written before `t7_legacy_cutover` (the deploy that shipped the writers), only in tables we cannot rewrite: the OTel log `body` (decimal numbers removed before the rule), and `fraud_ops.routing_proposal` `card`, `agent_run_id`, `evidence_refs` and `fraud_ops.routing_change_audit.approver_subject` (append-only). In those id columns a bare run is accepted only if it fails the Luhn check, which every real PAN passes, or is one of the pinned, verified values (one today: a segment_metrics run id). A grouped 4-4-4-n PAN is never accepted. With no cutover set, no legacy relief applies.
- `t7_backfill` rewrites the pre-fix rows of the tables that are not append-only (`fraud.segment_metrics`, `fraud_ops.feed_event`, `fraud_ops.injector_pick`).

## Live and pending

| Component | Status | Where |
|---|---|---|
| Fraud catalog bound to fevm-disputes-demo (read-write); the disputes bundle owns all 7 schemas | Live | UC binding, same metastore as disputes |
| IDM `dispute.dispute_case`, chargebacks from approved fraud | Live | job `derive_chargebacks` |
| Serverless setup and gate jobs | Live | `resources/jobs_setup.yml`, `resources/jobs_gates.yml`, `resources/jobs_gates2.yml` |
| Lakebase `fraud-demo-online`, seeded; scoring SP SELECT-only | Live | `seed_online_store`, `src/schema/lakebase/scoring_grants.sql` |
| Model Serving `fraud-demo-scoring` on `fraud_scoring_service` v5 | Live | `resources/serving.yml` |
| Live jobs: `feed_simulator`, `segment_metrics_eval`, `injector_pick` | Live | `resources/jobs_live.yml` |
| App `fraud-ffd-ui` in live mode, feed scored by the endpoint | Live | `app/`, `resources/app.yml` |
| Portfolio agent (beat 3), drafting proposals as the agent SP | Live | `resources/jobs_agent.yml` |
| Genie G1 Ask panel (OBO) | Live | `app/` |
| Genie G2 explain this decline, G3 analyst chat | Built, not merged | lane `g2-genie` |
| UC grants equal the IaC files; MODIFY on `fraud.rule_version` only to `fraud-demo-approvers` | Live | job `apply_grants_gate2` |
| Approver-OBO Lakebase writer for the active routing row; app SP write removed | Pending | lane `g2-gov` (V1) |
| T5 six refusals (agent SP and app SP, three layers) | Pending | lane `g2-gov` (V2) |
| AI Runtime training job, one run registered as a non-champion version | Live | `resources/jobs_airuntime.yml` |
| Fresh-seed regenerate (by 10/25) | Pending | lane `g2-features` (D1) |

Simulated: the network, consortium and bureau scores, and all data. Databricks returns scores and a recommendation; the issuer's authorization host decides.

Slide figures that need 16:9 or numbered callouts are hand-built SVGs (the play's `fraud-arch-v2` is the model). These mmdc renders are the reference set for the repo.
