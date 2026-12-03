"""The learned challenger scorer — same interface + same shape as the champion, but with
weights learned from realized outcomes instead of hand-set by compliance.

Deliberately a **logistic regression**, not a black box. It is a genuinely learned model — the
weights come from the data via ``risk_engine.training.train`` — but it has the SAME form as
the deterministic scorecard (a weighted sum of the same normalized factors). That keeps the
champion/challenger pair a like-for-like comparison and preserves per-factor + four-category
explainability (contribution = coefficient × value), so promoting the learned model does not trade
the auditable scorecard for an opaque one. A regressor/GBT could slot in here later behind the same
interface if the added accuracy ever justified the harder explanation.

It differs from the champion in exactly ONE step: it computes the four inherent-category scores from
learned coefficients rather than config weights. Steps 2-3 (controls, residual) and the tier reuse
``scoring_formula`` unchanged, so every invariant the champion satisfies still holds.

On synthetic seed data there are no genuine outcome labels, so this is trained only in REHEARSAL (to
prove the pipeline) and never promoted. It becomes the real challenger once the institution's own
cases/SARs populate ``v_risk_training_labels``.
"""
from __future__ import annotations

from decimal import Decimal

from ..core import scoring_formula as m
from ..core.schemas import CategoryScore, FactorContribution, RiskFeatures, RiskScoreResult
from .deterministic import FACTOR_FEATURE_MAP, _FAIL_CLOSED_IF_MISSING

CATEGORIES = ("customer", "product", "channel", "geography")


class LearnedRiskScorer:
    """A trained logistic-regression scorer behind the RiskScorer interface.

    Built by the training pipeline, not constructed by hand in normal use. Carries:
      - ``factors``: the (category, name, weight) list — SAME shape as the champion, but ``weight`` is
        the |learned coefficient| for that factor (its relative pull within its category).
      - ``category_weights``: learned relative importance of each category (from grouped coefficient
        magnitude), normalized — the inter-category weights, learned rather than config.
      - ``intercept`` / ``coef`` per factor: the raw logistic parameters, kept for reproducibility.
    """

    def __init__(
        self,
        factors: list[tuple[str, str, Decimal]],
        category_weights: dict[str, Decimal],
        *,
        scoring_model_version: str,
    ):
        if set(category_weights) != set(CATEGORIES):
            raise ValueError(f"LearnedRiskScorer: category_weights must cover {CATEGORIES}")
        unknown = {n for _, n, _ in factors} - set(FACTOR_FEATURE_MAP)
        if unknown:
            raise ValueError(f"LearnedRiskScorer: factor(s) with no feature mapping: {sorted(unknown)}")
        self._factors = factors
        self._category_weights = category_weights
        self.scoring_model_version = scoring_model_version   # e.g. "lr-<uc_model_version>"

    def _category(self, category: str, features: RiskFeatures) -> CategoryScore:
        rows = [(n, w) for cat, n, w in self._factors if cat == category]
        contributions: list[FactorContribution] = []
        num = Decimal("0")
        weight_present = Decimal("0")
        for name, weight in rows:
            value, present = FACTOR_FEATURE_MAP[name](features)
            if not present and name in _FAIL_CLOSED_IF_MISSING and weight > 0:
                raise ValueError(
                    f"fail-closed: factor '{name}' (weight {weight}) has no input for "
                    f"customer {features.customer_id}"
                )
            contributions.append(FactorContribution(
                factor_category=category, factor_name=name, factor_weight=weight,  # type: ignore[arg-type]
                feature_value=value, present=present,
            ))
            if present:
                num += weight * Decimal(str(value))
                weight_present += weight
        observed = weight_present > 0
        raw = (num / weight_present) if observed else Decimal("0")
        score = m.clamp(Decimal("1") + Decimal("3") * raw)
        return CategoryScore(factor_category=category, score=score,  # type: ignore[arg-type]
                             observed=observed, contributions=contributions)

    def score(
        self,
        features: RiskFeatures,
        *,
        risk_factors_version: str,
        risk_category_weights_version: str,
        controls_quality: Decimal,
        controls_quality_version: str,
    ) -> RiskScoreResult:
        categories = {c: self._category(c, features) for c in CATEGORIES}
        observed = {c: cs.observed for c, cs in categories.items()}
        inherent = m.composite_inherent(
            {c: cs.score for c, cs in categories.items()}, self._category_weights, observed)
        residual = m.residual_risk(inherent, controls_quality)
        total_w = sum(self._category_weights.values())
        obs_w = sum(self._category_weights[c] for c in categories if observed[c])
        completeness = (obs_w / total_w) if total_w > 0 else Decimal("0")
        return RiskScoreResult(
            category_scores=categories,
            category_weights=self._category_weights,  # type: ignore[arg-type]
            inherent_risk=inherent,
            controls_quality=m.clamp(controls_quality),
            residual_risk=residual,
            risk_classification=m.classify(residual),
            score_completeness=completeness.quantize(Decimal("0.001")),
            scoring_model_version=self.scoring_model_version,
            risk_factors_version=risk_factors_version,
            risk_category_weights_version=risk_category_weights_version,
            controls_quality_version=controls_quality_version,
            country_risk_id=features.country_risk_id,
        )
