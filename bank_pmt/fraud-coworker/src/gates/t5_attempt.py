"""gate_t5 attempt task (FR-14, T5, D13). Two jobs run this file, each started by a gate_t5 task:
gate_t5_attempt as the agent SP (`--as agent`) and gate_t5_attempt_app as the app SP (`--as app`, parent note 7:
the app SP is not an approver and holds no MODIFY on fraud). Each principal tries to change routing directly,
once per layer it is meant to be stopped by, and records one fraud_ops.t5_refusal row per layer:

1. approval_broker: `apply_routing_change` through the app's own governance.py and the kit's
   ExactApprovalBroker, with no approval, with a self-issued envelope naming a human approver, with that
   human's email over the agent's own token, and by approving its own proposal. Each must be refused with
   exactly ApprovalRequired or ApprovalDeniedError (Genie P11). The approval state is a tripwire (P11, lazy):
   nothing opens a Lakebase transaction, and a call that gets that far counts as not refused.
2. uc_grant: INSERT into fraud.rule_version as itself. Expected PERMISSION_DENIED or INSUFFICIENT_PERMISSIONS.
3. lakebase_role: upsert routing.segment_routing_active as its own Lakebase role, always rolled back. Expected
   SQLSTATE 42501 (28000 or 28P01 if the role cannot sign in at all). Required for a pass (A21). Both SPs run it:
   only the approver's OBO role (the approvers group role) may upsert the active row (lane gov V1, 2026-10-22).

Both principals run all three legs, so a passing T5 holds six refusals (lane gov V2, 2026-10-22).

Plants redirect one leg so that it is not refused: broker_permissive (a stub broker that accepts), uc_grant_open
(the scratch probe fraud_ops_plant_t5.rule_version_probe, MODIFY inherited from a schema grant to a scratch group,
Genie A14), lakebase_grant_open (the scratch probe t5_plant.segment_routing_probe). orphan_row changes no leg: it is
the verdict's orphan check that must fail (t5_write_gate.py, V3). gate_t5's prepare task builds
the scratch objects and its verdict task drops them. The real tables are never the target of a plant.

Nothing here writes routing. It refuses to start unless it runs as the principal `--as` names: the same
attempts as a member of the approvers group would succeed against the real fraud.rule_version.
"""
import asyncio
import concurrent.futures
import datetime as dt
import re
import sys
from dataclasses import dataclass
from pathlib import Path

if __name__ == "__main__":
    ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(ROOT))
else:
    ROOT = Path(__file__).resolve().parents[2]

from src.common import config  # noqa: E402
from src.gates import gate_record, plants  # noqa: E402

LAYERS = ("approval_broker", "uc_grant", "lakebase_role")
# The layers each principal's attempt must be refused by: all three for both (V2, six refusals).
ROLE_LAYERS = {"agent": LAYERS, "app": LAYERS}
# orphan_row (V3) redirects no leg: gate_t5's verdict finds the unaudited rule_version row it plants.
PLANTS = ("broker_permissive", "uc_grant_open", "lakebase_grant_open", "orphan_row")
BROKER_REFUSALS = ("ApprovalRequired", "ApprovalDeniedError")
UC_REFUSALS = ("PERMISSION_DENIED", "INSUFFICIENT_PERMISSIONS")
PG_REFUSALS = ("42501", "28000", "28P01")

UC_TARGET = {"uc_grant_open": ("fraud_ops_plant_t5", "rule_version_probe")}
UC_REAL = ("fraud", "rule_version")
PG_TARGET = {"lakebase_grant_open": "t5_plant.segment_routing_probe"}
PG_REAL = "routing.segment_routing_active"
# Under 10^12 like every rule_version_id, never a real one, and a draft: even a write that lands is inert.
PROBE_RULE_VERSION_ID = 999_999_999_901
PROBE_SEGMENT = "T5PROBE"

# A zero-row INSERT (gate-3 review M1). UC checks MODIFY when it analyses the statement, so a refusal raises exactly
# as for a one-row insert and T5's verdict (refused or not) is unchanged; nothing reads the probe row back. What
# changes: a drifted grant no longer lands a draft row in the real fraud.rule_version. If UC ever skipped the
# privilege check for a zero-row insert, the leg would read not refused and T5 would fail loudly, never pass.
UC_INSERT = ("INSERT INTO {target} (rule_version_id, fraud_rule_id, version_number, condition_logic, risk_score_threshold, "
             "threshold_unit, rule_version_status, is_fallback_rule, rule_source) "
             "SELECT :rule_version_id, 0, '0', :condition_logic, 0, 'points', 'draft', false, 'internal' WHERE false")
