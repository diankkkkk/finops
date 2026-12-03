"""FR-7: TreeSHAP contributions from explain() add up to the margin, and top_reasons returns
the 5 largest by absolute contribution with feature names from definitions.py."""
import numpy as np
import pandas as pd
import xgboost as xgb

from src.features import definitions as D
from src.model import explain


def toy_booster(rng):
    X = pd.DataFrame(rng.normal(size=(2000, len(D.MODEL_FEATURE_NAMES))), columns=D.MODEL_FEATURE_NAMES)
    y = (X["amount_requested"] + 2 * X["new_device_7d"] + rng.normal(size=2000) > 2).astype(int)
    return xgb.train({"objective": "binary:logistic", "max_depth": 4}, xgb.DMatrix(X, label=y), 30), X


def test_contributions_add_up_and_top_five():
    booster, X = toy_booster(np.random.default_rng(0))
    r = explain.explain(booster, X.head(200))
    assert np.allclose(r["base_value"] + r["contributions"].sum(axis=1), r["margin"], atol=1e-4)
    assert np.allclose(r["score"], np.round(999 / (1 + np.exp(-r["margin"])), 2))
    assert ((r["score"] >= 0) & (r["score"] <= 999)).all()
    reasons = explain.top_reasons(r["contributions"][0], X.iloc[0].to_numpy())
    assert len(reasons) == 5
    assert all(x["feature"] in D.MODEL_FEATURE_NAMES for x in reasons)
    mags = [abs(x["contribution"]) for x in reasons]
    assert mags == sorted(mags, reverse=True) and mags[-1] >= np.sort(np.abs(r["contributions"][0]))[-5]
    assert all(x["direction"] == ("raises_risk" if x["contribution"] > 0 else "lowers_risk") for x in reasons)
