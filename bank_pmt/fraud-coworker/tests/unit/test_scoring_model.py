"""AC-13: with StaticFeatureProvider loaded with the features of 500 test-window authorizations,
scoring_model.predict reproduces the batch issuer_inhouse score within 1e-6, and the response
matches the Interface field list exactly. Fixture: scripts/make_scoring_fixture.py.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xgboost as xgb
import yaml

from src.data.generator import routing as routing_seed
from src.features import definitions as D
from src.serving import contract
from src.serving.feature_provider import StaticFeatureProvider
from src.serving.scoring_model import ScoringService

REPO = Path(__file__).resolve().parents[2]
FIX = REPO / "tests" / "fixtures" / "scoring"
CFG = yaml.safe_load((REPO / "src" / "data" / "config" / "generator.yml").read_text())
pytestmark = pytest.mark.skipif(not (FIX / "requests.csv").exists(), reason="run scripts/make_scoring_fixture.py first")


def load():
    df = pd.read_csv(FIX / "requests.csv", dtype={"merchant_category_code": str, "inhouse_model_version": str})
    for b in ("is_card_present", "is_cross_border"):
        df[b] = df[b].astype(str).str.lower() == "true"
    return df


def provider(df):
    ts = pd.to_datetime(df["request_timestamp"], utc=True)
    tz = ((df["hour_of_day_local"].astype(int) - ts.dt.hour + 12) % 24) - 12
    default_gap = df["seconds_since_last_txn"] >= D.DEFAULTS["seconds_since_last_txn"]
    card = pd.DataFrame({"pan_record_id": df["pan_record_id"], **{c: df[c] for c in D.CARD_STATE if c != "tz_offset_h"},
                         "tz_offset_h": tz,
                         "last_txn_ts": (ts - pd.to_timedelta(df["seconds_since_last_txn"], unit="s")).where(~default_gap),
                         # the batch flag as a first-seen time: same day if new, 30 days back if not (Genie P2)
                         "device_first_seen_ts": ts - pd.to_timedelta(np.where(df["new_device_7d"] == 1, 0, 30), unit="D"),
                         "feature_ts": ts, "feature_source": "batch_seed"})
    day = ts.dt.floor("D")
    account = pd.DataFrame({"cardholder_account_id": df["cardholder_account_id"], "tenure_days": df["tenure_days"],
                            "account_tier_ord": df["account_tier_ord"], "plaid_signal": df["plaid_signal"],
                            "plaid_link_age_days": df["plaid_link_age_days"], "ews_signal": df["ews_signal"],
                            "ews_account_age_days": df["tenure_days"], "signal_ts": day})
    return StaticFeatureProvider(card, account, routing_seed.online_rows(CFG))


def service(df):
    booster = xgb.Booster()
    booster.load_model(str(FIX / "booster.json"))
    meta = json.loads((FIX / "meta.json").read_text())
    return ScoringService(provider=provider(df), booster=booster, model_version=meta["model_version"])


def test_serving_matches_batch_and_contract():
    meta = json.loads((FIX / "meta.json").read_text())
    if str(meta.get("booster", "")).startswith("stand-in"):
        pytest.skip("serving-vs-batch parity needs the champion fixture: run scripts/make_scoring_fixture.py after the retrain")
    df = load()
    assert len(df) == 500
    svc = service(df)
    out = svc.predict(None, df[contract.REQUEST_FIELDS].copy())
    assert len(out) == len(df)
    status = {"declined": "decline", "referral": "review", "approved": "approve"}
    for rec, (_, row) in zip(out, df.iterrows()):
        rec = contract.decode(rec)
        assert list(rec) == contract.RESPONSE_FIELDS
        assert rec["authorization_id"] == row["authorization_id"]
        scores = {s["source"]: s for s in rec["scores"]}
        assert [s["source"] for s in rec["scores"]] == list(contract.SOURCES)
        assert {s for s, v in scores.items() if v["simulated"]} == set(contract.SIMULATED_SOURCES)
        assert all(set(s) == {n for n, _ in contract.SCORE} for s in rec["scores"])
        assert abs(scores["issuer_inhouse"]["score"] - row["inhouse_score"]) <= 1e-6, rec["authorization_id"]
        assert scores["issuer_inhouse"]["reason_code"] == row["inhouse_reason_code"]
        assert abs(scores["plaid"]["score"] - row["plaid_score"]) <= 1e-6
        assert abs(scores["ews"]["score"] - row["ews_score"]) <= 1e-6
        assert rec["segment_code"] == row["segment_code"]
        assert rec["recommendation"] == status[row["auth_status"]]  # routing v1 on the same network score
        assert rec["model_version"] == row["inhouse_model_version"]
        assert len(rec["inhouse_reasons"]) == 5
        assert all(set(r) == {n for n, _ in contract.REASON} and r["feature"] in D.MODEL_FEATURE_NAMES
                   and r["direction"] in contract.DIRECTIONS for r in rec["inhouse_reasons"])
        assert rec["feature_source"] == "batch_seed" and rec["feature_age_ms"] == 0
        assert rec["routing_version"] == "1" and rec["deciding_source"] == "network_di_rules"
        assert set(rec["timing_ms"]) == {n for n, _ in contract.TIMING}
        assert rec["disclaimer"] == contract.DISCLAIMER


def test_missing_card_scores_with_defaults():
    df = load().head(3)
    svc = service(df)
    req = df[contract.REQUEST_FIELDS].copy()
    req.loc[0, "pan_record_id"] = 999_999_999
    out = svc.predict(None, req)
    assert out[0]["feature_source"] == "missing" and out[1]["feature_source"] == "batch_seed"
    assert len(out[0]["scores"]) == 4 and len(out[0]["inhouse_reasons"]) == 5


def test_json_string_shape_round_trips():
    df = load().head(2)
    rec = service(df).predict(None, df[contract.REQUEST_FIELDS].copy())[0]
    enc = contract.encode(rec, nested=False)
    assert all(isinstance(enc[k], str) for k in contract.JSON_STRING_FIELDS)
    assert contract.decode(enc) == rec
    sig = contract.signature()
    assert [c.name for c in sig.outputs.inputs] == contract.RESPONSE_FIELDS
    assert [c.name for c in sig.inputs.inputs if c.required] == contract.REQUEST_FIELDS
    assert [c.name for c in sig.inputs.inputs if not c.required] == [contract.REPLAY_REF]  # A19, optional


def test_explain_full_param_adds_additive_contributions():
    """AC-18 support: params explain=full adds the full TreeSHAP vector; base + sum == margin."""
    df = load().head(20)
    out = service(df).predict(None, df[contract.REQUEST_FIELDS].copy(), params={contract.EXPLAIN_PARAM: contract.EXPLAIN_FULL})
    for rec in out:
        assert list(rec) == contract.RESPONSE_FIELDS + [contract.FULL_CONTRIBUTIONS]
        full = rec[contract.FULL_CONTRIBUTIONS]
        assert [c["feature"] for c in full] == D.MODEL_FEATURE_NAMES
        assert abs(rec["inhouse_base_value"] + sum(c["contribution"] for c in full) - rec["inhouse_margin"]) <= 1e-3
        top = sorted(full, key=lambda c: -abs(c["contribution"]))[:5]
        assert [r["feature"] for r in rec["inhouse_reasons"]] == [c["feature"] for c in top]
    sig = contract.signature()
    assert sig.params.to_dict()[0]["name"] == contract.EXPLAIN_PARAM


def test_t2_check_counts_planted_missing_reasons(monkeypatch):
    """T2 check logic on local predictions: clean batch passes, drop_reasons hits every 10th record."""
    from src.gates import t2_explain_check as T2
    df = load().head(50)
    svc = service(df)
    full = {contract.EXPLAIN_PARAM: contract.EXPLAIN_FULL}
    c = T2.check_records(svc.predict(None, df[contract.REQUEST_FIELDS].copy(), params=full))
    c["http_errors"] = 0
    assert T2.passed(c, 50), c
    monkeypatch.setenv("FRAUD_DEMO_PLANT", "drop_reasons")
    c = T2.check_records(svc.predict(None, df[contract.REQUEST_FIELDS].copy(), params=full))
    c["http_errors"] = 0
    assert c["missing_reasons"] == 5 and not T2.passed(c, 50), c
