"""Reset the demo and the demo run (DEMO-OPS 2026-10-24). The screens show what happened since the current demo run
started (the latest fraud_ops.demo_run row); no row means no filter. Reset the demo is for approvers only, queues a request row on the
approver's own session (the job's table-update trigger starts it; the app starts nothing), refuses a second press while one
is queued or running, and reports the queue and the latest run's state.

The live SQL is read here, not executed (the fakes answer by route tag). The predicate it states is tested in Python
through `in_current_run`, which the mock uses, and the mock reset is exercised end to end.
"""

from datetime import UTC, datetime

import pytest
from databricks.sdk.service.jobs import Run, RunLifeCycleState, RunResultState, RunState
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.live.jobs import ResetJobs

from .fakes import APPROVERS, FakeMe, live_plane

READERS = "fraud-demo-readers"
APPROVER_TOKEN, READER_TOKEN = "approver-obo-token", "reader-obo-token"
APPROVER = {"X-Forwarded-Access-Token": APPROVER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
READER = {"X-Forwarded-Access-Token": READER_TOKEN, "X-Forwarded-Email": "marc.leprince@databricks.com"}
RESET_JOB = 4242


def at(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# --- the run filter, as Python (the mock uses the same predicate the live SQL states) ---

@pytest.mark.parametrize(("created", "approved", "run_start", "shown"), [
    ("2026-10-21T13:45:00Z", None, None, True),  # no run row: no filter
    ("2026-10-21T13:45:00Z", None, "2026-10-22T00:00:00Z", False),  # a draft from an earlier run
    ("2026-10-22T09:00:00Z", None, "2026-10-22T00:00:00Z", True),  # a draft in this run
    ("2026-10-21T13:45:00Z", "2026-10-23T00:55:00Z", "2026-10-23T00:00:00Z", True),  # approved in this run
    ("2026-10-21T13:45:00Z", "2026-10-21T14:00:00Z", "2026-10-22T00:00:00Z", False),  # approved before the run
    ("2026-10-22T00:00:00Z", None, "2026-10-22T00:00:00Z", True),  # drafted at the exact start: in the run
])
def test_a_change_belongs_to_the_run_it_was_drafted_or_approved_in(created, approved, run_start, shown):
    start = at(run_start) if run_start else None
    assert D.in_current_run(created, approved, start) is shown


def test_the_live_proposals_sql_filters_by_the_current_run_and_has_no_row_fallback():
    sql = D._PROPOSALS_SQL
    assert "FROM fraud_ops.demo_run" in sql and D.DEMO_RUN_START in sql
    assert "TIMESTAMP '1900-01-01 00:00:00'" in D.DEMO_RUN_START  # no row: every row is at or after 1900
    assert "(a.executed_at IS NULL AND p.created_at >= " in sql  # a pending draft: drafted in the run
    assert "OR a.executed_at >= " in sql  # an approved change: approved in the run
    assert "ORDER BY p.created_at DESC" in sql


# --- the mock: a demo run, and a reset that starts a new one ---

def test_the_mock_shows_its_fixture_draft_until_a_reset_starts_a_run():
    ds = D.MockDataSource()
    assert [p.proposal_id for p in ds.proposals().proposals] == ["prop-0001"]


def test_an_approval_before_the_mock_run_start_is_hidden_and_one_after_is_shown():
    ds = D.MockDataSource()
    p = ds._proposals["prop-0001"]
    p.update(status="approved", applied_routing_version="2",
             approval={"approval_id": "a1", "proposal_id": "prop-0001", "proposal_hash": "h", "approved_by": "a@x",
                       "approved_at": "2026-10-21T14:00:00Z"})
    ds._run_start = at("2026-10-22T00:00:00Z")
    assert ds.proposals().proposals == []  # approved in an earlier run
    p["approval"]["approved_at"] = "2026-10-22T10:00:00Z"
    assert [x.proposal_id for x in ds.proposals().proposals] == ["prop-0001"]  # approved in this run


def test_mock_reset_starts_a_new_run_rewinds_routing_and_drafts_a_fresh_proposal():
    ds = D.MockDataSource()
    before = ds.routing().routing_version
    out = ds.demo_reset("spencer.cook@databricks.com")
    assert out.state == "succeeded" and out.run_id == D.MOCK_RESET_RUN_BASE
    assert ds.routing().routing_version == "1" and before == "1"
    shown = [p.proposal_id for p in ds.proposals().proposals]
    assert shown == [f"prop-mock-{D.MOCK_RESET_RUN_BASE}"]  # the fixture draft is out of the run; the fresh one is in
    assert ds._proposals["prop-0001"]["status"] == "pending_approval"  # kept, not deleted
    status = ds.demo_reset_status()
    assert (status.state, status.run_id) == ("succeeded", out.run_id)


def test_mock_status_is_none_before_any_reset():
    assert D.MockDataSource().demo_reset_status().state == "none"


@pytest.fixture
def mock_client(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        yield c, app


def test_mock_reset_route_is_approver_only_and_the_status_route_reads_back(mock_client):
    c, app = mock_client
    app.state.datasource = D.MockDataSource(approver=False)
    assert c.post("/api/demo/reset", headers=READER).status_code == 403
    assert c.get("/api/demo/reset/status").json() == {"run_id": None, "state": "none", "started_at": None}
    app.state.datasource = D.MockDataSource()
    r = c.post("/api/demo/reset", headers=APPROVER)
    assert r.status_code == 200, r.text
    status = c.get("/api/demo/reset/status").json()
    assert status["state"] == "succeeded" and status["run_id"] == r.json()["run_id"]


# --- live: an approver's press queues one request row; the trigger starts the job; the app never does ---

RESET_JOB = 4242


class FakeResetJobsApi:
    """The Jobs API calls the app makes on demo_reset with CAN_VIEW: list and get runs. There is no run_now: the app cannot
    start the job (the table-update trigger does, `trigger_run` here), so a call to start one would fail the test."""

    def __init__(self):
        self.runs: dict[int, Run] = {}

    def trigger_run(self) -> int:
        """What the table-update trigger does once a request is seen: a run starts."""
        rid = 800_000 + len(self.runs) + 1
        self.runs[rid] = Run(run_id=rid, job_id=RESET_JOB, start_time=1_792_000_000_000 + rid,
                             state=RunState(life_cycle_state=RunLifeCycleState.RUNNING))
        return rid

    def finish(self, rid, result="SUCCESS"):
        self.runs[rid].state = RunState(life_cycle_state=RunLifeCycleState.TERMINATED, result_state=RunResultState(result))

    def list_runs(self, *, job_id, active_only=False, limit=None, **_):
        runs = sorted((r for r in self.runs.values() if r.job_id == job_id), key=lambda r: -(r.run_id or 0))
        if active_only:
            runs = [r for r in runs if r.state and r.state.life_cycle_state == RunLifeCycleState.RUNNING]
        return runs[:limit]

    def get_run(self, run_id):
        return self.runs[run_id]


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    me = FakeMe()
    me.user(APPROVER_TOKEN, "u-1", "spencer.cook@databricks.com", groups=(APPROVERS,))
    me.user(READER_TOKEN, "u-2", "marc.leprince@databricks.com", groups=(READERS,))
    api = FakeResetJobsApi()
    plane = live_plane(approvers_group=APPROVERS, me_lookup=lambda token: me.user_client(token).api_client.do("GET", "/Me"),
                       reset_jobs=ResetJobs(type("C", (), {"jobs": api})(), RESET_JOB))
    plane.tables.reset_write_tokens.add(APPROVER_TOKEN)  # the approvers group holds MODIFY on the request table; no one else
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c, api, plane


def reset_statements(plane):
    return [e for e in plane.log if e.route in ("reset_request", "reset_queued")]


def test_a_reader_is_refused_and_writes_no_request(live):
    c, api, plane = live
    r = c.post("/api/demo/reset", headers=READER)
    assert r.status_code == 403 and r.json()["error"] == "approvers_only"
    assert plane.tables.reset_requests == [] and reset_statements(plane) == []
    assert c.get("/api/demo/reset/status", headers=READER).status_code == 403


def test_an_approver_queues_one_request_on_their_own_session_and_the_app_starts_no_job(live):
    c, api, plane = live
    r = c.post("/api/demo/reset", headers=APPROVER)
    assert r.status_code == 200, r.text  # the fake has no run_now: a start by the app would have failed here
    assert r.json()["run_id"] is None and r.json()["state"] == "queued"
    (insert,) = [e for e in plane.log if e.route == "reset_request"]
    assert insert.token == APPROVER_TOKEN  # the approver's own OBO session, never the app SP's
    assert "current_user()" in insert.statement and "current_timestamp()" in insert.statement
    assert len(plane.tables.reset_requests) == 1 and api.runs == {}


def test_a_uc_refusal_of_the_request_insert_is_403_and_queues_nothing(live):
    c, api, plane = live
    plane.tables.reset_write_tokens.discard(APPROVER_TOKEN)  # in the group, but UC does not grant MODIFY
    r = c.post("/api/demo/reset", headers=APPROVER)
    assert r.status_code == 403 and r.json()["error"] == "approvers_only"
    assert plane.tables.reset_requests == []


def test_a_second_press_while_a_request_is_queued_is_409_and_writes_nothing(live):
    c, api, plane = live
    assert c.post("/api/demo/reset", headers=APPROVER).status_code == 200
    r = c.post("/api/demo/reset", headers=APPROVER)
    assert r.status_code == 409 and r.json()["error"] == "reset_running"
    assert len(plane.tables.reset_requests) == 1


def test_a_press_while_a_run_is_active_is_409_and_writes_nothing(live):
    c, api, plane = live
    plane.tables.reset_served = True  # a demo run started after the last request
    api.trigger_run()
    r = c.post("/api/demo/reset", headers=APPROVER)
    assert r.status_code == 409 and r.json()["error"] == "reset_running"
    assert plane.tables.reset_requests == []


def test_the_status_is_queued_then_running_then_the_job_result_and_a_failed_one_allows_a_press(live):
    c, api, plane = live
    assert c.get("/api/demo/reset/status", headers=APPROVER).json()["state"] == "none"
    assert c.post("/api/demo/reset", headers=APPROVER).status_code == 200
    queued = c.get("/api/demo/reset/status", headers=APPROVER).json()
    assert queued["state"] == "queued" and queued["run_id"] is None and queued["started_at"] == "2026-10-24T15:00:00Z"
    plane.tables.reset_served = True  # the trigger's run wrote its demo run row: the request is served
    rid = api.trigger_run()
    running = c.get("/api/demo/reset/status", headers=APPROVER).json()
    assert running["state"] == "running" and running["run_id"] == rid
    api.finish(rid, "FAILED")
    status = c.get("/api/demo/reset/status", headers=APPROVER).json()
    assert status["state"] == "failed" and status["run_id"] == rid and status["started_at"]
    assert c.post("/api/demo/reset", headers=APPROVER).status_code == 200  # a failed run does not block the next press
    assert plane.tables.reset_served is False  # and that press is a new, unserved request


def test_the_reset_job_is_read_with_can_view_and_the_app_has_no_start():
    """The app holds CAN_VIEW on demo_reset (bundle, test_bundle_gate2.py): it reads runs and cannot start one."""
    assert not hasattr(ResetJobs, "start")
    assert not hasattr(FakeResetJobsApi, "run_now")


def test_the_request_sql_names_the_approver_and_the_queue_window():
    assert D._RESET_REQUEST_INSERT_SQL.strip().startswith("INSERT INTO fraud_ops.demo_reset_request (request_id, requested_at, requested_by)")
    assert "current_user()" in D._RESET_REQUEST_INSERT_SQL and ":requested_by" not in D._RESET_REQUEST_INSERT_SQL
    assert "FROM fraud_ops.demo_reset_request" in D._RESET_QUEUED_SQL and D.DEMO_RUN_START in D._RESET_QUEUED_SQL
    assert "requested_at > current_timestamp() - INTERVAL 15 MINUTES" in D._RESET_QUEUED_SQL  # a stuck request expires


def test_the_reset_job_config_is_optional_and_checked(monkeypatch):
    from fraud_false_decline_demo.backend.live.startup import LiveConfig
    from .test_datasource import LIVE_ENV

    env = {k: v for k, v in LIVE_ENV.items()}
    assert LiveConfig.from_env(env).reset_job_id is None
    assert LiveConfig.from_env({**env, "FRAUD_DEMO_RESET_JOB_ID": "512"}).reset_job_id == 512
    with pytest.raises(Exception, match="FRAUD_DEMO_RESET_JOB_ID"):
        LiveConfig.from_env({**env, "FRAUD_DEMO_RESET_JOB_ID": "demo-reset"})


def test_a_draft_from_an_earlier_run_cannot_be_approved_after_a_reset():
    """The screens do not show it, so the approve route must refuse it too (409 proposal_changed)."""
    ds = D.MockDataSource()
    old = ds._proposals["prop-0001"]
    ds.demo_reset("spencer.cook@databricks.com")
    with pytest.raises(D.Conflict):
        ds.approve("prop-0001", D.proposal_hash(old), "spencer.cook@databricks.com")
    assert old["status"] == "pending_approval"  # refused, not written
