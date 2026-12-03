"""The pluggable scorer seam — the one stable interface the whole engine depends on.

Everything downstream of a scorer (persist, orchestration, the pyfunc/serving wrapper) depends
ONLY on :class:`RiskScorer` and :class:`~risk_engine.core.schemas.RiskScoreResult`. Swapping
the v0 deterministic champion for a learned ML challenger therefore changes nothing but the
implementation registered behind the endpoint — this is exactly how RSK-010 "challenger model
support" is realized: champion and challenger are two ``RiskScorer`` implementations, registered
in Unity Catalog and served identically.

A scorer is PURE: it maps a feature vector to a result and never reads or writes tables. It MUST
fail loud on any input it cannot score (rule 4 / fail-closed) rather than return a plausible
default — the persist layer turns a raised error into "no profile written," never a fabricated
score.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Protocol, runtime_checkable

from .schemas import RiskFeatures, RiskScoreResult


@runtime_checkable
class RiskScorer(Protocol):
    """Maps a :class:`RiskFeatures` vector to a full :class:`RiskScoreResult`.

    Implementations declare ``scoring_model_version`` (pinned onto every score as part of the
    recipe) and implement :meth:`score`.
    """

    scoring_model_version: str

    def score(
        self,
        features: RiskFeatures,
        *,
        risk_factors_version: str,
        risk_category_weights_version: str,
        controls_quality: Decimal,
        controls_quality_version: str,
    ) -> RiskScoreResult:
        """Produce the AMLA RTS decomposition + residual + tier + explanation + pinned versions.

        Pure — no I/O. Raises on any input required by an active factor that is missing (e.g. a
        geography factor with weight > 0 but no resolved country tier): the engine denies/escalates
        rather than scoring around a gap.
        """
        ...
