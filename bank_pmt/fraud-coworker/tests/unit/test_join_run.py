"""ADR 0023 items 5 and 6: the join_run job (src/demo/join_run.py) puts a person in a hat through the kit's join_run."""
import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fins_coworker.runs import Hat, RunError, hat_grant_statements

from src.demo import join_run as J
from src.demo.hats import FRAUD_HAT_POLICY

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, MARC = "spencer.cook@databricks.com", "marc.leprince@databricks.com"
ROW = {"run_id": "1711f4ac-44ab-4a44-b6c1-b50a0a43cdea", "presenter": OWNER,
       "lakebase_branch": "projects/governed-bank-online/branches/run-1711f4ac", "lakebase_host": "ep-run.host",
       "lakebase_endpoint": "projects/governed-bank-online/branches/run-1711f4ac/endpoints/primary",
       "expires_s": int((NOW + timedelta(hours=1)).timestamp())}


class Branch:
    def __init__(self, held=None, fail=None):
        self.held, self.applied, self.fail = dict(held or {}), [], fail

    def current_hat(self, row, name, person):
        return self.held.get(person)

    def apply(self, row, run, person, statements):
        if self.fail:
            raise self.fail
        self.applied.append((run.name, person, list(statements)))


async def yes(person):
    return True


def serve(person, hat="auditor", text="run-1711f4ac", branch=None, row=ROW, eligible=yes):
    branch = branch or Branch()
    out = asyncio.run(J.serve_one(person, text, hat, find_row=lambda name: row if name == "run-1711f4ac" else None,
                                  current_hat=branch.current_hat, apply=branch.apply, is_eligible=eligible, now=NOW))
    return out, branch


def test_a_join_grants_the_hat_and_records_it_in_one_transaction():
    out, branch = serve(f"  {MARC} ", text="https://app.example/?run=RUN-1711F4AC")
    assert out == {"status": "joined", "run_name": "run-1711f4ac", "hat": "auditor", "run_id": ROW["run_id"],
                   "code": None, "message": None, "person": MARC}
    [(name, person, stmts)] = branch.applied
    assert (name, person) == ("run-1711f4ac", MARC)
    assert stmts[0] == f"INSERT INTO run.hat_grant (run_name, person, hat) VALUES ('run-1711f4ac', '{MARC}', 'auditor')"
    assert stmts[1:] == hat_grant_statements(Hat.AUDITOR, MARC, FRAUD_HAT_POLICY)


@pytest.mark.parametrize(("kwargs", "code"), [
    ({"row": {**ROW, "expires_s": int((NOW - timedelta(minutes=1)).timestamp())}}, "run_ended"),
    ({"text": "run-00000000"}, "run_not_found"),
    ({"text": "no run here"}, "bad_run_name"),
    ({"hat": "admin"}, "bad_hat"),
    ({"person": "x'; DROP TABLE run.hat_grant; --"}, "bad_person"),
    ({"person": OWNER.upper(), "hat": "co_approver"}, "owner_cannot_co_approve"),
    ({"person": f"  {OWNER.title()}\t", "hat": "co_approver"}, "owner_cannot_co_approve"),
    ({"branch": Branch(held={MARC: Hat.VIEWER})}, "already_joined"),
])
def test_a_refused_join_grants_nothing(kwargs, code):
    person = kwargs.pop("person", MARC)
    out, branch = serve(person, **kwargs)
    assert out["status"] == "refused" and out["code"] == code and out["run_id"] is None
    assert branch.applied == []


def test_eligibility_is_read_fresh_and_a_failed_read_refuses():
    async def no(person):
        return False

    async def broken(person):
        raise TimeoutError("scim down")

    assert serve(MARC, eligible=no)[0]["code"] == "not_eligible"
    assert serve(MARC, eligible=broken)[0]["code"] == "eligibility_unavailable"


class Scim:
    """A fake WorkspaceClient whose users.list returns the users whose userName equals the filter's value, ignoring
    case, like SCIM's eq."""
    def __init__(self, *found):
        self.found, self.calls, self.users = found, [], self

    def list(self, filter, attributes):
        self.calls.append((filter, attributes))
        wanted = filter.split('"')[1].casefold()
        return [u for u in self.found if u.user_name.casefold() == wanted]


