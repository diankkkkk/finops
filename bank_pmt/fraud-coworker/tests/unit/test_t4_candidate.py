"""D3: T4 --candidate-version N reads issuer scores from fraud_ml.candidate_score_event; without it T4 reads
fraud.score_event as before; the gate_run config records the table, the version and holdout_status."""
import ast
from pathlib import Path

import yaml

from src.common import holdout
from src.gates import t4_offline_eval as T4
from tests.unit import fake_spark

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "src" / "data" / "config" / "generator.yml").read_text())
SRC = (ROOT / "src" / "gates" / "t4_offline_eval.py").read_text()


def wheres(df):
    return [a[0] for op, a in df.ops if op == "where"]


def test_candidate_version_reads_the_candidate_table():
    df, table = T4.issuer_scores(fake_spark.FakeSpark(), "cat", "3")
    assert table == "fraud_ml.candidate_score_event" and df.source == "fraud_ml.candidate_score_event"
    assert wheres(df) == ["model_version = '3'"]


def test_without_the_flag_t4_reads_score_event_as_before():
    for v in (None, ""):  # the gate_t4 job passes "" when candidate_version is unset
        df, table = T4.issuer_scores(fake_spark.FakeSpark(), "cat", v)
        assert table == "fraud.score_event" and df.source == "fraud.score_event"
        assert wheres(df) == ["pmod(score_event_id, 4) = 3"]


def test_matrix_takes_the_three_simulated_sources_from_score_event_and_the_issuer_from_the_candidate():
    s = fake_spark.FakeSpark()
    issuer, _ = T4.issuer_scores(s, "cat", "3")
    m = T4.matrix_scores(s, "cat", issuer)
    assert m.source == "fraud.score_event" and wheres(m) == ["pmod(score_event_id, 4) != 3"]
    (other,) = [a[0] for op, a in m.ops if op == "unionByName"]
    assert other.source == "fraud_ml.candidate_score_event" and wheres(other) == ["model_version = '3'"]


def test_gate_run_config_records_table_version_and_holdout_status():
    fresh = T4.run_config(CFG, "cat", "issuer_inhouse", "fraud_ml.candidate_score_event", ["3"], "3", str(CFG["seed"]))
    assert fresh["score_table"] == "fraud_ml.candidate_score_event" and fresh["model_version"] == "3"
    assert fresh["candidate_version"] == "3" and fresh["holdout_status"] == "fresh" and fresh["data_seed"] == CFG["seed"]
    before = T4.run_config(CFG, "cat", "issuer_inhouse", "fraud.score_event", ["2"], None, None)  # history before D1
    assert before["score_table"] == "fraud.score_event" and before["model_version"] == "2"
    assert before["candidate_version"] is None and before["holdout_status"] == "reused_after_tuning"
    old_seed = T4.run_config(CFG, "cat", "issuer_inhouse", "fraud.score_event", ["2"], None, "20261020")
    assert old_seed["holdout_status"] == "reused_after_tuning"
    assert {"seed", "holdout", "max_ratio", "label_mode"} <= set(fresh)  # what the gate row carried before D3


def test_read_seed_from_table_properties():
    s = fake_spark.FakeSpark(sql_rows={r"SHOW TBLPROPERTIES": [{"key": "delta.minReaderVersion", "value": "3"},
                                                                {"key": holdout.SEED_PROPERTY, "value": "20261022"}]})
    assert holdout.read_seed(s, "`cat`.`transaction`.`authorization`") == "20261022"
    assert holdout.read_seed(fake_spark.FakeSpark(sql_rows={r"SHOW TBLPROPERTIES": []}), "t") is None


def test_main_reads_scores_through_issuer_scores_and_writes_only_ops():
    tree = ast.parse(SRC)
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    calls = {ast.unparse(n) for n in ast.walk(main) if isinstance(n, ast.Call)}
    assert "issuer_scores(spark, catalog, args.candidate_version)" in calls
    assert "matrix_scores(spark, catalog, issuer)" in calls
    # The only direct reads of fraud.score_event are inside issuer_scores and matrix_scores.
    assert "t('fraud', 'score_event')" not in ast.unparse(main)
    targets = {ast.unparse(n.args[0]) for n in ast.walk(main)
               if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "insertInto"}
    assert targets == {"t('fraud_ops', 't4_source_matrix')", "t('fraud_ops', 't4_offline_result')"}, targets


def test_gate_t4_job_passes_candidate_version():
    job = yaml.safe_load((ROOT / "resources" / "jobs_gates.yml").read_text())["resources"]["jobs"]["gate_t4"]
    assert {"name": "candidate_version", "default": ""} in job["parameters"]
    p = job["tasks"][0]["spark_python_task"]["parameters"]
    assert p[p.index("--candidate-version") + 1] == "{{job.parameters.candidate_version}}"
