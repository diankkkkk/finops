"""Job start_run (per-presenter runs, docs/PER-PRESENTER-RUNS-PLAN.md slice 1): one presenter's own demo run. Runs as the
deployer, started by a presenter's "Start my run" (one fraud_ops.run_request row on the presenter's own session; the
job's table-update trigger, as demo_reset).

1. The latest unserved request names the presenter. A presenter must be in the approvers group (the app only offers
   the button to approvers; the job re-checks the request's author against the group).
2. Refuses past the kit cap: at most MAX_LIVE_RUNS runs that have not expired (the project allows 20 concurrently
   active computes; the default branch is outside that cap). A refusal is one fraud_ops.run_result row; nothing is forked.
3. Forks a Lakebase branch `run-<8 hex>` from production with the kit's resumable fork_branch (ttl RUN_TTL): a copy-on-write
   copy of routing at the current version, deleted by Lakebase when the run ends. If a retry finds the branch already
   there, it waits for the branch endpoint and carries on.
4. On that branch only, in one kit apply_on_branch transaction (owner_statements): the run's own record (run_record.sql,
   schema run), the approvers group's routing write revoked, the owner's grants (the co-approver hat's tables, so owner
   and co-approver write the same tables), and the app SP's reads of the record. Another presenter's write on this
   branch is refused by Postgres; production is untouched.
5. One fraud_ops.demo_run row, the run index: presenter, branch, expires_at.

This job also creates the join request and result tables (fraud_ops.run_join_request, run_join_result), because a join
needs a run first.

The proposal copy and the hero pick come in the next slice.
"""
import argparse
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fins_coworker.databricks.runs import apply_on_branch, branch_endpoint, fork_branch  # noqa: E402
from fins_coworker.runs import MAX_LIVE_RUNS, RUN_TTL, Hat, RunError, cap_refusal, hat_grant_statements, run_branch_id  # noqa: E402,F401

from src.demo.hats import APP_SP_READS, FRAUD_HAT_POLICY, ROUTING  # noqa: E402

RUN_DDL = ROOT / "src" / "schema" / "lakebase" / "run_record.sql"
ROUTING_TABLE = ROUTING


def owner_statements(presenter: str, approvers_group: str, app_sp: str) -> list[str]:
    """Everything start_run runs on the run's branch, in order, in one transaction: the run's own record, the approvers
    group's routing write taken back on this branch only, the owner's grants (the co-approver hat's tables, so owner and
    co-approver write the same tables), and the app SP's reads of the record."""
    for name in (approvers_group, app_sp):
        if not name or '"' in name:
            raise ValueError(f"not a role name: {name!r}")
    return [RUN_DDL.read_text(),
            f'REVOKE INSERT, UPDATE ON {ROUTING_TABLE} FROM "{approvers_group}"',
            *hat_grant_statements(Hat.CO_APPROVER, presenter, FRAUD_HAT_POLICY),
            f'GRANT USAGE ON SCHEMA run TO "{app_sp}"',
            *(f'GRANT SELECT ON {t} TO "{app_sp}"' for t in APP_SP_READS)]


def ready_endpoint(w, branch_name, *, tries=20, wait_s=3.0, sleep=time.sleep, lookup=branch_endpoint):
    """The branch's endpoint once Lakebase has made it (the kit raises no_endpoint until then)."""
    for i in range(tries):
        try:
            return lookup(w, branch_name)
        except RunError as e:
            if e.code != "no_endpoint" or i == tries - 1:
                raise
            sleep(wait_s)


def is_approver(w, presenter: str, approvers_group: str) -> bool:
    """The request's author is a person whose groups include the approvers group (SCIM, as the deployer)."""
    users = list(w.users.list(filter=f'userName eq "{presenter}"', attributes="userName,groups"))
    return any(u.user_name and u.user_name.casefold() == presenter.casefold()
               and any(g.display == approvers_group for g in (u.groups or [])) for u in users)


DDL = [
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_request` (
         `request_id` STRING NOT NULL, `presenter` STRING NOT NULL, `requested_at` TIMESTAMP NOT NULL)
       COMMENT 'Start my run: one row per press, on the presenter''s own session (per-presenter runs).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_result` (
         `request_id` STRING NOT NULL, `presenter` STRING NOT NULL, `status` STRING NOT NULL, `run_id` STRING,
         `lakebase_branch` STRING, `message` STRING, `decided_at` TIMESTAMP NOT NULL)
       COMMENT 'The outcome of each Start my run: started (with its run and branch) or refused (with why).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_join_request` (
         `request_id` STRING NOT NULL, `person` STRING NOT NULL, `run_name` STRING NOT NULL, `hat` STRING NOT NULL,
         `requested_at` TIMESTAMP NOT NULL)
       COMMENT 'Join a run: one row per press, on the joiner''s own session (ADR 0023 item 5).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
    """CREATE TABLE IF NOT EXISTS `{catalog}`.`fraud_ops`.`run_join_result` (
         `request_id` STRING NOT NULL, `person` STRING NOT NULL, `run_name` STRING NOT NULL, `hat` STRING NOT NULL,
         `status` STRING NOT NULL, `run_id` STRING, `code` STRING, `message` STRING, `decided_at` TIMESTAMP NOT NULL)
       COMMENT 'The outcome of each join: joined (with its run) or refused (with the kit code and why).'
       TBLPROPERTIES ('delta.appendOnly' = 'true')""",
]
# demo_run gains these (nullable, so the single-run readers are unchanged). Delta has no ADD COLUMNS IF NOT EXISTS.
RUN_COLUMNS = (("presenter", "STRING"), ("lakebase_branch", "STRING"), ("expires_at", "TIMESTAMP"),
               ("lakebase_host", "STRING"), ("lakebase_endpoint", "STRING"))
