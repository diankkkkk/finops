"""Segment assignment (FR-3). The single definition, imported by the generator, training,
batch scoring and the scoring endpoint. `segment_code_sql` renders the same rules as a
Spark SQL expression for views and Spark jobs, built from the same constants.

Code shape: T{tenure}{channel}{X|D}{mcc group}, e.g. T3OXTRV. Seven characters, matches
the upstream segment_code rule ^[A-Z0-9]{3,10}$. Tenure is measured at request time
from cardholder_account.open_date.
"""
import itertools
import json

TENURE_BANDS = [("T1", "<1y", 0, 365), ("T2", "1-5y", 365, 1826), ("T3", "5y+", 1826, None)]
CHANNELS = {"pos": "P", "online": "O", "mobile": "M"}
CROSS_BORDER = {True: "X", False: "D"}
MCC_GROUPS = ["TRV", "GRO", "DIG", "RET"]
MCC_GROUP_NAMES = {"TRV": "travel", "GRO": "grocery", "DIG": "digital goods", "RET": "general retail"}

# Inclusive MCC ranges per group; anything else is general retail.
MCC_RANGES = {
    "TRV": [(3000, 3299), (3501, 3999), (4411, 4411), (4511, 4511), (4722, 4722), (7011, 7011)],
    "GRO": [(5411, 5411), (5422, 5422), (5441, 5441), (5451, 5451)],
    "DIG": [(5815, 5818)],
}

# Long-tenure cross-border travel, all three channels (Spencer 2026-10-21). On the gate 1 test window the issuer
# model wins card-present travel too (T3PXTRV, 2.33% false declines at 80% catch); the only segment another
# source wins is T1ODRET (Bureau). The 10/20 two-segment narrowing came from a proxy window and is reverted.
HERO_SEGMENTS = ("T3PXTRV", "T3OXTRV", "T3MXTRV")
HERO_TIERS = ("platinum", "enterprise")
FALLBACK_CODE = "FALLBACK"

# Teams by segment (coworker parity, Spencer 2026-11-13): the cross-border desk owns X segments, the domestic desk D
# segments. The hero cohort (HERO rows, and the three hero segments) is cross-border. FALLBACK belongs to no team.
TEAMS = ("cross_border", "domestic")
TEAM_LETTER = {"cross_border": "X", "domestic": "D"}
HERO_CODE = "HERO"
CRITERIA_VERSION = "v1"


def tenure_band(tenure_days):
    for code, _, lo, hi in TENURE_BANDS:
        if tenure_days >= lo and (hi is None or tenure_days < hi):
            return code
    raise ValueError(f"negative tenure: {tenure_days}")


def mcc_group(mcc):
    m = int(mcc)
    for group, ranges in MCC_RANGES.items():
        if any(lo <= m <= hi for lo, hi in ranges):
            return group
    return "RET"


def segment_code(tenure_days, payment_channel, is_cross_border, mcc):
    return f"{tenure_band(tenure_days)}{CHANNELS[payment_channel]}{CROSS_BORDER[bool(is_cross_border)]}{mcc_group(mcc)}"


def team_of(code):
    """The team that owns a segment code: cross_border (X), domestic (D), cross_border for HERO, None for FALLBACK."""
    if code == HERO_CODE:
        return "cross_border"
    if not code or code == FALLBACK_CODE or len(code) < 4:
        return None
    return next((t for t, letter in TEAM_LETTER.items() if code[3] == letter), None)


def team_of_segments(codes):
    """The one team that owns every code, or None when they span teams (or include FALLBACK)."""
    teams = {team_of(c) for c in codes}
    return next(iter(teams)) if len(teams) == 1 and None not in teams else None


def is_hero(segment, account_tier):
    return segment in HERO_SEGMENTS and account_tier in HERO_TIERS


def all_segments():
    """The 72 segment codes in a stable order (tenure, channel, cross-border, MCC group)."""
    return [f"{t[0]}{c}{x}{g}" for t, c, x, g in itertools.product(
        TENURE_BANDS, CHANNELS.values(), ("X", "D"), MCC_GROUPS)]


def describe(code):
    """Name, description and criteria JSON for one segment code (cardholder.segment row)."""
    band = next(b for b in TENURE_BANDS if b[0] == code[:2])
    channel = next(k for k, v in CHANNELS.items() if v == code[2])
    xb = code[3] == "X"
    group = code[4:]
    name = f"{band[1]} {channel} {'cross-border' if xb else 'domestic'} {MCC_GROUP_NAMES[group]}"
    criteria = {"tenure_band": band[1], "tenure_days_min": band[2], "tenure_days_max_exclusive": band[3],
                "payment_channel": channel, "is_cross_border": xb, "mcc_group": MCC_GROUP_NAMES[group],
                "mcc_ranges": MCC_RANGES.get(group, "not in travel, grocery or digital goods ranges")}
    return name, f"Authorizations by {name} cardholders. Assigned per authorization.", json.dumps(criteria, sort_keys=True)


def mcc_group_sql(mcc_col):
    m = f"CAST({mcc_col} AS INT)"
    whens = []
    for group, ranges in MCC_RANGES.items():
        cond = " OR ".join(f"{m} BETWEEN {lo} AND {hi}" for lo, hi in ranges)
        whens.append(f"WHEN {cond} THEN '{group}'")
    return f"CASE {' '.join(whens)} ELSE 'RET' END"


def tenure_band_sql(tenure_days_col):
    whens = " ".join(f"WHEN {tenure_days_col} < {hi} THEN '{code}'" for code, _, _, hi in TENURE_BANDS if hi)
    return f"CASE {whens} ELSE '{TENURE_BANDS[-1][0]}' END"


def segment_code_sql(tenure_days_col, channel_col, cross_border_col, mcc_col):
    ch = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in CHANNELS.items())
    return (f"concat({tenure_band_sql(tenure_days_col)}, CASE {channel_col} {ch} END, "
            f"CASE WHEN {cross_border_col} THEN 'X' ELSE 'D' END, {mcc_group_sql(mcc_col)})")


def is_hero_sql(segment_col, tier_col):
    segs = ", ".join(f"'{s}'" for s in HERO_SEGMENTS)
    tiers = ", ".join(f"'{t}'" for t in HERO_TIERS)
    return f"({segment_col} IN ({segs}) AND {tier_col} IN ({tiers}))"
