"""Card state as of a point in time, for the online store seed (Genie P1, P2).

`card_state_asof(recent, latest, at)` returns each card's CARD_STATE as the batch features
(build_training_features.card_state) would compute it for an authorization at `at`: every window
holds the authorizations with ts in [at - window, at - 1], so the card's latest authorization is
counted. The seed used to take the point-in-time row of the latest authorization itself, which
is strictly before it and so left that authorization out of every counter.

Times are unix seconds (UTC). Cards with no authorization in the 30-day window get the
definitions.DEFAULTS counters; `latest` still sets their last-transaction gap and device age.
"""
import numpy as np
import pandas as pd

from src.features import definitions as D

WINDOWS_S = {"10m": 600, "1h": 3600, "24h": 86400, "30d": 30 * 86400}
RECENT_COLS = ["pan_record_id", "ts", "amount_requested", "merchant_category_code", "xb_travel"]
LATEST_COLS = ["pan_record_id", "last_ts", "device_first_seen"]
OUT_COLS = [c for c in D.CARD_STATE if c != "tz_offset_h"] + ["last_ts", "device_first_seen"]
CARD_ROW_COLS = ["pan_record_id", *D.CARD_STATE, "last_txn_ts", "device_first_seen_ts", "feature_ts", "feature_source"]


def card_state_asof(recent, latest, at):
    """recent: RECENT_COLS, the authorizations with ts in [at - 30d, at - 1] (more is filtered here).
    latest: LATEST_COLS, one row per card with authorization history: the time of its latest
    authorization and when that authorization's device was first seen on the card (NaN: no device).
    Returns OUT_COLS indexed by pan_record_id, one row per card in `latest`."""
    at = int(at)
    r = recent[(recent["ts"] >= at - WINDOWS_S["30d"]) & (recent["ts"] <= at - 1)]
    age = at - r["ts"]
    within = {k: age <= s for k, s in WINDOWS_S.items()}
    g = r.assign(**{f"in_{k}": m.astype(int) for k, m in within.items()},
                 amount_24h=r["amount_requested"].where(within["24h"], 0.0),
                 mcc_24h=r["merchant_category_code"].where(within["24h"])).groupby("pan_record_id")
    agg = pd.DataFrame({
        "txn_count_10m": g["in_10m"].sum(), "txn_count_1h": g["in_1h"].sum(), "txn_count_24h": g["in_24h"].sum(),
        "amount_sum_24h": g["amount_24h"].sum(), "distinct_mcc_24h": g["mcc_24h"].nunique(),
        "xb_travel_count_30d": g["xb_travel"].sum(), "avg_amount_30d": g["amount_requested"].mean(),
    })
    lt = latest.set_index("pan_record_id")[["last_ts", "device_first_seen"]]
    out = agg.reindex(lt.index)
    for c in agg.columns:
        out[c] = out[c].fillna(D.DEFAULTS[c])
    out["seconds_since_last_txn"] = (at - lt["last_ts"]).astype(float).fillna(D.DEFAULTS["seconds_since_last_txn"])
    first = lt["device_first_seen"]
    out["new_device_7d"] = np.where(first.notna() & ((at - first) < D.NEW_DEVICE_WINDOW_S), 1, 0)
    out["last_ts"], out["device_first_seen"] = lt["last_ts"], first
    return out[OUT_COLS]


def new_device_flag(request_ts, device_first_seen_ts):
    """new_device_7d at request time from the stored first-seen time of the card's device (Genie P2):
    1 while the device is under NEW_DEVICE_WINDOW_S old, else 0; no device (NaT) is 0, as in batch."""
    utc = lambda v: pd.to_datetime(pd.Series(v), utc=True).reset_index(drop=True)  # noqa: E731
    age = (utc(request_ts) - utc(device_first_seen_ts)).dt.total_seconds()
    return np.where(age.notna().to_numpy() & (age.to_numpy() < D.NEW_DEVICE_WINDOW_S), 1, 0)


def online_card_rows(cards, state, at, feature_source):
    """features.card_features rows (CARD_ROW_COLS order): cards (pan_record_id, tz_offset_h) left-joined
    to card_state_asof output, DEFAULTS for cards with no history, timestamps as naive UTC."""
    out = cards.join(state, on="pan_record_id")
    for c in D.CARD_STATE:
        if c != "tz_offset_h":
            out[c] = out[c].fillna(D.DEFAULTS[c])
    as_ts = lambda v: pd.to_datetime(v, unit="s")  # noqa: E731  naive UTC, like Spark timestamps under SET TIME ZONE 'UTC'
    out["last_txn_ts"], out["device_first_seen_ts"] = as_ts(out["last_ts"]), as_ts(out["device_first_seen"])
    out["feature_ts"], out["feature_source"] = as_ts(at), feature_source
    return out[CARD_ROW_COLS]
