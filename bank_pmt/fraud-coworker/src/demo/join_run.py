"""Job join_run (ADR 0023 items 5 and 6): put a person in a hat on someone's run, through the kit's join_run. Runs as the
deployer, started by Join a run in the app (one fraud_ops.run_join_request row on the joiner's own session; the job's
table-update trigger, as start_run).

Each unserved request, oldest first: the kit resolves the run name, finds the run in fraud_ops.demo_run, refuses an ended
run, reads eligibility fresh (SCIM; the bundle variable coworker_eligibility_group, where empty means exactly one active
workspace user with that userName; the approvers group, the app SP and the agent SP are refused by name),
refuses the owner as their own co-approver and a second hat, then grants the hat to the person's own Postgres role on
that run's branch only. The run.hat_grant row and the GRANTs commit in one transaction; its unique (run, person) key
refuses a second hat even if two requests race. One fraud_ops.run_join_result row per request.
"""
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fins_coworker.databricks.runs import apply_on_branch, ensure_role, scim_group_member  # noqa: E402
from fins_coworker.runs import Hat, RunError, RunInfo, join_run, parse_run_name  # noqa: E402

from src.common.aio import run_sync  # noqa: E402
from src.demo.hats import FRAUD_HAT_POLICY  # noqa: E402

_PERSON = re.compile(r"[A-Za-z0-9._@+-]+")
UNSERVED = """SELECT q.request_id, q.person, q.run_name, q.hat FROM `{catalog}`.`fraud_ops`.`run_join_request` q
  LEFT ANTI JOIN `{catalog}`.`fraud_ops`.`run_join_result` x ON x.request_id = q.request_id
  ORDER BY q.requested_at"""
# Only a run that is still open is found: an ended run is no live run (run_not_found), so it is never granted into.
FIND_RUN = """SELECT run_id, presenter, lakebase_branch, lakebase_host, lakebase_endpoint,
       unix_timestamp(expires_at) AS expires_s
  FROM `{catalog}`.`fraud_ops`.`demo_run`
  WHERE presenter IS NOT NULL AND lakebase_branch LIKE concat('%/branches/', :name)
    AND expires_at > current_timestamp()
  ORDER BY started_at DESC LIMIT 1"""
CURRENT_HAT = "SELECT hat FROM run.hat_grant WHERE run_name = %(run)s AND person = %(person)s"
RESULT = ("INSERT INTO `{catalog}`.`fraud_ops`.`run_join_result` VALUES (:request_id, :person, :run_name, :hat, "
          ":status, :run_id, :code, :message, current_timestamp())")


def person_of(text) -> str:
    """The person as the run knows them: the request's email, stripped. Exactly this is their Postgres role name."""
    person = str(text or "").strip()
    if not _PERSON.fullmatch(person):
        raise RunError("bad_person", "a person here is the signed-in email, with no quotes or spaces")
    return person


def _hat(text) -> Hat:
    try:
        return Hat(str(text))
    except ValueError:
        raise RunError("bad_hat", "a hat is viewer, auditor or co_approver") from None


def hat_record_statement(run_name: str, person: str, hat: Hat) -> str:
    """The run.hat_grant row, from checked values only (a run name, a role-safe person, a Hat), so it cannot be broken."""
    if parse_run_name(run_name) != run_name:
        raise RunError("bad_run_name", f"{run_name!r} is not a canonical run name")
    return (f"INSERT INTO run.hat_grant (run_name, person, hat) "
            f"VALUES ('{run_name}', '{person_of(person)}', '{Hat(hat).value}')")


def workspace_user(w, person: str) -> bool:
    """Exactly one active SCIM user whose userName is this person, ignoring case. A group name, a service principal's
    id or an unknown string is no user, so it is not eligible (the request table is writable by readers and approvers,
    so a row's person is not proof of a signed-in user)."""
    users = list(w.users.list(filter=f'userName eq "{person}"', attributes="id,userName,active"))
    return (len(users) == 1 and str(users[0].user_name or "").casefold() == person.casefold()
            and users[0].active is True)


def eligibility(w, group: str, scim=scim_group_member, refused=()):
    """The kit's is_eligible. `refused` names the approvers group, the app SP and the agent SP: never a hat, whatever
    SCIM says. An empty group means any single active workspace user, read from SCIM."""
    never = {str(n).strip().casefold() for n in refused if str(n or "").strip()}

    async def is_eligible(person: str) -> bool:
        if person.strip().casefold() in never:
            return False
        if not group.strip():
            return workspace_user(w, person.strip())
        return scim(w, group.strip(), person)
    return is_eligible


def run_info(row, name: str) -> RunInfo:
    return RunInfo(name=name, owner=str(row["presenter"]), branch=str(row["lakebase_branch"]),
                   expires_at=datetime.fromtimestamp(int(row["expires_s"]), UTC))


def refusal(exc) -> tuple[str, str]:
    """(code, message) for a refused join: the kit's RunError, or the unique key refusing a second hat. Else re-raised."""
    if isinstance(exc, RunError):
        return exc.code, str(exc)
    if type(exc).__name__ == "UniqueViolation":
        return "already_joined", "you already wear a hat in this run"
    raise exc


