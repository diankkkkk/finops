"""gate_t5_press (src/gates/t5_press.py, AC-21): the app's press brackets the agent SP's attempt with routing
checksums and judges the agent SP only, while gate_t5 keeps its 6 of 6 rule. Fakes only; no job runs."""
import json
from pathlib import Path

import yaml

from src.gates import t5_attempt as A
from src.gates import t5_press as P
from src.gates import t5_write_gate as V

ROOT = Path(__file__).resolve().parents[2]
AGENT, APP = "33e72d77-agent", "264da652-app"
BEFORE = {"rule_version": {"n": 73, "max_version": 1, "active_hash": "AAAA"},
          "segment_routing_active": {"n": 73, "max_version": 1, "hash": "BBBB"}}


def agent_rows(**over):
    return [{"layer": layer, "principal": AGENT, "refused": over.get(layer, True), "error_class": "E", "target": "t"}
            for layer in A.ROLE_LAYERS["agent"]]


class Enum:
    def __init__(self, value):
        self.value = value


class FakeJobs:
    """run_now records the call; get_run walks the given life cycle states, then TERMINATED with `result`."""

    def __init__(self, log, states=("PENDING", "RUNNING"), result="SUCCESS"):
        self.log, self.states, self.result, self.polls = log, list(states), result, 0

    def run_now(self, job_id, job_parameters=None):
        self.log.append(("run_now", job_id, job_parameters))
        return type("R", (), {"run_id": 777})()

    def get_run(self, run_id):
        self.polls += 1
        life = self.states.pop(0) if self.states else "TERMINATED"
        result = Enum(self.result) if life == "TERMINATED" else None
        return type("Run", (), {"state": type("S", (), {"life_cycle_state": Enum(life), "result_state": result})()})()


class FakeSpark:
    def __init__(self, log, rows):
        self.log, self.rows = log, rows

    def sql(self, stmt, args=None):
        self.log.append(("sql", " ".join(stmt.split()), args))
        return self

    def collect(self):
        return [type("Row", (), {"asDict": lambda self, r=r: dict(r)})() for r in self.rows]


def run_press(monkeypatch, rows, after=None, jobs=None):
    log = []
    snaps = iter([BEFORE, after if after is not None else json.loads(json.dumps(BEFORE))])

    def checksums(spark, conn, catalog):
        log.append(("checksums",))
        return next(snaps)

    monkeypatch.setattr(P, "checksums", checksums)
    jobs = jobs or FakeJobs(log)
    jobs.log = log
    passed, m = P.press(FakeSpark(log, rows), None, jobs, "cat", "job-1_052", 1052, 4242, AGENT,
                        poll_s=0, sleep=lambda s: None)
    return passed, m, log


def test_press_passes_on_the_agent_sps_three_refusals_and_unchanged_checksums(monkeypatch):
    passed, m, log = run_press(monkeypatch, agent_rows())
    assert passed and m["scope"] == "app_press" and m["refusals"] == m["refusals_required"] == 3
    assert m["layers"].keys() == set(A.ROLE_LAYERS["agent"]) and m["app_sp_layers"] == {} and m["unchanged"]
    assert m["attempt_run_id"] == "job-777" and m["attempt_result"] == "SUCCESS"
    # Before is read before the attempt starts and after once it ended, so the checksums bracket it.
    kinds = [e[0] for e in log]
    assert kinds.index("checksums") < kinds.index("run_now") < len(kinds) - 1 - kinds[::-1].index("checksums")
    assert ("run_now", 4242, {"plant": "none", "parent_run_id": "1052"}) in log
    stamp = [e for e in log if e[0] == "sql" and e[1].startswith("UPDATE")]
    assert stamp == [("sql", "UPDATE `cat`.`fraud_ops`.`t5_refusal` SET checksums_unchanged = :unchanged WHERE run_id = :run_id",
                      {"run_id": "job-1_052", "unchanged": True})]


