"""D2: a candidate is scored into fraud_ml.candidate_score_event and never touches fraud.score_event; the
booster goes to the executors in the UDF closure, not a broadcast (serverless)."""
import ast
import pickle
from pathlib import Path

import cloudpickle
import numpy as np
import pandas as pd
import pytest
import xgboost as xgb
import yaml
from pyspark.sql import types as T

from src.features import definitions as D
from src.model import batch_score as B
from src.model import candidate as C
from tests.unit import fake_spark

ROOT = Path(__file__).resolve().parents[2]
CAT = "cat"
ARGS = ["--catalog", CAT, "--catalog-guard", CAT]
CHAMPION_VERSION = "2"
SCORE_EVENT_SCHEMA = T.StructType([T.StructField(n, t) for n, t in (
    ("score_event_id", T.LongType()), ("authorization_id", T.LongType()), ("cardholder_profile_id", T.LongType()),
    ("fraud_rule_id", T.LongType()), ("merchant_id", T.LongType()), ("fraud_score", T.DecimalType(18, 2)),
    ("score_band", T.StringType()), ("recommended_action", T.StringType()), ("decision", T.StringType()),
    ("reason_code", T.StringType()), ("model_version", T.StringType()), ("latency_ms", T.StringType()),
    ("feature_set_hash", T.StringType()), ("event_source", T.StringType()), ("event_timestamp", T.TimestampType()),
    ("channel", T.StringType()), ("transaction_amount", T.DecimalType(18, 2)), ("is_high_risk", T.BooleanType()))])
FEATURE_COLS = ["authorization_id", "split", "segment_code", *D.MODEL_FEATURE_NAMES]
AUTH_COLS = ["authorization_id", "payment_txn_id", "cardholder_profile_id", "merchant_id", "payment_channel",
             "amount_requested", "request_timestamp"]


class Alias:
    def __init__(self, version):
        self.version = version


class Client:
    def get_model_version_by_alias(self, name, alias):
        assert alias == "champion"
        return Alias(CHAMPION_VERSION)


def spark():
    s = fake_spark.FakeSpark(schemas={"fraud.score_event": SCORE_EVENT_SCHEMA, "fraud_ml.candidate_score_event": SCORE_EVENT_SCHEMA})
    s.schemas["fraud_ml.auth_features"] = T.StructType([T.StructField(c, T.StringType()) for c in FEATURE_COLS])
    s.schemas["transaction.authorization"] = T.StructType([T.StructField(c, T.StringType()) for c in AUTH_COLS])
    return s


def run(monkeypatch, *extra):
    s = spark()
    fake_spark.install(monkeypatch, B, s)
    loaded = []
    B.main(ARGS + list(extra), load_booster=lambda uri: loaded.append(uri) or b"{}", client=Client())
    return s, loaded


def test_candidate_writes_only_the_candidate_table(monkeypatch):
    s, loaded = run(monkeypatch, "--target", "candidate", "--model-version", "3")
    assert loaded == [f"models:/{CAT}.fraud_ml.{B.MODEL}/3"]
    written = s.written()
    assert set(written) == {"fraud_ml.candidate_score_event"}, written
    assert "fraud.score_event" not in written and "idm_ext.score_event_ext" not in written
    deletes = [w for k, w, _ in s.log if k == "sql" and w.startswith("DELETE")]
    assert deletes == ["DELETE FROM `cat`.`fraud_ml`.`candidate_score_event` WHERE model_version = '3'"]
    assert len(s.inserts("fraud_ml.candidate_score_event")) == 1


def test_candidate_rows_carry_their_version_and_cover_validation_and_test(monkeypatch):
    s, _ = run(monkeypatch, "--target", "candidate", "--model-version", "3")
    out = s.inserts("fraud_ml.candidate_score_event")[0]
    sel = [op for op in out.ops if op[0] == "select"][-1][1]
    assert "CAST(3 AS STRING) AS model_version" in [str(c).removeprefix("Column<'").removesuffix("'>") for c in sel]
    wheres = [w[0] for op, w in out.ops if op == "where"]
    assert "Column<'in(split, validation, test)'>" in wheres, wheres


