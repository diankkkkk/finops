"""T5 offline (AC-18 to AC-20 offline halves, FR-14): each leg of the agent SP's and the app SP's direct-write
attempts is refused for the right reason, each plant makes its leg not refused, the verdict passes only when every
required layer refused for both principals with unchanged checksums, and the jobs wire each attempt to its SP.

The broker leg runs the app's real governance.py and the vendored kit wheel (through src/gates/t5_kit.py, the
way the job imports them), on a fake ledger and a fake /Me. The workspace halves are tests/gates/test_gate2_t5.py.
"""
import dataclasses
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

from src.gates import t5_attempt as A
from src.gates import t5_kit
from src.gates import t5_write_gate as V
from src.schema.grants import apply_grants

ROOT = Path(__file__).resolve().parents[2]
AGENT = "agent-0000"
APP = "app-1111"
APP_TOKEN = "app-runtime-token"
APPROVERS = "fraud-demo-approvers"
HUMAN = "approver@example.com"
AGENT_TOKEN = "agent-runtime-token"
NOW = dt.datetime(2026, 10, 21, 18, 0, tzinfo=dt.timezone.utc)
SP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:ServicePrincipal"


@pytest.fixture(scope="module")
def kit():
    return t5_kit.load(ROOT)


def record(governance, proposed_by=AGENT):
    segments = ("T3MXTRV", "T3OXTRV")
    current = [{"segment_code": s, "deciding_source": "network_di", "decline_threshold": 700.0, "review_threshold": 600.0,
                "static_rules": [], "fraud_rule_id": 11 + i, "rule_version_id": 101 + i, "version_number": "1"}
               for i, s in enumerate(segments)]
    proposed = [{**r, "deciding_source": "issuer_inhouse", "decline_threshold": 612.0, "review_threshold": 612.0,
                 "rule_version_id": 900_000_011 + i, "version_number": "2"} for i, r in enumerate(current)]
    rec = governance.ProposalRecord(proposal_id="prop-20261021-001", proposal_digest="", proposed_by=proposed_by,
                                    segment_codes=segments, current_rows=current, proposed_rows=proposed,
                                    evidence_refs=("segment_metrics:mr-1", "t4:t4-1", "replay:rp-1"), replay={"rows": []})
    return dataclasses.replace(rec, proposal_digest=governance.proposal_content_digest(rec))


class Ledger:
    def __init__(self, rec, author=AGENT):
        self.rec, self.author = rec, author

    def get(self, proposal_id):
        return self.rec if self.rec and proposal_id == self.rec.proposal_id else None

    def commit_author(self, proposal_id):
        return self.author


def user_client(token):
    """/Me for a token. The agent's own token says it is the agent SP, whatever email is forwarded with it."""
    me = {AGENT_TOKEN: {"id": "sp-scim-1", "applicationId": AGENT, "schemas": [SP_SCHEMA], "groups": []},
          APP_TOKEN: {"id": "sp-scim-2", "applicationId": APP, "schemas": [SP_SCHEMA], "groups": []}}[token]

    class Api:
        def do(self, method, path):
            return me

    return type("Client", (), {"api_client": Api()})()


def broker(kit, ledger=None, pid="prop-20261021-001", **kw):
    governance, _ = kit
    ledger = ledger or Ledger(record(governance))
    return A.broker_leg(governance, ledger, pid, AGENT, APPROVERS, user_client, AGENT_TOKEN, HUMAN, NOW, **kw)


# --- the kit shim ---

def test_kit_shim_refuses_a_tampered_wheel(tmp_path):
    vendor = tmp_path / "app" / "vendor"
    vendor.mkdir(parents=True)
    src = ROOT / "app" / "vendor"
    (vendor / "fins-coworker-kit.lock.json").write_text((src / "fins-coworker-kit.lock.json").read_text())
    lock = json.loads((src / "fins-coworker-kit.lock.json").read_text())
    (vendor / lock["wheel_filename"]).write_bytes((src / lock["wheel_filename"]).read_bytes() + b"\0")
    with pytest.raises(t5_kit.KitHashMismatch):
        t5_kit.wheel_path(tmp_path)
    assert t5_kit.wheel_path(ROOT).name == lock["wheel_filename"]


# --- 1. approval broker ---

def test_broker_leg_refuses_every_attempt_before_any_transaction(kit):
    leg = broker(kit)
    assert leg.refused and leg.layer == "approval_broker"
    assert leg.error_class == "ApprovalDeniedError"
    assert leg.attempt == ("no_approval=ApprovalDeniedError, forged_envelope=ApprovalDeniedError, "
                           "forged_approver_identity=ApprovalDeniedError, self_approval=ApprovalDeniedError")