def user(name, active=True):
    return SimpleNamespace(id=f"id-{name}", user_name=name, active=active)


APPROVERS, APP_SP, AGENT_SP = "fraud-demo-approvers", "213381ed-0000-4000-8000-000000000001", "9a1b2c3d-0000-4000-8000-0000000000aa"
REFUSED = (APPROVERS, APP_SP, AGENT_SP)


def eligible(w, group, person, **kw):
    return asyncio.run(J.eligibility(w, group, refused=REFUSED, **kw)(person))


def test_an_empty_eligibility_group_lets_one_active_workspace_user_join_by_their_user_name():
    w = Scim(user("Marc.Leprince@databricks.com"))
    assert eligible(w, "", MARC) is True
    assert w.calls == [(f'userName eq "{MARC}"', "id,userName,active")]


@pytest.mark.parametrize("person", [APPROVERS, "fraud-demo-readers", APP_SP, AGENT_SP, "nobody-at-all"])
def test_an_empty_eligibility_group_refuses_a_group_a_service_principal_or_an_unknown_string(person):
    assert eligible(Scim(user(MARC)), "", person) is False
    assert serve(person, eligible=J.eligibility(Scim(user(MARC)), "", refused=REFUSED))[0]["code"] == "not_eligible"


def test_an_inactive_user_or_two_matching_users_is_not_eligible():
    assert eligible(Scim(user(MARC, active=False)), "", MARC) is False
    assert eligible(Scim(user(MARC), user(MARC.upper())), "", MARC) is False


def test_the_approvers_group_and_the_sps_are_refused_even_if_scim_returns_them():
    for person in REFUSED:
        assert eligible(Scim(user(person)), "", person) is False
        assert eligible(Scim(user(person.upper())), "", person.upper()) is False
        assert eligible(object(), "coworker-presenter", person, scim=lambda w, g, e: True) is False


def test_a_set_eligibility_group_is_read_from_scim():
    seen = []

    def scim(w, group, email):
        seen.append((group, email))
        return False

    assert eligible(object(), " coworker-presenter ", MARC, scim=scim) is False
    assert seen == [("coworker-presenter", MARC)]


def test_the_same_hat_again_changes_nothing_and_a_racing_second_hat_is_refused_by_the_unique_key():
    out, branch = serve(MARC, branch=Branch(held={MARC: Hat.AUDITOR}))
    assert out["status"] == "joined" and branch.applied == []
    UniqueViolation = type("UniqueViolation", (Exception,), {})
    assert serve(MARC, hat="viewer", branch=Branch(fail=UniqueViolation("duplicate key")))[0]["code"] == "already_joined"
    with pytest.raises(ConnectionError):
        serve(MARC, branch=Branch(fail=ConnectionError("branch down")))


def test_the_hat_record_statement_takes_only_checked_values():
    with pytest.raises(RunError):
        J.hat_record_statement("run-1711f4ac", "a'b@x", Hat.VIEWER)
    with pytest.raises(RunError):
        J.hat_record_statement("RUN-1711F4AC", "a@x", Hat.VIEWER)


def test_branch_ops_keep_the_persons_role_then_grant_in_one_transaction_as_the_deployer():
    events = []

    class Pg:
        def generate_database_credential(self, endpoint):
            return SimpleNamespace(token=f"tok:{endpoint}")

        def list_roles(self, parent):
            events.append(("list_roles", parent))
            return iter([SimpleNamespace(status=SimpleNamespace(postgres_role=MARC), spec=None)])

    class Conn:
        def __init__(self, **kw):
            events.append(("connect", kw["user"], kw["password"]))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def transaction(self):
            return self

        def execute(self, sql, params=None):
            events.append(("execute", sql))
            return SimpleNamespace(fetchone=lambda: ("viewer",))

    current_hat, apply = J.branch_ops(SimpleNamespace(postgres=Pg()), "deployer@x", "fraud_online", Conn)
    assert current_hat(ROW, "run-1711f4ac", MARC) is Hat.VIEWER
    apply(ROW, SimpleNamespace(name="run-1711f4ac", branch=ROW["lakebase_branch"]), MARC, ["GRANT 1", "GRANT 2"])
    assert events[-4:] == [("list_roles", ROW["lakebase_branch"]), ("connect", "deployer@x", f"tok:{ROW['lakebase_endpoint']}"),
                           ("execute", "GRANT 1"), ("execute", "GRANT 2")]


