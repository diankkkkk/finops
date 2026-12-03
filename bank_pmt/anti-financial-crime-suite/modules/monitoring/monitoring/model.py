"""Train the relationship-level XGBoost classifier.

Production retraining supplies labelled historical outcomes. The seeded cohort is only an acceptance
fixture and is never presented as institution-trained evidence.
"""
from __future__ import annotations

import numpy as np
from xgboost import XGBClassifier


def train(X: np.ndarray, y: np.ndarray) -> XGBClassifier:
    if X.ndim != 2 or X.shape[1] != 5:
        raise ValueError("X must contain the five governed monitoring features")
    if len(np.unique(y)) != 2:
        raise ValueError("training labels must contain both classes")
    model = XGBClassifier(
        n_estimators=120, max_depth=3, learning_rate=0.05, subsample=0.85,
        colsample_bytree=0.9, objective="binary:logistic", eval_metric="logloss",
        random_state=417, n_jobs=1,
    )
    model.fit(X, y)
    return model
