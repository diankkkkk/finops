"""Persist a score as ONE append-only row in ``gold.customer_risk_profiles`` (the engine's only
write, kind=event).

Never UPDATE/MERGE — a re-score is a NEW row linked to the prior via ``previous_risk_profile_id``. Every recipe pin (scoring model, risk-factor version, controls-quality version, country
tier) and input snapshot (segment, nationalities, residence, product risk, PEP status) is written so
the score is reproducible after the config is re-tuned (rules 6+8). Fail-closed: a result missing a
mandatory pin raises before any write — the engine records nothing rather than an unreconstructable
profile.
"""
from __future__ import annotations

from decimal import Decimal

from pyspark.sql import functions as F
from agent_framework.schema import fq
from agent_framework.ids import new_ulid

from .core.schemas import RiskFeatures, RiskScoreResult

_TRIGGER_TYPES = {"onboarding", "screening_hit", "alert", "case_outcome", "periodic_review", "manual"}
# which trigger id column must be set for which trigger type
_TRIGGER_ID_COL = {
    "screening_hit": "trigger_screening_id",
    "alert": "trigger_alert_id",
    "case_outcome": "trigger_case_id",
}


# The three affirmative channel flags on RiskFeatures (the AMLR Art. 10(2) delivery-channel inputs).
_CHANNEL_FLAGS = ("correspondent_banking", "non_face_to_face", "third_party_introduced")


def _encode_channel(features: RiskFeatures) -> str | None:
    """Faithful string encoding of the channel profile scored (see call site). Returns the True flags
    (sorted, comma-joined), 'standard' when assessed-but-none-flagged, or None when NONE was assessed."""
    values = {f: getattr(features, f, None) for f in _CHANNEL_FLAGS}
    if all(v is None for v in values.values()):
        return None  # channel not assessed — honest NULL, never fabricate 'standard'
    flagged = sorted(f for f, v in values.items() if v)
    return ",".join(flagged) if flagged else "standard"


def _latest_profile_id(spark, catalog: str, customer_id: str, scoring_role: str) -> str | None:
    """The customer's most recent prior score row id for this scoring_role (champion chains to
    champion, challenger to challenger — a shadow score never links into the official history)."""
    rows = spark.sql(
        f"SELECT risk_profile_id FROM {fq(catalog, 'gold', 'customer_risk_profiles')} "
        f"WHERE customer_id = '{customer_id}' AND scoring_role = '{scoring_role}' "
        f"ORDER BY scored_at DESC, risk_profile_id DESC LIMIT 1"
    ).collect()
    return rows[0]["risk_profile_id"] if rows else None


