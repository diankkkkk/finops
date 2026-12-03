"""AC-3: FRAUD_DEMO_DATA=live probes the warehouse, the scoring endpoint and the Lakebase routing rows at
startup, and fails fast naming the first dependency missing. No route ever serves mock data in live mode."""

import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import datasource
from fraud_false_decline_demo.backend.live import startup
from fraud_false_decline_demo.backend.live import warehouse as warehouse_mod
from fraud_false_decline_demo.backend.live.jobs import FeedJobs
from fraud_false_decline_demo.backend.live.startup import LiveStartupError

from . import fakes
from .conftest import APP_DIR

LIVE_ENV = {
    "FRAUD_DEMO_DATA": "live",
    "DATABRICKS_WAREHOUSE_ID": "wh-test",
    "FRAUD_DEMO_CATALOG": fakes.CATALOG,
    "FRAUD_DEMO_SCORING_ENDPOINT": "fraud-demo-scoring",
    "LAKEBASE_ENDPOINT": "projects/p-test/branches/production/endpoints/primary",
    "PGHOST": "lakebase.test",
    "PGDATABASE": "fraud_online",
    "DATABRICKS_CLIENT_ID": fakes.APP_SP,
    "FRAUD_DEMO_FEED_JOB_ID": "4242",
    "FRAUD_DEMO_AGENT_JOB_ID": "4343",
    "FRAUD_DEMO_T5_JOB_ID": "4444",
    "FRAUD_DEMO_AGENT_SP": fakes.AGENT_SP,
    "FRAUD_DEMO_APPROVERS_GROUP": fakes.APPROVERS,
}


