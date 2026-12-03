"""GAPS perf 2026-10-24: the live screens' remote calls, per route, on the fakes.

Each cache has its own tests: its window is respected, one person's read is never served to another, and a write or a
change of the champion T4 run or the demo run drops what was read from the old one. The fan-out runs independent reads
side by side under the caller's own identity. The warm-up reads the shared app SP reads at startup, off the request
path. The budget test counts what a route sends to the warehouse, Lakebase, the workspace /Me and the Jobs API.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

import pytest
from databricks.sdk.service.jobs import Run, RunLifeCycleState, RunOutput, RunResultState, RunState
from fastapi.testclient import TestClient
from fins_coworker.mechanics.read_cache import ReadCache, RunWatch, Window

from fraud_false_decline_demo.backend.datasource import Conflict, Forbidden, LiveDataSource, NotFound, NotReady
from fraud_false_decline_demo.backend.live.governance import Governance
from fraud_false_decline_demo.backend.live.jobs import AgentJobs, ResetJobs
from fraud_false_decline_demo.backend.live.read_cache import INVALIDATES, MAX_STALE_S, WINDOWS
from fraud_false_decline_demo.backend.live.uc import UcProposalLedger, UcRuleVersionStore

from . import fakes

APPROVERS = fakes.APPROVERS
TOKEN_A, TOKEN_B = "approver-token-a", "reader-token-b"
HEADERS_A = {"X-Forwarded-Access-Token": TOKEN_A, "X-Forwarded-Email": "a@databricks.com"}
HEADERS_B = {"X-Forwarded-Access-Token": TOKEN_B, "X-Forwarded-Email": "b@databricks.com"}
AGENT_JOB, T5_JOB, RESET_JOB = 4101, 4102, 4103


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class Deferred:
    """A submit that runs background refreshes only when the test says so."""

    def __init__(self) -> None:
        self.jobs: list[Any] = []

    def __call__(self, fn: Any) -> None:
        self.jobs.append(fn)

    def run(self) -> None:
        jobs, self.jobs = self.jobs, []
        for fn in jobs:
            fn()


class FakeResetJobsApi:
    """The `demo_reset` job's runs over the Jobs API: `list_runs` (newest first, `active_only` filters) and `get_run`."""

    def __init__(self) -> None:
        self.runs: dict[int, Run] = {}
        self.newest: int | None = None
        self.calls: list[tuple[str, int]] = []

    def set_latest(self, run_id: int, life: str = "TERMINATED", result: str | None = "SUCCESS") -> None:
        self.runs[run_id] = Run(run_id=run_id, job_id=RESET_JOB, start_time=1_792_000_000_000 + run_id,
                                state=RunState(life_cycle_state=RunLifeCycleState(life),
                                               result_state=RunResultState(result) if result else None))
        self.newest = run_id

    def list_runs(self, *, job_id: int, active_only: bool = False, limit: int | None = None) -> list[Any]:
        self.calls.append(("list_runs", job_id))
        if self.newest is None:
            return []
        run = self.runs[self.newest]
        life = run.state.life_cycle_state.value if run.state and run.state.life_cycle_state else ""
        if active_only and life not in ("PENDING", "QUEUED", "RUNNING"):
            return []
        return [Run(run_id=run.run_id, job_id=job_id)][:limit]

    def get_run(self, run_id: int) -> Run:
        self.calls.append(("get_run", run_id))
        return self.runs[run_id]