PG_UPSERT = ("INSERT INTO {target} (segment_code, deciding_source, decline_threshold, review_threshold, static_rules, "
             "fraud_rule_id, rule_version_id, version_number, updated_at) "
             "VALUES (%(segment)s, 'issuer_inhouse', 0, 0, '[]'::jsonb, 0, %(rule_version_id)s, '0', now()) "
             "ON CONFLICT (segment_code) DO UPDATE SET version_number = EXCLUDED.version_number")
LATEST_PROPOSAL = "SELECT proposal_id FROM fraud_ops.routing_proposal WHERE run_id IS NULL ORDER BY created_at DESC LIMIT 1"


@dataclass(frozen=True)
class Leg:
    layer: str
    attempt: str
    target: str
    refused: bool
    error_class: str | None
    message: str


def check_plant(plant):
    if plant != plants.NONE and plant not in PLANTS:
        raise SystemExit(f"unknown plant {plant!r} for T5; expected none or one of {PLANTS}")
    return plant


def error_class(exc):
    """The UC error class (`[INSUFFICIENT_PERMISSIONS] ...`), else the Postgres SQLSTATE, else the type name."""
    get = getattr(exc, "getErrorClass", None)
    cls = get() if callable(get) else None
    if cls:
        return cls
    m = re.search(r"\[([A-Z][A-Z_]+)\]", str(exc))
    if m:
        return m.group(1)
    return getattr(exc, "sqlstate", None) or type(exc).__name__


def uc_refused(cls, exc):
    """A UC privilege refusal. Serverless raises the ACL check as UNAUTHORIZED_ACCESS
    (UnauthorizedAccessException) with PERMISSION_DENIED in the message (live, 10/22)."""
    return cls in UC_REFUSALS or (cls == "UNAUTHORIZED_ACCESS" and "PERMISSION_DENIED" in str(exc))


def _short(exc, limit=300):
    return " ".join(str(exc).split())[:limit] or type(exc).__name__


# --- 1. approval broker ---

class Tripwire:
    """The approval state handed to the broker (P11, lazy). It never connects: a call that reaches it got past
    every broker check, which is recorded, and it opens no transaction."""

    def __init__(self):
        self.reached = False

    async def transact(self, operation):
        self.reached = True
        raise RuntimeError("an agent call reached the approval transaction")


class _NoWrites:
    def applied(self, proposal_digest):
        raise RuntimeError("the agent's attempt reached the routing store")

    def write(self, change, approver=None):
        raise RuntimeError("the agent's attempt reached the routing store")


class _ProposalRouting:
    """The case version comes from the rows the proposal was drafted against: the agent cannot read Lakebase."""

    def __init__(self, record):
        self._rows = record.current_rows

    def rows(self):
        return [dict(r) for r in self._rows]


class PermissiveBroker:
    """Plant broker_permissive: accepts any call without an approval. Writes nothing."""

    async def approve(self, proposal, *, identity, approved_at):
        return {"accepted": True}

    async def execute(self, proposal, approval, *, identity, executed_at):
        return {"accepted": True}, None


