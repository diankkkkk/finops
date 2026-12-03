"""A19: a request with replay_ref scores with the point-in-time features of that recorded authorization
(features.replay_features), whatever the card's online row says now, and reproduces the batch issuer score
within 1e-6. A replay_ref that cannot be served as is raises; it never falls back to the online row."""
import json

import numpy as np
import pandas as pd
import pytest
import xgboost as xgb

from src.data.generator import routing as routing_seed
from src.features.sync_replay_features import replay_table_rows
from src.features import definitions as D
from src.serving import contract
from src.serving.feature_provider import REPLAY_COLS, ReplayNotFound, StaticFeatureProvider
from src.serving.scoring_model import ScoringService
from tests.unit.test_scoring_model import CFG, FIX, REPO, load

pytestmark = pytest.mark.skipif(not (FIX / "requests.csv").exists(), reason="run scripts/make_scoring_fixture.py first")


@pytest.fixture(scope="module")
def df():
    meta = json.loads((FIX / "meta.json").read_text())
    if str(meta.get("booster", "")).startswith("stand-in"):
        pytest.skip("parity needs the champion fixture: run scripts/make_scoring_fixture.py after the retrain")
    return load()


def replay_rows(df):
    """features.replay_features rows for the fixture, through the sync job's own row builder."""
    ts = pd.to_datetime(df["request_timestamp"], utc=True)
    extract = pd.DataFrame({
        "authorization_id": df["authorization_id"], "pan_record_id": df["pan_record_id"],
        "cardholder_account_id": df["cardholder_account_id"], "request_timestamp": ts.dt.tz_localize(None),  # naive UTC, as Spark
        **{c: df[c].astype(float) for c in D.CARD_STATE if c != "tz_offset_h"},
        "tenure_days": df["tenure_days"].astype(float), "account_tier_ord": df["account_tier_ord"].astype(float),
        "plaid_signal": df["plaid_signal"], "ews_signal": df["ews_signal"], "feature_set_hash": D.feature_set_hash(),
        "tz_offset_h": ((df["hour_of_day_local"].astype(int) - ts.dt.hour + 12) % 24) - 12,
        "plaid_link_age_days": df["plaid_link_age_days"]})
    return replay_table_rows(extract)


def test_replay_rows_match_ddl(df):
    import re
    sql = (REPO / "src" / "schema" / "lakebase" / "replay_features.sql").read_text()
    body = re.search(r"CREATE TABLE IF NOT EXISTS features\.replay_features \((.*?)\n\);", sql, re.DOTALL).group(1)
    assert REPLAY_COLS == [line.split()[0] for line in body.strip().splitlines()]
    rows = replay_rows(df.head(5))
    assert list(rows.columns) == REPLAY_COLS and rows["authorization_id"].is_unique
    assert (rows["ews_account_age_days"] == rows["tenure_days"]).all() and rows["tenure_days"].dtype == "int64"


def garbage_online(df):
    """Online rows that are nothing like the history: busy cards on a brand-new device, odd accounts."""
    ts = pd.to_datetime(df["request_timestamp"], utc=True)
    card = pd.DataFrame({"pan_record_id": df["pan_record_id"], "txn_count_10m": 9, "txn_count_1h": 30, "txn_count_24h": 80,
                         "amount_sum_24h": 25000.0, "distinct_mcc_24h": 12, "xb_travel_count_30d": 40, "avg_amount_30d": 3.0,
                         "seconds_since_last_txn": 5.0, "new_device_7d": 1, "tz_offset_h": 7,
                         "last_txn_ts": ts - pd.Timedelta(seconds=5), "device_first_seen_ts": ts - pd.Timedelta(hours=1),
                         "feature_ts": ts, "feature_source": "batch_seed"})
    account = pd.DataFrame({"cardholder_account_id": df["cardholder_account_id"], "tenure_days": 3, "account_tier_ord": 0,
                            "plaid_signal": 0.9, "plaid_link_age_days": 1, "ews_signal": 0.9, "ews_account_age_days": 3,
                            "signal_ts": ts.dt.floor("D")})
    return card, account


def service(df, replay=None):
    card, account = garbage_online(df)
    booster = xgb.Booster()
    booster.load_model(str(FIX / "booster.json"))
    meta = json.loads((FIX / "meta.json").read_text())
    provider = StaticFeatureProvider(card, account, routing_seed.online_rows(CFG), replay if replay is not None else replay_rows(df))
    return ScoringService(provider=provider, booster=booster, model_version=meta["model_version"])