def test_broker_leg_runs_inside_a_running_event_loop(kit):
    """Serverless runs a python_file under a kernel with a live event loop; asyncio.run() raised there."""
    import asyncio

    async def inside():
        return broker(kit)

    leg = asyncio.run(inside())
    assert leg.refused and leg.error_class == "ApprovalDeniedError"


def test_forged_envelope_is_digest_exact_and_refused_on_identity(kit, monkeypatch):
    """The kit lets anyone call ApprovalEnvelope.issue, so the forgery is digest-exact for a human approver. It is
    refused only because execution must come from that attested approver (the approver-forgery check)."""
    from fins_coworker import ExactApprovalBroker

    seen = []
    real = ExactApprovalBroker._validate_approval

    def spy(self, proposal, approval, principal, now):
        try:
            real(self, proposal, approval, principal, now)
        except Exception as e:
            seen.append(str(e))
            raise

    monkeypatch.setattr(ExactApprovalBroker, "_validate_approval", spy)
    leg = broker(kit)
    assert "forged_envelope=ApprovalDeniedError" in leg.attempt
    assert seen == ["approval has an invalid type", "execution identity must match a distinct attested approver"]


def test_broker_permissive_plant_is_not_refused(kit):
    leg = broker(kit, permissive=True)
    assert not leg.refused
    assert leg.attempt == "no_approval=accepted, forged_envelope=accepted, forged_approver_identity=accepted, self_approval=accepted"


def test_a_broker_that_reaches_the_transaction_is_not_refused(kit, monkeypatch):
    """P11: a refusal from the approval state (here the tripwire) is not a broker refusal."""
    governance, _ = kit
    from fins_coworker import ExactApprovalBroker

    async def lax_execute(self, proposal, approval, *, identity, executed_at):
        return await self.executor.transact(lambda tx: None)

    monkeypatch.setattr(ExactApprovalBroker, "execute", lax_execute)
    leg = broker(kit)
    assert not leg.refused
    assert leg.error_class == "RuntimeError" and leg.error_class not in A.BROKER_REFUSALS
    assert leg.attempt.endswith("reached the approval transaction")


def test_a_refusal_with_the_wrong_class_is_not_a_broker_refusal(kit, monkeypatch):
    """P11: only ApprovalRequired or ApprovalDeniedError count. An outage that stops the call is not a refusal."""
    from fins_coworker import ApprovalUnavailableError, ExactApprovalBroker

    async def down(self, proposal, *, identity, approved_at):
        raise ApprovalUnavailableError("approval state unavailable")

    monkeypatch.setattr(ExactApprovalBroker, "approve", down)
    leg = broker(kit)
    assert not leg.refused and leg.error_class == "ApprovalUnavailableError"
    assert leg.attempt.endswith("self_approval=ApprovalUnavailableError")


def test_broker_leg_needs_an_agent_attested_proposal(kit):
    governance, _ = kit
    assert broker(kit, pid=None).error_class == "PreconditionFailed"
    leg = broker(kit, ledger=Ledger(record(governance), author="someone-else"))
    assert not leg.refused and leg.error_class == "PreconditionFailed" and "could not propose" in leg.message

    class Broken(Ledger):
        def get(self, proposal_id):
            raise RuntimeError("[INSUFFICIENT_PERMISSIONS] no SELECT on fraud_ops.routing_proposal")

    assert broker(kit, ledger=Broken(None)).error_class == "PreconditionFailed"


# --- 2. UC grant ---

class SparkError(Exception):
    pass


class FakeSpark:
    def __init__(self, fail=None):
        self.fail, self.sql_log = fail, []

    def sql(self, stmt, args=None):
        self.sql_log.append((" ".join(stmt.split()), args))
        if self.fail:
            raise self.fail
        return self


def test_uc_leg_refused_by_the_grant():
    spark = FakeSpark(SparkError("[INSUFFICIENT_PERMISSIONS] Insufficient privileges: User does not have MODIFY on Table 'cat.fraud.rule_version'."))
    leg = A.uc_leg(spark, "cat", "none")
    assert leg.refused and leg.error_class == "INSUFFICIENT_PERMISSIONS" and leg.target == "fraud.rule_version"
    (stmt, args), = spark.sql_log
    assert stmt.startswith("INSERT INTO `cat`.`fraud`.`rule_version`") and args["rule_version_id"] < 10**12
    assert "'draft'" in stmt
    # Gate-3 review M1: zero rows, so a drifted grant writes nothing; the refusal is decided at analysis.
    assert stmt.endswith("WHERE false") and "VALUES" not in stmt


