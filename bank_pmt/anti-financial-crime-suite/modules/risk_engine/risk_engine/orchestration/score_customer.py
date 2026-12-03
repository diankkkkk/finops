"""Score one customer and persist the result — the unit both onboarding and batch build on.

The scorer is injected (dependency-inverted on the :class:`RiskScorer` interface), so this function
is identical for the deterministic champion and any ML challenger. It does not decide onboard/
escalate/reject — that is the KYC module's, calibrated by the score it reads back. The engine's job
ends at writing the profile.
"""
from __future__ import annotations

from .. import persist
from ..core.schemas import RiskFeatures, RiskScoreResult
from ..reference_config import LoadedConfig
from ..core.scorer import RiskScorer


def score_customer(
    spark,
    catalog: str,
    features: RiskFeatures,
    scorer: RiskScorer,
    config: LoadedConfig,
    *,
    score_trigger_type: str = "onboarding",
    rescore_reason: str = "Initial onboarding score",
    scoring_role: str = "champion",
    trigger_screening_id: str | None = None,
    trigger_alert_id: str | None = None,
    trigger_case_id: str | None = None,
) -> tuple[RiskScoreResult, str]:
    """Score `features` with `scorer` under `config`, persist one append-only row, return
    ``(result, risk_profile_id)`` — the id of the persisted row, so the caller can pin the exact score
    a downstream decision was made against (rule 6).

    Any scorer error (e.g. fail-closed on a missing mandatory input) propagates — the caller records
    nothing, never a fabricated score. Pass ``scoring_role='challenger'`` to shadow-score for A/B.
    """
    result = scorer.score(
        features,
        risk_factors_version=config.risk_factors_version,
        risk_category_weights_version=config.risk_category_weights_version,
        controls_quality=config.controls_quality,
        controls_quality_version=config.controls_quality_version,
    )
    risk_profile_id = persist.write_profile(
        spark,
        catalog,
        result,
        features,
        score_trigger_type=score_trigger_type,
        rescore_reason=rescore_reason,
        scoring_role=scoring_role,
        trigger_screening_id=trigger_screening_id,
        trigger_alert_id=trigger_alert_id,
        trigger_case_id=trigger_case_id,
    )
    return result, risk_profile_id
