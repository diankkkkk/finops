"""Gate 3 CS-5: `GET /api/agent/runs/{id}/steps` shows the portfolio agent's plan for one run: every step waiting
while it runs (the agent records its steps at the end, so none are invented), then its own record. A halted run
names where it stopped; a run of another job is a 404."""

import json

from fraud_false_decline_demo.backend import coworker
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import AgentStepsOut

from .test_agent_routes import AGENT_JOB, T5_JOB, live  # noqa: F401  (the fixture)
from .test_live_datasource import APPROVER

PLAN = [k for k, _ in coworker.PLAN]


def _result(api, run_id, result):
    api.logs[run_id * 10] = "GATEWAY heavy tier ok\nPORTFOLIO_AGENT " + json.dumps(result) + "\n"


def test_a_running_run_shows_the_plan_waiting(live):  # noqa: F811
    c, plane, api = live
    run_id = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(run_id, "RUNNING")
    out = AgentStepsOut.model_validate(c.get(f"/api/agent/runs/{run_id}/steps", headers=APPROVER).json())
    assert out.state == "running" and [s.key for s in out.steps] == PLAN
    assert out.steps[0].status == "running" and {s.status for s in out.steps[1:]} == {"waiting"}
    assert out.source == "portfolio_agent run state" and not out.halted


def test_a_halted_run_names_where_it_stopped(live):  # noqa: F811
    c, plane, api = live
    run_id = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(run_id, "TERMINATED", "SUCCESS")
    _result(api, run_id, {"outcome": "no_candidate", "proposal_id": None, "trail": ["metrics_read", "no_candidate"]})
    out = AgentStepsOut.model_validate(c.get(f"/api/agent/runs/{run_id}/steps", headers=APPROVER).json())
    assert out.halted and out.halt_reason == "no_candidate" and out.source == "portfolio_agent run output"
    st = [(s.key, s.status) for s in out.steps]
    assert st[0] == ("metrics_read", "done") and st[1] == ("no_candidate", "halted")
    assert {s for _, s in st[2:]} == {"skipped"}


def test_a_drafting_run_reads_its_stored_trail(live):  # noqa: F811
    c, plane, api = live
    run_id = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(run_id, "TERMINATED", "SUCCESS")
    pid = plane.tables.routing_proposal[0]["proposal_id"]
    trail = [{"seq": i, "event": e, "source": f"src.{e}", "time": f"10:0{i}:00", "content_hash": "h"}
             for i, e in enumerate(["metrics_read", "candidate_selected", "replay_run", "card_drafted", "proposal_recorded"], 1)]
    plane.tables.routing_proposal[0]["trail"] = json.dumps(trail)
    _result(api, run_id, {"outcome": "pending_approval", "proposal_id": pid, "trail": [t["event"] for t in trail]})
    out = AgentStepsOut.model_validate(c.get(f"/api/agent/runs/{run_id}/steps", headers=APPROVER).json())
    assert [s.status for s in out.steps] == ["done"] * 6 and out.proposal_id == pid and not out.halted
    done = {s.key: s for s in out.steps}
    assert done["replay_run"].source == "src.replay_run" and done["replay_run"].time == "10:03:00"


def test_a_failed_run_without_a_result_is_halted(live):  # noqa: F811
    c, plane, api = live
    run_id = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(run_id, "INTERNAL_ERROR", "FAILED")
    out = AgentStepsOut.model_validate(c.get(f"/api/agent/runs/{run_id}/steps", headers=APPROVER).json())
    assert out.state == "failed" and out.halted and out.halt_reason


def test_another_jobs_run_is_a_404(live):  # noqa: F811
    c, plane, api = live
    attempt = c.post("/api/routing/agent-attempt", headers=APPROVER).json()["run_id"]
    assert c.get(f"/api/agent/runs/{attempt}/steps", headers=APPROVER).status_code == 404
    assert AGENT_JOB != T5_JOB


def test_mock_steps_follow_the_same_plan():
    ds = MockDataSource(clock=lambda: 0.0)
    run = ds.run_agent()
    assert {s.status for s in ds.agent_steps(run.run_id).steps} <= {"running", "waiting"}
    ds._clock = lambda: 10_000.0
    out = ds.agent_steps(run.run_id)
    assert [s.status for s in out.steps] == ["done"] * 6 and not out.halted and out.proposal_id
    assert out.steps[0].time  # the fixture records this one; unrecorded steps carry no invented time
    assert out.steps[1].time is None
