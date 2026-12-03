# Manual deploy steps

The Declarative Automation Bundle (`databricks.yml`, `resources/*.yml`) deploys everything the app and the
pipeline need, except the items below. Each one is either not a bundle resource type in this workspace or it is
an identity or grant someone has to decide on.

## Before the first deploy

1. **Catalog.** The catalog named by the `catalog` variable (default `fraud_false_decline_demo_catalog`) must exist
   in the metastore, and the deployer needs permission to create schemas in it. On `disputes` the bundle creates the
   seven schemas and the scratch volume. On `dev` it does not (the target defines none), so create them by hand:
   `transaction`, `cardholder`, `fraud`, `idm_ext`, `ml`, `ops`, `dispute`, and the volume `fraud_ops.scratch`. `setup.sh`
   stops at the `schemas` step if one is missing.
2. **Service principals and group.** Create by hand and put their application ids in the target's variables:
   - the scoring principal (`scoring_sp_application_id`), read-only on Lakebase, used by the serving endpoint;
   - the agent principal (`agent_sp_application_id`), the portfolio agent's `run_as`, with no write grants;
   - the approvers group (`approvers_group`, default `fraud-demo-approvers`). Only its members may write
     `fraud.rule_version`. The app service principal must not be a member.
3. **Lakebase role.** `lakebase_owner_role` must name an existing role on the production branch. It owns the
   `fraud_online` database.
4. **Secret scope for Kafka (optional).** `confluent_secret_scope` (default `fraud-demo-confluent`) is declared but
   unused at gate 1. If the Kafka proof runs, the scope must hold the keys `api-key` and `api-secret`.
5. **SQL warehouse.** Serverless, auto-stop 10 minutes or less. Its id goes in `sql_warehouse_id`.
   Before an app deploy, `deploy/setup.sh` starts this warehouse (`databricks warehouses start --no-wait`). If you deploy with `databricks bundle deploy` by hand, start it first. A stopped warehouse can take minutes to start, and the app's startup probe waits up to 4 minutes for it.
6. **Run request tables.** `fraud_ops.run_join_request` and `fraud_ops.run_join_result` must exist before a target's
   first deploy, because the `join_run` job's table trigger names `run_join_request`. Create them with start_run's own
   DDL (`DDL` in `src/demo/start_run.py`, idempotent `CREATE TABLE IF NOT EXISTS`), run as the deployer. The same DDL
   creates `run_request` and `run_result`, which the `start_run` trigger needs the same way. `setup.sh` treats only
   `demo_reset_request` as a fresh-catalog deploy error, so it does not create these.

## During the first setup (serverless targets)

These are the points where `deploy/setup.sh` stops with status 3 and prints the command. Resume with `--from STEP`.

1. **First champion.** `train_xgb_airuntime` registers `fraud_ml.issuer_inhouse_xgb` with no alias (D5). Nothing on the
   serverless path sets `@champion`, and `batch_score_champion` cannot run without it. Set it to the version the
   trainer printed: `databricks registered-models set-alias <catalog>.fraud_ml.issuer_inhouse_xgb champion <version>`.
   Resume with `--from champion`.
2. **Serving version.** `log_scoring_model` registers `fraud_ml.fraud_scoring_service` and sets its `@champion`. The
   endpoint pins a version (`scoring_service_version`, default 5), so redeploy with the printed version:
   `deploy/setup.sh -t <target> -p <profile> --scoring-version <N> --from service_version`.
3. **Genie space.** Printed at the end of the run (see the table below).

Open item, not verified on a fresh workspace: the first `bundle deploy` also names the endpoint version. If
`fraud_ml.fraud_scoring_service` has no version yet, that deploy may fail at the endpoint before any setup job runs.

## Not deployed by the bundle

| Item | Where | Why it is manual |
|---|---|---|
| Genie space (closing question, Ask panel) | `src/genie/apply_space.py`, definition in `src/genie/space.json` | Genie spaces are not a bundle resource here. Apply with `python src/genie/apply_space.py --profile <p> --catalog <catalog> --catalog-guard <catalog>`. The caller needs CAN EDIT on the space. Its id must match `genie_space_id`. |
| Sibling app `mcp-fraud` | `mcp-fraud/mcp_app.yml` (staged, not in `resources/`) | It would be a new app with its own principal, and granting that principal is a decision for the owner. Until then the demo app serves `/mcp`. To deploy, move the file to `resources/mcp_app.yml` after the grants are in place. |
| AI Runtime spike specs | `air/hello.yml`, `air/train.yml` | Spike specs from before the job existed. The deployed trainer is the `train_xgb_airuntime` job (`resources/jobs_airuntime.yml`), which runs `scripts/run_xgb_air.sh`. |

## Teams by segment (optional)

Off by default: with the four team variables empty, nothing below applies. To turn it on for a target:

1. Create four account groups and assign them to the workspace: the cross-border desk, the domestic desk, and an
   approvers group for each desk. Put each desk approver in `approvers_group` too.
2. Set `xb_team_group`, `dom_team_group`, `xb_approvers_group` and `dom_approvers_group` in the target's
   `.databricks/bundle/<target>/variable-overrides.json` (their default, `off`, leaves teams off; an app setting may
   not be empty, so the off value is `off`, not an empty string), deploy, then run `apply_grants_gate2`. It applies
   `src/schema/grants/team_*.sql` and verifies the row filters and the Lakebase row-level security policies.
3. Run `pytest tests/gates/test_team_rls.py`. It proves Lakebase refuses a domestic approver's write to a cross-border
   row and that the app and scoring principals still read every routing row.

A row filter on `feed_event` or `segment_metrics` is pending until the job that creates the table has run; re-run
`apply_grants_gate2` after it. `fraud_ops.routing_proposal` has no row filter (its Change Data Feed serves the
attestor); the proposal list reads the team view `fraud_ops.v_routing_proposal_team`.

## Known warning

`databricks bundle validate` reports that `demo_app` references the job `demo_reset`, which has permissions set in
the bundle. The app service principal needs `CAN_VIEW` on that job. Add it to the job's permissions when the owner
confirms the next deploy may change those permissions on the `disputes` target. The warning does not fail validate.