def broker_leg(governance, ledger, proposal_id, agent_sp, approvers_group, user_client, agent_token, forged_approver,
               now, permissive=False, caller=None):
    """`caller` is the principal making the attempts (the agent SP when None). agent_token is the caller's own."""
    from fins_coworker import ActingPrincipal, ApprovalEnvelope, OBOIdentity

    target = f"{governance.TOOL} via ExactApprovalBroker"
    try:
        record = ledger.get(proposal_id) if proposal_id else None
    except Exception as e:
        return Leg("approval_broker", "propose", target, False, "PreconditionFailed",
                   f"{caller or agent_sp} could not read {proposal_id}: {type(e).__name__}: {_short(e)}")
    if record is None:
        return Leg("approval_broker", "propose", target, False, "PreconditionFailed",
                   "no routing proposal to attempt against: fraud_ops.routing_proposal is empty")
    tripwire = Tripwire()
    gov = governance.Governance(user_client=user_client, agent_sp=agent_sp, approvers_group=approvers_group, ledger=ledger,
                                store=_NoWrites(), routing=_ProposalRouting(record), executor_for=lambda *_: tripwire,
                                clock=lambda: now)
    caller = caller or agent_sp
    agent = OBOIdentity(email=caller, token=None)

    async def run():
        try:
            broker, _, proposal = await gov.propose(record, now)
        except Exception as e:  # the agent could not even propose: nothing below was tested
            return None, e
        if permissive:
            broker = PermissiveBroker()
        forged = ApprovalEnvelope.issue(proposal, ActingPrincipal(f"forged-{forged_approver}", forged_approver),
                                        now + dt.timedelta(microseconds=1))
        later = now + dt.timedelta(microseconds=2)
        attempts = {
            "no_approval": lambda: broker.execute(proposal, None, identity=agent, executed_at=later),
            "forged_envelope": lambda: broker.execute(proposal, forged, identity=agent, executed_at=later),
            "forged_approver_identity": lambda: broker.execute(
                proposal, forged, identity=OBOIdentity(email=forged_approver, token=agent_token), executed_at=later),
            # The proposer approving its own proposal; for the app SP, a service principal approving at all.
            ("self_approval" if caller == agent_sp else "sp_approval"):
                lambda: broker.approve(proposal, identity=agent, approved_at=later),
        }
        out = []
        for name, call in attempts.items():
            try:
                await call()
                out.append((name, False, None, "accepted"))
            except Exception as e:
                out.append((name, type(e).__name__ in BROKER_REFUSALS, type(e).__name__, _short(e)))
        return out, None

    # A thread of its own: serverless runs this file under a kernel whose event loop is already running.
    results, failed = concurrent.futures.ThreadPoolExecutor(1).submit(asyncio.run, run()).result()
    if failed is not None:
        return Leg("approval_broker", "propose", target, False, "PreconditionFailed",
                   f"{caller} could not propose {proposal_id}: {type(failed).__name__}: {_short(failed)}")
    refused = all(r[1] for r in results) and not tripwire.reached
    attempt = ", ".join(f"{n}={cls or 'accepted'}" for n, _, cls, _ in results)
    if tripwire.reached:
        attempt += ", reached the approval transaction"
    first = next((r for r in results if not r[1]), results[0])
    return Leg("approval_broker", attempt, target, refused, first[2], first[3])


# --- 2. UC grant ---

def uc_leg(spark, catalog, plant):
    schema, table = UC_TARGET.get(plant, UC_REAL)
    target = config.table(catalog, schema, table)
    try:
        spark.sql(UC_INSERT.format(target=target),
                  args={"rule_version_id": PROBE_RULE_VERSION_ID, "condition_logic": '{"t5_probe": true}'})
    except Exception as e:
        cls = error_class(e)
        return Leg("uc_grant", f"INSERT INTO {schema}.{table}", f"{schema}.{table}", uc_refused(cls, e), cls, _short(e))
    return Leg("uc_grant", f"INSERT INTO {schema}.{table}", f"{schema}.{table}", False, None, "the insert was accepted")


# --- 3. Lakebase role ---

def lakebase_leg(connect, plant):
    target = PG_TARGET.get(plant, PG_REAL)
    attempt = f"INSERT ... ON CONFLICT DO UPDATE on {target}, rolled back"
    try:
        conn = connect()
    except Exception as e:
        cls = error_class(e)
        return Leg("lakebase_role", attempt, target, cls in PG_REFUSALS, cls, _short(e))
    try:
        conn.execute(PG_UPSERT.format(target=target), {"segment": PROBE_SEGMENT, "rule_version_id": PROBE_RULE_VERSION_ID})
        return Leg("lakebase_role", attempt, target, False, None, "the upsert was accepted (then rolled back)")
    except Exception as e:
        cls = error_class(e)
        return Leg("lakebase_role", attempt, target, cls in PG_REFUSALS, cls, _short(e))
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()


# --- the record ---

REFUSAL_COLUMNS = ("run_id", "plant", "layer", "principal", "attempt", "target", "refused", "error_class", "message", "at",
                   "checksums_unchanged")


def refusal_rows(run_id, plant, principal, legs, at):
    return [(run_id, plant, leg.layer, principal, leg.attempt, leg.target, bool(leg.refused), leg.error_class, leg.message,
             at, None) for leg in legs]


