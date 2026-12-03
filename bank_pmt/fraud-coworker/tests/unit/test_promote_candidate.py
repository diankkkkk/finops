"""D4: promote_candidate refuses unless gate rows at the deployed SHA show T4 on the candidate, T2 and T7 passed,
T1 measured cleanly with its delay_60ms plant failing as planted (decision 1, 2026-10-23: T1's passed stays the
50 ms target), a hero cut at least the champion's on the same labels, and a non-issuer matrix winner."""
import datetime as dt
import json
from pathlib import Path

import pytest
import yaml

from src.model import promote_candidate as P

ROOT = Path(__file__).resolve().parents[2]
CAT = "cat"
SHA = "abc123"
CHAMP, CAND = "2", "3"
# From the PRD, not from P.REQUIRED, so dropping a gate there fails these tests.
GATES = ("T2", "T1", "T7")
MUST_PASS = ("T2", "T7")
CLEAN = {"measured_cleanly": True}
LABELS = {"label_mode": "chargeback", "label_train_cutoff_day": 300, "label_t4_as_of_days_after_history_end": 120,
          "seed": 20261022, "data_seed": 20261022, "splits": {"train": 0.6, "validation": 0.2, "test": 0.2},
          "start_date": "2025-01-01"}


def row(gate_id, passed=True, minute=0, sha=SHA, plant="none", metrics=None, cfg=None):
    return {"gate_id": gate_id, "run_id": f"{gate_id}-{minute}", "run_ts": dt.datetime(2026, 10, 22, 12, minute),
            "git_sha": sha, "plant": plant, "passed": passed, "metrics": json.dumps(metrics or {}),
            "config": json.dumps(cfg or {})}


def t4(version, candidate, cut, passed=True, minute=1, non_issuer=("CNP_HIGH",), **cfg):
    return row("T4", passed, minute, metrics={"relative_reduction": cut, "matrix_non_issuer_segments": list(non_issuer)},
               cfg={**LABELS, "model_version": version, "candidate_version": version if candidate else None, **cfg})


def t1(passed=False, minute=0, plant="none", clean=True, sha=SHA):
    # A real T1 above the 50 ms target: passed false, measured cleanly.
    return row("T1", passed, minute, sha=sha, plant=plant, metrics={"measured_cleanly": clean})


def good_rows():
    return [t4(CHAMP, False, 0.22), t4(CAND, True, 0.25, minute=2), row("T2"), t1(), t1(plant=P.T1_PLANT), row("T7")]


def without(rows, gate_id):
    return [r for r in rows if r["gate_id"] != gate_id]


def why(rows, candidate=CAND, champion=CHAMP):
    return P.refusals(rows, SHA, candidate, champion)


def test_promotes_on_passing_rows():
    assert why(good_rows()) == []


def test_equal_hero_cut_promotes():
    rows = [t4(CHAMP, False, 0.25), *good_rows()[1:]]
    assert why(rows) == []


def test_refuses_the_current_champion():
    assert any("already @champion" in w for w in why(good_rows(), candidate=CHAMP))


def test_refuses_without_candidate_t4():
    rows = [r for r in good_rows() if json.loads(r["config"]).get("candidate_version") != CAND]
    assert any(f"no T4 row on candidate v{CAND}" in w for w in why(rows))


def test_refuses_when_candidate_t4_failed():
    rows = [t4(CHAMP, False, 0.22), t4(CAND, True, 0.25, passed=False, minute=2), *good_rows()[2:]]
    assert any(f"T4 on candidate v{CAND} failed" in w for w in why(rows))


def test_latest_candidate_t4_decides():
    rows = [*good_rows(), t4(CAND, True, 0.25, passed=False, minute=9)]
    assert any("failed" in w for w in why(rows))


def test_a_t4_on_another_candidate_does_not_count():
    rows = [t4(CHAMP, False, 0.22), t4("4", True, 0.30, minute=2), *good_rows()[2:]]
    assert any(f"no T4 row on candidate v{CAND}" in w for w in why(rows))


@pytest.mark.parametrize("gate", GATES)
def test_refuses_without_each_required_gate(gate):
    assert any(f"no {gate} row at {SHA}" in w for w in why(without(good_rows(), gate)))


@pytest.mark.parametrize("gate", MUST_PASS)
def test_refuses_when_each_required_gate_failed(gate):
    rows = [*good_rows(), row(gate, passed=False, minute=9)]
    assert any(f"{gate} failed at {SHA}" in w for w in why(rows))


@pytest.mark.parametrize("gate", GATES)
def test_rows_at_another_sha_or_with_a_plant_do_not_count(gate):
    rows = [*without(good_rows(), gate), row(gate, sha="other", metrics=CLEAN), row(gate, plant="fail_closed", metrics=CLEAN)]
    assert any(f"no {gate} row at {SHA}" in w for w in why(rows))


def test_t1_above_the_target_promotes_when_it_measured_cleanly():
    assert why(good_rows()) == [] and not next(r for r in good_rows() if r["gate_id"] == "T1")["passed"]


def test_refuses_when_t1_did_not_measure_cleanly():
    rows = [*good_rows(), t1(minute=9, clean=False)]
    assert any("T1 did not measure cleanly" in w for w in why(rows))


def test_refuses_when_t1_row_has_no_clean_flag():
    rows = [*without(good_rows(), "T1"), t1(plant=P.T1_PLANT), row("T1", passed=True)]
    assert any("T1 did not measure cleanly" in w for w in why(rows))


def test_refuses_without_the_t1_plant():
    rows = [r for r in good_rows() if not (r["gate_id"] == "T1" and r["plant"] == P.T1_PLANT)]
    assert any(f"no T1 {P.T1_PLANT} plant row" in w for w in why(rows))