class StartupPlane:
    """The app SP's view of the workspace at startup, with one dependency optionally broken."""

    def __init__(self, warehouse_down=False, endpoint_state="READY", routing_rows=73, lakebase_unreachable=False):
        self.tables = fakes.Tables.from_fixtures()
        self.tables.warehouse_down = warehouse_down
        self.log: list = []
        self.client = fakes.FakeWorkspaceClient(fakes.SERVICE_TOKEN, self.tables, self.log)
        self.client.serving_endpoints.ready = endpoint_state
        self.routing_rows, self.lakebase_unreachable = routing_rows, lakebase_unreachable
        self.stores: list[fakes.FakeRoutingStore] = []

    def client_factory(self):
        return self.client

    def store_factory(self, config, client):
        assert client is self.client and config.lakebase_user == fakes.APP_SP
        if self.lakebase_unreachable:
            raise ConnectionError("connection to lakebase.test refused")
        self.stores.append(fakes.FakeRoutingStore(self.routing_rows))
        return self.stores[-1]

    def install(self, monkeypatch, env=LIVE_ENV):
        for k in startup.REQUIRED_ENV:
            monkeypatch.delenv(k[0], raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        monkeypatch.setattr(startup, "service_client", self.client_factory)
        monkeypatch.setattr(startup, "lakebase_store", self.store_factory)
        monkeypatch.setattr(warehouse_mod, "_workspace_client", self.user_client_factory)

    def user_client_factory(self, *, host, token, auth_type):
        """Per-request OBO clients: never the real SDK, so nothing leaves the test."""
        assert auth_type == "pat" and token != fakes.SERVICE_TOKEN
        return fakes.FakeWorkspaceClient(token, self.tables, self.log)


PROBES = [
    pytest.param(dict(warehouse_down=True), "SQL warehouse wh-test", id="warehouse"),
    pytest.param(dict(endpoint_state="NOT_READY"), "serving endpoint fraud-demo-scoring: state is NOT_READY", id="endpoint_not_ready"),
    pytest.param(dict(routing_rows=72), "Lakebase routing.segment_routing_active: returned 72 rows, expected 73", id="routing_72"),
    pytest.param(dict(lakebase_unreachable=True), "Lakebase routing.segment_routing_active: routing read failed", id="lakebase_down"),
]


@pytest.mark.parametrize(("broken", "named"), PROBES)
def test_live_fails_fast_naming_missing_dependency(monkeypatch, broken, named):
    """The real app lifespan refuses to start, names the dependency, and stops at the first failing probe."""
    plane = StartupPlane(**broken)
    plane.install(monkeypatch)
    from fraud_false_decline_demo.backend.app import app

    with pytest.raises(LiveStartupError, match=named) as e:
        with TestClient(app):
            pass
    assert "no mock fallback" in str(e.value)
    # Later probes never ran: a broken warehouse never reads the endpoint, a broken endpoint never opens Lakebase.
    if "warehouse_down" in broken:
        assert plane.client.serving_endpoints.gets == 0
    if "endpoint_state" in broken or "warehouse_down" in broken:
        assert plane.stores == []
    if "routing_rows" in broken:
        assert plane.stores[0].closed


def test_live_probes_run_as_app_sp_then_serve_live(monkeypatch):
    """All three probes pass: the app starts in live mode. The warehouse probe ran as the app SP, and a
    signed-in request is served from the live plane, never from the fixtures."""
    plane = StartupPlane()
    plane.install(monkeypatch)
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        assert app.state.datasource.mode == "live"
        # The probe runs first, synchronously; the budget's startup read of today's ai_spend rows (G9) and the off-path
        # warm-up (GAPS perf 2026-10-24) follow, and every statement is the app SP's.
        assert [(e.route, e.token) for e in plane.log][:1] == [("startup_probe", fakes.SERVICE_TOKEN)]
        assert ("ai_spend_today", fakes.SERVICE_TOKEN) in [(e.route, e.token) for e in plane.log]
        assert {e.token for e in plane.log} == {fakes.SERVICE_TOKEN}
        r = c.get("/api/routing", headers={"x-forwarded-access-token": "user-oauth-token-spencer"})
        assert r.status_code == 200
        body = r.json()
        assert len(body["rows"]) == 73 and any(row["segment_code"] == "FALLBACK" for row in body["rows"])
        assert c.get("/api/feed").status_code == 401  # no user token, no read, no mock


@pytest.mark.parametrize("missing", [k for k, _ in startup.REQUIRED_ENV])
def test_live_names_first_missing_env(missing):
    env = {k: v for k, v in LIVE_ENV.items() if k != missing}
    with pytest.raises(LiveStartupError, match=f"environment variable {missing}"):
        startup.LiveConfig.from_env(env)


def test_live_server_process_exits_naming_dependency():
    """The real start path: uvicorn exits non-zero and says what is missing, instead of serving."""
    env = {k: v for k, v in os.environ.items() if k not in dict(startup.REQUIRED_ENV)}
    env["FRAUD_DEMO_DATA"] = "live"
    proc = subprocess.run(
        [sys.executable, "-m", "uvicorn", "fraud_false_decline_demo.backend.app:app", "--port", "0"],
        cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode != 0
    assert "environment variable DATABRICKS_WAREHOUSE_ID" in proc.stderr
    assert "Application startup complete" not in proc.stderr


def test_feed_jobs_start_once_and_cancel():
    api = fakes.FakeJobsApi()
    jobs = FeedJobs(type("C", (), {"jobs": api})(), job_id=4242)
    assert not jobs.streaming()
    jobs.start()
    jobs.start()  # already running: no second run
    assert jobs.streaming() and api.calls == [("run_now", 4242)]
    jobs.stop()
    assert not jobs.streaming() and api.calls[-1] == ("cancel_all_runs", 4242)


def test_no_fallback_for_unknown_mode():
    with pytest.raises(ValueError, match="FRAUD_DEMO_DATA"):
        datasource.make_datasource("mocked")
    assert isinstance(datasource.make_datasource("mock"), datasource.MockDataSource)


def test_default_mode_is_mock(monkeypatch):
    monkeypatch.delenv("FRAUD_DEMO_DATA", raising=False)
    assert datasource.make_datasource().mode == "mock"
