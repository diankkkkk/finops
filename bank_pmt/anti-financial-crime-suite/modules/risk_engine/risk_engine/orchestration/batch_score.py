"""Batch-score a population (whole catalog or one segment lane) — the initial-scoring pass over the
seeded world and the way a fresh deployment gets a baseline profile for every customer.

Segment-aware: the per-segment serving/batch path passes a `segment` so each lane scores its own
population. Each customer is scored independently; a fail-closed error on one customer is
collected and re-raised at the end (so one un-tiered country does not silently drop the rest, and the
job still goes red).
"""
from __future__ import annotations

from .. import reference_config
from ..features.extract import extract_features
from ..core.scorer import RiskScorer
from .score_customer import score_customer


def batch_score(
    spark,
    catalog: str,
    scorer: RiskScorer,
    *,
    segment: str | None = None,
    config: reference_config.LoadedConfig | None = None,
    score_trigger_type: str = "onboarding",
    rescore_reason: str = "Batch baseline score",
) -> dict:
    """Score every customer (optionally one segment). Returns counts; raises if any customer failed."""
    cfg = config or reference_config.load_config(spark, catalog)
    population = extract_features(spark, catalog, segment=segment)
    scored, failures = 0, []
    for feats in population:
        try:
            score_customer(
                spark, catalog, feats, scorer, cfg,
                score_trigger_type=score_trigger_type, rescore_reason=rescore_reason,
            )
            scored += 1
        except Exception as exc:  # noqa: BLE001 - collect, then fail loud at the end
            failures.append((feats.customer_id, str(exc)))
    result = {"scored": scored, "failed": len(failures), "segment": segment or "ALL"}
    if failures:
        preview = "; ".join(f"{cid}: {msg}" for cid, msg in failures[:5])
        raise RuntimeError(
            f"batch_score: {len(failures)}/{len(population)} customers failed to score "
            f"(fail-closed) — {preview}"
        )
    return result