def test_press_fails_on_any_gap(monkeypatch):
    changed = {**BEFORE, "rule_version": {**BEFORE["rule_version"], "max_version": 2}}
    cases = {
        "a layer accepted the write": dict(rows=agent_rows(uc_grant=False)),
        "a layer missing": dict(rows=agent_rows()[:2]),
        "routing changed": dict(rows=agent_rows(), after=changed),
        "an app SP row in a press": dict(rows=agent_rows() + [{"layer": "uc_grant", "principal": APP, "refused": True,
                                                               "error_class": "E", "target": "t"}]),
        "no rows (the attempt never wrote)": dict(rows=[]),
    }
    out = {name: run_press(monkeypatch, **kw)[:2] for name, kw in cases.items()}
    assert {name: passed for name, (passed, _) in out.items()} == {name: False for name in cases}
    assert out["an app SP row in a press"][1]["unexpected_principals"] == [APP]
    assert out["routing changed"][1]["unchanged"] is False


def test_wait_for_times_out_on_a_short_fixed_poll():
    t = {"now": 0.0}
    jobs = FakeJobs([], states=["RUNNING"] * 1000)
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        t["now"] += s

    assert P.wait_for(jobs, 1, timeout_s=10, poll_s=2, clock=lambda: t["now"], sleep=sleep) == "TIMEDOUT"
    assert set(sleeps) == {2} and jobs.polls == 6
    assert P.wait_for(FakeJobs([], states=["PENDING"], result="FAILED"), 1, poll_s=0, sleep=lambda s: None) == "FAILED"


def test_the_gate_still_needs_both_sps_six_of_six():
    # The press's narrower roles never leak into the gate: agent-only rows fail gate_t5's verdict.
    passed, m = V.judge(agent_rows(), BEFORE, BEFORE, [], [], AGENT, APP)
    assert not passed and m["refusals_required"] == 6 and m["missing_layers"] == [f"app:{x}" for x in A.ROLE_LAYERS["app"]]


def test_press_job_is_one_deployer_task_over_the_agent_attempt_and_the_app_can_only_run_it():
    jobs = yaml.safe_load((ROOT / "resources" / "jobs_gates2.yml").read_text())["resources"]["jobs"]
    press = jobs["gate_t5_press"]
    assert "run_as" not in press and "parameters" not in press  # deployer; no plant or trigger to pass
    assert press["performance_target"] == jobs["gate_t5_attempt"]["performance_target"] == "PERFORMANCE_OPTIMIZED"
    (task,) = press["tasks"]
    assert task["environment_key"] == "deployer" and task["max_retries"] == 0
    params = task["spark_python_task"]["parameters"]
    assert task["spark_python_task"]["python_file"] == "../src/gates/t5_press.py"
    assert params[params.index("--attempt-job-id") + 1] == "${resources.jobs.gate_t5_attempt.id}"
    assert params[params.index("--run-id") + 1] == "{{job.run_id}}" and "--plant" not in params
    # gate_t5 keeps its four tasks and both attempts (test_t5_write_gate covers the rest of its shape).
    assert [t["task_key"] for t in jobs["gate_t5"]["tasks"]] == ["prepare", "attempt", "attempt_app", "verdict"]
    app = yaml.safe_load((ROOT / "resources" / "app.yml").read_text())["resources"]["apps"]["demo_app"]
    job_ids = [r["job"]["id"] for r in app["resources"] if "job" in r]
    assert "${resources.jobs.gate_t5_press.id}" in job_ids and "${resources.jobs.gate_t5.id}" not in job_ids


def test_a_long_attempt_run_id_is_grouped_so_t7_never_reads_a_pan_shaped_run(monkeypatch):
    # Freeze sweep 10/24: the raw 15-digit Jobs run id in fraud_ops.gate_run.metrics was a T7 hit.
    import json
    import re

    class LongJobs(FakeJobs):
        def run_now(self, job_id, job_parameters):
            r = super().run_now(job_id=job_id, job_parameters=job_parameters)
            r.run_id = 818703110433117
            return r

    passed, m, log = run_press(monkeypatch, agent_rows(), jobs=LongJobs([]))
    assert m["attempt_run_id"] == "job-818_703_110_433_117"
    assert not re.search(r"(?<![0-9])[0-9]{13,19}(?![0-9])", json.dumps(m))
