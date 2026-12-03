"""The v0 champion: a transparent, config-driven deterministic scorer.

It reads the weighted factor library the compliance function owns (``reference.risk_factors``,
pinned to a version) and computes the AMLA RTS four-category decomposition. It is deliberately NOT
a rulebook: the weights are versioned config the bank calibrates (not constants in code), the
output is a proportionate 1.00-4.00 score (not a verdict), every score is explainable factor by
factor, and it sits behind the same :class:`~risk_engine.core.scorer.RiskScorer` interface a
learned ML challenger will later occupy. On synthetic data it is an explainable prior; the bank's
own outcomes turn the prior into a validated, calibrated model over time.

How a factor value is derived from :class:`RiskFeatures` is the ONE piece of methodology that lives
in code (the ``scoring_logic`` text in the config describes it for auditors). Each factor maps to a
normalized 0..1 value (1.0 = maximum risk). A category score is the weight-normalized mean over the
factors that are PRESENT, rescaled to 1.00-4.00 via ``1 + 3·raw`` — so an absent input (e.g. a
retail individual has no ownership complexity, no transaction flows at onboarding) is excluded and
renormalized, never counted as zero-risk (which would fail-open toward ``low``).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Callable

from ..core import scoring_formula as m
from ..core.schemas import (
    CategoryScore,
    FactorContribution,
    RiskFeatures,
    RiskScoreResult,
)

# Where a scored factor value comes from, per shipped factor_name (reference.risk_factors).
# Each returns (value in 0..1, present) — present=False means the input is absent for this
# customer and the factor is dropped from the renormalized category. 1.0 = maximum risk.

_PEP_VALUE = {"none": 0.0, "family_member": 0.66, "close_associate": 0.66, "pep": 1.0}
_COUNTRY_VALUE = {"low": 0.0, "medium": 0.5, "high": 1.0, "prohibited": 1.0}
_ADVERSE_MEDIA_CAP = 4  # articles at/above this saturate the factor at 1.0


def _pep_status(f: RiskFeatures) -> tuple[float, bool]:
    return _PEP_VALUE[f.pep_status], True


def _adverse_media(f: RiskFeatures) -> tuple[float, bool]:
    return min(f.adverse_media_count, _ADVERSE_MEDIA_CAP) / _ADVERSE_MEDIA_CAP, True


_BO_BREADTH_THRESHOLD = 3   # more than this many beneficial owners saturates the breadth factor at 1.0


def _ownership_nominees(f: RiskFeatures) -> tuple[float, bool]:
    # nominee shareholders/directors present → max opacity on this factor. Absent for individuals.
    if f.has_nominees is None:
        return 0.0, False
    return (1.0 if f.has_nominees else 0.0), True


def _ownership_indirect_control(f: RiskFeatures) -> tuple[float, bool]:
    if f.has_indirect_control is None:
        return 0.0, False
    return (1.0 if f.has_indirect_control else 0.0), True


def _ownership_breadth(f: RiskFeatures) -> tuple[float, bool]:
    # structural breadth: more than _BO_BREADTH_THRESHOLD beneficial owners → 1.0, else 0.0.
    if f.bo_count is None:
        return 0.0, False
    return (1.0 if f.bo_count > _BO_BREADTH_THRESHOLD else 0.0), True


def _sanctions_proximity(f: RiskFeatures) -> tuple[float, bool]:
    return (1.0 if f.sanctions_proximity else 0.0), True


def _cash_intensity(f: RiskFeatures) -> tuple[float, bool]:
    if f.cash_intensity is None:
        return 0.0, False
    return max(0.0, min(1.0, f.cash_intensity)), True


def _correspondent_banking(f: RiskFeatures) -> tuple[float, bool]:
    if f.correspondent_banking is None:
        return 0.0, False
    return (1.0 if f.correspondent_banking else 0.0), True


def _trade_finance(f: RiskFeatures) -> tuple[float, bool]:
    if f.trade_finance is None:
        return 0.0, False
    return (1.0 if f.trade_finance else 0.0), True


def _non_face_to_face(f: RiskFeatures) -> tuple[float, bool]:
    if f.non_face_to_face is None:
        return 0.0, False
    return (1.0 if f.non_face_to_face else 0.0), True


def _third_party_introduced(f: RiskFeatures) -> tuple[float, bool]:
    if f.third_party_introduced is None:
        return 0.0, False
    return (1.0 if f.third_party_introduced else 0.0), True


def _product_risk(f: RiskFeatures) -> tuple[float, bool]:
    # caller-supplied inherent product risk on the 1.00-4.00 scale (from the onboarding application);
    # normalize back to 0..1 for the weighted aggregate. Absent when no product was requested.
    if f.product_risk_input is None:
        return 0.0, False
    v = (float(f.product_risk_input) - 1.0) / 3.0
    return max(0.0, min(1.0, v)), True


def _country_of_residence(f: RiskFeatures) -> tuple[float, bool]:
    # A geography factor with no resolved tier is a fail-CLOSED condition, not a 0. Signalled by
    # raising in the scorer when this factor carries weight; here we mark it absent so the scorer
    # can distinguish "no tier" (raise) from "tier says low" (value 0.0, present).
    if f.country_risk_level is None:
        return 0.0, False
    return _COUNTRY_VALUE[f.country_risk_level], True


def _transaction_geography(f: RiskFeatures) -> tuple[float, bool]:
    if f.transaction_geography_level is None:
        return 0.0, False       # absent at onboarding (no flows yet); enters at monitoring re-score
    return _COUNTRY_VALUE[f.transaction_geography_level], True


def _normalized_optional(value: float | None) -> tuple[float, bool]:
    if value is None:
        return 0.0, False
    return max(0.0, min(1.0, float(value))), True


def _optional_flag(value: bool | None) -> tuple[float, bool]:
    if value is None:
        return 0.0, False
    return (1.0 if value else 0.0), True


def _structuring_pattern(f: RiskFeatures) -> tuple[float, bool]:
    return _normalized_optional(f.structuring_pattern_score)


def _source_of_funds_variance(f: RiskFeatures) -> tuple[float, bool]:
    return _normalized_optional(f.source_of_funds_variance_ratio)


def _related_party_round_tripping(f: RiskFeatures) -> tuple[float, bool]:
    return _optional_flag(f.related_party_round_tripping)


def _confirmed_alias(f: RiskFeatures) -> tuple[float, bool]:
    return _optional_flag(f.confirmed_alias)


def _undisclosed_beneficial_owner(f: RiskFeatures) -> tuple[float, bool]:
    return _optional_flag(f.undisclosed_beneficial_owner)


# factor_name -> deriver. Keys MUST match reference.risk_factors.factor_name exactly.
FACTOR_FEATURE_MAP: dict[str, Callable[[RiskFeatures], tuple[float, bool]]] = {
    "pep_status": _pep_status,
    "adverse_media": _adverse_media,
    "ownership_nominees": _ownership_nominees,
    "ownership_indirect_control": _ownership_indirect_control,
    "ownership_breadth": _ownership_breadth,
    "sanctions_proximity": _sanctions_proximity,
    "product_risk": _product_risk,
    "cash_intensity": _cash_intensity,
    "correspondent_banking": _correspondent_banking,
    "trade_finance": _trade_finance,
    "non_face_to_face": _non_face_to_face,
    "third_party_introduced": _third_party_introduced,
    "country_of_residence": _country_of_residence,
    "transaction_geography": _transaction_geography,
    "investigation_structuring_pattern": _structuring_pattern,
    "investigation_source_of_funds_variance": _source_of_funds_variance,
    "investigation_related_party_round_tripping": _related_party_round_tripping,
    "investigation_related_party_network": _related_party_round_tripping,
    "investigation_confirmed_alias": _confirmed_alias,
    "investigation_undisclosed_beneficial_owner": _undisclosed_beneficial_owner,
}

# Factors that, when carrying weight but lacking their input, are a fail-CLOSED condition rather
# than an absent-and-renormalize condition. Geography-of-residence is the one hard input: a
# customer whose residence country has no risk tier must not be scored around (would fail-open).
_FAIL_CLOSED_IF_MISSING = {"country_of_residence"}


class DeterministicWeightedScorer:
    """Config-driven AMLA RTS scorer. Champion for v0.

    Constructed with the pinned factor library (the ``reference.risk_factors`` rows for one
    version, as ``(factor_category, factor_name, factor_weight)`` triples). Segment-agnostic in v1:
    the segment differences live in which features are present, handled by renormalization.
    """

    def __init__(
        self,
        factors_by_segment: dict[str, list[tuple[str, str, Decimal]]],
        category_weights_by_segment: dict[str, dict[str, Decimal]],
        *,
        risk_factors_version: str,
    ):
        if not factors_by_segment:
            raise ValueError("DeterministicWeightedScorer: empty factor library")
        required_cats = {"customer", "product", "channel", "geography"}
        for seg, factors in factors_by_segment.items():
            if not factors:
                raise ValueError(f"DeterministicWeightedScorer: empty factor library for segment {seg!r}")
            unknown = {name for _, name, _ in factors} - set(FACTOR_FEATURE_MAP)
            if unknown:
                raise ValueError(
                    f"DeterministicWeightedScorer: factor(s) with no feature mapping in segment "
                    f"{seg!r}: {sorted(unknown)} — add a deriver to FACTOR_FEATURE_MAP or fix config"
                )
        for seg, cw in category_weights_by_segment.items():
            if set(cw) != required_cats:
                raise ValueError(
                    f"DeterministicWeightedScorer: category_weights for segment {seg!r} must cover "
                    f"exactly {sorted(required_cats)}, got {sorted(cw)}"
                )
        if set(factors_by_segment) != set(category_weights_by_segment):
            raise ValueError(
                f"DeterministicWeightedScorer: factor segments {sorted(factors_by_segment)} and "
                f"category-weight segments {sorted(category_weights_by_segment)} must match"
            )
        self._factors_by_segment = factors_by_segment
        self._category_weights_by_segment = category_weights_by_segment
        self.scoring_model_version = f"det-{risk_factors_version}"

    def _factors_for(self, features: RiskFeatures) -> list[tuple[str, str, Decimal]]:
        seg = features.segment
        if seg not in self._factors_by_segment:
            raise ValueError(
                f"fail-closed: no risk-factor weights configured for segment {seg!r} "
                f"(customer {features.customer_id}) — refusing to score against an unknown segment")
        return self._factors_by_segment[seg]

    def _category(self, category: str, features: RiskFeatures) -> CategoryScore:
        rows = [(n, w) for cat, n, w in self._factors_for(features) if cat == category]
        contributions: list[FactorContribution] = []
        num = Decimal("0")
        weight_present = Decimal("0")
        for name, weight in rows:
            value, present = FACTOR_FEATURE_MAP[name](features)
            if not present and name in _FAIL_CLOSED_IF_MISSING and weight > 0:
                raise ValueError(
                    f"fail-closed: factor '{name}' (weight {weight}) has no input for "
                    f"customer {features.customer_id} — refusing to score around a missing "
                    f"mandatory input"
                )
            contributions.append(
                FactorContribution(
                    factor_category=category,  # type: ignore[arg-type]
                    factor_name=name,
                    factor_weight=weight,
                    feature_value=value,
                    present=present,
                )
            )
            if present:
                num += weight * Decimal(str(value))
                weight_present += weight
        # Renormalize over PRESENT factors. `observed` is False when the category has NO factor with
        # data — then it is EXCLUDED from the composite (its category weight redistributed), never
        # counted as minimum-risk (which would fail open toward `low`). The score of an unobserved
        # category is a placeholder (1.00) that the composite does not use.
        observed = weight_present > 0
        raw = (num / weight_present) if observed else Decimal("0")
        score = m.clamp(Decimal("1") + Decimal("3") * raw)
        return CategoryScore(
            factor_category=category,  # type: ignore[arg-type]
            score=score, observed=observed, contributions=contributions,
        )

    def score(
        self,
        features: RiskFeatures,
        *,
        risk_factors_version: str,
        risk_category_weights_version: str,
        controls_quality: Decimal,
        controls_quality_version: str,
    ) -> RiskScoreResult:
        self._factors_for(features)   # fail-closed on an unknown segment before any scoring
        category_weights = self._category_weights_by_segment[features.segment]
        categories = {
            cat: self._category(cat, features)
            for cat in ("customer", "product", "channel", "geography")
        }
        observed = {c: cs.observed for c, cs in categories.items()}
        inherent = m.composite_inherent(
            {c: cs.score for c, cs in categories.items()}, category_weights, observed,
        )
        residual = m.residual_risk(inherent, controls_quality)
        # data-coverage signal: fraction of total category weight that was observed
        total_w = sum(category_weights.values())
        obs_w = sum(category_weights[c] for c in categories if observed[c])
        completeness = (obs_w / total_w) if total_w > 0 else Decimal("0")
        return RiskScoreResult(
            category_scores=categories,
            category_weights=category_weights,  # type: ignore[arg-type]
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
