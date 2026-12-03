"""FR-13 agent routes, Phase A: Run now, the latest agent run, and "Try the write without an approval" on
the agent path (`gate_t5` as the agent SP), in mock and in live on fakes. The gate half of AC-21 drives the
deployed app; the vitest half renders the result.

Live: the app SP only starts and reads job runs (the jobs run as the agent SP). A finished agent run is
`pending_approval` only if `fraud_ops.routing_proposal` has a row for it, read as the user. An attempt's result is
exactly what `gate_t5` wrote to `fraud_ops.t5_refusal`, read as the app SP: never filled in, never predicted."""

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.t7safe import run_ref
from fraud_false_decline_demo.backend.datasource import LiveDataSource, MockDataSource
from fraud_false_decline_demo.backend.live.jobs import AgentJobs
from fraud_false_decline_demo.backend.models import AgentAttemptOut, AgentRunOut

from . import fakes

USER_TOKEN = "user-obo-token-for-tests"
USER = {"X-Forwarded-Access-Token": USER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
AGENT_JOB, T5_JOB = 4343, 4444
LAYERS = ["approval_broker", "uc_grant", "lakebase_role"]


@pytest.fixture
def mock(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    t = [0.0]
    with TestClient(app) as c:
        app.state.datasource = MockDataSource(clock=lambda: t[0])
        yield c, t


def test_mock_run_now_reaches_pending_then_no_change_after_approval(mock):
    c, t = mock
    assert c.get("/api/agent/runs/latest").status_code == 404
    run = AgentRunOut.model_validate(c.post("/api/agent/run").json())
    assert run.state == "queued"
    t[0] = 2.0
    assert c.get("/api/agent/runs/latest").json()["state"] == "running"
    t[0] = 7.0
    assert c.get("/api/agent/runs/latest").json() == {**run.model_dump(), "state": "pending_approval"}

    p = c.get("/api/proposals").json()["proposals"][0]
    assert c.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]}).status_code == 200
    again = c.post("/api/agent/run").json()
    assert again["run_id"] != run.run_id
    t[0] = 20.0
    assert c.get("/api/agent/runs/latest").json()["state"] == "no_change"


def test_mock_agent_attempt_is_refused_by_each_layer_and_changes_nothing(mock):
    c, t = mock
    before = (c.get("/api/routing").json(), c.get("/api/proposals").json())
    start = AgentAttemptOut.model_validate(c.post("/api/routing/agent-attempt").json())
    assert start.state == "queued" and start.refusals == [] and start.principal is None
    t[0] = 2.0
    assert c.get(f"/api/routing/agent-attempt/{start.run_id}").json()["state"] == "running"
    t[0] = 5.0
    done = AgentAttemptOut.model_validate(c.get(f"/api/routing/agent-attempt/{start.run_id}").json())
    assert done.state == "done" and done.unchanged is True
    assert done.principal == before[1]["proposals"][0]["proposed_by"]  # the agent's identity, as on the card
    assert [r.layer for r in done.refusals] == LAYERS
    assert {r.layer: r.error_class for r in done.refusals}["approval_broker"] == "ApprovalRequired"
    assert all("—" not in r.message for r in done.refusals)
    assert (c.get("/api/routing").json(), c.get("/api/proposals").json()) == before
    assert c.get("/api/routing/agent-attempt/1").status_code == 404


def _live() -> tuple[LiveDataSource, fakes.LivePlane, fakes.FakeAgentJobsApi]:
    plane = fakes.live_plane()
    api = fakes.FakeAgentJobsApi()
    client = type("JobsClient", (), {"jobs": api})()
    src = plane.source
    live = LiveDataSource(src._warehouse, src._routing_store, src._feed_jobs, src._scoring, None,
                          AgentJobs(client, AGENT_JOB, T5_JOB, fakes.AGENT_SP))
    return live, plane, api


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    ds, plane, api = _live()
    with TestClient(app) as c:
        app.state.datasource = ds
        yield c, plane, api


def test_live_routes_need_a_user_token(live):
    c, plane, api = live
    for method, path in (("post", "/api/agent/run"), ("get", "/api/agent/runs/latest"),
                         ("post", "/api/routing/agent-attempt"), ("get", "/api/routing/agent-attempt/900001")):
        r = getattr(c, method)(path)
        assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}, path
    assert api.calls == [] and plane.log == []


def test_live_run_now_maps_the_job_run(live):
    c, plane, api = live
    run = c.post("/api/agent/run", headers=USER).json()
    assert api.calls[0] == ("run_now", AGENT_JOB, {"mode": "run_now"})
    assert run["state"] == "queued" and run["started_at"].startswith("2026-")
    rid = run["run_id"]
    api.set(rid, "RUNNING")
    assert c.get("/api/agent/runs/latest", headers=USER).json()["state"] == "running"
    assert plane.log == []  # nothing read until the run ends

    api.set(rid, "TERMINATED", "SUCCESS")
    assert c.get("/api/agent/runs/latest", headers=USER).json()["state"] == "no_change"
    # The agent stores its Jobs run id the gate-row way (T7, src/common/t7safe.py); the app looks it up the same way.
    plane.tables.routing_proposal[0]["agent_run_id"] = run_ref(rid)
    assert c.get("/api/agent/runs/latest", headers=USER).json()["state"] == "pending_approval"
    assert [(e.route, e.token, e.parameters["agent_run_id"][1]) for e in plane.log] == [("agent_run_proposal", USER_TOKEN, run_ref(rid))] * 2

    api.set(rid, "TERMINATED", "FAILED")
    assert c.get("/api/agent/runs/latest", headers=USER).json()["state"] == "failed"
    api.set(rid, "INTERNAL_ERROR")
    assert c.get("/api/agent/runs/latest", headers=USER).json()["state"] == "failed"


