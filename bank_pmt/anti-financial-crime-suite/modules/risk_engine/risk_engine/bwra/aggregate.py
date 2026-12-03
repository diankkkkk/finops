"""BWRA aggregation — the PURE core (no Spark, no I/O), unit-tested directly.

Turns a set of champion per-customer score records into the firm-wide exposure snapshot that lands as
one ``governance.bwra_assessments`` row. The firm-level residual + classification reuse the SAME AMLA
RTS math as the per-customer scorer (``core.scoring_formula``) — a firm aggregate is not RTS-prescribed,
so this is a deliberate, flagged v1 methodology borrow (see risk_engine_next.md §2 "Uncertainty").

Honesty markers this core is responsible for (never fabricate a distribution):
  * ``channel_decomposable`` — false when ANY aggregated row lacks ``channel_scored`` (pre-backfill
    population); then ``exposure_by_channel`` is an explicit marker, not a fake breakdown.
  * ``methodology_homogeneous`` — false when the aggregated rows span >1 risk_factors_version or
    >1 risk_category_weights_version; the single recipe pins are the compute-time reference, not a
    homogeneity claim.
  * the unscored tail (``current_customers_without_score``) is surfaced, not hidden.

Fail-closed: an empty scored book raises — there is nothing to assess.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from ..core.scoring_formula import classify, residual_risk

# The four AMLA RTS 1.00-4.00 residual tiers, in order (PRD §13.4).
_TIERS = ("low", "medium", "substantial", "high")


@dataclass(frozen=True)
class ChampionScore:
    """One customer's current (champion) score, as aggregated into a BWRA. Plain values — the Spark
    read layer (read.py) builds these from customer_risk_profiles; tests build them directly."""
    customer_id: str
    inherent_risk: Decimal
    controls_quality: Decimal
    residual_risk: Decimal
    risk_classification: str
    segment_scored: str | None
    country_of_residence_scored: str | None
    product_risk_scored: Decimal | None
    pep_status_scored: str | None
    channel_scored: str | None
    risk_factors_version: str
    risk_category_weights_version: str


def _mean(values: list[Decimal]) -> Decimal:
    return sum(values) / Decimal(len(values))


def _distribution(labels: list[str]) -> dict:
    """Count + percent per residual tier over the whole book (tiers with zero still listed)."""
    counts = Counter(labels)
    total = len(labels)
    return {
        t: {"count": counts.get(t, 0),
            "pct": round(counts.get(t, 0) / total * 100, 2) if total else 0.0}
        for t in _TIERS
    }


def _exposure_by(scores: list[ChampionScore], key) -> dict:
    """Count + mean-residual per value of a dimension key (skips rows where the key is None).
    A book-derived rollup — the caller labels whether it is a faithful proxy or inventory-incomplete."""
    buckets: dict[str, list[Decimal]] = {}
    for s in scores:
        k = key(s)
        if k is None:
            continue
        buckets.setdefault(str(k), []).append(s.residual_risk)
    return {
        k: {"count": len(v), "mean_residual": float(round(_mean(v), 2))}
        for k, v in sorted(buckets.items())
    }


def aggregate_bwra(
    scores: list[ChampionScore],
    *,
    current_customers_without_score: int,
    controls_quality_version: str,
    risk_factors_version: str,
    risk_category_weights_version: str,
) -> dict:
    """Compute the firm-wide BWRA snapshot from champion scores. Returns a dict of the
    ``bwra_assessments`` column values (the Spark driver adds ids/scope/timestamps and writes it).

    ``risk_factors_version`` / ``risk_category_weights_version`` are the COMPUTE-TIME REFERENCE the job
    loaded — recorded as the single pin, with ``methodology_homogeneous`` telling the truth about
    whether the aggregated population actually shares them. ``controls_quality_version`` is a genuine
    single firm-level pin.
    """
    if not scores:
        raise ValueError("aggregate_bwra: no champion-scored customers — cannot assess (fail-closed)")

    n = len(scores)
    overall_inherent_risk_score = _mean([s.inherent_risk for s in scores])
    overall_controls = _mean([s.controls_quality for s in scores])
    # Firm residual + tier reuse the per-customer RTS math (a flagged v1 borrow, not RTS-prescribed).
    overall_residual = residual_risk(overall_inherent_risk_score, overall_controls)
    overall_classification = classify(overall_residual)

    # Honesty markers.
    channel_decomposable = all(s.channel_scored is not None for s in scores)
    methodology_homogeneous = (
        len({s.risk_factors_version for s in scores}) == 1
        and len({s.risk_category_weights_version for s in scores}) == 1
    )

    total_book = n + current_customers_without_score
    score_completeness = round(Decimal(n) / Decimal(total_book), 3) if total_book else Decimal("0.000")

    return {
        "overall_inherent_risk_score": _q2(overall_inherent_risk_score),
        "overall_controls_quality": _q2(overall_controls),
        "overall_residual": overall_residual,
        "overall_classification": overall_classification,
        "classification_distribution": _distribution([s.risk_classification for s in scores]),
        "customers_assessed": n,
        "current_customers_without_score": current_customers_without_score,
        "score_completeness": score_completeness,
        "channel_decomposable": channel_decomposable,
        "methodology_homogeneous": methodology_homogeneous,
        "exposure_by_customer": _exposure_by(
            scores, lambda s: f"{s.segment_scored or 'unknown'}|pep={s.pep_status_scored or 'unknown'}"),
        "exposure_by_geography": _exposure_by(scores, lambda s: s.country_of_residence_scored),
        "exposure_by_product": _exposure_by(
            scores, lambda s: str(s.product_risk_scored) if s.product_risk_scored is not None else None),
        # channel: an explicit marker when the population predates the channel_scored snapshot —
        # never a fabricated distribution (the load-bearing honesty rule).
        "exposure_by_channel": (
            _exposure_by(scores, lambda s: s.channel_scored) if channel_decomposable
            else {"_marker": "not_decomposable", "reason": "population predates channel_scored snapshot"}),
        "controls_quality_version": controls_quality_version,
        "risk_factors_version": risk_factors_version,
        "risk_category_weights_version": risk_category_weights_version,
    }


def _q2(value: Decimal) -> Decimal:
    from ..core.scoring_formula import _q  # the DECIMAL(3,2) quantum, single source
    return _q(value)