def write_profile(
    spark,
    catalog: str,
    result: RiskScoreResult,
    features: RiskFeatures,
    *,
    score_trigger_type: str,
    rescore_reason: str,
    scoring_role: str = "champion",
    trigger_screening_id: str | None = None,
    trigger_alert_id: str | None = None,
    trigger_case_id: str | None = None,
) -> str:
    """Append one customer_risk_profiles row. Fail-closed on any missing pin / bad trigger.
    Returns the ``risk_profile_id`` of the row just written — the caller pins it as the exact score a
    downstream decision was made against (rule 6; e.g. cdd_records.trigger_risk_profile_id). The id is
    minted here in Python (a ULID) rather than in-SQL so it is knowable without a re-read.

    ``scoring_role`` defaults to ``champion`` (the official score consumers act on). A ``challenger``
    row is a shadow score written for A/B comparison on the same customer; it is never read by
    v_customers_current and never drives a decision until promoted.
    """
    # --- fail-closed guards (rule 4) ---
    if score_trigger_type not in _TRIGGER_TYPES:
        raise ValueError(f"write_profile: invalid score_trigger_type '{score_trigger_type}'")
    if scoring_role not in ("champion", "challenger"):
        raise ValueError(f"write_profile: invalid scoring_role '{scoring_role}'")
    if not result.risk_factors_version or not result.controls_quality_version \
            or not result.risk_category_weights_version:
        raise ValueError("write_profile: score is missing a recipe version pin — refusing to write")
    id_col = _TRIGGER_ID_COL.get(score_trigger_type)
    trigger_ids = {
        "trigger_screening_id": trigger_screening_id,
        "trigger_alert_id": trigger_alert_id,
        "trigger_case_id": trigger_case_id,
    }
    if id_col and not trigger_ids[id_col]:
        raise ValueError(
            f"write_profile: score_trigger_type '{score_trigger_type}' requires {id_col}"
        )

    previous = _latest_profile_id(spark, catalog, features.customer_id, scoring_role)
    risk_profile_id = new_ulid()  # minted in Python so the caller can pin it (rule 6) without a re-read

    def _dec(v: Decimal) -> str:
        return str(v)

    # channel_scored: the delivery-channel input applied at score time (AMLR Art. 10(2) channel category),
    # the sixth snapshot alongside segment/nationalities/residence/product/pep. Channel is modelled as
    # three affirmative flags, not one value — encode faithfully: the flags that were True (sorted,
    # comma-joined); "standard" when channel was assessed but nothing flagged; NULL when NONE of the
    # three was assessed (not observed — never fabricate "standard"). This is what lets a BWRA set
    # channel_decomposable honestly: pre-this-column rows carry NULL.
    channel_scored = _encode_channel(features)

    # Build the single row via SQL-side uuid()/current_timestamp() so ids/timestamps are generated
    # in-engine (no extra dependency), then append by the DataFrame writer.
    df = (
        spark.range(1)
        .select(
            F.lit(risk_profile_id).alias("risk_profile_id"),
            F.lit(features.customer_id).alias("customer_id"),
            F.lit(_dec(result.risk_score)).cast("decimal(3,2)").alias("risk_score"),
            F.lit(result.risk_classification).alias("risk_classification"),
            F.lit(_dec(result.inherent_risk)).cast("decimal(3,2)").alias("inherent_risk"),
            F.lit(_dec(result.controls_quality)).cast("decimal(3,2)").alias("controls_quality"),
            F.lit(_dec(result.residual_risk)).cast("decimal(3,2)").alias("residual_risk"),
            F.lit(result.scoring_model_version).alias("scoring_model_version"),
            F.lit(scoring_role).alias("scoring_role"),
            F.lit(result.risk_factors_version).alias("risk_factors_version"),
            F.lit(result.risk_category_weights_version).alias("risk_category_weights_version"),
            F.lit(result.controls_quality_version).alias("controls_quality_version"),
            F.lit(result.country_risk_id).alias("country_risk_id"),
            F.lit(_dec(result.score_completeness)).cast("decimal(4,3)").alias("score_completeness"),
            F.lit(features.segment).alias("segment_scored"),
            F.array(*[F.lit(n) for n in features.nationalities]).alias("nationalities_scored")
            if features.nationalities
            else F.array().cast("array<string>").alias("nationalities_scored"),
            F.lit(features.country_of_residence).alias("country_of_residence_scored"),
            F.lit(_dec(features.product_risk_input)).cast("decimal(3,2)").alias("product_risk_scored")
            if features.product_risk_input is not None
            else F.lit(None).cast("decimal(3,2)").alias("product_risk_scored"),
            F.lit(features.pep_status).alias("pep_status_scored"),
            F.lit(channel_scored).alias("channel_scored"),
            F.lit(score_trigger_type).alias("score_trigger_type"),
            F.lit(trigger_screening_id).alias("trigger_screening_id"),
            F.lit(trigger_alert_id).alias("trigger_alert_id"),
            F.lit(trigger_case_id).alias("trigger_case_id"),
            F.lit(rescore_reason).alias("rescore_reason"),
            F.lit(previous).alias("previous_risk_profile_id"),
            F.current_timestamp().alias("scored_at"),
        )
    )
    df.writeTo(f"{fq(catalog, 'gold', 'customer_risk_profiles')}").append()
    return risk_profile_id