def _refusal(run_id: int, layer: str, refused: bool, unchanged: bool = True, plant: str = "none",
             principal: str = fakes.AGENT_SP) -> dict:
    # As gate_t5 and gate_t5_press store it: the parent run id digit-grouped (gate_record.run_id, T7), one row per
    # principal per layer.
    return {"run_id": f"job-{run_id:_}", "plant": plant, "layer": layer, "principal": principal, "refused": refused,
            "error_class": {"approval_broker": "ApprovalRequired", "uc_grant": "PERMISSION_DENIED", "lakebase_role": "42501"}[layer],
            "message": f"{layer} refused", "at": "2026-10-21T15:00:0%dZ" % LAYERS.index(layer),
            "checksums_unchanged": unchanged}


def test_live_agent_attempt_reads_what_gate_t5_recorded(live):
    c, plane, api = live
    start = c.post("/api/routing/agent-attempt", headers=USER).json()
    assert api.calls[0] == ("run_now", T5_JOB, None)  # gate_t5_press takes no parameters (AC-21)
    rid = start["run_id"]
    assert start == {"run_id": rid, "state": "queued", "principal": None, "refusals": [], "unchanged": None,
                     "recorded_at": None, "git_sha": None, "trigger": None}  # a live press is not a recorded result
    api.set(rid, "RUNNING")
    assert c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()["state"] == "running"
    assert plane.log == []

    api.set(rid, "TERMINATED", "SUCCESS")
    assert c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()["state"] == "failed"  # no rows: not filled in

    plane.tables.t5_refusal += [_refusal(rid, layer, True) for layer in LAYERS]
    # A plant row on the same run id (gate history), ignored: it would show as a changed checksum.
    plane.tables.t5_refusal.append(_refusal(rid, "uc_grant", False, unchanged=False, plant="uc_grant_open"))
    # The app SP's own attempt in the same run (parent note 7) is not the agent's: not listed, not its principal.
    plane.tables.t5_refusal += [_refusal(rid, layer, False, unchanged=False, principal=fakes.APP_SP)
                                for layer in ("approval_broker", "uc_grant")]
    done = AgentAttemptOut.model_validate(c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json())
    assert done.state == "done" and done.principal == fakes.AGENT_SP and done.unchanged is True
    assert [r.layer for r in done.refusals] == LAYERS
    t5_reads = [e for e in plane.log if e.route == "t5_refusal"]
    assert t5_reads and all(e.token == fakes.SERVICE_TOKEN and e.parameters["run_id"] == ("STRING", f"job-{rid:_}")
                            and e.parameters["principal"] == ("STRING", fakes.AGENT_SP) for e in t5_reads)

    # A layer that did not refuse is not listed, and a changed checksum shows as changed.
    plane.tables.t5_refusal[:] = [_refusal(rid, "approval_broker", True, unchanged=False), _refusal(rid, "uc_grant", False, unchanged=False)]
    shown = c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()
    assert [r["layer"] for r in shown["refusals"]] == ["approval_broker"] and shown["unchanged"] is False


def test_live_attempt_result_folds_repeated_layer_rows_as_the_gate_verdict_does(live):
    """A retried gate task can write a layer's row twice. The banner lists each layer once, and a layer counts as
    refused only when every row for it refused (`src/gates/t5_write_gate.judge`), so the screen never shows a
    refusal the gate would not count."""
    c, plane, api = live
    rid = c.post("/api/routing/agent-attempt", headers=USER).json()["run_id"]
    api.set(rid, "TERMINATED", "SUCCESS")
    plane.tables.t5_refusal += [_refusal(rid, layer, True) for layer in LAYERS] * 2
    shown = c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()
    assert [r["layer"] for r in shown["refusals"]] == LAYERS

    # The second uc_grant row did not refuse: the layer is not shown as refused.
    plane.tables.t5_refusal[:] = [_refusal(rid, layer, True) for layer in LAYERS] + [_refusal(rid, "uc_grant", False)]
    shown = c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()
    assert [r["layer"] for r in shown["refusals"]] == ["approval_broker", "lakebase_role"]


def test_live_attempt_result_only_reads_gate_t5_runs(live):
    c, _, api = live
    other = c.post("/api/agent/run", headers=USER).json()["run_id"]
    r = c.get(f"/api/routing/agent-attempt/{other}", headers=USER)
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_live_press_shows_the_agent_rows_of_the_shorter_run_even_when_its_verdict_failed(live):
    """gate_t5_press (AC-21) writes only the agent SP's three rows under its own run id. A press whose verdict
    failed (the job ends FAILED) still shows what was recorded, with the changed checksum, never a refusal it
    did not read."""
    c, plane, api = live
    rid = c.post("/api/routing/agent-attempt", headers=USER).json()["run_id"]
    api.set(rid, "TERMINATED", "FAILED")
    plane.tables.t5_refusal += [_refusal(rid, layer, True, unchanged=False) for layer in LAYERS]
    shown = c.get(f"/api/routing/agent-attempt/{rid}", headers=USER).json()
    assert shown["state"] == "done" and shown["principal"] == fakes.AGENT_SP and shown["unchanged"] is False
    assert [r["layer"] for r in shown["refusals"]] == LAYERS
