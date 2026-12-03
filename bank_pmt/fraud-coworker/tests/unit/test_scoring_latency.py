"""Scoring tail-latency settings (T1): XGBoost predicts on one OpenMP thread, the model is warmed at load,
and the endpoint sets OMP_NUM_THREADS=1."""
import json
from pathlib import Path

import xgboost as xgb
import yaml

from src.serving.scoring_model import prepare_booster, warm_up

REPO = Path(__file__).resolve().parents[2]
BOOSTER = REPO / "tests" / "fixtures" / "scoring" / "booster.json"


def booster():
    b = xgb.Booster()
    b.load_model(str(BOOSTER))
    return b


def nthread(b):
    return json.loads(b.save_config())["learner"]["generic_param"]["nthread"]


def test_booster_predicts_on_one_thread():
    assert nthread(prepare_booster(booster())) == "1"


def test_warm_up_runs_on_the_served_feature_order():
    warm_up(prepare_booster(booster()))


def test_endpoint_sets_one_openmp_thread():
    spec = yaml.safe_load((REPO / "resources" / "serving.yml").read_text())
    env = spec["resources"]["model_serving_endpoints"]["scoring"]["config"]["served_entities"][0]["environment_vars"]
    assert env["OMP_NUM_THREADS"] == "1"