class Rig:
    """One live data source on the fakes, with every remote read counted: statements by route, Lakebase routing reads,
    the workspace /Me per token, the feed job's streaming read, and the Jobs API calls of the agent and reset jobs."""

    def __init__(self, cache: ReadCache | None = None) -> None:
        self.clock, self.bg = Clock(), Deferred()
        self.cache = cache if cache is not None else ReadCache(WINDOWS, clock=self.clock, submit=self.bg)
        self.tables = fakes.Tables.from_fixtures()
        self.plane = fakes.live_plane(self.tables, cache=self.cache)
        self.bp = fakes.broker_plane()
        self.bp.me.user(TOKEN_A, "7001", "a@databricks.com", groups=(APPROVERS,))
        self.bp.me.user(TOKEN_B, "7002", "b@databricks.com", groups=("fraud-demo-readers",))
        self.me_calls: list[str] = []
        self.streaming_reads = {"n": 0}
        feed_jobs = self.plane.feed_jobs
        inner_streaming = feed_jobs.streaming

        def streaming() -> bool:
            self.streaming_reads["n"] += 1
            return inner_streaming()

        setattr(feed_jobs, "streaming", streaming)
        self.agent_api = fakes.FakeAgentJobsApi()
        self.reset_api = FakeResetJobsApi()
        wh = self.plane.source._warehouse

        def me_client(token: str) -> Any:
            self.me_calls.append(token)
            return self.bp.me.user_client(token)

        self.gov = Governance(user_client=me_client, agent_sp=fakes.AGENT_SP, approvers_group=APPROVERS,
                              ledger=UcProposalLedger(wh.as_app()), store=UcRuleVersionStore(wh.as_app(), wh.as_user),
                              routing=self.bp.lakebase, executor_for=self.bp.lakebase.executor)
        self.ds = LiveDataSource(
            wh, self.plane.routing_store, feed_jobs, self.plane.source._scoring, self.gov,
            AgentJobs(type("C", (), {"jobs": self.agent_api})(), AGENT_JOB, T5_JOB, fakes.AGENT_SP),
            approvers_group=APPROVERS,
            reset_jobs=ResetJobs(type("C", (), {"jobs": self.reset_api})(), RESET_JOB),
            me_lookup=lambda token: me_client(token).api_client.do("GET", "/api/2.0/preview/scim/v2/Me"),
            _cache=self.cache,
        )

    def as_user(self, token: str = TOKEN_A) -> LiveDataSource:
        email = "a@databricks.com" if token == TOKEN_A else "b@databricks.com"
        headers = {"X-Forwarded-Access-Token": token, "X-Forwarded-Email": email}
        return self.ds.bind(fakes.obo_identity(headers))

    def sql(self, route: str, token: str | None = None) -> int:
        return sum(1 for e in self.plane.log if e.route == route and (token is None or e.token == token))

    def sql_total(self) -> int:
        return len(self.plane.log)

    def routing_reads(self) -> int:
        return self.plane.routing_store.reads


def _counts(rig: Rig) -> dict[str, int]:
    return {"sql": rig.sql_total(), "lakebase_routing": rig.routing_reads(), "me": len(rig.me_calls),
            "jobs": len(rig.reset_api.calls) + len(rig.agent_api.calls) + rig.streaming_reads["n"]}


# --- /Me: one remote read per person per minute, shared by the roster role and the identity chip ---

def test_me_is_one_workspace_read_per_person_per_minute_and_never_shared_across_people():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    a.roster("a@databricks.com")
    a.roles()
    a.roster("a@databricks.com")
    assert rig.me_calls == [TOKEN_A]  # one /Me serves both reads
    rig.clock.t += 59.0
    a.roles()
    assert rig.me_calls == [TOKEN_A]
    rig.clock.t += 2.0  # past the minute: the next read goes to the workspace
    a.roles()
    assert rig.me_calls == [TOKEN_A, TOKEN_A]
    b = rig.as_user(TOKEN_B)
    assert b.roles() == [] and b.roster("b@databricks.com") == (None, ["fraud-demo-readers"])
    assert rig.me_calls[-1] == TOKEN_B and rig.me_calls.count(TOKEN_A) == 2  # B reads its own /Me, never A's


def test_the_approver_gates_read_groups_fresh_not_from_the_me_cache():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    a.roles()  # cached
    n = len(rig.me_calls)
    a._my_groups()  # the auditor and approver write gates
    assert len(rig.me_calls) == n + 1


# --- routing rows: a short window, shared by every caller, refused when empty ---

