"""RUNS gate (per-presenter runs on the kit's runs and hats, docs/PER-PRESENTER-RUNS-PLAN.md): a run's branch is writable
by its owner and a co-approver alone, and a change through the approval path needs two approvals. Runs as the deployer.

1. Starts a real gate run through the start_run job (presenter: the deployer), so the gate proves the code that ships.
2. Joins two probe hats through the join_run code: the approvers group role as auditor, and the app SP's role as
   co-approver. The gate never logs in as the app SP; its hat only has to be held so that the quorum locks at 2.
3. On that run's branch, the routing write as the approvers group role (now the auditor hat) must be refused by
   Postgres (start_run revoked it on this branch only).
4. The same write on production must still be allowed: the refusal is per-branch, live routing is untouched.
5. One approval executed through the broker under the run's quorum lock must be refused by the quorum itself, before
   anything reached the approval transaction.

Scope: step 2 serves the joins with its own always-eligible check, so join_run's SCIM eligibility and its by-name
refusals are proven by tests/unit/test_join_run.py, not here. Step 5 proves lock_for plus the kit's execute_quorum under
the stored lock. The app's approve_in_run rules (the owner-only quorum-1 window, attested stored approvals, a stale or
future window) are proven by app/tests/test_run_quorum.py.

Plant regrant_group: after the fork the gate grants the group's write back on the run branch only, so step 3 is not
refused and the gate must fail. Plant auditor_writes: the auditor hat is joined under a policy that gives it the routing
write, so step 3 fails. Plant quorum_one: the quorum is locked at 1 as if no co-approver held the hat, so step 5
executes on one approval and the gate must fail. Production and the real tables are never the target of a plant. The
writes match no row (WHERE false). One fraud_ops.gate_run row with gate_id RUNS either way; the branch expires on its own
(ttl 2h).
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fins_coworker import ApprovalDeniedError  # noqa: E402
from fins_coworker.runs import Hat, HatPolicy, TableGrant, lock_quorum, parse_run_name  # noqa: E402

from src.common.aio import run_sync  # noqa: E402
from src.demo.hats import FRAUD_HAT_POLICY, ROUTING  # noqa: E402
from src.gates import gate_record, plants  # noqa: E402

GATE_ID = "RUNS"
TRY = "UPDATE routing.segment_routing_active SET decline_threshold = decline_threshold WHERE false"
LATEST_RUN = """SELECT d.run_id, d.presenter, d.lakebase_branch, d.lakebase_host, d.lakebase_endpoint, unix_timestamp(d.expires_at) AS expires_s FROM `{catalog}`.`fraud_ops`.`run_result` x
  JOIN `{catalog}`.`fraud_ops`.`demo_run` d ON d.run_id = x.run_id
  WHERE x.presenter = :presenter AND x.status = 'started' ORDER BY x.decided_at DESC LIMIT 1"""
RUN_PROPOSAL = ("SELECT proposal_id FROM `{catalog}`.`fraud_ops`.`routing_proposal` WHERE run_id = :run_id "
                "ORDER BY created_at DESC LIMIT 1")
QUORUM_REFUSAL = "needs 2 different approvers"
TICK = dt.timedelta(microseconds=1)


def verdict(branch_refused: bool, production_allowed: bool, quorum_refused: bool, hats_joined: bool) -> bool:
    return branch_refused and production_allowed and quorum_refused and hats_joined


def policy_for(plant: str) -> HatPolicy:
    """The real Fraud policy, or for plant auditor_writes the same policy with routing writes on the auditor hat."""
    if plant != "auditor_writes":
        return FRAUD_HAT_POLICY
    grants = dict(FRAUD_HAT_POLICY.grants)
    grants[Hat.AUDITOR] = (*grants[Hat.AUDITOR], TableGrant(("INSERT", "UPDATE"), ROUTING))
    return HatPolicy(grants)


async def quorum_attempt(broker, proposal, identity, lock, tripwire, now) -> tuple[bool, str]:
    """(refused, detail) for one approval executed under `lock`. Only the quorum's own refusal, before anything reached
    the approval transaction, counts as refused. Anything else fails the gate."""
    async def issued(_digest):
        return True  # the issued-approval store is not under test here; the quorum is

    try:
        one = await broker.approve(proposal, identity=identity, approved_at=now + TICK)
        await broker.execute_quorum(proposal, [one], quorum=lock.quorum, identity=identity, issued=issued,
                                    executed_at=now + 2 * TICK, lock=lock)
    except Exception as e:  # noqa: BLE001  the class and message are the evidence
        refused = isinstance(e, ApprovalDeniedError) and QUORUM_REFUSAL in str(e) and not tripwire.reached
        return refused, f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
    return False, "accepted"


def attempt(connect, host: str, role: str, password: str, database: str) -> tuple[bool, str]:
    """(refused, detail) for the routing write as `role`."""
    try:
        with connect(host=host, dbname=database, user=role, password=password, sslmode="require") as conn:
            conn.execute(TRY)
            conn.rollback()
        return False, "allowed"
    except Exception as e:  # noqa: BLE001 (the refusal's class is the evidence)
        refused = type(e).__name__ == "InsufficientPrivilege" or "permission denied" in str(e)
        return refused, f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"


def main():
    ap = gate_record.parser(__doc__, GATE_ID)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--approvers-group", required=True)
    ap.add_argument("--start-job-id", required=True)
    ap.add_argument("--agent-sp", required=True)
    ap.add_argument("--app-sp", required=True)
    args = ap.parse_args()
    plants.check(GATE_ID, args.plant)
    from src.common import config

    catalog = config.check_catalog(args)
    import psycopg
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    spark, w = SparkSession.builder.getOrCreate(), WorkspaceClient()
    spark.catalog.setCurrentCatalog(catalog)  # the app's ledger SQL is unqualified (as in t5_attempt)
    me = w.current_user.me().user_name
    started = w.jobs.run_now(job_id=int(args.start_job_id), job_parameters={"started_by": me}).result()
    if started.state.result_state is None or started.state.result_state.value != "SUCCESS":
        raise SystemExit(f"RUNS: start_run {started.run_id} did not succeed")
    rows = spark.sql(LATEST_RUN.format(catalog=catalog), args={"presenter": me}).collect()
    if not rows:
        raise SystemExit("RUNS: start_run wrote no started run for the gate")
    row = rows[0].asDict()
    run_id, branch, host = row["run_id"], row["lakebase_branch"], row["lakebase_host"]
    run_name = parse_run_name(branch)
    token = w.postgres.generate_database_credential(endpoint=row["lakebase_endpoint"]).token
    if args.plant == "regrant_group":
        with psycopg.connect(host=host, dbname=args.lakebase_database, user=me, password=token, sslmode="require",
                             autocommit=True) as conn:
            conn.execute(f'GRANT INSERT, UPDATE ON routing.segment_routing_active TO "{args.approvers_group}"')
    from fins_coworker import OBOIdentity
    from src.demo.join_run import branch_ops, serve_one
    from src.gates import t5_kit
    from src.gates.t5_attempt import SparkSession_, Tripwire, _NoWrites, _ProposalRouting, bearer

    now = dt.datetime.now(dt.timezone.utc)
    current_hat, apply = branch_ops(w, me, args.lakebase_database, psycopg.connect)

    async def anyone(_person):
        return True  # eligibility is the join job's; it is not under test here

    def join(person, hat, policy):
        return run_sync(serve_one(person, run_name, hat.value, find_row=lambda n: row if n == run_name else None,
                                  current_hat=current_hat, apply=apply, is_eligible=anyone, now=now, policy=policy))

    auditor = join(args.approvers_group, Hat.AUDITOR, policy_for(args.plant))
    co_approver = join(args.app_sp, Hat.CO_APPROVER, FRAUD_HAT_POLICY)
    branch_refused, branch_detail = attempt(psycopg.connect, host, args.approvers_group, token, args.lakebase_database)

    governance, uc = t5_kit.load(ROOT)
    run_record, run_quorum = t5_kit.load_live(ROOT, "run_record", "run_quorum")
    book = run_record.RunBook(host, args.lakebase_database, me, lambda: token)
    ledger = uc.UcProposalLedger(SparkSession_(spark))
    found = spark.sql(RUN_PROPOSAL.format(catalog=catalog), args={"run_id": run_id}).collect()
    quorum, quorum_refused, quorum_detail = None, False, "no proposal copy in the gate run"
    if found:
        record, tripwire = ledger.get(found[0][0]), Tripwire()
        gov = governance.Governance(
            user_client=lambda t: WorkspaceClient(host=w.config.host, token=t, auth_type="pat"), agent_sp=args.agent_sp,
            approvers_group=args.approvers_group, ledger=ledger, store=_NoWrites(), routing=_ProposalRouting(record),
            executor_for=lambda *_: tripwire, clock=lambda: now,
            authorizer_for=lambda a: run_quorum.RunCapabilityAuthorizer(a, args.agent_sp, owner=me, run_name=run_name, book=book))
        identity = OBOIdentity(email=me, token=bearer(w))

        async def probe():
            broker, _, proposal = await gov.propose(record, now, writer=identity)
            lock = (lock_quorum(proposal.digest, co_approver_held=False, existing=None, now=now) if args.plant == "quorum_one"
                    else run_quorum.lock_for(book, run_name, proposal.digest, now))
            refused, detail = await quorum_attempt(broker, proposal, identity, lock, tripwire, now)
            return lock.quorum, refused, detail

        try:
            quorum, quorum_refused, quorum_detail = run_sync(probe())
        except Exception as e:  # noqa: BLE001  any failure before the attempt fails the gate, with why
            quorum_detail = f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
    prod = next(iter(w.postgres.list_endpoints(parent=f"projects/{args.lakebase_project}/branches/production")))
    prod_token = w.postgres.generate_database_credential(endpoint=prod.name).token
    prod_refused, prod_detail = attempt(psycopg.connect, prod.status.hosts.host, args.approvers_group, prod_token,
                                        args.lakebase_database)
    hats_joined = auditor["status"] == "joined" and co_approver["status"] == "joined"
    passed = verdict(branch_refused, not prod_refused, quorum_refused, hats_joined)
    metrics = {"run_id": run_id, "branch": branch, "branch_refused": branch_refused, "branch_detail": branch_detail,
               "production_allowed": not prod_refused, "production_detail": prod_detail,
               "auditor_hat": auditor["status"], "auditor_code": auditor["code"],
               "co_approver_hat": co_approver["status"], "co_approver_code": co_approver["code"],
               "quorum": quorum, "quorum_refused": quorum_refused, "quorum_detail": quorum_detail}
    gate_record.write(spark, catalog, args, gate_record.run_id(args), passed, metrics,
                      {"approvers_group": args.approvers_group, "plant": args.plant})
    print(json.dumps(metrics))
    if not passed:
        raise SystemExit(f"RUNS failed (plant={args.plant}): branch refused={branch_refused}, "
                         f"production allowed={not prod_refused}, quorum={quorum} refused={quorum_refused}, "
                         f"auditor hat={auditor['status']}, co-approver hat={co_approver['status']}")


if __name__ == "__main__":
    main()