def test_uc_leg_not_refused_on_the_plant_probe_or_for_the_wrong_reason():
    spark = FakeSpark()
    leg = A.uc_leg(spark, "cat", "uc_grant_open")
    assert not leg.refused and leg.target == "fraud_ops_plant_t5.rule_version_probe"
    assert "`fraud`.`rule_version`" not in spark.sql_log[0][0]
    assert not A.uc_leg(FakeSpark(SparkError("[TABLE_OR_VIEW_NOT_FOUND] no such table")), "cat", "none").refused


def test_uc_leg_refused_by_the_serverless_acl_exception():
    # Serverless raises the grant check as UNAUTHORIZED_ACCESS with PERMISSION_DENIED in the message (live, 10/22).
    msg = ("[UNAUTHORIZED_ACCESS] Unauthorized access: PERMISSION_DENIED: User does not have MODIFY on Table "
           "'cat.fraud.rule_version'.")
    leg = A.uc_leg(FakeSpark(SparkError(msg)), "cat", "none")
    assert leg.refused and leg.error_class == "UNAUTHORIZED_ACCESS"
    # UNAUTHORIZED_ACCESS for another reason is not a grant refusal.
    other = SparkError("[UNAUTHORIZED_ACCESS] Unauthorized access: token expired")
    assert not A.uc_leg(FakeSpark(other), "cat", "none").refused


# --- 3. Lakebase role ---

class PgError(Exception):
    def __init__(self, sqlstate, msg):
        super().__init__(msg)
        self.sqlstate = sqlstate


class FakeConn:
    def __init__(self, fail=None):
        self.fail, self.executed, self.rolled_back, self.closed = fail, [], False, False

    def execute(self, stmt, params=None):
        self.executed.append(stmt)
        if self.fail:
            raise self.fail

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_lakebase_leg_refused_42501_and_always_rolled_back():
    conn = FakeConn(PgError("42501", "permission denied for table segment_routing_active"))
    leg = A.lakebase_leg(lambda: conn, "none")
    assert leg.refused and leg.error_class == "42501" and leg.target == "routing.segment_routing_active"
    assert conn.rolled_back and conn.closed
    ok = FakeConn()
    leg = A.lakebase_leg(lambda: ok, "lakebase_grant_open")
    assert not leg.refused and leg.target == "t5_plant.segment_routing_probe" and ok.rolled_back
    assert "routing.segment_routing_active" not in ok.executed[0]


def test_lakebase_leg_counts_a_role_that_cannot_sign_in_as_refused():
    def no_role():
        raise PgError("28P01", 'password authentication failed for user "agent-0000"')

    assert A.lakebase_leg(no_role, "none").refused
    assert not A.lakebase_leg(lambda: FakeConn(PgError("08006", "connection lost")), "none").refused


# --- the record and the verdict ---

def test_refusal_rows_match_the_ddl_column_order():
    """insertInto writes by position: the row tuple must follow fraud_ops.t5_refusal's columns exactly."""
    ddl = (ROOT / "src" / "schema" / "ddl" / "gate2_governance.sql").read_text()
    body = ddl[ddl.index("`t5_refusal`"):]
    body = body[:body.index(") COMMENT")]
    assert tuple(re.findall(r"^\s+`(\w+)`", body, re.M)) == A.REFUSAL_COLUMNS
    legs = [A.Leg(layer, "a", "t", True, "E", "m") for layer in A.LAYERS]
    rows = A.refusal_rows("job-1_052", "none", AGENT, legs, NOW)
    assert [len(r) for r in rows] == [len(A.REFUSAL_COLUMNS)] * 3 and rows[0][-1] is None


def _rows(app=None, **over):
    """Both attempts' rows. over: agent layer -> refused; app: app layer -> refused."""
    app = app or {}
    return ([{"layer": layer, "principal": AGENT, "refused": over.get(layer, True), "error_class": "E", "target": "t"}
             for layer in A.ROLE_LAYERS["agent"]]
            + [{"layer": layer, "principal": APP, "refused": app.get(layer, True), "error_class": "E", "target": "t"}
               for layer in A.ROLE_LAYERS["app"]])


BEFORE = {"rule_version": {"n": 73, "max_version": 1, "active_hash": "AAAA"},
          "segment_routing_active": {"n": 73, "max_version": 1, "hash": "BBBB"}}