def test_champion_replaces_issuer_rows_in_score_event(monkeypatch):
    s, loaded = run(monkeypatch)
    assert loaded == [f"models:/{CAT}.fraud_ml.{B.MODEL}/{CHAMPION_VERSION}"]
    assert s.written() == ["fraud.score_event", "idm_ext.score_event_ext", "fraud.score_event", "idm_ext.score_event_ext"]


def test_version_rules():
    assert B.resolve_version(Client(), "m", C.CHAMPION, None) == CHAMPION_VERSION
    assert B.resolve_version(Client(), "m", C.CHAMPION, CHAMPION_VERSION) == CHAMPION_VERSION
    assert B.resolve_version(Client(), "m", C.CANDIDATE, "7") == "7"
    with pytest.raises(SystemExit, match="needs --model-version"):
        B.resolve_version(Client(), "m", C.CANDIDATE, "")  # the job's empty default
    with pytest.raises(SystemExit, match="scores @champion"):
        B.resolve_version(Client(), "m", C.CHAMPION, "7")


def test_writer_refuses_score_event_for_candidate():
    s = spark()
    w = B.Writer(s, CAT, C.CANDIDATE)
    with pytest.raises(RuntimeError, match="may not write fraud.score_event"):
        w.insert(s.table("`cat`.`fraud_ml`.`auth_features`"), C.SCORE_EVENT)
    with pytest.raises(RuntimeError, match="may not write idm_ext.score_event_ext"):
        w.sql(C.SCORE_EVENT_EXT, "DELETE FROM {t}")
    assert s.written() == []


def test_planted_score_event_write_fails_the_check(monkeypatch):
    """Plant: a candidate run that also deletes champion rows. The recorder must see it."""
    real = B.write_scores

    def planted(spark_, writer, out, version):
        spark_.sql(f"DELETE FROM `{CAT}`.`fraud`.`score_event` WHERE pmod(score_event_id, 4) = 3")
        return real(spark_, writer, out, version)

    monkeypatch.setattr(B, "write_scores", planted)
    s, _ = run(monkeypatch, "--target", "candidate", "--model-version", "3")
    assert "fraud.score_event" in s.written()
    with pytest.raises(AssertionError):
        assert set(s.written()) == {"fraud_ml.candidate_score_event"}


def tiny_booster():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, len(D.MODEL_FEATURE_NAMES)))
    y = (X[:, 0] > 0.5).astype(int)
    b = xgb.train({"max_depth": 2, "objective": "binary:logistic"}, xgb.DMatrix(X, label=y, feature_names=D.MODEL_FEATURE_NAMES), 3)
    return bytes(b.save_raw("json")), X


def test_booster_travels_in_the_udf_closure():
    raw, X = tiny_booster()
    fn = B.scorer(raw, str(ROOT))
    cells = [c.cell_contents for c in fn.__closure__]
    assert raw in cells and all(isinstance(c, (bytes, str)) for c in cells), [type(c) for c in cells]
    fn = pickle.loads(cloudpickle.dumps(fn))  # what Spark Connect ships to the executors
    batch = pd.DataFrame(X[:5], columns=D.MODEL_FEATURE_NAMES).assign(score_event_id=np.arange(5) * 4 + 3)
    out = pd.concat(list(fn(iter([batch]))))
    assert list(out.columns) == ["score_event_id", "fraud_score", "reason_code", "latency_us"]
    assert len(out) == 5 and out.fraud_score.between(0, 999).all()


def test_batch_score_uses_no_classic_only_api():
    tree = ast.parse((ROOT / "src" / "model" / "batch_score.py").read_text())
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not used & {"sparkContext", "broadcast", "localCheckpoint", "checkpoint", "cache", "persist", "rdd"}, used


def test_batch_score_candidate_job_is_serverless_and_targets_candidate():
    job = yaml.safe_load((ROOT / "resources" / "jobs_retrain.yml").read_text())["resources"]["jobs"]["batch_score_candidate"]
    task = job["tasks"][0]
    assert job["environments"] and "environment_key" in task and "job_cluster_key" not in task
    p = task["spark_python_task"]["parameters"]
    assert p[p.index("--target") + 1] == "candidate"
    assert p[p.index("--model-version") + 1] == "{{job.parameters.model_version}}"
    deps = job["environments"][0]["spec"]["dependencies"]
    assert any(d.startswith("xgboost==") for d in deps) and any(d.startswith("mlflow") for d in deps)
