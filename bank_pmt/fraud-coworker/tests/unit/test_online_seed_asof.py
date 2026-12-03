"""Genie P1 and P2 (gate 1 PR #1 review): the online seed counts each card's latest authorization,
and the endpoint ages the new-device flag from the stored first-seen time at request time."""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.data.generator import routing as routing_seed
from src.features import definitions as D
from src.features.asof import card_state_asof
from src.serving.feature_provider import StaticFeatureProvider
from src.serving.scoring_model import ScoringService

REPO = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((REPO / "src" / "data" / "config" / "generator.yml").read_text())
S = int(pd.Timestamp("2026-10-13", tz="UTC").timestamp())  # the snapshot: the day after history ends
H, DAY = 3600, 86400


def recent(rows):
    return pd.DataFrame(rows, columns=["pan_record_id", "ts", "amount_requested", "merchant_category_code", "xb_travel"])


def test_seeded_txn_count_24h_counts_last_authorization():
    auths = recent([(1, S - 100, 50.0, "5411", 0),       # the latest authorization, 100 s before the snapshot
                    (1, S - 2 * H, 30.0, "4511", 1),
                    (1, S - 3 * DAY, 20.0, "5411", 1),
                    (1, S - 40 * DAY, 999.0, "5812", 1),  # outside every window
                    (2, S - 5 * DAY, 10.0, "5812", 0)])
    latest = pd.DataFrame({"pan_record_id": [1, 2], "last_ts": [S - 100, S - 5 * DAY],
                           "device_first_seen": [S - 2 * DAY, np.nan]})
    out = card_state_asof(auths, latest, S)
    one = out.loc[1]
    assert one["txn_count_24h"] == 2  # the latest authorization is counted (was 1 when seeded strictly before it)
    assert (one["txn_count_10m"], one["txn_count_1h"]) == (1, 1)
    assert one["amount_sum_24h"] == 80.0 and one["distinct_mcc_24h"] == 2
    assert one["xb_travel_count_30d"] == 2 and one["avg_amount_30d"] == (50.0 + 30.0 + 20.0) / 3
    assert one["seconds_since_last_txn"] == 100 and one["new_device_7d"] == 1
    two = out.loc[2]
    assert (two["txn_count_24h"], two["txn_count_10m"], two["amount_sum_24h"]) == (0, 0, 0.0)
    assert two["xb_travel_count_30d"] == 0 and two["avg_amount_30d"] == 10.0
    assert two["seconds_since_last_txn"] == 5 * DAY and two["new_device_7d"] == 0  # no device on the latest authorization


def test_window_edges_match_batch_convention():
    """Batch windows are rangeBetween(-window, -1) seconds: an authorization exactly 24 h before
    counts, one second more does not, and none at the snapshot second itself."""
    auths = recent([(1, S - DAY, 1.0, "5411", 0), (1, S - DAY - 1, 1.0, "5411", 0), (1, S, 1.0, "5411", 0)])
    latest = pd.DataFrame({"pan_record_id": [1], "last_ts": [S - DAY], "device_first_seen": [np.nan]})
    assert card_state_asof(auths, latest, S).loc[1, "txn_count_24h"] == 1


def test_card_without_recent_history_gets_default_counters():
    latest = pd.DataFrame({"pan_record_id": [7], "last_ts": [S - 60 * DAY], "device_first_seen": [S - 61 * DAY]})
    row = card_state_asof(recent([]), latest, S).loc[7]
    for c in ("txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "distinct_mcc_24h",
              "xb_travel_count_30d", "avg_amount_30d"):
        assert row[c] == D.DEFAULTS[c], c
    assert row["seconds_since_last_txn"] == 60 * DAY and row["new_device_7d"] == 0


