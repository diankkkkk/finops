"""Exact TreeSHAP reasons (FR-7). One code path for batch scoring and the endpoint: XGBoost
`pred_contribs` gives per-feature contributions in log-odds plus the expected value (bias),
and they add up to the raw margin. Scores are probabilities on the 0 to 999 scale.
"""
import numpy as np
import xgboost as xgb

from src.features import definitions as D

TOP_N = 5


def score_from_margin(margin):
    return np.round(999.0 / (1.0 + np.exp(-np.asarray(margin, dtype=float))), 2)


def explain(booster, X):
    """X: float64 frame in MODEL_FEATURE_NAMES order. Returns dict of arrays: margin, base_value,
    contributions (n x features), score (0 to 999)."""
    assert list(X.columns) == D.MODEL_FEATURE_NAMES, "feature order differs from definitions.py"
    dm = xgb.DMatrix(X.to_numpy(dtype=np.float64), feature_names=D.MODEL_FEATURE_NAMES)
    contribs = booster.predict(dm, pred_contribs=True, validate_features=False)
    margin = booster.predict(dm, output_margin=True, validate_features=False)
    return {"margin": margin.astype(float), "base_value": contribs[:, -1].astype(float),
            "contributions": contribs[:, :-1].astype(float), "score": score_from_margin(margin)}


def top_reasons(contributions, values, n=TOP_N):
    """Top n reasons for one record by absolute contribution, ties broken by feature order.
    `value` is the model input as a double (categoricals encoded, see definitions.decode) so the
    serving signature has one type per field."""
    order = sorted(range(len(D.MODEL_FEATURE_NAMES)), key=lambda j: (-abs(contributions[j]), j))[:n]
    return [{"feature": D.MODEL_FEATURE_NAMES[j], "value": float(values[j]),
             "contribution": float(contributions[j]),
             "direction": "raises_risk" if contributions[j] > 0 else "lowers_risk"} for j in order]
