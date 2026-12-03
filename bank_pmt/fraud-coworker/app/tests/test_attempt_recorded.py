"""AC-21 (10/24): the press shows the newest passed T5 refusal recorded at the deployed commit at once, from
`fraud_ops.gate_run` (OBO) and `fraud_ops.t5_refusal` (app SP), and a run from another commit is never shown as current."""
import json

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import LiveDataSource
from fraud_false_decline_demo.backend.live.jobs import AgentJobs
from fraud_false_decline_demo.backend.models import AgentAttemptOut

from . import fakes
from .test_agent_routes import AGENT_JOB, LAYERS, T5_JOB, USER, USER_TOKEN, _refusal

SHA = "28f40f0aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
OTHER = "1c93ef0bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def _gate_row(run_id: int, sha: str, ts: str, trigger: str = "app", passed: bool = True, plant: str = "none") -> dict:
    return {"gate_id": "T5", "run_id": f"job-{run_id:_}", "run_ts": ts, "git_sha": sha, "passed": passed,
            "plant": plant, "metrics": "{}", "config": json.dumps({"trigger": trigger})}


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    plane = fakes.live_plane()
    api = fakes.FakeAgentJobsApi()
    client = type("JobsClient", (), {"jobs": api})()
    src = plane.source

    def make(sha: str) -> LiveDataSource:
        return LiveDataSource(src._warehouse, src._routing_store, src._feed_jobs, src._scoring, None,
                              AgentJobs(client, AGENT_JOB, T5_JOB, fakes.AGENT_SP), deployed_sha=sha)

    with TestClient(app) as c:
        app.state.datasource = make(SHA)
        yield c, plane, app, make


def test_the_recorded_refusal_at_the_deployed_commit_shows_at_once(live):
    c, plane, _, _ = live
    rid = 812_345_678_901_234
    plane.tables.gate_run.append(_gate_row(rid, SHA, "2026-10-24T06:40:00Z", trigger="gate"))
    plane.tables.t5_refusal += [_refusal(rid, layer, True) for layer in LAYERS]
    r = c.get("/api/routing/agent-attempt/latest", headers=USER)
    assert r.status_code == 200
    out = AgentAttemptOut.model_validate(r.json())
    assert out.state == "done" and out.run_id == rid and out.principal == fakes.AGENT_SP and out.unchanged is True
    assert [x.layer for x in out.refusals] == LAYERS
    assert (out.recorded_at, out.git_sha, out.trigger) == ("2026-10-24T06:40:00Z", SHA, "gate")
    # The gate row is read on the caller's own token; the refusal rows as the app SP, for the agent SP only.
    gate_reads = [e for e in plane.log if e.route == "t5_latest"]
    assert gate_reads and all(e.token == USER_TOKEN and e.parameters["git_sha"] == ("STRING", SHA) for e in gate_reads)
    t5_reads = [e for e in plane.log if e.route == "t5_refusal"]
    assert t5_reads and all(e.token == fakes.SERVICE_TOKEN and e.parameters["principal"] == ("STRING", fakes.AGENT_SP)
                            for e in t5_reads)


def test_a_newer_run_from_another_commit_is_never_shown_as_current(live):
    c, plane, _, _ = live
    old, newer = 812_000_000_000_001, 812_000_000_000_002
    plane.tables.gate_run += [_gate_row(old, SHA, "2026-10-24T06:00:00Z"),
                              _gate_row(newer, OTHER, "2026-10-24T07:00:00Z")]
    plane.tables.t5_refusal += [_refusal(rid, layer, True) for rid in (old, newer) for layer in LAYERS]
    out = c.get("/api/routing/agent-attempt/latest", headers=USER).json()
    assert out["run_id"] == old and out["git_sha"] == SHA


def test_only_another_commit_or_a_failed_run_means_run_it_live(live):
    c, plane, _, _ = live
    rid, failed = 812_000_000_000_003, 812_000_000_000_004
    plane.tables.gate_run += [_gate_row(rid, OTHER, "2026-10-24T07:00:00Z"),
                              _gate_row(failed, SHA, "2026-10-24T07:05:00Z", passed=False),
                              _gate_row(failed + 1, SHA, "2026-10-24T07:06:00Z", plant="broker_permissive")]
    plane.tables.t5_refusal += [_refusal(r, layer, True) for r in (rid, failed, failed + 1) for layer in LAYERS]
    r = c.get("/api/routing/agent-attempt/latest", headers=USER)
    assert r.status_code == 404 and r.json()["error"] == "no_recorded_attempt"


def test_no_deployed_commit_means_no_recorded_result_and_no_read(live):
    c, plane, app, make = live
    app.state.datasource = make("")
    plane.tables.gate_run.append(_gate_row(812_000_000_000_005, SHA, "2026-10-24T07:00:00Z"))
    r = c.get("/api/routing/agent-attempt/latest", headers=USER)
    assert r.status_code == 404
    assert not [e for e in plane.log if e.route in ("t5_latest", "t5_refusal")]


def test_the_latest_route_needs_a_user_token(live):
    c, plane, _, _ = live
    r = c.get("/api/routing/agent-attempt/latest")
    assert r.status_code == 401 and plane.log == []


def test_mock_recorded_refusal_is_labelled_mock(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        out = AgentAttemptOut.model_validate(c.get("/api/routing/agent-attempt/latest").json())
    assert out.git_sha == "mock" and out.recorded_at and [x.layer for x in out.refusals] == LAYERS