def scored_flag(device_age_days, stored_flag):
    ts = pd.Timestamp("2026-10-20T12:00:00Z")
    card = pd.DataFrame({"pan_record_id": [11], **{c: [D.DEFAULTS[c]] for c in D.CARD_STATE}, "last_txn_ts": [ts - pd.Timedelta(hours=1)],
                         "device_first_seen_ts": [ts - pd.Timedelta(days=device_age_days)], "feature_ts": [ts - pd.Timedelta(days=7)],
                         "feature_source": ["batch_seed"]})
    card["new_device_7d"] = stored_flag  # the flag as of the seed, which the endpoint must not serve as is
    account = pd.DataFrame({"cardholder_account_id": [21], "tenure_days": [2000], "account_tier_ord": [2], "plaid_signal": [0.1],
                            "plaid_link_age_days": [300], "ews_signal": [0.1], "ews_account_age_days": [2000],
                            "signal_ts": [ts - pd.Timedelta(days=7)]})
    svc = ScoringService(provider=StaticFeatureProvider(card, account, routing_seed.online_rows(CFG)))
    req = pd.DataFrame({"pan_record_id": [11], "cardholder_account_id": [21], "request_timestamp": [ts.isoformat()],
                        "amount_requested": [120.0], "merchant_category_code": ["4511"], "payment_channel": ["online"],
                        "is_card_present": [False], "is_cross_border": [True]})
    X, _ = svc.features(req, svc.provider.lookup(req["pan_record_id"], req["cardholder_account_id"]))
    return int(X["new_device_7d"].iloc[0])


def test_new_device_flag_aged_at_request_time():
    assert scored_flag(6, stored_flag=1) == 1
    assert scored_flag(8, stored_flag=1) == 0  # seeded as new, a week later it has expired
    assert scored_flag(6, stored_flag=0) == 1  # follows the first-seen time, not the stored flag


def test_missing_card_keeps_default_flag():
    ts = pd.Timestamp("2026-10-20T12:00:00Z")
    empty_card = pd.DataFrame(columns=["pan_record_id", *D.CARD_STATE, "last_txn_ts", "device_first_seen_ts", "feature_ts",
                                       "feature_source"])
    account = pd.DataFrame({"cardholder_account_id": [21], "tenure_days": [2000], "account_tier_ord": [2], "plaid_signal": [0.1],
                            "plaid_link_age_days": [300], "ews_signal": [0.1], "ews_account_age_days": [2000], "signal_ts": [ts]})
    svc = ScoringService(provider=StaticFeatureProvider(empty_card, account, routing_seed.online_rows(CFG)))
    req = pd.DataFrame({"pan_record_id": [99], "cardholder_account_id": [21], "request_timestamp": [ts.isoformat()],
                        "amount_requested": [1.0], "merchant_category_code": ["5411"], "payment_channel": ["pos"],
                        "is_card_present": [True], "is_cross_border": [False]})
    X, meta = svc.features(req, svc.provider.lookup(req["pan_record_id"], req["cardholder_account_id"]))
    assert int(X["new_device_7d"].iloc[0]) == D.DEFAULTS["new_device_7d"] and meta["feature_source"][0] == "missing"


def ddl_columns(table):
    import re
    sql = (REPO / "src" / "schema" / "lakebase" / "online_store.sql").read_text()
    body = re.search(rf"CREATE TABLE IF NOT EXISTS {re.escape(table)} \((.*?)\n\);", sql, re.S).group(1)
    return [line.split()[0] for line in body.strip().splitlines()]


def test_seed_rows_match_card_features_ddl():
    from src.features.asof import CARD_ROW_COLS, online_card_rows
    assert CARD_ROW_COLS == ddl_columns("features.card_features")
    cards = pd.DataFrame({"pan_record_id": [1, 3], "tz_offset_h": [-5, 1]})  # card 3 has no history
    latest = pd.DataFrame({"pan_record_id": [1], "last_ts": [S - 100], "device_first_seen": [S - 2 * DAY]})
    rows = online_card_rows(cards, card_state_asof(recent([(1, S - 100, 5.0, "5411", 0)]), latest, S), S, "batch_seed")
    assert list(rows.columns) == CARD_ROW_COLS and rows.notna().sum()["feature_ts"] == 2
    one, none = rows.iloc[0], rows.iloc[1]
    assert one["txn_count_24h"] == 1 and one["last_txn_ts"] == pd.Timestamp(S - 100, unit="s")
    assert one["device_first_seen_ts"] == pd.Timestamp(S - 2 * DAY, unit="s") and one["feature_ts"] == pd.Timestamp(S, unit="s")
    assert pd.isna(none["last_txn_ts"]) and pd.isna(none["device_first_seen_ts"]) and none["tz_offset_h"] == 1
    assert all(none[c] == D.DEFAULTS[c] for c in D.CARD_STATE if c != "tz_offset_h")
