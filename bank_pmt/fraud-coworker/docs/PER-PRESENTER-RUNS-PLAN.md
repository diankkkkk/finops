# Per-presenter runs on the governed Fraud tile (plan of record, updated 2026-11-05 for the kit's runs and hats)

This branch (`kit-runs`) consumes the kit 1.3.0.dev7 runs and hats primitives (ADR 0023). The 11/03 version, with Fraud's
own copies of those primitives, is in git history. Decisions are Spencer's (grilling 11/02 and 11/03, kit move 11/05).

Architecture (11/03, replaces "a second app, then a swap"): one app, one bundle, one tile. Runs ship dark behind the
bundle variable `per_presenter_runs` (default "false": the certified single-run tile, unchanged). Isolation lives in
the data layer (a Lakebase branch per run), not in a copy of the app. Certification is a pipeline, not a snapshot:
`scripts/certify.sh` deploys HEAD and re-earns every gate, the reset, preflight and kit certification at that SHA, so
moving the SHA costs only run time. Launch = flip the flag, run certify.sh; rollback = flip it back.

## Decisions

| | Decision |
|---|---|
| Presenters/Start | An approvers-group member starts a run. It lasts 2 hours (kit RUN_TTL). The kit cap refuses the 21st live run. |
| Isolation | A kit fork_branch from production. On that branch only, start_run creates schema `run`, revokes the group's routing write, and grants the owner the co-approver hat's tables, in one transaction. |
| Record | Everything on the branch: rule versions, audit with both approvers, quorum lock, issued approvals, kit claims and executions, hats. UC keeps demo_run as the index. rule_version_run and the UC run audit are no longer written, and those tables stay. |
| Hats | Join by name or by the `?run=run-xxxxxxxx` link in the account menu, as viewer, auditor or co-approver. join_run (deployer, table trigger) calls the kit's join_run with SCIM eligibility (coworker_eligibility_group; empty means exactly one active workspace user with that userName; the approvers group, the app SP and the agent SP are refused by name), ensure_role, then the hat and its row in one transaction. One hat per person (unique key). A hat ends with the branch. Share a join link only with the intended co-approver: while eligibility is open, anyone with it can join in any hat. |
| Two-person approval | A co-approver holding the hat at the first approval means two different people, either order, same exact proposal, inside 5 minutes. The first is stored as pending. The second executes through execute_quorum with the stored lock. A solo run needs one. This is the app's approval path, not a Postgres rule: the hats are Postgres grants, and the owner and a co-approver can both write the branch directly outside the app. Live routing is never touched. |
| Agent | One proposal per data day, cached; each run gets its own copy (own id, digest, run_id). Starting a run makes no model calls. |
| Feed | One shared feed, scored under the live routing. Each run's screens re-decide the transactions in view under that run's routing from the feed's four scores (`src/common/routing.apply`). The live table and the scorer are untouched. |
| Visibility | Readers watch open runs. A person who joined sees that run. |
| Expiry | "Your run ended at ..." with Start my run; an expired run's approve is refused. Rows stay, append-only. |
| Gates | RUNS with plants regrant_group, auditor_writes and quorum_one, inside certify.sh. |

## Spike (2026-11-03, done)

`databricks postgres create-branch projects/governed-bank-online spike-run-1 --ttl 7200s`:

- READY in 5 s, with its own `primary` endpoint ACTIVE and every role inherited.
- `routing.segment_routing_active` on the branch: the 73 rows at v1 (a true copy).
- After `REVOKE INSERT, UPDATE ... FROM "fraud-demo-approvers"` on the branch: a write as that role is refused
  (`InsufficientPrivilege: permission denied for table segment_routing_active`); the same write on production is
  still allowed. The change is branch-local.
- Left to expire at 2026-11-04 01:16 UTC, as evidence that the TTL deletes it.
- Not testable yet: the presenter's own role allowed on their branch (the only approver is a project superuser). T5
  proves it with the run's identities.

Limits (docs, 11/03): 500 branches per project; 20 concurrently active computes per project (the default branch is
excluded); an expiring branch is billed only for the data that changes on it; a child branch inherits databases,
roles and data, and later role or grant changes on one branch do not affect others.

## Where it lives

- `src/demo/start_run.py`: the start job (fork, schema `run`, revoke, owner grants).
- `src/demo/join_run.py`: the join job.
- `src/demo/hats.py`: the Fraud hat policy.
- `src/schema/lakebase/run_record.sql`: the run record tables on the branch.
- `app/src/fraud_false_decline_demo/backend/live/run_record.py`: reads and writes of the run record.
- `app/src/fraud_false_decline_demo/backend/live/run_quorum.py`: the quorum lock and the capability authorizer.
- `app/src/fraud_false_decline_demo/backend/live/runs.py`: the run routes.
- `src/gates/runs_isolation.py`: the RUNS gate.

Not here: the Gateway tier (fins target, bank_pmt) is a later plan.
