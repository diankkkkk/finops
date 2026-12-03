"""Gate 2 A19, T4P live replay parity (the live half of AC-8): the plant first (a non-champion
fraud_scoring_service version on the scratch endpoint must fail), then 500 test-window hero-cohort
authorizations sent to fraud-demo-scoring with replay_ref score exactly as in batch (1e-6).
Run after sync_replay_features. Plant test first (file order), both at the same git SHA."""
import json

import pytest

from tests.gates.conftest import git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(5400)
JOB = "gate_t4_parity"


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T4P' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T4P gate_run row for plant {plant}"
    return rows[0], json.loads(rows[0]["metrics"])


def test_t4p_fails_on_a_non_champion_version(sql, catalog, ws):
    run_bundle_job(JOB, plant="non_champion")
    r, m = latest_run(sql, catalog, "non_champion")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert "error" not in m, m["error"]
    assert m["served_version"] != m["champion_version"], m
    assert m["n_mismatch"] > 0 or m["model_version_mismatch"] > 0 or m["not_replay"] > 0, m
    assert m["scratch_endpoint_deleted"] is True
    assert m["scratch_endpoint"] not in {e.name for e in ws.serving_endpoints.list()}


def test_t4p_live_replay_scores_equal_batch(sql, catalog):
    run_bundle_job(JOB, plant="none")
    r, m = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert m["n_compared"] == 500 and m["n_responses"] == 500
    assert m["max_abs_diff"] <= 1e-6, m["examples"]
    assert m["served_version"] == m["champion_version"]
    for k in ("n_mismatch", "not_replay", "model_version_mismatch", "unexpected", "missing", "http_errors"):
        assert m[k] == 0, (k, m)
    assert r["passed"] == "true"
