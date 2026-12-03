"""Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md), dark-launched behind PER_PRESENTER_RUNS. The routes are off (404)
until the flag is on; Start my run is approvers only; a presenter sees their own run; readers list the open runs. The
live SQL scopes to the caller's own session (current_user()) and the run_out mapping is checked directly."""

import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from fins_coworker import OBOIdentity

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.models import RunJoinOut

APPROVER = {"X-Forwarded-Access-Token": "approver-obo-token", "X-Forwarded-Email": "spencer.cook@databricks.com"}
READER = {"X-Forwarded-Access-Token": "reader-obo-token", "X-Forwarded-Email": "marc.leprince@databricks.com"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        yield c, app


def test_runs_are_off_until_the_flag_is_on(client, monkeypatch):
    c, app = client
    monkeypatch.delenv("PER_PRESENTER_RUNS", raising=False)
    for method, path in (("post", "/api/runs/start"), ("get", "/api/runs/mine"), ("get", "/api/runs/open"),
                         ("post", "/api/runs/join"), ("get", "/api/runs/join")):
        extra = {"json": {"run": "run-1711f4ac", "hat": "viewer"}} if method == "post" and path.endswith("join") else {}
        r = getattr(c, method)(path, headers=APPROVER, **extra)
        assert r.status_code == 404 and "runs_off" in r.text, path


def test_start_my_run_is_approvers_only_and_reads_back(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource(approver=False)
    assert c.post("/api/runs/start", headers=READER).status_code == 403
    app.state.datasource = D.MockDataSource()
    assert c.get("/api/runs/mine", headers=APPROVER).json()["state"] == "none"
    started = c.post("/api/runs/start", headers=APPROVER).json()
    assert started["state"] == "started" and started["presenter"] == "spencer.cook@databricks.com"
    assert re.fullmatch(r"run-[0-9a-f]{8}", started["run_name"]) and started["lakebase_branch"].endswith(started["run_name"])
    mine = c.get("/api/runs/mine", headers=APPROVER).json()
    assert mine["run_id"] == started["run_id"] and mine["expires_at"] > mine["started_at"]
    assert [r["run_id"] for r in c.get("/api/runs/open", headers=READER).json()["runs"]] == [started["run_id"]]


def test_live_queries_scope_to_the_callers_own_session_and_open_runs_only():
    assert "current_user()" in D._RUN_REQUEST_INSERT_SQL and "WHERE r.presenter = current_user()" in D._MY_RUN_SQL
    assert "presenter IS NOT NULL AND expires_at > current_timestamp()" in D._OPEN_RUNS_SQL


@pytest.mark.parametrize(("row", "state"), [
    ({"status": None, "requested_at": "2026-11-03T18:00:00Z"}, "queued"),
    ({"status": "refused", "message": "20 runs are in use"}, "refused"),
    ({"status": "started", "ended": "false", "expires_at": "2026-11-03T20:00:00Z"}, "started"),
    ({"status": "started", "ended": "true", "expires_at": "2026-11-03T20:00:00Z"}, "ended"),
])
def test_run_out_maps_the_request_result_and_expiry(row, state):
    out = D.run_out({"presenter": "p@x", **row})
    assert out.state == state
    if state == "refused":
        assert out.message == "20 runs are in use"


def test_a_reader_joins_an_open_run_by_its_link_in_one_hat(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource()
    name = c.post("/api/runs/start", headers=APPROVER).json()["run_name"]
    assert c.get("/api/runs/join", headers=READER).json()["state"] == "none"
    r = c.post("/api/runs/join", headers=READER, json={"run": f"https://x/?run={name.upper()}", "hat": "auditor"})
    assert r.status_code == 200 and r.json()["state"] == "joined" and r.json()["run_name"] == name
    assert c.get("/api/runs/join", headers=READER).json()["hat"] == "auditor"
    again = c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "viewer"}).json()
    assert again["state"] == "refused" and again["code"] == "already_joined"


def test_a_join_names_its_refusal(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource()
    name = c.post("/api/runs/start", headers=APPROVER).json()["run_name"]
    bad = c.post("/api/runs/join", headers=READER, json={"run": "my run", "hat": "viewer"})
    assert bad.status_code == 400 and bad.json()["error"] == "bad_run_name"
    missing = c.post("/api/runs/join", headers=READER, json={"run": "run-00000000", "hat": "viewer"})
    assert missing.status_code == 404 and missing.json() == {"error": "run_not_found"}
    own = c.post("/api/runs/join", headers=APPROVER, json={"run": name, "hat": "co_approver"}).json()
    assert own["code"] == "owner_cannot_co_approve"
    assert c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "admin"}).status_code == 422


