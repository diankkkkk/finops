"""PR #1 review (2026-11-07), one failing test per finding, then the fix. B1: a pending run state is never served from the
cache. B2: an explicit retry bypasses the wake window. B3: a wake that does not succeed raises."""

from typing import Any, cast

import pytest

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.live import warm
from fraud_false_decline_demo.backend.live.warehouse import WarehouseError, Warehouse
from fraud_false_decline_demo.backend.live.warm import WAKE_WINDOW_S, Waker


def live(monkeypatch):
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._cache, ds._ikey = D.ReadCache(D.WINDOWS), "caller-token-key"
    return ds


def test_b1_a_queued_run_is_read_again_not_served_from_the_cache(monkeypatch):
    ds = live(monkeypatch)
    states = iter([D.RunOut(state="queued"), D.RunOut(state="started", run_id="r1", run_name="run-1711f4ac")])
    calls = []

    def now(presenter):
        calls.append(presenter)
        return next(states)

    monkeypatch.setattr(ds, "_my_run_now", now)
    assert ds.my_run("p@x").state == "queued"
    assert ds.my_run("p@x").state == "started"  # the pending state was not cached
    assert len(calls) == 2


def test_b1_a_queued_join_is_read_again_not_served_from_the_cache(monkeypatch):
    ds = live(monkeypatch)
    states = iter([D.RunJoinOut(state="queued"), D.RunJoinOut(state="joined", run_id="r1", run_name="run-1711f4ac", hat="viewer")])
    calls = []

    def now(person):
        calls.append(person)
        return next(states)

    monkeypatch.setattr(ds, "_my_join_now", now)
    assert ds.my_join("p@x").state == "queued"
    assert ds.my_join("p@x").state == "joined"
    assert len(calls) == 2


def test_b1_a_settled_run_is_still_served_from_the_cache_within_30_seconds(monkeypatch):
    ds = live(monkeypatch)
    calls = []

    def now(presenter):
        calls.append(presenter)
        return D.RunOut(state="started", run_id="r1", run_name="run-1711f4ac")

    monkeypatch.setattr(ds, "_my_run_now", now)
    ds.my_run("p@x")
    ds.my_run("p@x")
    assert len(calls) == 1


def test_b2_an_explicit_retry_starts_a_wake_inside_the_window():
    started = []
    waker = Waker(clock=lambda: 1000.0, spawn=lambda run: run())
    wakes = {"compute": lambda: started.append("c")}
    assert waker.request(wakes) is True
    assert waker.request(wakes) is False  # the automatic wake keeps the window
    assert waker.request(wakes, force=True) is True  # an explicit retry does not
    assert started == ["c", "c"]


def test_b3_a_wake_whose_statement_fails_raises(monkeypatch):
    from databricks.sdk.service.sql import StatementState

    class Api:
        def execute_statement(self, **kw):
            return type("R", (), {"statement_id": "s", "status": type("S", (), {"state": StatementState.FAILED})()})()

        def get_statement(self, sid):
            raise AssertionError("a failed statement is not polled")

        def cancel_execution(self, sid):
            pass

    wh = cast(Any, Warehouse.__new__(Warehouse))
    wh.warehouse_id, wh._poll = "wh-1", 0.0
    wh.as_app = lambda: type("S", (), {"client": type("C", (), {"statement_execution": Api()})()})()
    with pytest.raises(WarehouseError):
        wh.wake()
