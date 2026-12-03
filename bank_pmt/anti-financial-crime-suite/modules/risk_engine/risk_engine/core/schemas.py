"""Interface data objects for the Risk Engine — frozen dataclasses, pure Python, serializable.

These are the types the pluggable scorer interface speaks (:mod:`risk_engine.core.scorer`):
what the feature layer produces (:class:`RiskFeatures`) and what a scorer returns
(:class:`RiskScoreResult`, carrying the four-category decomposition, the composite/residual, the
per-factor explanation for RSK-007, and the pinned recipe versions for rules 6+8). Nothing here
touches Spark, so the whole scoring path is unit-testable and portable into an MLflow pyfunc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

FactorCategory = Literal["customer", "product", "channel", "geography"]
Segment = Literal["retail_sme", "wealth", "corporate"]
PepStatus = Literal["none", "pep", "family_member", "close_associate"]


@dataclass(frozen=True)
class RiskFeatures:
    """The fixed input vector a scorer consumes, assembled by the feature-extraction layer.

    Segment-aware: a field a segment cannot produce (e.g. beneficial-ownership
    complexity for a retail individual) is left ``None``, and the scorer renormalizes each
    category over the factors that actually have data — so an absent factor does not silently
    pull the score toward ``low`` (fail-open). Geography carries the resolved country tier plus
    the ``country_risk_id`` it resolved to, so the score can pin that exact version.
    """
    customer_id: str
    segment: Segment
    # --- geography ---
    country_of_residence: str | None            # residence (persons) / creation (entities)
    country_risk_level: str | None              # low|medium|high|prohibited, from v_country_risk_current
    country_risk_id: str | None                 # pinned tier version; None => fail-closed downstream
    nationalities: list[str] = field(default_factory=list)
    transaction_geography_level: str | None = None   # high-risk-flow exposure; absent at onboarding
    # --- customer ---
    pep_status: PepStatus = "none"
    adverse_media_count: int = 0
    sanctions_proximity: bool = False
    # Ownership opacity — RAW FACTS the KYC module supplies; the Risk Engine (not KYC) turns these
    # into the weighted ownership-factor contributions. None for individuals (no ownership to assess —
    # absent, not zero); for a legal entity a resolved value (bool / count) is present.
    has_nominees: bool | None = None            # nominee shareholders/directors present
    has_indirect_control: bool | None = None    # control via intermediate entities/layers
    bo_count: int | None = None                 # number of beneficial owners resolved
    # --- product (from the onboarding application; snapshotted, no products reference table) ---
    product_risk_input: Decimal | None = None   # inherent product risk 1.00-4.00, caller-supplied
    cash_intensity: float | None = None
    trade_finance: bool | None = None           # affirmative flag: True adds risk, None = not assessed
    # --- channel (onboarding application flags) ---
    # affirmative risk flags — True raises risk, None = not assessed (absent, excluded from scoring).
    # False is NOT the default: "not flagged" without an assessment is unknown, not observed-low, so an
    # unassessed flag must not count as a present low-risk observation and dilute its category.
    correspondent_banking: bool | None = None
    non_face_to_face: bool | None = None
    third_party_introduced: bool | None = None
    # --- investigation findings (absent outside an investigation-triggered re-score) ---
    # These are evidence-derived facts, not investigator conclusions or score overrides. ``None``
    # means the finding was not assessed and is excluded by factor renormalization.
    structuring_pattern_score: float | None = None       # detection confidence, normalized 0..1
    source_of_funds_variance_ratio: float | None = None  # unexplained/declared flow ratio, capped at 1
    related_party_round_tripping: bool | None = None
    confirmed_alias: bool | None = None
    undisclosed_beneficial_owner: bool | None = None


@dataclass(frozen=True)
class FactorContribution:
    """One factor's contribution within its category — the unit of the RSK-007 explanation."""
    factor_category: FactorCategory
    factor_name: str                # matches reference.risk_factors.factor_name exactly
    factor_weight: Decimal          # the pinned weight from that version
    feature_value: float            # normalized 0..1 (1.0 = maximum risk for this factor)
    present: bool                   # False => absent input, excluded from the renormalized category


@dataclass(frozen=True)
class CategoryScore:
    """A single inherent-risk category's 1.00-4.00 score plus its factor breakdown.

    ``observed`` is False when NO factor in the category had data — the category is then excluded
    from the composite and its inter-category weight redistributed, rather than counted as
    minimum-risk (which would fail open toward ``low``).
    """
    factor_category: FactorCategory
    score: Decimal
    observed: bool
    contributions: list[FactorContribution]


@dataclass(frozen=True)
class RiskScoreResult:
    """The full result a scorer returns — the AMLA RTS decomposition + pinned recipe.

    ``risk_score`` (persisted to ``customer_risk_profiles.risk_score``) IS the residual (PRD
    contract). The four ``category_scores`` and their contributions are the explainability record; the ``*_version`` / ``country_risk_id`` fields are the recipe pins (rules 6+8) the
    persist layer writes so the score is reproducible after the config is re-tuned.
    """
    category_scores: dict[FactorCategory, CategoryScore]
    category_weights: dict[FactorCategory, Decimal]
    inherent_risk: Decimal
    controls_quality: Decimal
    residual_risk: Decimal
    risk_classification: str        # low|medium|substantial|high
    score_completeness: Decimal     # 0-1 fraction of category weight actually observed (data-coverage signal)
    # recipe pins
    scoring_model_version: str
    risk_factors_version: str
    risk_category_weights_version: str
    controls_quality_version: str
    country_risk_id: str | None

    @property
    def risk_score(self) -> Decimal:
        """Persisted ``risk_score`` == residual (AMLA RTS)."""
        return self.residual_risk