def test_routing_is_read_once_inside_its_window_then_refreshed_in_the_background():
    rig = Rig()
    store = rig.plane.routing_store
    a = rig.as_user(TOKEN_A)
    a.routing()
    rig.clock.t += 1.9
    a.routing()
    assert store.reads == 1
    rig.clock.t += 0.2  # past the 2 s fresh window: served as it is, refreshed once in the background
    a.routing()
    assert store.reads == 1 and len(rig.bg.jobs) == 1
    rig.bg.run()
    assert store.reads == 2
    rig.clock.t += 60.0  # past the stale window: loads inline
    a.routing()
    assert store.reads == 3


def test_an_empty_routing_read_is_refused_and_never_stored():
    rig = Rig()
    store = rig.plane.routing_store
    saved, store._rows = store._rows, []
    a = rig.as_user(TOKEN_A)
    with pytest.raises(NotReady):
        a.routing()
    store._rows = saved
    assert len(a.routing().rows) == 73  # the empty read was not stored: the next read goes to Lakebase


def test_a_refused_approval_drops_the_routing_read():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    a.routing()
    assert rig.routing_reads() == 1
    with pytest.raises(NotFound):
        a.approve("prop-missing", "0" * 16, "a@databricks.com")
    a.routing()  # the refusal dropped the cached rows: this read is fresh, inside the window
    assert rig.routing_reads() == 2


# --- demo reset status: per approver, a few seconds, dropped at once by a request or a new run ---

def test_reset_status_is_per_approver_and_short_lived():
    rig = Rig()
    rig.reset_api.set_latest(101)
    a, b = rig.as_user(TOKEN_A), rig.as_user(TOKEN_B)
    assert a.demo_reset_status().run_id == 101
    a.demo_reset_status()
    assert [c for c in rig.reset_api.calls if c[0] == "get_run"] == [("get_run", 101)]
    with pytest.raises(Forbidden):  # A's cached status is never served to a reader
        b.demo_reset_status()
    rig.clock.t += 3.5  # past the 3 s window: served as it is, and refreshed in the background as A
    a.demo_reset_status()
    rig.bg.run()
    assert [c for c in rig.reset_api.calls if c[0] == "get_run"] == [("get_run", 101)] * 2


def test_a_reset_request_is_seen_at_once_by_the_status_read():
    rig = Rig()
    rig.tables.reset_write_tokens.add(TOKEN_A)
    rig.reset_api.set_latest(101)
    a = rig.as_user(TOKEN_A)
    assert a.demo_reset_status().state == "succeeded"
    a.demo_reset(started_by="a@databricks.com")  # no clock moves: the POST drops the status entry
    assert a.demo_reset_status().state == "queued"


def test_a_new_demo_run_drops_the_feed_read_at_once():
    rig = Rig()
    rig.reset_api.set_latest(101)
    a = rig.as_user(TOKEN_A)
    a.demo_reset_status()  # baseline: demo run 101
    a.feed(20)
    assert rig.sql("feed") == 1
    rig.clock.t += 3.5
    rig.reset_api.set_latest(102)  # a new demo run started outside the app
    a.demo_reset_status()  # the status window has ended: 101 is served once, and the refresh is queued as A
    rig.bg.run()  # the refresh reads run 102: a new demo run, so the feed read is dropped
    assert a.demo_reset_status().run_id == 102
    a.feed(20)  # the feed was read under run 101: dropped, so this read loads inline and is fresh
    assert rig.sql("feed") == 2


def test_the_run_watch_baselines_on_first_sight_and_drops_only_its_routes():
    cache = ReadCache(WINDOWS, clock=Clock(), submit=Deferred())
    for route in ("feed", "source_matrix", "routing", "reset_status"):
        cache.get(route, "app-sp", (), lambda: "v")
    watch = RunWatch(INVALIDATES)
    assert watch.observe(cache, "demo", "101") is False  # the first sight is the baseline
    assert watch.observe(cache, "demo", "101") is False
    assert cache.peek("feed", "app-sp", ()) == "v"
    assert watch.observe(cache, "demo", "102") is True
    assert cache.peek("feed", "app-sp", ()) is None and cache.peek("routing", "app-sp", ()) is None
    assert cache.peek("source_matrix", "app-sp", ()) == "v"  # the champion's route is not the demo's
    assert cache.peek("reset_status", "app-sp", ()) == "v"  # the status drops by its own window, not by a run change
    assert watch.observe(cache, "demo", None) is False


