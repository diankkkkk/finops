"""Wake on arrival (live/warm.py): the first page request wakes the warehouse and the Lakebase project in parallel, once per
window, never failing anything. Covered: the coalescing window and the in-flight guard, the 202, failures swallowed and logged,
and one log line with each wake's duration."""

import logging
from typing import Any, cast

import pytest

from fraud_false_decline_demo.backend.core import _config
from fraud_false_decline_demo.backend.datasource import LiveDataSource
from fraud_false_decline_demo.backend.live import warm
from fraud_false_decline_demo.backend.live.warm import WAKE_WINDOW_S, Waker


class Lines(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.messages: list[str] = []

    def emit(self, record):
        self.messages.append(record.getMessage())


@pytest.fixture
def lines():
    _config.configure_app_logging()  # the same INFO level the app sets at startup
    h = Lines()
    _config.logger.addHandler(h)
    yield h
    _config.logger.removeHandler(h)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def synchronous(run):
    run()


def test_a_second_request_inside_the_window_starts_nothing_and_one_after_it_does(lines):
    clock, calls = Clock(), []
    waker = Waker(clock=clock, spawn=synchronous)
    wakes = {"warehouse": lambda: calls.append("w"), "lakebase": lambda: calls.append("l")}
    assert waker.request(wakes) is True
    assert waker.request(wakes) is False  # inside the window
    clock.now += WAKE_WINDOW_S - 1
    assert waker.request(wakes) is False
    clock.now += 2
    assert waker.request(wakes) is True
    assert calls == ["w", "l", "w", "l"]


def test_no_second_wake_starts_while_one_is_in_flight():
    clock, parked = Clock(), []
    waker = Waker(clock=clock, spawn=parked.append)  # the background run waits until this test starts it
    wakes = {"warehouse": lambda: None}
    assert waker.request(wakes) is True
    clock.now += WAKE_WINDOW_S * 5  # even past the window: still in flight
    assert waker.request(wakes) is False
    parked[0]()
    clock.now += WAKE_WINDOW_S * 5
    assert waker.request(wakes) is True


def test_a_failing_wake_is_logged_by_class_and_the_other_still_runs(lines):
    calls = []

    def boom():
        raise RuntimeError("the warehouse did not answer")

    waker = Waker(clock=Clock(), spawn=synchronous)
    waker.request({"warehouse": boom, "lakebase": lambda: calls.append("ok")})
    assert calls == ["ok"]
    assert "wake warehouse failed: RuntimeError" in lines.messages
    assert "the warehouse did not answer" not in " ".join(lines.messages)  # no message text in the log either


def test_one_line_names_each_wakes_duration_and_a_failure(lines):
    waker = Waker(clock=Clock(), spawn=synchronous)
    waker.request({"warehouse": lambda: None, "lakebase": lambda: 1 / 0})
    summary = [m for m in lines.messages if m.startswith("wake on arrival: ")]
    assert len(summary) == 1
    assert "warehouse " in summary[0] and " ms" in summary[0] and "lakebase failed" in summary[0]


def test_the_live_warm_hands_both_wakes_to_the_process_waker(monkeypatch):
    seen = {}

    class Warehouse:
        def wake(self, on_slow=None):
            seen["warehouse"] = True

    class Routing:
        def wake(self):
            seen["lakebase"] = True

    waker = Waker(clock=Clock(), spawn=synchronous)
    monkeypatch.setattr(warm, "WAKER", waker)
    monkeypatch.setattr("fraud_false_decline_demo.backend.datasource.WAKER", waker)
    ds = cast(Any, LiveDataSource.__new__(LiveDataSource))
    ds._warehouse, ds._routing_store = Warehouse(), Routing()
    ds.wake_on_arrival()
    assert seen == {"warehouse": True, "lakebase": True}


def test_wake_on_arrival_never_raises_even_if_the_waker_breaks(monkeypatch):
    class Broken:
        def request(self, wakes):
            raise RuntimeError("no thread")

    monkeypatch.setattr("fraud_false_decline_demo.backend.datasource.WAKER", Broken())
    ds = cast(Any, LiveDataSource.__new__(LiveDataSource))
    ds._warehouse = type("W", (), {"wake": staticmethod(lambda: None)})()
    ds._routing_store = object()
    ds.wake_on_arrival()  # no exception


def test_the_route_answers_202_at_once_in_the_mock(client):
    first = client.post("/api/warm")
    second = client.post("/api/warm")
    assert first.status_code == 202 and second.status_code == 202
    assert [s["key"] for s in first.json()["stages"]] == ["compute", "data", "desk"]


def test_a_route_failure_is_swallowed_and_still_202(client, monkeypatch):
    ds = client.app.state.datasource
    monkeypatch.setattr(ds, "wake_on_arrival", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert client.post("/api/warm").status_code == 202


# --- the stage state the UI shows (GET /api/warm) ---


def test_before_any_wake_every_stage_is_pending_and_nothing_is_cold():
    status = Waker(clock=Clock(), spawn=synchronous).status()
    assert status["started_at"] is None and status["cold"] is False
    assert [(s["key"], s["state"]) for s in status["stages"]] == [("compute", "pending"), ("data", "pending"), ("desk", "pending")]


def test_the_stages_go_active_at_the_request_then_done_with_their_milliseconds():
    parked = []
    waker = Waker(clock=Clock(), spawn=parked.append)
    waker.request({"compute": lambda: None, "data": lambda: None})
    active = waker.status()
    assert [(s["key"], s["state"]) for s in active["stages"]] == [("compute", "active"), ("data", "active"), ("desk", "active")]
    assert active["started_at"] is not None
    parked[0]()
    done = waker.status()
    assert [s["state"] for s in done["stages"]] == ["done", "done", "active"]  # desk is the UI's to complete, never the server's
    assert all(isinstance(s["ms"], int) for s in done["stages"][:2]) and done["stages"][2]["ms"] is None


def test_a_failed_stage_maps_to_failed_with_no_internals_in_the_status(lines):
    waker = Waker(clock=Clock(), spawn=synchronous)
    waker.request({"compute": lambda: (_ for _ in ()).throw(RuntimeError("the secret warehouse id is w-123")), "data": lambda: None})
    status = waker.status()
    assert [s["state"] for s in status["stages"]][:2] == ["failed", "done"]
    body = repr(status)
    assert "secret" not in body and "w-123" not in body and "RuntimeError" not in body


def test_mark_cold_sets_the_flag_and_a_new_wake_clears_it():
    waker = Waker(clock=Clock(), spawn=synchronous)
    waker.request({"compute": lambda: waker.mark_cold()})
    assert waker.status()["cold"] is True
    clock = waker._clock  # the same waker, a window later
    waker._clock = lambda: clock() + WAKE_WINDOW_S + 1
    waker.request({"compute": lambda: None})
    assert waker.status()["cold"] is False


from databricks.sdk.service.sql import StatementState  # the enum the warehouse code compares against


class FakeStatement:
    def __init__(self, state):
        self.state = state


class FakeResp:
    def __init__(self, statement_id, state):
        self.statement_id = statement_id
        self.status = FakeStatement(state)


class FakeApi:
    """A warehouse statement that reports RUNNING for `running_polls` polls before it succeeds."""

    def __init__(self, running_polls):
        self.polls_left = running_polls

    def execute_statement(self, **kwargs):
        return FakeResp("s1", StatementState.PENDING)

    def get_statement(self, statement_id):
        if self.polls_left > 0:
            self.polls_left -= 1
            return FakeResp(statement_id, StatementState.RUNNING)
        return FakeResp(statement_id, StatementState.SUCCEEDED)

    def cancel_execution(self, statement_id):
        raise AssertionError("should not cancel")


def warehouse_with(api, monkeypatch, slow_s):
    from fraud_false_decline_demo.backend.live import warehouse as W

    monkeypatch.setattr(W, "SLOW_S", slow_s)
    wh = cast(Any, W.Warehouse.__new__(W.Warehouse))
    wh.warehouse_id, wh._poll = "wh-1", 0.0
    wh.as_app = lambda: type("S", (), {"client": type("C", (), {"statement_execution": api})()})()
    return wh


def test_the_slow_callback_fires_once_when_the_statement_runs_past_the_threshold(monkeypatch):
    calls = []
    warehouse_with(FakeApi(running_polls=3), monkeypatch, slow_s=0.0).wake(on_slow=lambda: calls.append(1))
    assert calls == [1]


def test_a_warm_warehouse_never_fires_the_slow_callback(monkeypatch):
    calls = []
    warehouse_with(FakeApi(running_polls=0), monkeypatch, slow_s=60.0).wake(on_slow=lambda: calls.append(1))
    assert calls == []


def test_a_status_read_never_starts_a_wake(client, monkeypatch):
    from fraud_false_decline_demo.backend import datasource as D

    def boom(*a, **k):
        raise AssertionError("a read must never start a wake")

    monkeypatch.setattr(warm.WAKER, "request", boom)
    monkeypatch.setattr(D.WAKER, "request", boom)
    assert client.get("/api/warm").status_code == 200  # the mock; the live read is in-memory and has no wake path


def test_the_mock_reports_every_stage_done_and_not_cold(client):
    body = client.get("/api/warm").json()
    assert body["cold"] is False
    assert [(s["key"], s["state"]) for s in body["stages"]] == [("compute", "done"), ("data", "done"), ("desk", "done")]


# --- the epoch: each wake names itself, so a stale snapshot is never shown as the current wake (review finding 4) ---


def test_each_wake_gets_a_new_epoch_and_a_request_that_joins_one_names_the_current_epoch():
    clock = Clock()
    waker = Waker(clock=clock, spawn=synchronous)
    assert waker.status()["epoch"] == 0  # no wake yet
    waker.request({"compute": lambda: None})
    assert waker.status()["epoch"] == 1
    assert waker.request({"compute": lambda: None}) is False  # inside the window: no new wake, so no new epoch
    assert waker.status()["epoch"] == 1
    clock.now += WAKE_WINDOW_S + 1
    waker.request({"compute": lambda: None})
    assert waker.status()["epoch"] == 2


def test_the_wake_status_the_route_serves_carries_the_epoch_of_the_current_wake(monkeypatch):
    waker = Waker(clock=Clock(), spawn=synchronous)
    waker.request({"compute": lambda: None})
    monkeypatch.setattr("fraud_false_decline_demo.backend.datasource.WAKER", waker)
    ds = cast(Any, LiveDataSource.__new__(LiveDataSource))
    assert ds.wake_status().epoch == 1


# --- review fixes: a wake that cannot start, and a stage with nothing to wake ---


def test_a_wake_that_cannot_start_clears_in_flight_and_marks_its_stages_failed(lines):
    def no_thread(run):
        raise RuntimeError("can't start new thread")

    waker = Waker(clock=Clock(), spawn=no_thread)
    assert waker.request({"compute": lambda: None}) is False  # no exception reaches the request
    states = {s["key"]: s["state"] for s in waker.status()["stages"]}
    assert states["compute"] == "failed" and states["desk"] == "failed"
    assert "wake could not start: RuntimeError" in lines.messages
    working = []
    waker._spawn = working.append  # the next request is not held by the failed one (in flight, or the window)
    assert waker.request({"compute": lambda: None}) is True


def test_a_stage_with_nothing_to_wake_is_done_and_the_ui_stops_waiting_on_it():
    parked = []
    waker = Waker(clock=Clock(), spawn=parked.append)
    waker.request({"compute": lambda: None})  # no "data" wake: the routing store has none
    states = {s["key"]: s["state"] for s in waker.status()["stages"]}
    assert states == {"compute": "active", "data": "done", "desk": "active"}


def test_a_wake_statement_carries_the_app_and_wake_query_tags(monkeypatch):
    api = FakeApi(running_polls=0)
    seen: dict[str, Any] = {}
    run_statement = api.execute_statement

    def capture(**kwargs: Any) -> Any:
        seen.update(kwargs)
        return run_statement(**kwargs)

    monkeypatch.setattr(api, "execute_statement", capture)
    warehouse_with(api, monkeypatch, slow_s=60.0).wake()
    tags = {t.key: t.value for t in seen["query_tags"]}
    assert tags == {"app": "fraud-false-decline-demo", "route": "wake"}


@pytest.mark.parametrize("ended", [StatementState.FAILED, StatementState.CANCELED, StatementState.CLOSED])
def test_a_wake_raises_unless_its_statement_succeeded(monkeypatch, ended):
    from fraud_false_decline_demo.backend.live import warehouse as W

    class Ended(FakeApi):
        def get_statement(self, statement_id):
            return FakeResp(statement_id, ended)

    with pytest.raises(W.WarehouseError):
        warehouse_with(Ended(running_polls=0), monkeypatch, slow_s=60.0).wake()
