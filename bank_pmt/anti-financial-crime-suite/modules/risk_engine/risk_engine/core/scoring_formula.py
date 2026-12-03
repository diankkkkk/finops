"""AMLA RTS three-step risk math — pure functions, no I/O, no Spark.

The regulatory core of the engine, isolated so it is trivially unit-testable and identical
across every scorer implementation (deterministic champion or ML challenger). All scores are on
the AMLA RTS 1.00-4.00 scale.

References: PRD §13.2-13.4, RSK-003, RSK-005; diagram docs/diagrams/06_risk_engine.mmd.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

# AMLA RTS scale bounds (PRD §13.2).
RISK_MIN = Decimal("1.00")
RISK_MAX = Decimal("4.00")
_Q = Decimal("0.01")  # DECIMAL(3,2) quantum

# Four-tier classification thresholds (PRD §13.4 / RSK-003). Lower bound inclusive.
#   < 1.75            low
#   1.75 .. < 2.50    medium
#   2.50 .. < 3.25    substantial
#   >= 3.25           high
TIER_MEDIUM_FROM = Decimal("1.75")
TIER_SUBSTANTIAL_FROM = Decimal("2.50")
TIER_HIGH_FROM = Decimal("3.25")


def _q(value: Decimal) -> Decimal:
    """Quantize to DECIMAL(3,2), half-up (the physical column precision)."""
    return value.quantize(_Q, rounding=ROUND_HALF_UP)


def clamp(value: Decimal) -> Decimal:
    """Clamp a raw score into the AMLA RTS [1.00, 4.00] band and quantize."""
    return _q(max(RISK_MIN, min(RISK_MAX, value)))


def composite_inherent(
    category_scores: dict[str, Decimal],
    category_weights: dict[str, Decimal],
    observed: dict[str, bool],
) -> Decimal:
    """Step 1 composite: the inter-category-weighted mean of the inherent-risk category scores,
    renormalized over the categories actually OBSERVED for this customer.

    The category weights are versioned config (``reference.risk_category_weights``) the compliance
    function owns — NOT hard-coded — so the whole scoring tree is calibratable, not just the
    within-category factor weights. A category with no observed factor is EXCLUDED and its weight
    redistributed across the observed ones (same principle as within-category renormalization): an
    absent category must not score as minimum-risk and drag the composite toward ``low`` (fail-open).
    Fails loud if NO category was observed — there is nothing to score.
    """
    required = {"customer", "product", "channel", "geography"}
    missing = required - set(category_scores)
    if missing:
        raise ValueError(f"composite_inherent: missing inherent categories {sorted(missing)}")
    num = sum(category_weights[c] * category_scores[c] for c in required if observed.get(c))
    wsum = sum(category_weights[c] for c in required if observed.get(c))
    if wsum <= 0:
        raise ValueError("composite_inherent: no inherent category was observed — cannot score")
    return clamp(num / wsum)


def residual_risk(inherent: Decimal, controls: Decimal) -> Decimal:
    """Step 3 residual.

    ``if controls >= inherent: residual = inherent; else residual = (inherent + controls) / 2``.

    The ``>=`` (not ``>``) resolves the RSK-005-vs-§13.2 wording split in favour of §13.2, the
    diagram, and the data-model contract comment (all ``>=``); at equality both branches yield the
    same value, so the boundary choice only documents intent.
    """
    if controls >= inherent:
        return _q(inherent)
    return clamp((inherent + controls) / Decimal(2))


def classify(residual: Decimal) -> str:
    """Four-tier classification from a residual score."""
    if residual < TIER_MEDIUM_FROM:
        return "low"
    if residual < TIER_SUBSTANTIAL_FROM:
        return "medium"
    if residual < TIER_HIGH_FROM:
        return "substantial"
    return "high"