# --- the champion T4 run: a new passing run drops the matrix, the cases and the gate rows at once ---

def _add_newer_champion(rig: Rig) -> None:
    t = rig.tables
    t.t4_offline_result += [{**r, "run_id": "t4-run-9", "run_ts": "2026-10-23T12:00:00Z"}
                            for r in t.t4_offline_result if r["run_id"] == "t4-run-7"]
    t.t4_source_matrix += [{**r, "run_id": "t4-run-9"} for r in t.t4_source_matrix if r["run_id"] == "t4-run-7"]
    t.gate_run.insert(0, {**t.gate_run[0], "run_id": "t4-run-9", "run_ts": "2026-10-23T12:00:00Z"})


def test_a_new_champion_run_drops_the_matrix_and_gate_rows_at_once():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    assert a.source_matrix().t4_run_id == "t4-run-7"
    assert rig.sql("source_matrix") == 1
    _add_newer_champion(rig)
    assert a.gate_rows().matrix_run_id == "t4-run-9"  # the gate read sees the new champion and drops the old matrix
    assert a.source_matrix().t4_run_id == "t4-run-9"  # inside the old window, yet read again at once
    assert rig.sql("source_matrix") == 2


# --- finished agent runs are immutable: read once by run id; a run still going is read every time ---

def test_a_finished_agent_run_is_read_once_and_a_running_one_every_time():
    api = fakes.FakeAgentJobsApi()
    jobs = AgentJobs(type("C", (), {"jobs": api})(), AGENT_JOB, T5_JOB, fakes.AGENT_SP)
    rid = jobs.run_agent().run_id
    api.set(rid, "RUNNING")
    run = jobs.latest_agent_run()
    assert jobs.agent_result(run) is None and jobs.agent_result(run) is None
    assert [c[1] for c in api.calls if c[0] == "get_run_output"] == [rid * 10] * 2
    api.logs[rid * 10] = "PORTFOLIO_AGENT " + json.dumps({"outcome": "no_change", "trail": [], "spend": {"tokens": 7, "ceiling": 9}})
    api.set(rid, "TERMINATED", "SUCCESS")
    done = jobs.latest_agent_run()
    assert (jobs.agent_result(done) or {})["spend"]["tokens"] == 7
    reads = len([c for c in api.calls if c[0] == "get_run_output"])
    for _ in range(5):
        assert (jobs.agent_result(jobs.latest_agent_run()) or {})["spend"]["tokens"] == 7
    assert len([c for c in api.calls if c[0] == "get_run_output"]) == reads  # finished: no further output reads


def test_a_finished_run_with_no_result_line_is_read_again():
    api = fakes.FakeAgentJobsApi()
    jobs = AgentJobs(type("C", (), {"jobs": api})(), AGENT_JOB, T5_JOB, fakes.AGENT_SP)
    rid = api.run_now(job_id=AGENT_JOB, job_parameters={"mode": "run_now"}).run_id
    api.set(rid, "TERMINATED", "SUCCESS")
    assert jobs.agent_result(jobs.latest_agent_run()) is None
    api.logs[rid * 10] = "PORTFOLIO_AGENT " + json.dumps({"outcome": "no_change", "trail": []})
    assert jobs.agent_result(jobs.latest_agent_run()) == {"outcome": "no_change", "trail": []}