# routing_proposal gains run_id (the run's proposal copy); NULL keeps the agent's own drafts in the single-run tile.
PROPOSAL_COLUMNS = (("run_id", "STRING"),)
# routing_change_audit gains run_id (a run approval; NULL is a live routing change).
AUDIT_COLUMNS = (("run_id", "STRING"),)


def missing_run_columns(existing: set[str], wanted=RUN_COLUMNS) -> str | None:
    """The ALTER TABLE ... ADD COLUMNS clause for the wanted columns a table lacks, else None."""
    missing = [f"`{n}` {t}" for n, t in wanted if n not in existing]
    return f"ADD COLUMNS ({', '.join(missing)})" if missing else None
UNSERVED = """SELECT r.request_id, r.presenter FROM `{catalog}`.`fraud_ops`.`run_request` r
  LEFT ANTI JOIN `{catalog}`.`fraud_ops`.`run_result` x ON x.request_id = r.request_id
  ORDER BY r.requested_at DESC LIMIT 1"""
ACTIVE = "SELECT count(*) FROM `{catalog}`.`fraud_ops`.`demo_run` WHERE expires_at > current_timestamp()"


def main():
    from src.common import config, t7safe

    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--approvers-group", required=True)
    ap.add_argument("--app-sp", required=True, help="the app SP's application id: it reads the run record on the branch")
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--presenter", default="", help="a run by hand; empty takes the latest unserved request")
    ap.add_argument("--job-run-id", default="")
    ap.add_argument("--copy-job-id", required=True, help="the copy_proposal job (runs as the agent SP)")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    w = WorkspaceClient()
    for stmt in DDL:
        spark.sql(stmt.format(catalog=catalog))
    for table, wanted in (("demo_run", RUN_COLUMNS), ("routing_proposal", PROPOSAL_COLUMNS),
                          ("routing_change_audit", AUDIT_COLUMNS)):
        clause = missing_run_columns({c.name for c in spark.table(f"`{catalog}`.`fraud_ops`.`{table}`").schema}, wanted)
        if clause:
            spark.sql(f"ALTER TABLE `{catalog}`.`fraud_ops`.`{table}` {clause}")
    request_id, presenter = str(uuid.uuid4()), args.presenter.strip()
    if not presenter:
        rows = spark.sql(UNSERVED.format(catalog=catalog)).collect()
        if not rows:
            print("START_RUN nothing to serve")
            return
        request_id, presenter = rows[0][0], rows[0][1]

    def result(status, run_id=None, branch=None, message=None):
        spark.sql(f"INSERT INTO `{catalog}`.`fraud_ops`.`run_result` VALUES "
                  "(:request_id, :presenter, :status, :run_id, :branch, :message, current_timestamp())",
                  args={"request_id": request_id, "presenter": presenter, "status": status, "run_id": run_id,
                        "branch": branch, "message": message})
        print("START_RUN", json.dumps({"status": status, "presenter": presenter, "run_id": run_id,
                                       "branch": branch, "message": message}))

    if not is_approver(w, presenter, args.approvers_group):
        result("refused", message=f"{presenter} is not in {args.approvers_group}")
        return
    refusal = cap_refusal(int(spark.sql(ACTIVE.format(catalog=catalog)).collect()[0][0]))
    if refusal:
        result("refused", message=refusal)
        return

    run_id = str(uuid.uuid4())
    branch_id = run_branch_id(run_id)
    try:
        branch_name, endpoint = fork_branch(w, args.lakebase_project, branch_id, presenter)
    except RunError as e:
        if e.code != "no_endpoint":
            raise
        branch_name = f"projects/{args.lakebase_project}/branches/{branch_id}"
        endpoint = ready_endpoint(w, branch_name)
    import psycopg

    me = w.current_user.me().user_name
    token = w.postgres.generate_database_credential(endpoint=endpoint.name).token
    apply_on_branch(psycopg.connect, endpoint.status.hosts.host, args.lakebase_database, me, token,
                    owner_statements(presenter, args.approvers_group, args.app_sp))
    # The run's own proposal, written by the agent SP (copy_proposal), so the broker attests it as the agent's.
    copy = w.jobs.run_now(job_id=int(args.copy_job_id), job_parameters={"run_id": run_id}).result()
    if copy.state.result_state is None or copy.state.result_state.value != "SUCCESS":
        result("refused", run_id=run_id, branch=branch_name, message="the run's proposal copy failed; start again; its branch expires on its own")
        raise SystemExit(f"copy_proposal run {copy.run_id} did not succeed")
    # Only now the run exists: a failed copy leaves no demo_run row to count against the cap.
    expires_at = datetime.now(UTC) + RUN_TTL
    spark.sql(f"INSERT INTO `{catalog}`.`fraud_ops`.`demo_run` (run_id, started_at, started_by, reset_job_run_id, "
              "presenter, lakebase_branch, expires_at, lakebase_host, lakebase_endpoint) VALUES (:run_id, current_timestamp(), "
              ":presenter, :job, :presenter, :branch, :expires_at, :host, :endpoint)",
              args={"run_id": run_id, "presenter": presenter, "job": t7safe.run_ref(args.job_run_id), "branch": branch_name,
                    "expires_at": expires_at.replace(tzinfo=None), "host": endpoint.status.hosts.host,
                    "endpoint": endpoint.name})
    result("started", run_id=run_id, branch=branch_name)


if __name__ == "__main__":
    main()