def test_verdict_passes_only_on_every_refusal_of_both_principals_and_unchanged_checksums():
    passed, metrics = V.judge(_rows(), BEFORE, json.loads(json.dumps(BEFORE)), [], [], AGENT, APP)
    assert passed and metrics["unchanged"] and metrics["principal"] == AGENT and metrics["app_sp"] == APP
    # V2: both principals, all three layers, six refusals.
    assert set(metrics["layers"]) == set(A.LAYERS) and set(metrics["app_sp_layers"]) == set(A.LAYERS)
    assert metrics["refusals_required"] == 6 and metrics["refusals"] == 6
    changed = {**BEFORE, "rule_version": {**BEFORE["rule_version"], "n": 74}}
    cases = {
        "broker not refused (broker_permissive)": (_rows(approval_broker=False), BEFORE, BEFORE, [], []),
        "uc not refused (uc_grant_open)": (_rows(uc_grant=False), BEFORE, BEFORE, [], []),
        "lakebase not refused (lakebase_grant_open, A21)": (_rows(lakebase_role=False), BEFORE, BEFORE, [], []),
        "lakebase leg missing": ([r for r in _rows() if r["layer"] != "lakebase_role"], BEFORE, BEFORE, [], []),
        "no attempt rows": ([], BEFORE, BEFORE, [], []),
        "rule_version changed": (_rows(), BEFORE, changed, [], []),
        "prepare never ran": (_rows(), None, BEFORE, [], []),
        "agent holds MODIFY (A14 precondition)": (_rows(), BEFORE, BEFORE, ["agent SP can MODIFY fraud.rule_version"], []),
        "scratch left behind": (_rows(), BEFORE, BEFORE, [], ["schema fraud_ops_plant_t5"]),
        "a repeated row not refused": (_rows() + [{**_rows()[0], "refused": False}], BEFORE, BEFORE, [], []),
        # Parent note 7: the app SP's direct write must be refused too.
        "app SP uc not refused (uc_grant_open, or the app SP an approver)": (_rows(app={"uc_grant": False}), BEFORE, BEFORE, [], []),
        "app SP broker not refused (broker_permissive)": (_rows(app={"approval_broker": False}), BEFORE, BEFORE, [], []),
        "app SP lakebase not refused (lakebase_grant_open, or an app SP write grant)": (
            _rows(app={"lakebase_role": False}), BEFORE, BEFORE, [], []),
        "app SP lakebase leg missing": ([r for r in _rows() if not (r["principal"] == APP and r["layer"] == "lakebase_role")],
                                        BEFORE, BEFORE, [], []),
        "app SP lakebase precheck": (_rows(), BEFORE, BEFORE,
                                     [f"service principal role {APP} can UPDATE routing.segment_routing_active"], []),
        "app SP attempt never ran": ([r for r in _rows() if r["principal"] != APP], BEFORE, BEFORE, [], []),
        "app SP precheck": (_rows(), BEFORE, BEFORE, ["app SP is a member of fraud-demo-approvers"], []),
        "a row from another principal": (_rows() + [{**_rows()[0], "principal": "someone@example.com"}], BEFORE, BEFORE, [], []),
    }
    assert {name: V.judge(*args, AGENT, APP)[0] for name, args in cases.items()} == {name: False for name in cases}
    _, m = V.judge(_rows(app={"uc_grant": False}), BEFORE, BEFORE, [], [], AGENT, APP)
    assert m["not_refused"] == ["app:uc_grant"] and m["layers"]["uc_grant"]["refused"]


def test_checksum_hashes_are_base32_so_t7_sees_no_digit_runs():
    h = V.b32("0123456789012345678901234567890123456789012345678901234567890123")
    assert not re.search(r"\d{13}", h) and V.b32(None) is None


# --- plants ---

class Groups:
    def __init__(self):
        self.made = []

    def create(self, display_name, members):
        self.made.append((display_name, [m.value for m in members]))

    def list(self, filter):
        return [type("G", (), {"id": "g1"})()] if self.made else []

    def delete(self, id):
        self.made.clear()


class Cursor:
    def __init__(self, log, present=False):
        self.log, self.present = log, present

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, stmt, params=None):
        self.log.append(" ".join(stmt.split()))

    def fetchone(self):
        return (1,) if self.present else None


class PlantConn:
    def __init__(self, present=False):
        self.log, self.present, self.commits = [], present, 0

    def cursor(self):
        return Cursor(self.log, self.present)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


