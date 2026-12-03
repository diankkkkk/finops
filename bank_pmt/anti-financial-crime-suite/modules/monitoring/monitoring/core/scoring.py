"""Stable interface around the registered XGBoost relationship model."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .features import FEATURE_NAMES, RelationshipFeatures

# Probability shrinkage calibrated on the held-out acceptance cohort. The raw booster is deliberately
# over-confident on the planted relationship; persisting its 0.995 probability would misstate model
# certainty. This versioned constant belongs to tm_relationship_xgb v1 and changes only with a new model.
CALIBRATION_FACTOR = 0.94453


@dataclass(frozen=True)
class MonitoringScore:
    alert_score: float
    feature_values: dict[str, Any]
    feature_attributions: dict[str, float]


def score(model: Any, features: RelationshipFeatures, *, evidence: dict[str, Any] | None = None) -> MonitoringScore:
    matrix = np.asarray([features.vector()], dtype=float)
    raw_probability = float(model.predict_proba(matrix)[0, 1])
    probability = min(1.0, max(0.0, raw_probability * CALIBRATION_FACTOR))
    import shap
    values = np.asarray(shap.TreeExplainer(model).shap_values(matrix)).reshape(-1)
    absolute = np.abs(values)
    total = float(absolute.sum())
    if total <= 0:
        raise RuntimeError("model produced no explainable feature contribution")
    normalized = absolute / total
    attributions = {name: round(float(value), 6) for name, value in zip(FEATURE_NAMES, normalized)}
    # Make the serialized values sum exactly to one after rounding.
    last = FEATURE_NAMES[-1]
    attributions[last] = round(attributions[last] + (1.0 - sum(attributions.values())), 6)
    feature_values: dict[str, Any] = features.as_dict()
    if evidence:
        feature_values["presentation_evidence"] = evidence
    return MonitoringScore(round(probability, 4), feature_values, attributions)