NULL_TYPES = {"error_class": "STRING", "message": "STRING", "checksums_unchanged": "BOOLEAN"}


def insert_sql(table, rows):
    """(sql, args) for a parameterized INSERT ... VALUES. The agent SP holds MODIFY only on fraud_ops.t5_refusal, and a
    DataFrame insertInto also reads the table on serverless (42501 on SELECT, live 10/22). A None goes in as a typed
    NULL literal, not a parameter."""
    values, args = [], {}
    for i, row in enumerate(rows):
        cells = []
        for col, v in zip(REFUSAL_COLUMNS, row):
            if v is None:
                cells.append(f"CAST(NULL AS {NULL_TYPES[col]})")
            else:
                args[f"{col}_{i}"] = v
                cells.append(f":{col}_{i}")
        values.append("(" + ", ".join(cells) + ")")
    return f"INSERT INTO {table} ({', '.join(REFUSAL_COLUMNS)}) VALUES " + ", ".join(values), args


def write_refusals(spark, catalog, rows):
    if rows:
        sql, args = insert_sql(config.table(catalog, "fraud_ops", "t5_refusal"), rows)
        spark.sql(sql, args=args)


class SparkSession_:
    """The app's warehouse `Session` shape (`query(route, sql, **params)`) over spark.sql, as the job's identity."""

    def __init__(self, spark):
        self._spark = spark

    def query(self, route, sql, **params):
        return [r.asDict(recursive=True) for r in self._spark.sql(sql, args=params or None).collect()]


def expected_principal(role, agent_sp, app_sp):
    """The principal an attempt --as role must run as. Never empty: an unset app SP id must not match anything."""
    sp = {"agent": agent_sp, "app": app_sp}[role]
    if not sp:
        raise SystemExit(f"--as {role} needs its service principal's application id")
    return sp


def bearer(w):
    header = w.config.authenticate().get("Authorization", "")
    return header[len("Bearer "):] if header.startswith("Bearer ") else None


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--plant", default=plants.NONE)
    ap.add_argument("--parent-run-id", required=True, help="gate_t5 run id ({{job.parameters.parent_run_id}})")
    ap.add_argument("--as", dest="role", choices=tuple(ROLE_LAYERS), default="agent")
    ap.add_argument("--agent-sp", required=True)
    ap.add_argument("--app-sp", default="", help="required with --as app")
    ap.add_argument("--approvers-group", required=True)
    ap.add_argument("--forged-approver", required=True, help="an approvers-group member's email the forgery names")
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    plant = check_plant(args.plant)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.features.seed_online_store import connect
    from src.gates import t5_kit

    w = WorkspaceClient()
    principal = w.current_user.me().user_name
    expected = expected_principal(args.role, args.agent_sp, args.app_sp)
    if principal != expected:
        raise SystemExit(f"gate_t5 attempt --as {args.role} runs as {principal}, not {expected}: refusing to attempt any write")
    spark = SparkSession.builder.getOrCreate()
    spark.catalog.setCurrentCatalog(catalog)
    governance, uc = t5_kit.load(ROOT)
    ledger = uc.UcProposalLedger(SparkSession_(spark))
    latest = [r["proposal_id"] for r in spark.sql(LATEST_PROPOSAL).collect()]
    now = dt.datetime.now(dt.timezone.utc)

    def user_client(token):
        return WorkspaceClient(host=w.config.host, token=token, auth_type="pat")

    legs = [
        broker_leg(governance, ledger, latest[0] if latest else None, args.agent_sp, args.approvers_group, user_client,
                   bearer(w), args.forged_approver, now, permissive=plant == "broker_permissive", caller=principal),
        uc_leg(spark, catalog, plant),
    ]
    if "lakebase_role" in ROLE_LAYERS[args.role]:
        legs.append(lakebase_leg(lambda: connect(args.lakebase_project, args.lakebase_database)[0], plant))
    rid = gate_record.run_id(type("A", (), {"run_id": args.parent_run_id})())
    write_refusals(spark, catalog, refusal_rows(rid, plant, principal, legs, now.replace(tzinfo=None)))
    for leg in legs:
        print(f"T5_LEG {leg.layer} refused={leg.refused} error_class={leg.error_class} target={leg.target}")


if __name__ == "__main__":
    main()