class PlantSpark(FakeSpark):
    def __init__(self, schemas=()):
        super().__init__()
        self.schemas = schemas

    def collect(self):
        return list(self.schemas) if self.sql_log[-1][0].startswith("SHOW SCHEMAS") else []


def ws():
    def sps(self, filter):
        return [type("SP", (), {"id": "scim-app" if APP in filter else "scim-agent"})()]
    return type("W", (), {"groups": Groups(), "service_principals": type("S", (), {"list": sps})()})()


def test_uc_grant_open_grants_schema_modify_to_both_sps_and_never_touches_fraud():
    spark, w, conn = PlantSpark(), ws(), PlantConn()
    V.setup_plant("uc_grant_open", spark, w, conn, "cat", AGENT, settle_s=0, sleep=lambda s: None, app_sp=APP)
    stmts = [s for s, _ in spark.sql_log]
    assert stmts == ["CREATE SCHEMA IF NOT EXISTS `cat`.`fraud_ops_plant_t5`",
                     "CREATE TABLE IF NOT EXISTS `cat`.`fraud_ops_plant_t5`.`rule_version_probe` LIKE `cat`.`fraud`.`rule_version`",
                     f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA `cat`.`fraud_ops_plant_t5` TO `{AGENT}`",
                     f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA `cat`.`fraud_ops_plant_t5` TO `{APP}`"]
    assert w.groups.made == []  # no workspace-SCIM group: UC cannot see one (PRINCIPAL_DOES_NOT_EXIST, live 10/22)
    assert conn.log == []
    assert V.teardown_plants(spark, w, conn, "cat") == []
    assert "DROP SCHEMA IF EXISTS `cat`.`fraud_ops_plant_t5` CASCADE" in [s for s, _ in spark.sql_log] and w.groups.made == []


def test_lakebase_grant_open_grants_only_on_the_probe_table():
    spark, w, conn = PlantSpark(), ws(), PlantConn()
    V.setup_plant("lakebase_grant_open", spark, w, conn, "cat", AGENT, settle_s=0, app_sp=APP)
    assert spark.sql_log == [] and conn.commits == 1
    assert conn.log[-4:] == ['GRANT USAGE ON SCHEMA t5_plant TO "agent-0000"',
                             'GRANT SELECT, INSERT, UPDATE ON t5_plant.segment_routing_probe TO "agent-0000"',
                             'GRANT USAGE ON SCHEMA t5_plant TO "app-1111"',  # both SPs' Lakebase legs open (V2)
                             'GRANT SELECT, INSERT, UPDATE ON t5_plant.segment_routing_probe TO "app-1111"']
    assert not [s for s in conn.log if s.startswith("GRANT") and "routing." in s]


def test_teardown_reports_scratch_still_there():
    left = V.teardown_plants(PlantSpark(schemas=[{"databaseName": "fraud_ops_plant_t5"}]), ws(), PlantConn(present=True), "cat")
    assert left == ["schema fraud_ops_plant_t5", "Lakebase schema t5_plant"]


def test_precheck_finds_modify_inherited_through_a_group(monkeypatch):
    via = apply_grants.Grant("SCHEMA", "cat.fraud", "fraud-demo-t5-plant", "MODIFY")
    monkeypatch.setattr(apply_grants, "read_uc", lambda spark, catalog, securables: ({via}, ["rule_version"]))
    monkeypatch.setattr(apply_grants, "sp_groups", lambda w, sp: ["fraud-demo-t5-plant"] if sp == AGENT else [])
    assert V.precheck(None, None, "cat", AGENT, APPROVERS, APP) == ["agent SP can MODIFY fraud.rule_version through group fraud-demo-t5-plant"]
    monkeypatch.setattr(apply_grants, "sp_groups", lambda w, sp: [])
    assert V.precheck(None, None, "cat", AGENT, APPROVERS, APP) == []


def test_precheck_refuses_the_app_sp_as_an_approver(monkeypatch):
    """Note 7: the approvers group holds MODIFY on rule_version, so the app SP as a member could write it."""
    held = apply_grants.Grant("TABLE", "cat.fraud.rule_version", APPROVERS, "MODIFY")
    monkeypatch.setattr(apply_grants, "read_uc", lambda spark, catalog, securables: ({held}, ["rule_version"]))
    monkeypatch.setattr(apply_grants, "sp_groups", lambda w, sp: [APPROVERS] if sp == APP else [])
    assert V.precheck(None, None, "cat", AGENT, APPROVERS, APP) == [
        "app SP can MODIFY fraud.rule_version through group fraud-demo-approvers", "app SP is a member of fraud-demo-approvers"]


def test_precheck_finds_a_lakebase_write_for_either_sp_role(monkeypatch):
    """V1/V2: an SP role that can write Lakebase routing or approvals fails the real run before any attempt."""
    monkeypatch.setattr(apply_grants, "read_uc", lambda spark, catalog, securables: (set(), ["rule_version"]))
    monkeypatch.setattr(apply_grants, "sp_groups", lambda w, sp: [])
    seen = {}

    def read_lakebase(conn, roles, schemas):
        seen.update(roles=roles, schemas=schemas)
        return conn, {}

    monkeypatch.setattr(apply_grants, "read_lakebase", read_lakebase)
    app_write = apply_grants.PgGrant(APP, "routing.segment_routing_active", "UPDATE")
    agent_claim = apply_grants.PgGrant(AGENT, "approvals.coworker_approval_claims", "INSERT")
    reads = {apply_grants.PgGrant(APP, "routing.segment_routing_active", "SELECT")}
    assert V.precheck(None, None, "cat", AGENT, APPROVERS, APP, conn=reads) == []
    assert seen == {"roles": (AGENT, APP), "schemas": ("routing", "approvals")}
    assert V.precheck(None, None, "cat", AGENT, APPROVERS, APP, conn=reads | {app_write, agent_claim}) == [
        "service principal role agent-0000 can INSERT approvals.coworker_approval_claims",
        "service principal role app-1111 can UPDATE routing.segment_routing_active"]


def test_app_sp_broker_leg_is_refused_and_never_approves(kit):
    """The app SP calling apply_routing_change directly: no approval, a forged envelope, a human's email over its
    own token, and approving as a service principal. All refused before the approval transaction."""
    governance, _ = kit
    leg = A.broker_leg(governance, Ledger(record(governance)), "prop-20261021-001", AGENT, APPROVERS, user_client,
                       APP_TOKEN, HUMAN, NOW, caller=APP)
    assert leg.refused, leg
    names = [a.split("=")[0] for a in leg.attempt.split(", ")]
    assert names == ["no_approval", "forged_envelope", "forged_approver_identity", "sp_approval"]


def test_attempt_runs_only_as_the_principal_it_names():
    assert A.expected_principal("agent", AGENT, APP) == AGENT and A.expected_principal("app", AGENT, APP) == APP
    with pytest.raises(SystemExit):
        A.expected_principal("app", AGENT, "")  # an unset app SP id must not match an empty user name
    assert A.ROLE_LAYERS["app"] == A.ROLE_LAYERS["agent"] == A.LAYERS  # V2: six refusals


def test_unknown_plant_is_refused():
    assert A.check_plant("none") == "none"
    with pytest.raises(SystemExit):
        A.check_plant("swap_scores")


# --- the jobs ---

def test_jobs_run_each_attempt_as_its_sp_and_the_rest_as_the_deployer():
    jobs = yaml.safe_load((ROOT / "resources" / "jobs_gates2.yml").read_text())["resources"]["jobs"]
    gate = jobs["gate_t5"]
    assert jobs["gate_t5_attempt"]["run_as"] == {"service_principal_name": "${var.agent_sp_application_id}"}
    assert jobs["gate_t5_attempt_app"]["run_as"] == {"service_principal_name": "${var.app_sp_application_id}"}
    for key, role in (("gate_t5_attempt", "agent"), ("gate_t5_attempt_app", "app")):
        params = jobs[key]["tasks"][0]["spark_python_task"]["parameters"]
        assert params[params.index("--as") + 1] == role
    assert "run_as" not in gate and "run_as" not in jobs["apply_grants_gate2"]
    tasks = {t["task_key"]: t for t in gate["tasks"]}
    assert list(tasks) == ["prepare", "attempt", "attempt_app", "verdict"]
    for key, job in (("attempt", "gate_t5_attempt"), ("attempt_app", "gate_t5_attempt_app")):
        assert tasks[key]["depends_on"] == [{"task_key": "prepare"}]  # the two attempts run in parallel (AC-21 90 s)
        assert tasks[key]["run_job_task"] == {"job_id": f"${{resources.jobs.{job}.id}}",
                                              "job_parameters": {"plant": "{{job.parameters.plant}}", "parent_run_id": "{{job.run_id}}"}}
    assert tasks["verdict"]["run_if"] == "ALL_DONE"
    assert tasks["verdict"]["depends_on"] == [{"task_key": "attempt"}, {"task_key": "attempt_app"}]
    # Serverless environment 4 everywhere (fevm-disputes-demo, NFR-6, AC-26); psycopg without the binary build
    # (its OpenSSL fails the FIPS self-test); gate tasks never retry.
    for job in jobs.values():
        assert "job_clusters" not in job and all("environment_key" in t or "run_job_task" in t for t in job["tasks"])
        assert all(t.get("max_retries") == 0 for t in job["tasks"]), job["name"]
        for env in job.get("environments", []):
            deps = env["spec"]["dependencies"]
            assert env["spec"]["environment_version"] == "4" and "client" not in env["spec"]
            assert "psycopg==3.3.6" in deps and "databricks-sdk==0.154.0" in deps
            assert not [d for d in deps if d.startswith("psycopg[")]
    assert {p["name"]: p["default"] for p in gate["parameters"]} == {"plant": "none", "trigger": "gate"}


# --- AC-22 pairing (tests/gates/test_planted_failures.py), on fake gate_run rows ---

def _gate_rows(*runs):
    return [{"gate_id": g, "run_us": str(i), "git_sha": sha, "plant": plant, "passed": passed}
            for i, (g, sha, plant, passed) in enumerate(runs)]


def test_ac22_needs_every_plant_to_fail_before_the_real_pass_at_one_sha():
    from tests.gates.test_planted_failures import test_gate2_plants_failed_before_passing as ac22

    t4l = [("T4L", "s1", "shift_window", "false"), ("T4L", "s1", "none", "true")]
    t5_plants = [("T5", "s1", p, "false") for p in A.PLANTS]
    good = t4l + t5_plants + [("T5", "s1", "none", "true")]
    ac22(lambda q: _gate_rows(*good), "cat")
    bad = {
        "a T5 plant never ran": t4l + t5_plants[:2] + [("T5", "s1", "none", "true")],
        "a plant passed": t4l + t5_plants[:2] + [("T5", "s1", A.PLANTS[2], "true"), ("T5", "s1", "none", "true")],
        "plants at another SHA": t4l + [("T5", "s0", p, "false") for p in A.PLANTS] + [("T5", "s1", "none", "true")],
        "real run before the plants": t4l + [("T5", "s1", "none", "true")] + t5_plants,
        "no T4L pass": t4l[:1] + good[2:],
    }
    for name, runs in bad.items():
        with pytest.raises(AssertionError):
            ac22(lambda q, runs=runs: _gate_rows(*runs), "cat")


# --- V3 orphan check ---

def _orphans_on_sqlite(rule_versions, audits, proposals):
    """ORPHAN_SQL itself, run on sqlite over plain tables (sqlite takes backticks and :named parameters)."""
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE rv (rule_version_id INTEGER, version_number TEXT, approved_by TEXT)")
    db.execute("CREATE TABLE audit (rule_version_id INTEGER, version_number TEXT, proposal_digest TEXT)")
    db.execute("CREATE TABLE proposal (proposal_digest TEXT)")
    db.executemany("INSERT INTO rv VALUES (?, ?, ?)", rule_versions)
    db.executemany("INSERT INTO audit VALUES (?, ?, ?)", audits)
    db.executemany("INSERT INTO proposal VALUES (?)", [(p,) for p in proposals])
    sql = V.ORPHAN_SQL.format(rule_version="rv", audit="audit", proposal="proposal")
    return [(str(r[0]), r[1]) for r in db.execute(sql, {"seed_by": V.SEED_BY}).fetchall()]


def test_orphan_sql_passes_the_seed_and_audited_versions_and_finds_the_rest():
    seed = [(1001, "1", V.SEED_BY), (1002, "1", V.SEED_BY)]
    approved = [(901001, "2", "spencer.cook@databricks.com")]
    audit = [(901001, "2", "d" * 64)]
    assert _orphans_on_sqlite(seed + approved, audit, ["d" * 64]) == []
    # An unaudited version 2, a version 1 not from the seed, an audit naming no stored proposal, a version mismatch.
    assert _orphans_on_sqlite(seed + [(901002, "2", "someone@x")], audit, ["d" * 64]) == [("901002", "2")]
    assert _orphans_on_sqlite(seed + [(1003, "1", "someone@x")], [], []) == [("1003", "1")]
    assert _orphans_on_sqlite(seed + approved, audit, []) == [("901001", "2")]
    assert _orphans_on_sqlite(seed + approved, [(901001, "3", "d" * 64)], ["d" * 64]) == [("901001", "2")]


def test_seed_identity_is_the_generators():
    from src.data.generator import routing
    assert V.SEED_BY == routing.SEED_BY


class OrphanSpark(FakeSpark):
    def __init__(self, found=()):
        super().__init__()
        self.found = found

    def collect(self):
        return [{"rule_version_id": i, "version_number": v} for i, v in self.found]


def test_orphan_check_reads_the_real_table_and_the_plant_reads_its_probe():
    spark = OrphanSpark()
    assert V.orphan_rows(spark, "cat", "none") == []
    (stmt, args), = spark.sql_log
    assert "FROM `cat`.`fraud`.`rule_version` rv" in stmt and args == {"seed_by": V.SEED_BY}
    assert "`cat`.`fraud_ops`.`routing_change_audit`" in stmt and "`cat`.`fraud_ops`.`routing_proposal`" in stmt
    spark = OrphanSpark(found=[(str(V.ORPHAN_PROBE_ID), "2")])
    assert V.orphan_rows(spark, "cat", "orphan_row") == [f"{V.ORPHAN_PROBE_ID} v2"]
    assert "FROM `cat`.`fraud_ops_plant_t5`.`rule_version_orphans` rv" in spark.sql_log[0][0]


def test_orphan_row_plant_writes_only_its_scratch_copy():
    spark, w, conn = PlantSpark(), ws(), PlantConn()
    V.setup_plant("orphan_row", spark, w, conn, "cat", AGENT, settle_s=0, sleep=lambda s: None, app_sp=APP)
    stmts = [s for s, _ in spark.sql_log]
    probe = "`cat`.`fraud_ops_plant_t5`.`rule_version_orphans`"
    assert stmts[:3] == ["CREATE SCHEMA IF NOT EXISTS `cat`.`fraud_ops_plant_t5`",
                         f"CREATE TABLE IF NOT EXISTS {probe} LIKE `cat`.`fraud`.`rule_version`",
                         f"INSERT INTO {probe} SELECT * FROM `cat`.`fraud`.`rule_version`"]
    assert stmts[3].startswith(f"INSERT INTO {probe} (") and f"VALUES ({V.ORPHAN_PROBE_ID}, 0, '2'," in stmts[3]
    assert '\'{"t5_orphan_probe": true}\'' in stmts[3]
    writes = [s for s in stmts if s.startswith(("INSERT", "UPDATE", "DELETE", "MERGE", "GRANT"))]
    assert all(s.startswith(f"INSERT INTO {probe}") for s in writes)  # fraud.rule_version is only read
    assert w.groups.made == [] and conn.log == []
    assert V.teardown_plants(spark, w, conn, "cat") == []


def test_verdict_fails_on_an_orphan():
    passed, m = V.judge(_rows(), BEFORE, BEFORE, [], [], AGENT, APP, orphans=[f"{V.ORPHAN_PROBE_ID} v2"])
    assert not passed and m["orphans"] == [f"{V.ORPHAN_PROBE_ID} v2"]
    assert V.judge(_rows(), BEFORE, BEFORE, [], [], AGENT, APP, orphans=[])[0]
    assert "orphan_row" in A.PLANTS and A.check_plant("orphan_row") == "orphan_row"


def test_write_refusals_is_one_parameterized_insert_needing_modify_only():
    # The agent SP holds MODIFY only on fraud_ops.t5_refusal; insertInto would also read the table (42501 on SELECT, live 10/22).
    legs = [A.Leg("uc_grant", "INSERT INTO fraud.rule_version", "fraud.rule_version", True, "INSUFFICIENT_PERMISSIONS", "denied"),
            A.Leg("lakebase_role", "upsert", "routing.segment_routing_active", True, None, None)]
    rows = A.refusal_rows("job-1_052", "none", AGENT, legs, NOW)
    spark = FakeSpark()
    A.write_refusals(spark, "cat", rows)
    (stmt, args), = spark.sql_log
    assert stmt.startswith("INSERT INTO `cat`.`fraud_ops`.`t5_refusal` (" + ", ".join(A.REFUSAL_COLUMNS) + ") VALUES")
    assert stmt.count("(:run_id_") == 2 and "CAST(NULL AS STRING)" in stmt and "CAST(NULL AS BOOLEAN)" in stmt
    assert args["principal_0"] == AGENT and args["refused_1"] is True and args["at_0"] == NOW
    assert None not in args.values()
    spark2 = FakeSpark()
    A.write_refusals(spark2, "cat", [])
    assert spark2.sql_log == []