def test_live_join_queries_scope_to_the_callers_own_session():
    assert "current_user()" in D._RUN_JOIN_INSERT_SQL and "WHERE q.person = current_user()" in D._MY_JOIN_SQL


@pytest.mark.parametrize(("row", "state"), [
    ({"status": None}, "queued"), ({"status": "refused", "code": "not_eligible"}, "refused"),
    ({"status": "joined", "ended": "false"}, "joined"), ({"status": "joined", "ended": "true"}, "ended"),
])
def test_join_out_maps_the_request_result_and_expiry(row, state):
    out = D.join_out({"run_name": "run-1711f4ac", "hat": "auditor", "requested_at": "2026-11-05T18:00:00Z", **row})
    assert out.state == state and out.run_name == "run-1711f4ac"


class Session:
    def __init__(self, rows):
        self.rows = rows

    def query(self, tag, sql, **params):
        return self.rows.get(tag, [])


RUN_ROW = {"run_id": "r1", "presenter": "spencer.cook@databricks.com", "lakebase_branch": "projects/p/branches/run-1711f4ac",
           "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-05 20:00:00", "ended": "false"}


def _ds(monkeypatch):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._run_governance_for = lambda run: None  # ty: ignore[invalid-assignment]
    ds._identity = OBOIdentity("marc.leprince@databricks.com", "reader-tok")
    ds._cache, ds._ikey = D.ReadCache(D.WINDOWS), "k"
    ds._warehouse = SimpleNamespace(as_app=lambda: Session({"run_for_view": [RUN_ROW]}))  # ty: ignore[invalid-assignment]
    return ds


def test_a_joined_person_sees_the_run_and_a_refused_own_run_read_is_no_error(monkeypatch):
    ds = _ds(monkeypatch)

    def refused(email):
        raise RuntimeError("[INSUFFICIENT_PERMISSIONS] User does not have SELECT on Table fraud_ops.run_request")

    ds.my_run = refused
    ds.my_join = lambda email: RunJoinOut(state="joined", run_id="r1", run_name="run-1711f4ac", hat="auditor")
    assert ds._my_open_run().run_id == "r1"


def test_any_other_failure_of_the_own_run_read_is_raised(monkeypatch):
    ds = _ds(monkeypatch)

    def broken(email):
        raise ConnectionError("warehouse down")

    ds.my_run = broken
    with pytest.raises(ConnectionError):
        ds._my_open_run()


def _my_join_rows(rows):
    """_MY_JOIN_SQL run for real on sqlite: the three tables, the caller's own rows, the query's ORDER BY and LIMIT 1."""
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.execute("ATTACH ':memory:' AS fraud_ops")
    db.execute("CREATE TABLE fraud_ops.run_join_request (request_id, person, run_name, hat, requested_at)")
    db.execute("CREATE TABLE fraud_ops.run_join_result (request_id, person, run_name, hat, status, run_id, code, message, served_at)")
    db.execute("CREATE TABLE fraud_ops.demo_run (run_id, expires_at)")
    db.execute("INSERT INTO fraud_ops.demo_run VALUES ('live', '2026-11-05 20:00:00'), ('gone', '2026-11-05 17:00:00')")
    for rid, at, status, run_id in rows:
        db.execute("INSERT INTO fraud_ops.run_join_request VALUES (?, 'marc@x', 'run-1711f4ac', 'auditor', ?)", (rid, at))
        if status is not None:
            db.execute("INSERT INTO fraud_ops.run_join_result VALUES (?, 'marc@x', 'run-1711f4ac', 'auditor', ?, ?, NULL, NULL, ?)",
                       (rid, status, run_id, at))
    db.execute("INSERT INTO fraud_ops.run_join_request VALUES ('other', 'someone@x', 'run-1711f4ac', 'viewer', '2026-11-05 17:59:00')")
    sql = (D._MY_JOIN_SQL.replace("current_user()", "'marc@x'").replace("current_timestamp()", "'2026-11-05 18:00:00'")
           .replace("AS STRING", "AS TEXT"))
    return [r[0] for r in db.execute(sql)]


def test_a_refused_re_join_does_not_hide_an_active_hat():
    joined_then_refused = [("a", "2026-11-05 17:00:00", "joined", "live"), ("b", "2026-11-05 17:30:00", "refused", None)]
    assert _my_join_rows(joined_then_refused) == ["a"]


