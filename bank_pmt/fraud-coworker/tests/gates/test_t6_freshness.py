"""AC-F4-5 then AC-F4-6 (AC-F4-7 once a Kafka run exists): T6 fails on the sink_delay plant, then
p95 of ingested_ts minus the offset-corrected event time is under 1 s over the 10 minute Rate
replay. Plant first, then the real run, at the same git SHA (pytest runs this file top to bottom)."""
import json

import pytest

from tests.gates.conftest import bundle_var, git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(3600)


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T6' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T6 gate_run row for plant {plant}"
    r = rows[0]
    return r, json.loads(r["metrics"]), json.loads(r["config"])


def percentile_rows(sql, catalog, run_id):
    rows = sql(f"""SELECT percentile, latency_ms, metric_type, samples FROM `{catalog}`.`fraud_ops`.`t6_result`
                   WHERE run_id = '{run_id}' ORDER BY percentile""")
    return {int(r["percentile"]): r for r in rows}


def lakebase_rows(ws, project):
    """Simulated (negative pan_record_id) rows left in features.card_features. Read-only."""
    import psycopg
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = ws.postgres.get_endpoint(name=endpoint).status.hosts.host
    token = ws.postgres.generate_database_credential(endpoint=endpoint).token
    with psycopg.connect(host=host, dbname="fraud_online", user=ws.current_user.me().user_name, password=token,
                         sslmode="require") as conn:
        return conn.execute("SELECT count(*) FROM features.card_features WHERE pan_record_id < 0").fetchone()[0]


def test_t6_fails_on_planted_sink_delay(ws, sql, catalog):
    run_bundle_job("gate_t6", plant="sink_delay")
    r, m, _ = latest_run(sql, catalog, "sink_delay")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert m["p95_ms"] >= 2000.0 and m["measurable"], m
    assert set(percentile_rows(sql, catalog, r["run_id"])) == {50, 95, 99}
    assert lakebase_rows(ws, bundle_var("lakebase_project_id")) == 0


def test_t6_p95_under_1_second(ws, sql, catalog):
    plant, _, _ = latest_run(sql, catalog, "sink_delay")
    assert plant["passed"] == "false" and plant["git_sha"] == git_sha(), "plant row first, same SHA"
    run_bundle_job("gate_t6", plant="none")
    r, m, cfg = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert cfg["source"] == "rate" and cfg["label"] == "Simulated stream (Rate source)" and cfg["replay_s"] == 600
    assert m["samples"] >= 1000 and m["measurable"] and m["offset_drift_ms"] <= 50.0, m
    assert m["p95_ci95_ms"][0] is not None and m["p95_ci95_ms"][0] <= m["p95_ms"] <= m["p95_ci95_ms"][1]
    assert m["real_time"] and m["real_time"]["pass"], m["real_time"]
    rows = percentile_rows(sql, catalog, r["run_id"])
    assert abs(float(rows[95]["latency_ms"]) - m["p95_ms"]) < 1e-3 and int(rows[95]["samples"]) == m["samples"]
    assert m["p95_ms"] < 1000.0
    assert r["passed"] == "true"
    assert lakebase_rows(ws, bundle_var("lakebase_project_id")) == 0


def test_t6_rate_fallback_tighter_latency(sql, catalog):
    kafka = sql(f"""SELECT metrics FROM `{catalog}`.`fraud_ops`.`gate_run` WHERE gate_id = 'T6' AND plant = 'none'
                    AND get_json_object(config, '$.source') = 'kafka' ORDER BY run_ts DESC LIMIT 1""")
    if not kafka:
        pytest.skip("no Kafka T6 run yet (Confluent keys, R-F4-1)")
    _, rate, _ = latest_run(sql, catalog, "none")
    assert rate["p95_ms"] < json.loads(kafka[0]["metrics"])["p95_ms"]