def test_the_finished_run_memo_is_bounded(monkeypatch):
    from fraud_false_decline_demo.backend.live import jobs as jobs_mod

    monkeypatch.setattr(jobs_mod, "FINISHED_MEMO_MAX", 3)
    api = fakes.FakeAgentJobsApi()
    jobs = AgentJobs(type("C", (), {"jobs": api})(), AGENT_JOB, T5_JOB, fakes.AGENT_SP)
    for _ in range(6):
        rid = api.run_now(job_id=AGENT_JOB, job_parameters={"mode": "run_now"}).run_id
        api.set(rid, "TERMINATED", "SUCCESS")
        jobs.agent_run(rid)
    assert len(jobs._finished_runs) == 3


# --- fan-out: independent reads run side by side, each under the caller's identity ---

def test_queue_and_standup_read_the_feed_and_proposals_once_each_under_the_callers_token():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    a.queue()
    assert rig.sql("feed") == 1 and rig.sql("proposals") == 1
    a.standup("a@databricks.com")
    assert rig.sql("feed") == 1  # the standup reuses the feed read the queue made
    assert all(e.token == TOKEN_A for e in rig.plane.log if e.route in ("feed", "proposals", "record_audit", "gate_rows"))


def _spans(monkeypatch) -> list[tuple[str, float, float]]:
    """Each statement's route, start and end, with a 0.2 s hold so two statements that run side by side overlap."""
    spans: list[tuple[str, float, float]] = []
    execute = fakes.FakeStatementExecution.execute_statement

    def held(self, **kwargs):
        tag = next(t.value for t in kwargs.get("query_tags") or [] if t.key == "route")
        start = time.monotonic()
        time.sleep(0.2)
        try:
            return execute(self, **kwargs)
        finally:
            spans.append((tag, start, time.monotonic()))

    monkeypatch.setattr(fakes.FakeStatementExecution, "execute_statement", held)
    return spans


def _overlap(spans: list[tuple[str, float, float]], a: str, b: str) -> bool:
    return any(x[1] < y[2] and y[1] < x[2] for x in spans if x[0] == a for y in spans if y[0] == b)


def test_queue_runs_its_feed_and_its_proposals_side_by_side(monkeypatch):
    spans = _spans(monkeypatch)
    rig = Rig()
    rig.as_user(TOKEN_A).queue()
    assert _overlap(spans, "feed", "proposals")  # the screen's two parts (fan_out)


def test_a_proposals_read_runs_its_rows_and_its_audit_side_by_side(monkeypatch):
    spans = _spans(monkeypatch)
    rig = Rig()
    rig.as_user(TOKEN_A).proposals()
    assert _overlap(spans, "proposals", "record_audit")  # the reads inside one part (gather)


def test_the_feed_statement_and_its_streaming_read_run_side_by_side(monkeypatch):
    spans = _spans(monkeypatch)
    rig = Rig()
    inner = rig.plane.feed_jobs.streaming

    def held_streaming() -> bool:
        start = time.monotonic()
        time.sleep(0.2)
        try:
            return inner()
        finally:
            spans.append(("streaming", start, time.monotonic()))

    setattr(rig.plane.feed_jobs, "streaming", held_streaming)
    rig.as_user(TOKEN_A).feed(20)
    assert _overlap(spans, "feed", "streaming")


# --- warm-up: the warehouse and the shared reads, off the request path, as the app SP ---

def test_warm_up_reads_the_shared_reads_once_so_the_first_request_does_not():
    rig = Rig()
    rig.reset_api.set_latest(101)
    rig.ds.warm()
    assert [e.route for e in rig.plane.log] == ["warm_warehouse"]
    assert {e.token for e in rig.plane.log} == {fakes.SERVICE_TOKEN}
    assert rig.routing_reads() == 1 and rig.streaming_reads["n"] == 1
    a = rig.as_user(TOKEN_A)
    a.routing()
    a.routing()
    assert rig.routing_reads() == 1  # the first routing read is already cached


def test_a_failed_warm_up_is_only_logged():
    rig = Rig()
    def down() -> list[dict[str, Any]]:
        raise ConnectionError("lakebase down")

    setattr(rig.plane.routing_store, "rows", down)
    rig.ds.warm()  # does not raise
    rig.plane.tables.warehouse_down = True
    rig.ds.warm()


