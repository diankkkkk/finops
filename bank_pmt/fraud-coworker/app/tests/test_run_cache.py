"""The run lookups are read once per caller for 30 s, and Start my run or Join a run drops them, so a new run shows at once.
The start and join pre-checks always read fresh: a cached "no run" must never let a second run through."""

import pytest
from fins_coworker import OBOIdentity

from fraud_false_decline_demo.backend import datasource as D


class Session:
    def __init__(self):
        self.tags: list[str] = []

    def query(self, tag, sql, **params):
        self.tags.append(tag)
        if tag == "run_by_name":  # the join's fast refusal: the run is open
            return [{"run_id": "r1", "ended": "false"}]
        return []


def live(session, monkeypatch) -> D.LiveDataSource:
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._cache, ds._ikey = D.ReadCache(D.WINDOWS), "caller-token-key"
    monkeypatch.setattr(ds, "_obo", lambda: session)
    monkeypatch.setattr(ds, "_approver_here", lambda *a, **k: None)
    return ds


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_no_run_and_no_join_are_never_cached(monkeypatch):
    """'none' is read fresh every time: a run that starts a moment later must show at once, not after 30 s."""
    session = Session()
    ds = live(session, monkeypatch)
    for _ in range(2):
        assert ds.my_run("marc.leprince@databricks.com").state == "none"
        assert ds.my_join("marc.leprince@databricks.com").state == "none"
    assert session.tags.count("my_run") == 2 and session.tags.count("my_join") == 2


def test_a_started_run_is_cached_for_30_seconds(monkeypatch):
    clock = Clock()
    ds = live(Session(), monkeypatch)
    ds._cache = D.ReadCache(D.WINDOWS, clock=clock)
    calls = []

    def started(presenter):
        calls.append(presenter)
        return D.RunOut(state="started", run_id="r1", run_name="run-1711f4ac")

    monkeypatch.setattr(ds, "_my_run_now", started)
    assert ds.my_run("p@x").state == "started"
    clock.now += 29.0
    assert ds.my_run("p@x").state == "started"
    assert len(calls) == 1  # served from the cache inside 30 s
    clock.now += 2.0
    assert ds.my_run("p@x").state == "started"
    assert len(calls) == 2  # past 30 s it is read again


def test_a_joined_join_is_cached_for_30_seconds(monkeypatch):
    clock = Clock()
    ds = live(Session(), monkeypatch)
    ds._cache = D.ReadCache(D.WINDOWS, clock=clock)
    calls = []

    def joined(person):
        calls.append(person)
        return D.RunJoinOut(state="joined", run_id="r1", run_name="run-1711f4ac", hat="viewer")

    monkeypatch.setattr(ds, "_my_join_now", joined)
    assert ds.my_join("p@x").state == "joined"
    clock.now += 29.0
    assert ds.my_join("p@x").state == "joined"
    assert len(calls) == 1
    clock.now += 2.0
    ds.my_join("p@x")
    assert len(calls) == 2


@pytest.mark.parametrize("route", ["my_run", "my_join"])
def test_a_pending_read_for_one_user_never_evicts_another_users_entry(monkeypatch, route):
    """invalidate() is route-wide: a queued read that dropped the route would drop every caller's cached run."""
    clock = Clock()
    cache = D.ReadCache(D.WINDOWS, clock=clock)
    a, b = live(Session(), monkeypatch), live(Session(), monkeypatch)
    a._cache = b._cache = cache
    b._ikey = "user-b-token"
    settled = {"my_run": D.RunOut(state="started", run_id="r1", run_name="run-1711f4ac"),
               "my_join": D.RunJoinOut(state="joined", run_id="r1", run_name="run-1711f4ac", hat="viewer")}
    pending = {"my_run": D.RunOut(state="queued"), "my_join": D.RunJoinOut(state="queued")}
    b_reads, a_reads = [], []
    monkeypatch.setattr(b, f"_{route}_now", lambda who: b_reads.append(who) or settled[route])
    monkeypatch.setattr(a, f"_{route}_now", lambda who: a_reads.append(who) or pending[route])

    read_b = getattr(b, route)
    read_a = getattr(a, route)
    read_b("b@x")  # B's settled entry is cached
    assert read_a("a@x").state == "queued"  # A's pending read goes to the warehouse and is not stored
    read_b("b@x")
    assert len(b_reads) == 1  # B's entry survived A's read
    assert len(a_reads) == 1


def test_the_window_is_30_seconds_for_both(monkeypatch):
    assert D.WINDOWS["my_run"].fresh_s == 30.0 and D.WINDOWS["my_join"].fresh_s == 30.0


def test_start_my_run_drops_the_cached_run_and_its_pre_check_reads_fresh(monkeypatch):
    session = Session()
    ds = live(session, monkeypatch)
    ds.my_run("spencer.cook@databricks.com")  # cached: no run
    before_start = session.tags.count("my_run")
    ds.start_run("spencer.cook@databricks.com")  # the pre-check reads fresh even though a cached value exists
    assert session.tags.count("my_run") == before_start + 1
    after_start = session.tags.count("my_run")
    ds.my_run("spencer.cook@databricks.com")  # dropped by the start: this read goes to the warehouse
    assert session.tags.count("my_run") == after_start + 1


def test_join_a_run_drops_the_cached_join_and_its_pre_check_reads_fresh(monkeypatch):
    session = Session()
    ds = live(session, monkeypatch)
    ds.my_join("marc.leprince@databricks.com")  # cached: no join
    before = session.tags.count("my_join")
    ds.join_run("marc.leprince@databricks.com", "run-1711f4ac", "viewer")
    assert session.tags.count("my_join") == before + 1  # the pre-check, fresh
    after = session.tags.count("my_join")
    ds.my_join("marc.leprince@databricks.com")
    assert session.tags.count("my_join") == after + 1  # dropped by the join: read again


def test_the_open_run_lookup_keeps_its_own_cache_entry(monkeypatch):
    """The screens' open run caches under its own route, so it never collides with the my_run row."""
    session = Session()
    ds = live(session, monkeypatch)
    ds._identity = OBOIdentity("marc.leprince@databricks.com", "marc-token")
    ds._my_open_run()
    assert ds._cache.get("my_run", ds._ikey, (), lambda: "untouched") == "untouched"
