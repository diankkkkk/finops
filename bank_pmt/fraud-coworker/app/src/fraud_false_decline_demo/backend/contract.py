"""The gate 1 scoring contract (prd_gate1.md, Design, Interface), mirrored field for field.

These models are the only place the Interface field names live in the app. `extra="forbid"`
makes a renamed or added field fail validation, so contract drift with gate 1 shows up as a
test failure (AC-2), not as a blank cell on screen.

Gate 1 risk R7: if Model Serving rejects nested types, `scores`, `inhouse_reasons` and
`timing_ms` arrive as JSON-encoded strings with the same field names. The validators below
accept both shapes and always emit the nested one.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer

DISCLAIMER = "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."

Source = Literal["network_di", "plaid", "ews", "issuer_inhouse"]
VENDOR_SOURCES: tuple[str, ...] = ("network_di", "plaid", "ews")
SOURCES: tuple[str, ...] = (*VENDOR_SOURCES, "issuer_inhouse")
# `deciding_source` comes from the routing row: a score source, or the network score plus static rules.
DecidingSource = Literal["network_di_rules", "network_di", "plaid", "ews", "issuer_inhouse"]
Recommendation = Literal["approve", "decline", "review"]
ScoreBand = Literal["low", "medium", "high", "critical"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScoringRequest(_Strict):
    """One `dataframe_records` entry."""

    authorization_id: int = Field(ge=0, lt=10**12)
    pan_record_id: int
    cardholder_account_id: int
    request_timestamp: str
    amount_requested: float
    currency_code: str = Field(pattern=r"^[A-Z]{3}$")
    merchant_category_code: str = Field(pattern=r"^[0-9]{4}$")
    payment_channel: Literal["pos", "online", "mobile"]
    is_card_present: bool
    is_cross_border: bool
    card_type: Literal["credit", "debit", "prepaid", "commercial", "corporate"]
    network_di_score: float = Field(ge=0, le=999)
    network_di_reason_code: str
    # A19 (gate 2): the one optional field. Absent or null is the online store path; set, the endpoint scores
    # with that recorded authorization's point-in-time features and an unresolved ref is an error.
    replay_ref: str | None = None

    @model_serializer(mode="wrap")
    def _omit_unset_replay_ref(self, handler):
        # Absent means the online store path; a plain request keeps gate 1's exact payload.
        data = handler(self)
        if data.get("replay_ref") in (None, ""):
            data.pop("replay_ref", None)
        return data


class SourceScore(_Strict):
    source: Source
    score: float = Field(ge=0, le=999)
    score_band: ScoreBand
    reason_code: str
    simulated: bool


class InhouseReason(_Strict):
    feature: str
    value: float
    contribution: float
    direction: Literal["raises_risk", "lowers_risk"]


class TimingMs(_Strict):
    feature_lookup: float
    model: float
    routing: float
    server_total: float


def _decode_json_string(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) else v


class ScoringResponse(_Strict):
    """One `predictions` entry."""

    authorization_id: int
    segment_code: str = Field(pattern=r"^T[123][POM][XD](TRV|GRO|DIG|RET)$")
    scores: list[SourceScore] = Field(min_length=4, max_length=4)
    inhouse_reasons: list[InhouseReason] = Field(max_length=5)
    inhouse_base_value: float
    inhouse_margin: float
    deciding_source: DecidingSource
    decline_threshold: float = Field(ge=0, le=999)
    review_threshold: float = Field(ge=0, le=999)
    recommendation: Recommendation
    rule_version_id: int
    routing_version: str
    model_version: str
    feature_set_hash: str
    feature_source: str
    feature_age_ms: int
    timing_ms: TimingMs
    disclaimer: str

    _decode_scores = field_validator("scores", "inhouse_reasons", "timing_ms", mode="before")(
        lambda v: _decode_json_string(v)
    )

    @field_validator("scores")
    @classmethod
    def _four_sources_simulated_flag(cls, v: list[SourceScore]) -> list[SourceScore]:
        if sorted(s.source for s in v) != sorted(SOURCES):
            raise ValueError(f"scores must carry exactly one of each source {SOURCES}")
        for s in v:
            if s.simulated != (s.source in VENDOR_SOURCES):
                raise ValueError(f"{s.source}: simulated must be {s.source in VENDOR_SOURCES}")
        return v


REQUEST_FIELDS: tuple[str, ...] = tuple(ScoringRequest.model_fields)


def as_replay(request: dict[str, Any]) -> dict[str, Any]:
    """A recorded authorization sent again (detail rescoring, the injector): `replay_ref` names itself and the
    recorded `request_timestamp` is kept, so the score equals batch (A19)."""
    return {**request, "replay_ref": str(request["authorization_id"])}
RESPONSE_FIELDS: tuple[str, ...] = tuple(ScoringResponse.model_fields)