# --- the budget: remote calls a presenter's screens make, cold and warm, on the live data source ---

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    rig = Rig()
    rig.reset_api.set_latest(101)
    rig.tables.reset_write_tokens.add(TOKEN_A)
    with TestClient(app) as c:
        app.state.datasource = rig.ds
        yield c, rig


def _window(rig: Rig, do) -> dict[str, int]:
    before = _counts(rig)
    do()
    after = _counts(rig)
    return {k: after[k] - before[k] for k in before}


def test_the_screens_stay_inside_their_remote_call_budget(client):
    c, rig = client
    cold = _window(rig, lambda: c.get("/api/me", headers=HEADERS_A))
    assert cold["me"] == 1 and cold["sql"] == 0
    assert _window(rig, lambda: c.get("/api/me", headers=HEADERS_A))["me"] == 0

    feed = _window(rig, lambda: c.get("/api/feed", params={"limit": 60}, headers=HEADERS_A))
    assert feed["sql"] == 1 and feed["lakebase_routing"] == 1 and feed["jobs"] == 1
    warm = _window(rig, lambda: c.get("/api/feed", params={"limit": 60}, headers=HEADERS_A))
    assert warm["sql"] == 0 and warm["lakebase_routing"] == 0

    queue = _window(rig, lambda: c.get("/api/queue", headers=HEADERS_A))
    assert rig.sql("feed") == 2  # the limit-60 feed and the queue's limit-200 feed: each read once
    assert rig.sql("proposals", TOKEN_A) == 1
    assert queue["sql"] <= 6  # + the beat 1 pick and her current detail (the pinned hero, each cached for its window)
    assert _window(rig, lambda: c.get("/api/queue", headers=HEADERS_A))["sql"] == 0

    standup = _window(rig, lambda: c.get("/api/standup", headers=HEADERS_A))
    assert rig.sql("feed") == 2  # the standup reuses the feed the queue read
    assert standup["sql"] <= 2  # the routing-segment population (Rev 3 §4), once

    assert _window(rig, lambda: c.get("/api/proposals", headers=HEADERS_A))["lakebase_routing"] == 0
    reset_cold = _window(rig, lambda: c.get("/api/demo/reset/status", headers=HEADERS_A))
    assert reset_cold["jobs"] <= 2 and reset_cold["me"] == 0
    reset_warm = _window(rig, lambda: c.get("/api/demo/reset/status", headers=HEADERS_A))
    assert reset_warm == {"sql": 0, "lakebase_routing": 0, "me": 0, "jobs": 0}
    assert c.get("/api/demo/reset/status", headers=HEADERS_B).status_code == 403


def test_the_spend_route_reads_a_finished_agent_run_output_once(client):
    c, rig = client
    rid = rig.agent_api.run_now(job_id=AGENT_JOB, job_parameters={"mode": "run_now"}).run_id
    rig.agent_api.set(rid, "TERMINATED", "SUCCESS")
    rig.agent_api.logs[rid * 10] = "PORTFOLIO_AGENT " + json.dumps(
        {"outcome": "no_change", "trail": [], "spend": {"operator": "agent", "tokens": 5, "ceiling": 9}})
    assert c.get("/api/spend", headers=HEADERS_A).status_code == 200
    out_reads = len([x for x in rig.agent_api.calls if x[0] == "get_run_output"])
    assert c.get("/api/spend", headers=HEADERS_A).status_code == 200
    assert len([x for x in rig.agent_api.calls if x[0] == "get_run_output"]) == out_reads


