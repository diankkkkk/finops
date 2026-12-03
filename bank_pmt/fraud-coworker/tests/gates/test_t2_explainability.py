"""AC-17 then AC-18: T2 fails on the drop_reasons plant (scratch endpoint, deleted afterward), then
every issuer_inhouse score from fraud-demo-scoring has 5 TreeSHAP reasons that pass additivity.
Plant test first (file order)."""
import json

import pytest

from tests.gates.conftest import git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(5400)


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T2' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T2 gate_run row for plant {plant}"
    return rows[0], json.loads(rows[0]["metrics"])


def test_t2_fails_on_planted_missing_reasons(sql, catalog, ws):
    run_bundle_job("gate_t2", plant="drop_reasons")
    r, m = latest_run(sql, catalog, "drop_reasons")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert "error" not in m, m["error"]
    assert m["n_records"] == 2000 and m["missing_reasons"] == 200, m
    assert m["scratch_endpoint_deleted"] is True
    assert m["scratch_endpoint"] not in {e.name for e in ws.serving_endpoints.list()}


def test_t2_treeshap_reasons_on_every_inhouse_score(sql, catalog):
    run_bundle_job("gate_t2", plant="none")
    r, m = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert m["n_records"] == 2000 and m["n_inhouse"] == 2000
    for k in ("missing_reasons", "wrong_reason_count", "bad_feature", "additivity_fail", "reasons_not_top5", "http_errors"):
        assert m[k] == 0, (k, m)
    assert m["max_additivity_err"] <= 1e-3
    assert r["passed"] == "true"