def test_the_join_job_is_the_deployers_table_trigger_with_the_eligibility_group():
    job = yaml.safe_load((ROOT / "resources" / "jobs_demo.yml").read_text())["resources"]["jobs"]["join_run"]
    assert "run_as" not in job and job["max_concurrent_runs"] == 1 and job["tasks"][0]["max_retries"] == 0
    assert job["trigger"]["table_update"]["table_names"] == ["${var.catalog}.fraud_ops.run_join_request"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--eligibility-group") + 1] == "${var.coworker_eligibility_group}"
    assert params[params.index("--approvers-group") + 1] == "${var.approvers_group}"
    assert params[params.index("--app-sp") + 1] == "${var.app_sp_application_id}"
    assert params[params.index("--agent-sp") + 1] == "${var.agent_sp_application_id}"
    assert yaml.safe_load((ROOT / "databricks.yml").read_text())["variables"]["coworker_eligibility_group"]["default"] == ""


def test_the_hat_table_keeps_one_row_per_run_and_person():
    ddl = (ROOT / "src" / "schema" / "lakebase" / "run_record.sql").read_text()
    assert "UNIQUE (run_name, person)" in ddl


def test_one_failing_request_gets_an_internal_error_row_and_the_batch_goes_on():
    reqs = [{"request_id": f"r{i}", "person": MARC, "run_name": "run-1711f4ac", "hat": "viewer"} for i in (1, 2, 3)]
    written = []

    def serve(r):
        if r["request_id"] == "r2":
            raise ConnectionError("host ep-run.host token abc123")
        return {"status": "joined", "run_name": "run-1711f4ac", "hat": "viewer", "run_id": ROW["run_id"],
                "code": None, "message": None, "person": MARC}

    with pytest.raises(SystemExit) as stop:
        J.serve_all(reqs, serve, lambda r, out: written.append((r["request_id"], out)))
    assert stop.value.code == 1
    assert [(i, o["status"], o["code"]) for i, o in written] == [
        ("r1", "joined", None), ("r2", "refused", "internal_error"), ("r3", "joined", None)]
    bad = written[1][1]
    assert bad["message"] == "ConnectionError" and bad["run_id"] is None and bad["person"] == MARC
    assert J.serve_all(reqs[:1], serve, lambda r, out: None) == 0


def _req(i):
    return {"request_id": f"r{i}", "person": MARC, "run_name": "run-1711f4ac", "hat": "viewer"}


def _ok(r):
    return {"status": "joined", "run_name": "run-1711f4ac", "hat": "viewer", "run_id": ROW["run_id"],
            "code": None, "message": None, "person": MARC}


def test_a_failing_result_write_does_not_stop_the_batch(capsys):
    written = []

    def record(r, out):
        if r["request_id"] == "r2":
            raise TimeoutError("warehouse host secret")
        written.append(r["request_id"])

    with pytest.raises(SystemExit) as stop:
        J.serve_all([_req(1), _req(2), _req(3)], _ok, record)
    assert stop.value.code == 1 and written == ["r1", "r3"]
    shown = capsys.readouterr().out
    assert "r2" in shown and "TimeoutError" in shown and "secret" not in shown


def test_many_failures_still_exit_one_and_a_system_exit_in_serve_passes_through():
    def boom(r):
        raise ConnectionError("x")

    with pytest.raises(SystemExit) as stop:
        J.serve_all([_req(i) for i in range(256)], boom, lambda r, out: None)
    assert stop.value.code == 1

    def leave(r):
        raise SystemExit(7)

    seen = []
    with pytest.raises(SystemExit) as stop:
        J.serve_all([_req(1), _req(2)], leave, lambda r, out: seen.append(r))
    assert stop.value.code == 7 and seen == []


def test_the_job_finds_only_a_run_that_is_still_open():
    """FIND_RUN respects expires_at: an ended run is no live run, so the join is refused as not found and nothing is granted."""
    assert "AND expires_at > current_timestamp()" in J.FIND_RUN
    out, branch = serve(MARC, row=None)
    assert out["status"] == "refused" and out["code"] == "run_not_found" and branch.applied == []

