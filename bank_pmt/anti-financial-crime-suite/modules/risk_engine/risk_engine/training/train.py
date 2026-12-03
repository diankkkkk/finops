"""Fit a learned scorer from a training frame — the "train" step of the pipeline.

Fits a logistic regression predicting ``label_adverse`` from the normalized factor features, then
translates the learned coefficients into the same (factor weight, category weight) shape the scorer
speaks — so the output is a :class:`~risk_engine.scorers.ml.LearnedRiskScorer` that plugs in
behind the identical interface as the deterministic champion. Learned model, scorecard shape.

Fails loud on degenerate data (too few rows, single-class labels) — a model that "learns" from 3
positives or all-zeros is worse than none, and must never silently register.
"""
from __future__ import annotations

from decimal import Decimal

from ..scorers.ml import LearnedRiskScorer
from .dataset import TrainingFrame

MIN_ROWS = 50
MIN_PER_CLASS = 10


def train_scorer(frame: TrainingFrame, *, scoring_model_version: str) -> LearnedRiskScorer:
    """Fit logistic regression on `frame` and return a LearnedRiskScorer. Fail loud if unlearnable."""
    from sklearn.linear_model import LogisticRegression  # local import: only needed at train time

    if frame.n < MIN_ROWS:
        raise ValueError(f"train_scorer: only {frame.n} rows (need >= {MIN_ROWS}) — refusing to train")
    pos, neg = frame.positives, frame.n - frame.positives
    if pos < MIN_PER_CLASS or neg < MIN_PER_CLASS:
        raise ValueError(
            f"train_scorer: class imbalance too severe ({pos} positive / {neg} negative; need "
            f">= {MIN_PER_CLASS} each) — cannot learn a reliable model. Report the base rate and wait "
            f"for more outcomes rather than shipping an unreliable challenger."
        )

    # class_weight balanced: adverse outcomes are rare; do not let the majority swamp the signal.
    model = LogisticRegression(class_weight="balanced", max_iter=1000)
    model.fit(frame.X, frame.y)
    coefs = model.coef_[0]

    # Translate coefficients -> scorer shape. A factor's weight is |coef| (its pull within a category);
    # a category's weight is the summed |coef| of its factors, normalized across the four. Sign is
    # not carried: the normalized features are oriented so higher = riskier, and a well-posed AML model
    # must be monotonic in that direction — a negative learned coefficient means the synthetic/real
    # data disagreed with that orientation, which we surface (below) rather than encode a risk-reducing
    # factor (which would be indefensible to a regulator).
    factors: list[tuple[str, str, Decimal]] = []
    cat_mag: dict[str, float] = {"customer": 0.0, "product": 0.0, "channel": 0.0, "geography": 0.0}
    negative_coef_factors: list[str] = []
    for i, full_name in enumerate(frame.feature_names):
        cat, name = full_name.split(".", 1)
        c = float(coefs[i])
        if c < 0:
            negative_coef_factors.append(full_name)
        w = abs(c)
        factors.append((cat, name, Decimal(str(round(w, 6)))))
        cat_mag[cat] += w

    total = sum(cat_mag.values()) or 1.0
    category_weights = {c: Decimal(str(round(v / total, 6))) for c, v in cat_mag.items()}
    # guard: every category must retain some weight, else composite_inherent would divide by zero for
    # a customer observed only in a zero-weight category. Floor tiny weights.
    for c in category_weights:
        if category_weights[c] <= 0:
            category_weights[c] = Decimal("0.0001")

    scorer = LearnedRiskScorer(factors, category_weights, scoring_model_version=scoring_model_version)
    # attach diagnostics for the evaluation/report step (not part of the scoring path)
    scorer.negative_coef_factors = negative_coef_factors  # type: ignore[attr-defined]
    scorer.raw_intercept = float(model.intercept_[0])     # type: ignore[attr-defined]
    return scorer
