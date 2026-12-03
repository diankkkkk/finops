"""The startup probe waits for a cold SQL warehouse; request queries keep their 60 s deadline.

11/17: a stopped warehouse took longer than the old 60 s statement deadline to start, so live startup raised
LiveStartupError and the app served 502. The probe now polls while the statement is PENDING or RUNNING, up to
STARTUP_PROBE_S, then fails naming the warehouse. A real FAILED statement still stops startup at once (FR-2: no mock
fallback). Time is fake: the clock advances only when the code sleeps, so no test really waits."""

from types import SimpleNamespace

import pytest
from databricks.sdk.service.sql import (
    ColumnInfo,
    ColumnInfoTypeName,
    ResultData,
    ResultManifest,
    ResultSchema,
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)

from fraud_false_decline_demo.backend.live import startup
from fraud_false_decline_demo.backend.live import warehouse as warehouse_mod
from fraud_false_decline_demo.backend.live.startup import LiveStartupError
from fraud_false_decline_demo.backend.live.warehouse import STARTUP_PROBE_S, Warehouse

LIVE_ENV = {
    "FRAUD_DEMO_DATA": "live",
    "DATABRICKS_WAREHOUSE_ID": "wh-test",
    "FRAUD_DEMO_CATALOG": "fins_test_catalog",
    "FRAUD_DEMO_SCORING_ENDPOINT": "fraud-demo-scoring",
    "LAKEBASE_ENDPOINT": "projects/p-test/branches/production/endpoints/primary",
    "PGHOST": "lakebase.test",
    "DATABRICKS_CLIENT_ID": "app-sp",
    "FRAUD_DEMO_FEED_JOB_ID": "4242",
    "FRAUD_DEMO_AGENT_JOB_ID": "4343",
    "FRAUD_DEMO_T5_JOB_ID": "4444",
    "FRAUD_DEMO_AGENT_SP": "agent-sp",
    "FRAUD_DEMO_APPROVERS_GROUP": "approvers",
}


class FakeClock:
    """Time moves only through sleep(), so a 240 s wait costs no real time."""

    def __init__(self):
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


class FakeStatements:
    """Scripted statement states: each get_statement pops the next state; the last one repeats."""

    def __init__(self, states):
        self.states = list(states)
        self.executes = 0
        self.gets = 0
        self.cancels: list[str] = []

    def execute_statement(self, **_kw):
        self.executes += 1
        return StatementResponse(statement_id="stmt-1", status=StatementStatus(state=StatementState.PENDING))

    def get_statement(self, statement_id):
        self.gets += 1
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if state == StatementState.SUCCEEDED:
            return StatementResponse(
                statement_id=statement_id,
                status=StatementStatus(state=StatementState.SUCCEEDED),
                manifest=ResultManifest(schema=ResultSchema(columns=[ColumnInfo(name="ok", type_name=ColumnInfoTypeName.INT)])),
                result=ResultData(data_array=[["1"]]),
            )
        if state == StatementState.FAILED:
            err = ServiceError(message="warehouse is stopped and cannot start")
            return StatementResponse(statement_id=statement_id, status=StatementStatus(state=state, error=err))
        return StatementResponse(statement_id=statement_id, status=StatementStatus(state=state))

    def cancel_execution(self, statement_id):
        self.cancels.append(statement_id)


def _warehouse(api: FakeStatements, clock: FakeClock) -> Warehouse:
    service = SimpleNamespace(statement_execution=api)
    return Warehouse(service, "wh-test", "fins_test_catalog", poll_s=0.5, clock=clock.now, sleep=clock.sleep)


def _cold(n_polls: int, then=StatementState.SUCCEEDED):
    return [StatementState.PENDING] * n_polls + [then]


def test_a_cold_warehouse_that_starts_within_the_bound_passes_startup():
    api = FakeStatements(_cold(40) + [StatementState.RUNNING] * 3 + [StatementState.SUCCEEDED])
    clock = FakeClock()
    rows = _warehouse(api, clock).startup_probe("SELECT 1 AS ok")
    assert rows == [{"ok": 1}]
    assert api.gets > 40  # it polled through the PENDING and RUNNING states
    assert clock.t < STARTUP_PROBE_S  # it answered before the bound ran out
    assert api.cancels == []


def test_a_warehouse_that_never_answers_within_the_bound_fails_naming_it(monkeypatch):
    api, clock = FakeStatements([StatementState.PENDING]), FakeClock()
    monkeypatch.setattr(startup, "Warehouse", lambda c, wid, cat: Warehouse(c, wid, cat, clock=clock.now, sleep=clock.sleep))
    with pytest.raises(LiveStartupError) as e:
        startup.start(LIVE_ENV, client_factory=lambda: SimpleNamespace(statement_execution=api))
    msg = str(e.value)
    assert "SQL warehouse wh-test" in msg
    assert "no mock fallback" in msg
    assert api.cancels == ["stmt-1"]  # the statement is cancelled at the bound, not left running
    assert STARTUP_PROBE_S <= clock.t <= STARTUP_PROBE_S + 5  # it waited the whole bound, then stopped


def test_a_real_failure_stops_startup_at_once_without_waiting(monkeypatch):
    api, clock = FakeStatements([StatementState.FAILED]), FakeClock()
    monkeypatch.setattr(startup, "Warehouse", lambda c, wid, cat: Warehouse(c, wid, cat, clock=clock.now, sleep=clock.sleep))
    with pytest.raises(LiveStartupError, match="SQL warehouse wh-test") as e:
        startup.start(LIVE_ENV, client_factory=lambda: SimpleNamespace(statement_execution=api))
    assert "stopped and cannot start" in str(e.value)
    assert api.gets == 1 and clock.t <= 5  # one poll sees FAILED and startup stops: no bound-long wait


def test_request_queries_keep_the_60_second_deadline():
    api, clock = FakeStatements([StatementState.PENDING]), FakeClock()
    with pytest.raises(warehouse_mod.WarehouseError, match="TIMEOUT: .* did not finish in 60s"):
        _warehouse(api, clock).as_app().query("feed", "SELECT 1")
    assert 60 <= clock.t <= 61
    assert api.cancels == ["stmt-1"]
