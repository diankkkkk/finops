"""RSK-004 — re-score a customer on a trigger event (screening hit, alert, case outcome, periodic
review, or manual).

A re-score re-extracts the customer's CURRENT features (which now reflect whatever the triggering
module wrote — a fresh screening hit, a case disposition) and writes a NEW append-only profile row
linked to the prior one. This is how the risk signal stays live as the relationship evolves, without
ever mutating a past score. The event that prompted it is pinned via the matching trigger id.
"""
from __future__ import annotations

from agent_framework.schema import fq

from .. import reference_config
from ..core.schemas import RiskScoreResult
from ..features.extract import extract_features
from ..core.scorer import RiskScorer
from .score_customer import score_customer


def rescore_customer(
    spark,
    catalog: str,
    customer_id: str,
    scorer: RiskScorer,
    *,
    score_trigger_type: str,
    rescore_reason: str,
    trigger_screening_id: str | None = None,
    trigger_alert_id: str | None = None,
    trigger_case_id: str | None = None,
    config: reference_config.LoadedConfig | None = None,
) -> tuple[RiskScoreResult, str]:
    """Re-extract current features for one customer and persist a new linked score row. Returns
    ``(result, risk_profile_id)`` — the id of the row written, so a re-CDD can pin the exact score it
    decided against (rule 6)."""
    if score_trigger_type == "onboarding":
        raise ValueError("rescore_customer is for re-scores; use score_customer for onboarding")
    cfg = config or reference_config.load_config(spark, catalog)
    feats = extract_features(spark, catalog, customer_id=customer_id)
    if not feats:
        raise ValueError(f"rescore_customer: no customer '{customer_id}' in {fq(catalog, 'silver', 'customers')}")
    return score_customer(
        spark,
        catalog,
        feats[0],
        scorer,
        cfg,
        score_trigger_type=score_trigger_type,
        rescore_reason=rescore_reason,
        trigger_screening_id=trigger_screening_id,
        trigger_alert_id=trigger_alert_id,
        trigger_case_id=trigger_case_id,
    )