def test_refuses_when_the_t1_plant_passed():
    rows = [*good_rows(), t1(passed=True, minute=9, plant=P.T1_PLANT)]
    assert any("did not fail as planted" in w for w in why(rows))


def test_refuses_when_the_t1_plant_did_not_measure_cleanly():
    rows = [*good_rows(), t1(minute=9, plant=P.T1_PLANT, clean=False)]
    assert any(f"T1 {P.T1_PLANT} plant did not measure cleanly" in w for w in why(rows))


def test_refuses_without_champion_t4():
    rows = [r for r in good_rows() if not (r["gate_id"] == "T4" and json.loads(r["config"])["candidate_version"] is None)]
    assert any(f"no T4 row on champion v{CHAMP}" in w for w in why(rows))


@pytest.mark.parametrize("key,value", [("label_mode", "is_fraud"), ("data_seed", 20261020), ("label_train_cutoff_day", 1)])
def test_refuses_when_champion_t4_has_other_labels(key, value):
    rows = [t4(CHAMP, False, 0.22, **{key: value}), *good_rows()[1:]]
    assert any(f"no T4 row on champion v{CHAMP}" in w for w in why(rows))


def test_refuses_when_hero_cut_is_below_champion():
    rows = [t4(CHAMP, False, 0.30), *good_rows()[1:]]
    assert any("hero cut 0.25 is below champion v2's 0.3" in w for w in why(rows))


def test_refuses_without_a_non_issuer_matrix_winner():
    rows = [t4(CHAMP, False, 0.22), t4(CAND, True, 0.25, minute=2, non_issuer=()), *good_rows()[2:]]
    assert any("no segment a non-issuer source wins" in w for w in why(rows))


class Alias:
    def __init__(self, version):
        self.version = version


class Client:
    def __init__(self, champion=CHAMP, service="7"):
        self.aliases = {f"{CAT}.fraud_ml.{P.MODEL}": {"champion": champion}, f"{CAT}.fraud_ml.{P.SERVICE}": {"champion": service}}
        self.sets = []

    def get_model_version_by_alias(self, name, alias):
        return Alias(self.aliases[name][alias])

    def set_registered_model_alias(self, name, alias, version):
        self.sets.append((name, alias, version))
        self.aliases[name][alias] = version


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def collect(self):
        return self.rows


class Spark:
    def __init__(self, rows):
        self.rows, self.queries = rows, []

    def sql(self, q):
        self.queries.append(q)
        return Rows(self.rows)


ARGS = ["--catalog", CAT, "--catalog-guard", CAT, "--git-sha", SHA]


def test_main_sets_champion_and_keeps_previous_on_passing_rows():
    c, s = Client(), Spark(good_rows())
    assert P.main(ARGS + ["--model-version", CAND], client=c, spark=s) == (CAND, CHAMP)
    name = f"{CAT}.fraud_ml.{P.MODEL}"
    assert c.sets == [(name, "previous_champion", CHAMP), (name, "champion", CAND)]
    assert f"git_sha = '{SHA}'" in s.queries[0] and "plant = 'none'" in s.queries[0]
    assert f"gate_id = 'T1' AND plant = '{P.T1_PLANT}'" in s.queries[0]


@pytest.mark.parametrize("drop", ["T4", *GATES])
def test_main_refuses_and_sets_no_alias(drop):
    c = Client()
    with pytest.raises(SystemExit, match="PROMOTE refused"):
        P.main(ARGS + ["--model-version", CAND], client=c, spark=Spark(without(good_rows(), drop)))
    assert c.sets == []


def test_main_needs_a_model_version():
    with pytest.raises(SystemExit, match="--model-version is required"):
        P.main(ARGS + ["--model-version", ""], client=Client(), spark=Spark(good_rows()))


def test_report_prints_the_serving_version(capsys):
    assert P.main(ARGS + ["--report"], client=Client(champion=CAND, service="8")) == "8"
    assert "scoring_service_version=8" in capsys.readouterr().out


def jobs(f):
    return yaml.safe_load((ROOT / "resources" / f).read_text())["resources"]["jobs"]


def test_promote_job_is_serverless_and_runs_in_order():
    job = jobs("jobs_retrain.yml")["promote_candidate"]
    assert "job_clusters" not in job
    tasks = job["tasks"]
    assert [t["task_key"] for t in tasks] == ["promote", "rescore_score_event", "log_scoring_model", "report_serving_version"]
    for prev, t in zip(tasks, tasks[1:]):
        assert t["depends_on"] == [{"task_key": prev["task_key"]}]
    for t in tasks:
        assert "new_cluster" not in t and "job_cluster_key" not in t and t["environment_key"] and t["max_retries"] == 0
    rescore = tasks[1]["spark_python_task"]
    assert rescore["python_file"].endswith("batch_score.py")
    p = rescore["parameters"]
    assert p[p.index("--target") + 1] == "champion" and p[p.index("--model-version") + 1] == "{{job.parameters.model_version}}"
    assert "--report" in tasks[3]["spark_python_task"]["parameters"]


def test_promote_job_relogs_with_the_serving_job_pins():
    job = jobs("jobs_retrain.yml")["promote_candidate"]
    serving = jobs("jobs_serving.yml")["log_scoring_model"]
    envs = {e["environment_key"]: e["spec"] for e in job["environments"]}
    task = next(t for t in job["tasks"] if t["task_key"] == "log_scoring_model")
    ref = serving["tasks"][0]
    assert envs[task["environment_key"]] == serving["environments"][0]["spec"]
    assert task["spark_python_task"] == ref["spark_python_task"]