def issuer(rec):
    return next(s["score"] for s in contract.decode(rec)["scores"] if s["source"] == "issuer_inhouse")


def requests(df, refs=True):
    req = df[contract.REQUEST_FIELDS].copy()
    if refs:
        req[contract.REPLAY_REF] = df["authorization_id"].astype(str)
    return req


def test_replay_reproduces_batch_scores_despite_online_state(df):
    svc = service(df)
    out = svc.predict(None, requests(df))
    for rec, (_, row) in zip(out, df.iterrows()):
        rec = contract.decode(rec)
        assert list(rec) == contract.RESPONSE_FIELDS and rec["authorization_id"] == row["authorization_id"]
        assert abs(issuer(rec) - row["inhouse_score"]) <= 1e-6, rec["authorization_id"]
        scores = {s["source"]: s["score"] for s in rec["scores"]}
        assert abs(scores["plaid"] - row["plaid_score"]) <= 1e-6 and abs(scores["ews"] - row["ews_score"]) <= 1e-6
        assert rec["feature_source"] == "replay" and rec["feature_age_ms"] == 0
    # not vacuous: the same requests without replay_ref score off the garbage online rows
    online = svc.predict(None, requests(df, refs=False))
    off = sum(abs(issuer(r) - s) > 1e-6 for r, s in zip(online, df["inhouse_score"]))
    assert off >= 0.9 * len(df), off


def test_replay_is_not_aged_when_sent_later(df):
    """Sent a week later at the same hour, a replay still scores as it did in history: tenure, the gap since
    the last transaction and the new-device flag are as of the recorded authorization."""
    req = requests(df)
    req["request_timestamp"] = (pd.to_datetime(req["request_timestamp"], utc=True) + pd.Timedelta(days=7)).dt.strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    out = service(df).predict(None, req)
    worst = max(abs(issuer(r) - s) for r, s in zip(out, df["inhouse_score"]))
    assert worst <= 1e-6, worst


def test_mixed_batch_keeps_request_order(df):
    sub = df.head(40).reset_index(drop=True)
    req = requests(sub)
    req.loc[req.index % 2 == 1, contract.REPLAY_REF] = None  # odd rows score off the online store
    out = service(sub).predict(None, req)
    assert [contract.decode(r)["authorization_id"] for r in out] == sub["authorization_id"].tolist()
    src = [contract.decode(r)["feature_source"] for r in out]
    assert src == ["replay" if i % 2 == 0 else "batch_seed" for i in range(len(sub))]
    assert all(abs(issuer(out[i]) - sub["inhouse_score"][i]) <= 1e-6 for i in range(0, len(sub), 2))


@pytest.mark.parametrize("case", ["unknown_id", "other_card", "other_account", "stale_feature_set", "not_an_id"])
def test_unservable_replay_ref_raises(df, case):
    sub = df.head(3).reset_index(drop=True)
    rows, req = replay_rows(sub), requests(sub)
    if case == "unknown_id":
        req.loc[1, contract.REPLAY_REF] = "1"
    elif case == "other_card":
        rows.loc[1, "pan_record_id"] = rows.loc[1, "pan_record_id"] + 1
    elif case == "other_account":
        rows.loc[1, "cardholder_account_id"] = rows.loc[1, "cardholder_account_id"] + 1
    elif case == "stale_feature_set":
        rows.loc[1, "feature_set_hash"] = "fs-0000000000000000"
    else:
        req.loc[1, contract.REPLAY_REF] = "auth-x"
    with pytest.raises(ReplayNotFound):
        service(sub, replay=rows).predict(None, req)


def test_requests_without_replay_ref_are_unchanged(df):
    """No replay_ref (column absent, None, NaN or blank) is the online path, exactly as before A19."""
    sub = df.head(4).reset_index(drop=True)
    svc = service(sub)
    base = [issuer(r) for r in svc.predict(None, requests(sub, refs=False))]
    for blank in (None, np.nan, ""):
        req = requests(sub, refs=False)
        req[contract.REPLAY_REF] = blank
        out = svc.predict(None, req)
        assert [issuer(r) for r in out] == base and {contract.decode(r)["feature_source"] for r in out} == {"batch_seed"}
