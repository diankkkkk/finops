"""SQL Warehouse persistence for online Risk Engine scores.

The batch path uses :mod:`risk_engine.persist` with Spark. Online callers use this adapter through a
bound SQL executor. Both paths are Risk Engine-owned and append the same governed event contract.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from agent_framework.schema import fq
from agent_framework.ids import new_ulid

SqlExecutor = Callable[[str, list[dict[str, Any]] | None], tuple[list[str], list[list[Any]]]]
_CHANNEL_FLAGS = ("correspondent_banking", "non_face_to_face", "third_party_introduced")


def _parameter(name: str, value: Any, type_name: str) -> dict[str, Any]:
    return {"name": name, "value": None if value is None else str(value), "type": type_name}


def _channel_snapshot(features: Mapping[str, Any]) -> str | None:
    values = {name: features.get(name) for name in _CHANNEL_FLAGS}
    if all(value is None for value in values.values()):
        return None
    flagged = sorted(name for name, value in values.items() if value)
    return ",".join(flagged) if flagged else "standard"


def write_online_profile(
    *, catalog: str, execute: SqlExecutor, features: Mapping[str, Any], result: Mapping[str, Any],
    score_trigger_type: str = "onboarding", rescore_reason: str = "Online onboarding score",
    scoring_role: str = "champion", trigger_screening_id: str | None = None,
    trigger_alert_id: str | None = None, trigger_case_id: str | None = None,
    previous_risk_profile_id: str | None = None,
) -> str:
    """Append one governed online score and return its ID.

    Trigger-bearing writes are idempotent: retrying the same role and immutable trigger returns the
    existing profile rather than duplicating the event. Onboarding and manual scores intentionally
    remain append-only on every invocation because they have no immutable external trigger key.
    """
    valid_triggers = {"onboarding", "screening_hit", "alert", "case_outcome", "periodic_review", "manual"}
    if score_trigger_type not in valid_triggers:
        raise ValueError(f"Unknown score trigger type: {score_trigger_type}")
    if scoring_role not in {"champion", "challenger"}:
        raise ValueError(f"Unknown scoring role: {scoring_role}")
    required_trigger = {
        "screening_hit": ("trigger_screening_id", trigger_screening_id),
        "alert": ("trigger_alert_id", trigger_alert_id),
        "case_outcome": ("trigger_case_id", trigger_case_id),
    }.get(score_trigger_type)
    if required_trigger and not required_trigger[1]:
        raise ValueError(f"{score_trigger_type} score requires {required_trigger[0]}")
    required_result = {
        "risk_score", "risk_classification", "inherent_risk", "controls_quality", "residual_risk",
        "scoring_model_version", "risk_factors_version", "risk_category_weights_version",
        "controls_quality_version", "score_completeness",
    }
    missing = sorted(key for key in required_result if result.get(key) is None)
    if missing:
        raise ValueError(f"Risk result is missing required persistence fields: {', '.join(missing)}")
    customer_id = features.get("customer_id")
    segment = features.get("segment")
    if not customer_id or not segment:
        raise ValueError("Risk feature snapshot is missing customer_id or segment")

    if required_trigger:
        trigger_column, trigger_value = required_trigger
        existing_columns, existing_rows = execute(
            f"SELECT risk_profile_id FROM {fq(catalog, 'gold', 'customer_risk_profiles')} "
            f"WHERE customer_id = :customer AND scoring_role = :role "
            f"AND score_trigger_type = :trigger_type AND {trigger_column} = :trigger_id "
            "ORDER BY scored_at DESC, risk_profile_id DESC LIMIT 1",
            [_parameter("customer", customer_id, "STRING"), _parameter("role", scoring_role, "STRING"),
             _parameter("trigger_type", score_trigger_type, "STRING"),
             _parameter("trigger_id", trigger_value, "STRING")],
        )
        if existing_rows:
            return str(existing_rows[0][existing_columns.index("risk_profile_id")])

    previous_columns, previous_rows = execute(
        f"SELECT risk_profile_id FROM {fq(catalog, 'gold', 'customer_risk_profiles')} "
        "WHERE customer_id = :customer AND scoring_role = 'champion' "
        "ORDER BY scored_at DESC, risk_profile_id DESC LIMIT 1",
        [_parameter("customer", customer_id, "STRING")],
    )
    previous = previous_risk_profile_id
    if previous_rows:
        try:
            if previous is None:
                previous = previous_rows[0][previous_columns.index("risk_profile_id")]
        except (ValueError, IndexError) as exc:
            raise RuntimeError("Risk profile lookup returned an invalid shape") from exc

    profile_id = new_ulid()
    execute(
        f"""
INSERT INTO {fq(catalog, 'gold', 'customer_risk_profiles')}
(risk_profile_id, customer_id, risk_score, risk_classification, inherent_risk, controls_quality,
 residual_risk, scoring_model_version, scoring_role, risk_factors_version,
 risk_category_weights_version, controls_quality_version, country_risk_id, score_completeness,
 segment_scored, nationalities_scored, country_of_residence_scored, product_risk_scored,
 pep_status_scored, channel_scored, score_trigger_type, trigger_screening_id, trigger_alert_id,
 trigger_case_id, rescore_reason, previous_risk_profile_id, scored_at)
VALUES
(:profile_id, :customer_id, :risk_score, :classification, :inherent, :controls, :residual,
 :model_version, :scoring_role, :factor_version, :category_version, :controls_version, :country_risk_id,
 :completeness, :segment, from_json(:nationalities, 'array<string>'), :country, :product,
 :pep, :channel, :trigger_type, :trigger_screening_id, :trigger_alert_id, :trigger_case_id,
 :reason, :previous, current_timestamp())
""",
        [
            _parameter("profile_id", profile_id, "STRING"),
            _parameter("customer_id", customer_id, "STRING"),
            _parameter("risk_score", result["risk_score"], "DECIMAL(3,2)"),
            _parameter("classification", result["risk_classification"], "STRING"),
            _parameter("inherent", result["inherent_risk"], "DECIMAL(3,2)"),
            _parameter("controls", result["controls_quality"], "DECIMAL(3,2)"),
            _parameter("residual", result["residual_risk"], "DECIMAL(3,2)"),
            _parameter("model_version", result["scoring_model_version"], "STRING"),
            _parameter("scoring_role", scoring_role, "STRING"),
            _parameter("factor_version", result["risk_factors_version"], "STRING"),
            _parameter("category_version", result["risk_category_weights_version"], "STRING"),
            _parameter("controls_version", result["controls_quality_version"], "STRING"),
            _parameter("country_risk_id", result.get("country_risk_id"), "STRING"),
            _parameter("completeness", result["score_completeness"], "DECIMAL(4,3)"),
            _parameter("segment", segment, "STRING"),
            _parameter("nationalities", json.dumps(features.get("nationalities") or []), "STRING"),
            _parameter("country", features.get("country_of_residence"), "STRING"),
            _parameter("product", features.get("product_risk_input"), "DECIMAL(3,2)"),
            _parameter("pep", features.get("pep_status"), "STRING"),
            _parameter("channel", _channel_snapshot(features), "STRING"),
            _parameter("trigger_type", score_trigger_type, "STRING"),
            _parameter("trigger_screening_id", trigger_screening_id, "STRING"),
            _parameter("trigger_alert_id", trigger_alert_id, "STRING"),
            _parameter("trigger_case_id", trigger_case_id, "STRING"),
            _parameter("reason", rescore_reason, "STRING"),
            _parameter("previous", previous, "STRING"),
        ],
    )
    return profile_id