def _name_or_text(text) -> str:
    try:
        return parse_run_name(text)
    except RunError:
        return str(text or "")[:80]


async def serve_one(person_text, run_text, hat_text, *, find_row, current_hat, apply, is_eligible, now,
                    policy=FRAUD_HAT_POLICY) -> dict:
    """One join request to its result row's fields. Nothing is granted unless every kit check passes."""
    rows = {}
    person = str(person_text or "").strip()
    try:
        person, hat = person_of(person_text), _hat(hat_text)

        async def find_run(name):
            row = find_row(name)
            if row is None:
                return None
            rows[name] = row
            return run_info(row, name)

        async def held(name, who):
            return current_hat(rows[name], name, who)

        async def grant(run, statements):
            apply(rows[run.name], run, person, [hat_record_statement(run.name, person, hat), *statements])

        got = await join_run(run_text, person=person, hat=hat, policy=policy, find_run=find_run,
                             is_eligible=is_eligible, current_hat=held, apply=grant, now=now)
        return {"status": "joined", "run_name": got.run, "hat": got.hat.value, "run_id": str(rows[got.run]["run_id"]),
                "code": None, "message": None, "person": person}
    except Exception as exc:  # noqa: BLE001  refusal() re-raises anything that is not a refusal
        code, message = refusal(exc)
        return {"status": "refused", "run_name": _name_or_text(run_text), "hat": str(hat_text), "run_id": None,
                "code": code, "message": message, "person": person}


def serve_all(requests, serve, record) -> int:
    """Serve each request in its own try, so one failing request cannot block the rest. A refusal is a result row from
    serve; any other error becomes a refused row with code internal_error (the exception class name only, never its text,
    which may carry a host or token). After every request has a result, exit non-zero if any hit internal_error."""
    failed = 0
    for r in requests:
        try:
            out = serve(r)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            out = {"status": "refused", "run_name": _name_or_text(r["run_name"]), "hat": str(r["hat"]), "run_id": None,
                   "code": "internal_error", "message": type(exc).__name__, "person": str(r["person"] or "").strip()}
        try:
            record(r, out)
        except Exception as exc:  # noqa: BLE001  a failed result write must not stop the rest
            failed += 1
            print("JOIN_RUN_RESULT_WRITE_FAILED", r["request_id"], type(exc).__name__)
    if failed:
        print("JOIN_RUN_FAILED", failed)
        raise SystemExit(1)  # not the count: an exit status wraps at 256
    return 0


def branch_ops(w, me: str, database: str, connect):
    """(current_hat, apply) on a run's branch, as `me` (the deployer, the branch's owner role)."""
    def token(row):
        return w.postgres.generate_database_credential(endpoint=row["lakebase_endpoint"]).token

    def current_hat(row, name, person):
        with connect(host=row["lakebase_host"], dbname=database, user=me, password=token(row), sslmode="require") as conn:
            got = conn.execute(CURRENT_HAT, {"run": name, "person": person}).fetchone()
        return Hat(got[0]) if got else None

    def apply(row, run, person, statements):
        ensure_role(w, run.branch, person)  # a hat goes to the person's own role (ADR 0023 item 6)
        apply_on_branch(connect, row["lakebase_host"], database, me, token(row), statements)

    return current_hat, apply


def main():
    from src.common import config
    from src.demo.start_run import DDL

    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--eligibility-group", default="", help="empty: any single active workspace user may join")
    ap.add_argument("--approvers-group", required=True, help="never a hat: refused by name")
    ap.add_argument("--app-sp", required=True, help="the app SP's application id; never a hat")
    ap.add_argument("--agent-sp", required=True, help="the agent SP's application id; never a hat")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    import psycopg
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    spark, w = SparkSession.builder.getOrCreate(), WorkspaceClient()
    for stmt in DDL:
        spark.sql(stmt.format(catalog=catalog))
    current_hat, apply = branch_ops(w, w.current_user.me().user_name, args.lakebase_database, psycopg.connect)
    is_eligible = eligibility(w, args.eligibility_group, refused=(args.approvers_group, args.app_sp, args.agent_sp))

    def find_row(name):
        rows = spark.sql(FIND_RUN.format(catalog=catalog), args={"name": name}).collect()
        return rows[0].asDict() if rows else None

    def serve(r):
        return run_sync(serve_one(r["person"], r["run_name"], r["hat"], find_row=find_row, current_hat=current_hat,
                                  apply=apply, is_eligible=is_eligible,
                                  now=datetime.now(UTC)))

    def record(r, out):
        spark.sql(RESULT.format(catalog=catalog), args={
            "request_id": r["request_id"], "person": out["person"], "run_name": out["run_name"], "hat": out["hat"],
            "status": out["status"], "run_id": out["run_id"], "code": out["code"], "message": out["message"]})
        print("JOIN_RUN", json.dumps({k: out[k] for k in ("status", "person", "run_name", "hat", "code")}))

    serve_all(spark.sql(UNSERVED.format(catalog=catalog)).collect(), serve, record)


if __name__ == "__main__":
    main()