def test_an_open_request_still_wins_and_an_ended_hat_falls_back_to_the_latest():
    assert _my_join_rows([("a", "2026-11-05 17:00:00", "joined", "live"), ("b", "2026-11-05 17:30:00", None, None)]) == ["b"]
    assert _my_join_rows([("a", "2026-11-05 16:00:00", "joined", "gone"), ("b", "2026-11-05 17:30:00", "refused", None)]) == ["b"]
    assert _my_join_rows([("a", "2026-11-05 16:00:00", "refused", None), ("b", "2026-11-05 17:30:00", "refused", None)]) == ["b"]


def test_the_mock_keeps_an_active_hat_after_a_refused_re_join(client, monkeypatch):
    c, app = client
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    app.state.datasource = D.MockDataSource()
    name = c.post("/api/runs/start", headers=APPROVER).json()["run_name"]
    assert c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "auditor"}).json()["state"] == "joined"
    assert c.post("/api/runs/join", headers=READER, json={"run": name, "hat": "viewer"}).json()["code"] == "already_joined"
    mine = c.get("/api/runs/join", headers=READER).json()
    assert mine["state"] == "joined" and mine["hat"] == "auditor"


class RefusedSession:
    def query(self, tag, sql, **params):
        raise RuntimeError("[INSUFFICIENT_PERMISSIONS] User does not have SELECT on Table fraud_ops.run_join_request")


def test_an_auditor_only_account_gets_403_join_refused_not_500(client, monkeypatch):
    c, app = client
    ds = _ds(monkeypatch)
    ds._user = RefusedSession()
    ds.bind = lambda identity: ds
    app.state.datasource = ds
    got = c.get("/api/runs/join", headers=READER)
    assert got.status_code == 403 and got.json()["error"] == "join_refused"
    posted = c.post("/api/runs/join", headers=READER, json={"run": "run-1711f4ac", "hat": "viewer"})
    assert posted.status_code == 403 and posted.json()["error"] == "join_refused"


def test_a_refused_join_read_is_still_no_error_for_the_open_run_view(monkeypatch):
    ds = _ds(monkeypatch)
    ds._user = RefusedSession()
    assert ds._my_open_run() is None


def test_me_says_whether_per_presenter_runs_are_on(client, monkeypatch):
    """The account menu's Reset the demo is for runs known OFF (review finding 4). The flag comes from the server's own
    setting on /api/me, not from the run lookup, which errors on its own."""
    c, _ = client
    monkeypatch.delenv("PER_PRESENTER_RUNS", raising=False)
    assert c.get("/api/me", headers=APPROVER).json()["runs_on"] is False
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    assert c.get("/api/me", headers=APPROVER).json()["runs_on"] is True
    assert c.get("/api/me").json()["runs_on"] is True


class JoinSession:
    """A joiner's own session: the run lookup answers from `run_rows`, the caller's own join reads as none; every other
    query is a write, and is recorded."""

    def __init__(self, run_rows):
        self.run_rows, self.writes = run_rows, []

    def query(self, tag, sql, **params):
        if tag == "run_by_name":
            assert params == {"name": "run-1711f4ac"}
            return self.run_rows
        if tag == "my_join":
            return []
        self.writes.append((tag, params))
        return []


def _live_join(monkeypatch, run_rows):
    ds = _ds(monkeypatch)
    session = JoinSession(run_rows)
    ds._user = session
    ds.bind = lambda identity: ds
    return ds, session


@pytest.mark.parametrize(("run_rows", "code"), [([], "run_not_found"), ([{"run_id": "r1", "ended": "true"}], "run_ended")])
def test_a_join_to_a_run_that_is_not_open_is_refused_before_anything_is_queued(client, monkeypatch, run_rows, code):
    c, app = client
    ds, session = _live_join(monkeypatch, run_rows)
    app.state.datasource = ds
    r = c.post("/api/runs/join", headers=READER, json={"run": "run-1711f4ac", "hat": "viewer"})
    assert r.status_code == 404 and r.json() == {"error": code}
    assert session.writes == []


def test_a_join_to_an_open_run_is_queued_as_before(client, monkeypatch):
    c, app = client
    ds, session = _live_join(monkeypatch, [{"run_id": "r1", "ended": "false"}])
    app.state.datasource = ds
    r = c.post("/api/runs/join", headers=READER, json={"run": "run-1711f4ac", "hat": "viewer"})
    assert r.status_code == 200 and r.json()["state"] == "queued"
    assert [tag for tag, _ in session.writes] == ["run_join_request"]


def test_the_run_lookup_reads_only_a_run_by_its_public_name():
    assert "lakebase_branch LIKE concat('%/branches/', :name)" in D._RUN_BY_NAME_SQL
    assert "expires_at <= current_timestamp() AS ended" in D._RUN_BY_NAME_SQL