def test_the_warm_up_starts_once_at_live_startup_on_its_own_thread_and_never_per_request(monkeypatch):
    from fraud_false_decline_demo.backend import datasource as ds_mod
    from fraud_false_decline_demo.backend.app import app

    calls: list[str] = []
    rig = Rig()
    monkeypatch.setattr(LiveDataSource, "warm", lambda self: calls.append(threading.current_thread().name))
    monkeypatch.setattr(ds_mod, "make_datasource", lambda: rig.ds)

    async def start() -> None:
        async with ds_mod._DataSourceDependency().lifespan(app):
            pass

    asyncio.run(start())
    deadline = time.monotonic() + 2.0
    while not calls and time.monotonic() < deadline:
        time.sleep(0.01)
    assert calls == ["warm-up"]
    class MockSource:
        mode = "mock"  # a mock source has nothing to warm

    monkeypatch.setattr(ds_mod, "make_datasource", lambda: MockSource())
    calls.clear()

    async def mock_start() -> None:
        async with ds_mod._DataSourceDependency().lifespan(app):
            pass

    asyncio.run(mock_start())
    time.sleep(0.05)
    assert calls == []


def test_the_cache_windows_are_bounded_except_the_documented_ones():
    for route, w in WINDOWS.items():
        assert isinstance(w, Window) and w.stale_s <= MAX_STALE_S, route
    assert WINDOWS["me"].fresh_s == 60.0 and WINDOWS["reset_status"].fresh_s == 3.0 and WINDOWS["routing"].fresh_s == 2.0


def test_an_approval_reads_routing_fresh_even_when_it_fails_before_the_ledger():
    rig = Rig()
    a = rig.as_user(TOKEN_A)
    a.routing()
    assert rig.routing_reads() == 1

    def ledger_down(proposal_id: str) -> Any:
        raise RuntimeError("ledger unavailable")

    setattr(rig.gov.ledger, "get", ledger_down)
    with pytest.raises(RuntimeError):
        a.approve("prop-any", "0" * 16, "a@databricks.com")
    a.routing()  # the approval dropped the window-old rows before it failed: this read is fresh
    assert rig.routing_reads() == 2


def test_the_me_client_is_reused_per_token_and_never_the_app_sp():
    from fraud_false_decline_demo.backend.live.warehouse import Warehouse

    rig = Rig()
    w = rig.plane.source._warehouse
    assert isinstance(w, Warehouse)
    assert w.user_client(TOKEN_A) is w.user_client(TOKEN_A)
    assert w.user_client(TOKEN_A) is not w.user_client(TOKEN_B)
    assert w.user_client(TOKEN_A) is not rig.plane.service


def test_the_reset_status_refuses_a_request_without_a_token_and_serves_it_nothing(client):
    c, rig = client
    rig.reset_api.set_latest(101)
    assert c.get("/api/demo/reset/status", headers=HEADERS_A).status_code == 200
    r = c.get("/api/demo/reset/status", headers={"X-Forwarded-Email": "a@databricks.com"})
    assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}


def test_recent_agent_runs_read_each_finished_run_once():
    # Live 10/26: recent_runs called get_run for each of the 8 newest runs on every /api/spend, about 15 s per call.
    from types import SimpleNamespace

    from databricks.sdk.service.jobs import RunLifeCycleState, RunResultState, RunState

    from fraud_false_decline_demo.backend.live.jobs import AgentJobs

    calls: list[tuple[str, int]] = []
    done = RunState(life_cycle_state=RunLifeCycleState.TERMINATED, result_state=RunResultState.SUCCESS)

    class _Jobs:
        def list_runs(self, *, job_id, limit=None, **_):
            # As the SDK does: a lazy iterator over the whole history; `limit` is only the page size (live 10/26).
            return (SimpleNamespace(run_id=i) for i in range(180, 0, -1))

        def get_run(self, run_id):
            calls.append(("get_run", run_id))
            return SimpleNamespace(run_id=run_id, state=done, tasks=[])

    jobs = AgentJobs(SimpleNamespace(jobs=_Jobs()), agent_job_id=7, t5_job_id=8, agent_sp="sp")
    newest = list(range(180, 172, -1))
    assert [r.run_id for r in jobs.recent_runs(8)] == newest
    assert [r.run_id for r in jobs.recent_runs(8)] == newest
    assert calls == [("get_run", i) for i in newest]  # 8 reads, once each, not the whole history
