"""AC-19 then AC-20: T1 fails on the delay_60ms plant (scratch endpoint deleted afterward), then
fraud-demo-scoring meets e2e p99 < 50.0ms with zero failures, with e2e, server_total,
serving_overhead and feature_lookup reported separately plus QPS vs 5,000 TPS. Plant first.
Run the real test with the bundle deployed with scoring_scale_to_zero=false and
lakebase_no_suspension=true (NFR-1); set both back afterwards (R9)."""
import json

import pytest

from tests.gates.conftest import git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(5400)
METRICS = ("e2e", "server_total", "serving_overhead", "feature_lookup")


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T1' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T1 gate_run row for plant {plant}"
    return rows[0], json.loads(rows[0]["metrics"]), json.loads(rows[0]["config"])


def test_t1_fails_on_planted_delay_and_cleans_up(sql, catalog, ws):
    run_bundle_job("gate_t1", plant="delay_60ms")
    r, m, _ = latest_run(sql, catalog, "delay_60ms")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert "error" not in m, m["error"]
    assert m["latency"]["e2e"]["p99"] >= 60.0
    assert m["scratch_endpoint_deleted"] is True
    assert m["scratch_endpoint"] not in {e.name for e in ws.serving_endpoints.list()}


def test_t1_p99_under_50ms_end_to_end(sql, catalog):
    run_bundle_job("gate_t1", plant="none")
    r, m, cfg = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert "error" not in m, m["error"]
    assert cfg["scale_to_zero"] == [False] and cfg["lakebase_no_suspension"] is True and cfg["route_optimized"] is True
    # The run row carries what the latency depends on (A2, P1, P3, P9), pass or fail (A18).
    assert m["qps_informational"] is True and "failures_by_status" in m and m["load_generator_cpu"]["ticks"] > 0
    assert {"workload_size", "lakebase_min_cu", "lakebase_max_cu", "pool_min_size", "pool_max_size"} <= cfg.keys()
    assert cfg["lakebase_restored"] is True
    assert m["latency"]["e2e"]["p99"] < 50.0 and m["failures"] == 0 and m["warmup_failures"] == 0
    rows = sql(f"""SELECT metric, percentile, value FROM `{catalog}`.`fraud_ops`.`t1_result` WHERE run_id = '{r['run_id']}'""")
    got = {(x["metric"], x["percentile"]) for x in rows}
    assert {(k, p) for k in METRICS for p in ("p50", "p95", "p99")} <= got
    assert {("qps", None), ("qps_pct_of_5000_tps", None)} <= got
    assert r["passed"] == "true"
