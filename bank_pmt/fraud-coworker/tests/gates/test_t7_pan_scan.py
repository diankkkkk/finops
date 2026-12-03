"""AC-21 then AC-22: T7 fails on the planted test PAN in every column kind it scans (and drops the plant schema),
then finds no PAN-shaped value in any catalog table or online store table. Plant test first (file order). The
exemptions, stripped keys and legacy rules it ran under are in the gate_run config (src/gates/t7_pan_scan.py)."""
import json

import pytest

from tests.gates.conftest import git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(3600)
SCANNED = ("STRING", "VARCHAR", "CHAR", "BIGINT", "LONG", "INT", "INTEGER", "SMALLINT", "TINYINT", "DECIMAL",
           "ARRAY", "STRUCT", "MAP", "VARIANT")
PLANT_COLUMNS = ("probe", "probe_json", "probe_array", "probe_bigint", "probe_variant")
EXEMPT = {("fraud_ops", "fraud-demo-scoring_otel_logs", "time_unix_nano"),
          ("fraud_ops", "fraud-demo-scoring_otel_logs", "observed_time_unix_nano")}


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T7' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T7 gate_run row for plant {plant}"
    return rows[0], json.loads(rows[0]["metrics"])


def test_t7_fails_on_planted_pan_and_cleans_up(sql, catalog):
    run_bundle_job("gate_t7", plant="pan_row")
    r, m = latest_run(sql, catalog, "pan_row")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert m["matches_by_schema"] == {"fraud_ops_plant_t7": len(PLANT_COLUMNS)}, m["matches_by_schema"]
    hit = sql(f"""SELECT `schema`, `table`, `column`, match_count FROM `{catalog}`.`fraud_ops`.`t7_scan_result`
                  WHERE run_id = '{r['run_id']}' AND match_count > 0 AND `schema` = 'fraud_ops_plant_t7'""")
    assert sorted((h["table"], h["column"], int(h["match_count"])) for h in hit) == sorted(
        ("pan_probe", c, 1) for c in PLANT_COLUMNS)
    assert m["plant_schema_dropped"] is True
    assert not sql(f"SHOW SCHEMAS IN `{catalog}` LIKE 'fraud_ops_plant_t7'")


def test_t7_no_pan_shaped_values_in_catalog(sql, catalog):
    run_bundle_job("gate_t7", plant="none")
    r, m = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert m["total_matches"] == 0, m["matched_columns"]
    scanned = {(x["schema"], x["table"], x["column"]) for x in sql(
        f"SELECT `schema`, `table`, `column` FROM `{catalog}`.`fraud_ops`.`t7_scan_result` WHERE run_id = '{r['run_id']}'")}
    expected = {(x["table_schema"], x["table_name"], x["column_name"]) for x in sql(f"""
        SELECT c.table_schema, c.table_name, c.column_name, c.full_data_type
        FROM `{catalog}`.information_schema.columns c JOIN `{catalog}`.information_schema.tables t
          ON t.table_schema = c.table_schema AND t.table_name = c.table_name
        WHERE c.table_schema <> 'information_schema' AND t.table_type <> 'VIEW'""")
        if x["full_data_type"].upper().split("(")[0].split("<")[0] in SCANNED} - EXEMPT
    assert expected - scanned == set(), sorted(expected - scanned)[:20]
    assert not (scanned & EXEMPT) and set(m["columns_exempt"]) <= {".".join(e) for e in EXEMPT}, m["columns_exempt"]
    cfg = json.loads(r["config"])
    assert {e["column"] for e in cfg["exempt_columns"]} == {".".join(e) for e in EXEMPT}
    assert cfg["legacy_cutover"], "the scan ran without a recorded legacy cutover"
    assert {s for s, _, _ in scanned if s.startswith("lakebase.")} == {"lakebase.features", "lakebase.routing"}
    assert m["lakebase_columns_scanned"] > 0
    assert r["passed"] == "true"
