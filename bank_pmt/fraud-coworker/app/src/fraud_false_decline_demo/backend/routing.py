"""Segment and routing semantics, ported from gate 1 (`src/common/segments.py`, `src/common/routing.py`)
as plain Python so the app ships without numpy. The mock scores with these; the live endpoint applies the
same rules server-side, so a mock decision and a live decision for the same inputs agree.
"""

from __future__ import annotations

from itertools import product
from typing import Any

NETWORK_RULES = "network_di_rules"
AUTH_STATUS = {"decline": "declined", "review": "referral", "approve": "approved"}
RESPONSE_CODE = {"decline": "59", "review": "01", "approve": "00"}

TENURE_BANDS = (("T1", 0, 365), ("T2", 365, 1826), ("T3", 1826, None))
CHANNELS = {"pos": "P", "online": "O", "mobile": "M"}
MCC_GROUPS = ("TRV", "GRO", "DIG", "RET")
MCC_GROUP_NAMES = {"TRV": "travel", "GRO": "grocery", "DIG": "digital goods", "RET": "general retail"}
_MCC_RANGES = {
    "TRV": ((3000, 3299), (3501, 3999), (4411, 4411), (4511, 4511), (4722, 4722), (7011, 7011)),
    "GRO": ((5411, 5411), (5422, 5422), (5441, 5441), (5451, 5451)),
    "DIG": ((5815, 5818),),
}
HERO_SEGMENTS = ("T3PXTRV", "T3OXTRV", "T3MXTRV")  # long-tenure cross-border travel, all channels (2026-10-21)
# Gate 1 source matrix (src/gates/t4_offline_eval.py MATRIX_CATCH): every source is held to this fraud catch per
# segment, threshold chosen on validation. Each T4 run records it as fraud_ops.gate_run metrics.matrix_catch.
MATRIX_CATCH = 0.80
HERO_TIERS = ("platinum", "enterprise")
BANDS = ((300.0, "low"), (600.0, "medium"), (800.0, "high"))


def mcc_group(mcc: str | int) -> str:
    m = int(mcc)
    for group, ranges in _MCC_RANGES.items():
        if any(lo <= m <= hi for lo, hi in ranges):
            return group
    return "RET"


def tenure_band(tenure_days: float) -> str:
    for code, _, hi in TENURE_BANDS:
        if hi is None or tenure_days < hi:
            return code
    return TENURE_BANDS[-1][0]


def segment_code(tenure_days: float, payment_channel: str, is_cross_border: bool, mcc: str | int) -> str:
    return f"{tenure_band(tenure_days)}{CHANNELS[payment_channel]}{'X' if is_cross_border else 'D'}{mcc_group(mcc)}"


ALL_SEGMENTS: tuple[str, ...] = tuple(
    f"{t}{c}{x}{g}" for t, c, x, g in product(("T1", "T2", "T3"), CHANNELS.values(), ("X", "D"), MCC_GROUPS)
)


def is_hero_cohort(segment: str, account_tier: str) -> bool:
    return segment in HERO_SEGMENTS and account_tier in HERO_TIERS


def score_band(score: float) -> str:
    for hi, name in BANDS:
        if score < hi:
            return name
    return "critical"


def rule_matches(rule: dict[str, Any], req: dict[str, Any]) -> bool:
    when = rule["when"]
    group = mcc_group(req["merchant_category_code"])
    checks = (
        ("amount_gte", lambda v: req["amount_requested"] >= v),
        ("is_card_present", lambda v: req["is_card_present"] == v),
        ("is_cross_border", lambda v: req["is_cross_border"] == v),
        ("payment_channel_in", lambda v: req["payment_channel"] in v),
        ("mcc_group_in", lambda v: group in v),
    )
    return all(test(when[key]) for key, test in checks if key in when)


def recommend(score: float, decline_threshold: float, review_threshold: float) -> str:
    if score >= decline_threshold:
        return "decline"
    if score >= review_threshold:
        return "review"
    return "approve"


def rules_fired(row: dict[str, Any], req: dict[str, Any]) -> list[str]:
    """Names of the static rules that add points to the network score under this routing row."""
    if row["deciding_source"] != NETWORK_RULES:
        return []
    return [r["name"] for r in row["static_rules"] if rule_matches(r, req)]


def decide(row: dict[str, Any], scores: dict[str, float], req: dict[str, Any]) -> tuple[float, str]:
    """(deciding score, recommendation) for one active routing row."""
    if row["deciding_source"] == NETWORK_RULES:
        points = sum(r["points"] for r in row["static_rules"] if rule_matches(r, req))
        s = round(min(scores["network_di"] + points, 999.0), 2)
    else:
        s = scores[row["deciding_source"]]
    return s, recommend(s, row["decline_threshold"], row["review_threshold"])
