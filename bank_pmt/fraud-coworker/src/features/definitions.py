"""The model feature vector (FR-5): names, order, dtypes, encodings and defaults. The single
definition read by training features, batch scoring, the online store seed and the endpoint.

Features come from three places:
- CARD_STATE: point-in-time card history (velocity, 30-day averages, device age), computed
  on Spark for training and batch-seeded into Lakebase card_features for serving.
- ACCOUNT_STATE: per-account fields (tier, tenure inputs, simulated vendor inputs), Lakebase
  vendor_signals at serving.
- derived in `derive()` from the request plus the two states. Training (via mapInPandas)
  and the endpoint both call `derive()`, so request features cannot skew.

The network DI score is not a feature, so the in-house model cannot inherit its planted bias.
"""
import hashlib
import json

import numpy as np
import pandas as pd

from src.common import segments

FEATURES = [
    ("tenure_days", "int"), ("account_tier_ord", "int"), ("amount_requested", "float"), ("log_amount", "float"),
    ("mcc_group", "int"), ("payment_channel", "int"), ("is_card_present", "int"), ("is_cross_border", "int"),
    ("hour_of_day_local", "int"), ("txn_count_10m", "int"), ("txn_count_1h", "int"), ("txn_count_24h", "int"),
    ("amount_sum_24h", "float"), ("distinct_mcc_24h", "int"), ("xb_travel_count_30d", "int"),
    ("avg_amount_30d", "float"), ("amount_to_avg_30d", "float"), ("seconds_since_last_txn", "float"),
    ("new_device_7d", "int"), ("plaid_signal", "float"), ("ews_signal", "float"),
]
FEATURE_NAMES = [n for n, _ in FEATURES]
# The issuer model is trained on the issuer's own first-party features only. The vendor signals stay in the
# feature vector because the endpoint recomputes the consortium and bureau scores from them, but the demo
# compares sources, so it does not blend them into the issuer model (realism pass, Spencer 2026-10-20).
MODEL_EXCLUDE = ("plaid_signal", "ews_signal")
MODEL_FEATURE_NAMES = [n for n in FEATURE_NAMES if n not in MODEL_EXCLUDE]

ENCODINGS = {
    "mcc_group": {g: i for i, g in enumerate(segments.MCC_GROUPS)},
    "payment_channel": {c: i for i, c in enumerate(segments.CHANNELS)},
    "account_tier_ord": {"standard": 0, "gold": 1, "platinum": 2, "enterprise": 3},
}
# cardholder_profile.time_zone -> UTC offset in hours (the generator's zones; fixed offsets, no DST).
TZ_OFFSET_H = {"EST": -5, "CST": -6, "PST": -8, "CET": 1, "GMT": 0}

CARD_STATE = ["txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "distinct_mcc_24h",
              "xb_travel_count_30d", "avg_amount_30d", "seconds_since_last_txn", "new_device_7d", "tz_offset_h"]
ACCOUNT_STATE = ["tenure_days", "account_tier_ord", "plaid_signal", "ews_signal"]
# Values for a card or account with no history (and for feature_source = 'missing' at serving).
DEFAULTS = {"txn_count_10m": 0, "txn_count_1h": 0, "txn_count_24h": 0, "amount_sum_24h": 0.0, "distinct_mcc_24h": 0,
            "xb_travel_count_30d": 0, "avg_amount_30d": 0.0, "seconds_since_last_txn": 1.0e7, "new_device_7d": 0,
            "tz_offset_h": 0, "tenure_days": 0, "account_tier_ord": 0, "plaid_signal": 0.0, "ews_signal": 0.0}
NEW_DEVICE_WINDOW_S = 7 * 86400


def feature_set_hash():
    """Hash of the feature vector definition, written to score_event.feature_set_hash."""
    spec = json.dumps({"features": FEATURES, "model_features": MODEL_FEATURE_NAMES, "encodings": ENCODINGS,
                       "defaults": DEFAULTS, "tz": TZ_OFFSET_H}, sort_keys=True)
    return "fs-" + hashlib.sha256(spec.encode()).hexdigest()[:16]


def derive(df):
    """Model matrix (FEATURE_NAMES order, float64) from a frame holding the request fields
    (amount_requested, merchant_category_code, payment_channel, is_card_present, is_cross_border,
    request_timestamp as UTC datetime64) plus CARD_STATE and ACCOUNT_STATE columns."""
    # Columns are built as numpy arrays and framed once: per-column DataFrame assignment
    # dominates the single-record serving path (T1).
    col = lambda name: df[name].to_numpy()  # noqa: E731
    amount = df["amount_requested"].to_numpy(float)
    avg = df["avg_amount_30d"].to_numpy(float)
    mcc_enc, ch_enc = ENCODINGS["mcc_group"], ENCODINGS["payment_channel"]
    hour_utc = pd.to_datetime(df["request_timestamp"]).dt.hour.to_numpy()
    out = {
        "tenure_days": col("tenure_days"),
        "account_tier_ord": col("account_tier_ord"),
        "amount_requested": amount,
        "log_amount": np.log1p(amount),
        "mcc_group": np.array([mcc_enc[segments.mcc_group(m)] for m in col("merchant_category_code")], dtype=float),
        "payment_channel": np.array([ch_enc.get(c, np.nan) for c in col("payment_channel")], dtype=float),
        "is_card_present": col("is_card_present").astype(int),
        "is_cross_border": col("is_cross_border").astype(int),
        "hour_of_day_local": (hour_utc + df["tz_offset_h"].to_numpy().astype(int)) % 24,
    }
    for name in ("txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "distinct_mcc_24h",
                 "xb_travel_count_30d", "avg_amount_30d", "seconds_since_last_txn", "new_device_7d"):
        out[name] = col(name)
    out["amount_to_avg_30d"] = np.where(avg > 0, amount / np.maximum(avg, 1.0), 0.0)
    out["plaid_signal"] = col("plaid_signal")
    out["ews_signal"] = col("ews_signal")
    return pd.DataFrame({n: np.asarray(out[n], dtype=np.float64) for n in FEATURE_NAMES}, index=df.index)


def decode(name, value):
    """Human-readable value for a reason (encoded categoricals back to labels)."""
    if name in ENCODINGS:
        inv = {v: k for k, v in ENCODINGS[name].items()}
        return inv.get(int(value), str(value))
    return float(value)
