"""Scoring service pyfunc, models-from-code (FR-9, D11, D12). Served as fraud-demo-scoring.

Per request: assign the segment, one feature lookup (card features plus vendor signals, or the
point-in-time replay row when the request carries replay_ref, A19),
plaid and ews from vendor_sim (SIMULATED), network_di from the request (SIMULATED, arrives on
the auth message), XGBoost with exact TreeSHAP (one thread), then the active routing row (2s cache,
refreshed in the background). It returns scores and an advisory recommendation; it never executes a
decision.

Artifacts: `booster` (champion issuer_inhouse_xgb, XGBoost JSON) and `service_meta`
(JSON with model_version). Env FRAUD_DEMO_PLANT is read only on the scratch plant endpoint.
"""
import json
import os
import time

import mlflow
import numpy as np
import pandas as pd

from src.common import routing, segments, t7safe, vendor_sim
from src.features import asof
from src.features import definitions as D
from src.model import explain
from src.serving import contract
from src.serving.routing_cache import RoutingCache

PLANT_ENV = "FRAUD_DEMO_PLANT"


def _utc(values):
    return pd.to_datetime(pd.Series(values), utc=True)


def _utc_day(ts):
    """Days since the epoch (UTC calendar day), independent of the timestamp unit."""
    return (ts - pd.Timestamp(0, tz="UTC")).dt.days.to_numpy()


def prepare_booster(booster):
    """One OpenMP thread per predict. A request is one row: threading it gains nothing, and with many
    concurrent requests per worker each predict would spread over every core and oversubscribe the
    container (batch_score pins nthread for the same reason)."""
    booster.set_param({"nthread": 1})
    return booster


def warm_up(booster):
    """One explain on a zero row at load, so the first real request does not pay XGBoost's first-call setup."""
    explain.explain(booster, pd.DataFrame(np.zeros((1, len(D.MODEL_FEATURE_NAMES))), columns=D.MODEL_FEATURE_NAMES))


class ScoringService(mlflow.pyfunc.PythonModel):
    def __init__(self, provider=None, booster=None, model_version=None):
        self.provider, self.booster, self.model_version = provider, booster, model_version
        self.routing = RoutingCache(provider.routing_table) if provider is not None else None
        self.vendor = vendor_sim.load_params()

    def load_context(self, context):
        import xgboost
        self.booster = xgboost.Booster()
        self.booster.load_model(context.artifacts["booster"])
        prepare_booster(self.booster)
        with open(context.artifacts["service_meta"]) as f:
            self.model_version = str(json.load(f)["model_version"])
        if self.provider is None:
            from src.serving import feature_provider
            self.provider = feature_provider.from_env()
            self.routing = RoutingCache(self.provider.routing_table)
        self.routing.table()  # warm the cache (and the pool) before the first request
        self.routing.start()  # reload in the background, off the request path
        warm_up(self.booster)

    def features(self, req, looked_up):
        """Model matrix and feature metadata for a request frame and its lookup rows."""
        n = len(req)
        lk = looked_up.reset_index(drop=True)
        ts = _utc(req["request_timestamp"])
        day = _utc_day(ts)
        card_found, account_found = lk["card_found"].to_numpy(bool), lk["account_found"].to_numpy(bool)
        # Replay rows (A19) hold the state as of the recorded authorization itself: nothing is aged.
        replay = lk["replay"].to_numpy(bool) if "replay" in lk else np.zeros(n, bool)
        found = card_found & account_found
        state = {c: pd.to_numeric(lk[c], errors="coerce").fillna(D.DEFAULTS[c]).to_numpy() for c in D.CARD_STATE + D.ACCOUNT_STATE}
        sig_day = np.where(account_found, _utc_day(_utc(lk["signal_ts"]).fillna(ts)), day)
        aged = np.where(replay, 0, day - sig_day)
        state["tenure_days"] = np.where(account_found, state["tenure_days"] + aged, D.DEFAULTS["tenure_days"])
        last = _utc(lk["last_txn_ts"])
        since = (ts - last).dt.total_seconds().to_numpy()
        state["seconds_since_last_txn"] = np.where(last.notna().to_numpy() & ~replay, since, state["seconds_since_last_txn"])
        flag = np.where(card_found, asof.new_device_flag(ts, _utc(lk["device_first_seen_ts"])), D.DEFAULTS["new_device_7d"])
        state["new_device_7d"] = np.where(replay, state["new_device_7d"], flag)
        frame = {c: req[c].to_numpy() for c in ("amount_requested", "merchant_category_code", "payment_channel",
                                                 "is_card_present", "is_cross_border")}
        frame.update(state)
        frame["request_timestamp"] = ts.dt.tz_localize(None).to_numpy()
        frame = pd.DataFrame(frame)
        X = D.derive(frame)
        feature_ts = _utc(lk["feature_ts"])
        age_ms = ((ts - feature_ts).dt.total_seconds() * 1000).round()
        meta = {
            "feature_source": np.where(found, lk["feature_source"].fillna("missing").astype(str), "missing"),
            "feature_age_ms": np.where(feature_ts.notna(), age_ms.fillna(-1), -1).astype(np.int64),
            "plaid_link_age_days": np.where(account_found, pd.to_numeric(lk["plaid_link_age_days"]).fillna(0) + aged, 0),
            "ews_account_age_days": np.where(account_found, pd.to_numeric(lk["ews_account_age_days"]).fillna(0) + aged, 0),
        }
        return X, meta

    def predict(self, context, model_input, params=None):
        t0 = time.perf_counter()
        plant = os.environ.get(PLANT_ENV, "none")
        full = (params or {}).get(contract.EXPLAIN_PARAM, contract.EXPLAIN_DEFAULT) == contract.EXPLAIN_FULL
        req = model_input.reset_index(drop=True) if isinstance(model_input, pd.DataFrame) else pd.DataFrame(model_input)
        req["amount_requested"] = req["amount_requested"].astype(float)
        refs = req[contract.REPLAY_REF].to_numpy() if contract.REPLAY_REF in req else None
        looked_up = self.provider.lookup(req["pan_record_id"].to_numpy(), req["cardholder_account_id"].to_numpy(), refs)
        t1 = time.perf_counter()

        X, meta = self.features(req, looked_up)
        Xm = X[D.MODEL_FEATURE_NAMES]
        r = explain.explain(self.booster, Xm)
        aid = req["authorization_id"].to_numpy(np.int64)
        amount = req["amount_requested"].to_numpy(float)
        channel = req["payment_channel"].to_numpy()
        pl, pl_r = vendor_sim.plaid(aid, X["plaid_signal"], meta["plaid_link_age_days"], channel, self.vendor)
        ew, ew_r = vendor_sim.ews(aid, X["ews_signal"], meta["ews_account_age_days"], amount, self.vendor)
        ndi = np.round(req["network_di_score"].to_numpy(float), 2)
        inhouse = r["score"]
        if plant == "delay_60ms":
            time.sleep(0.060)
        t2 = time.perf_counter()

        mcc_grp = [segments.mcc_group(m) for m in req["merchant_category_code"]]
        tenure = X["tenure_days"].to_numpy()
        codes = [segments.segment_code(int(t), c, xb, m) for t, c, xb, m in
                 zip(tenure, channel, req["is_cross_border"], req["merchant_category_code"])]
        rows = [self.routing.get(c) for c in codes]
        decided = []
        for i, row in enumerate(rows):
            scores = {"network_di": ndi[i:i + 1], "plaid": pl[i:i + 1], "ews": ew[i:i + 1], "issuer_inhouse": inhouse[i:i + 1]}
            s, rec = routing.apply(row, scores, amount[i:i + 1], channel[i:i + 1], req["is_card_present"].to_numpy()[i:i + 1],
                                   req["is_cross_border"].to_numpy()[i:i + 1], np.array(mcc_grp[i:i + 1]))
            decided.append(str(rec[0]))
        t3 = time.perf_counter()

        timing = {"feature_lookup": (t1 - t0) * 1e3, "model": (t2 - t1) * 1e3, "routing": (t3 - t2) * 1e3,
                  "server_total": (t3 - t0) * 1e3}
        vals = Xm.to_numpy()
        bands = {s: vendor_sim.score_band(v) for s, v in (("network_di", ndi), ("plaid", pl), ("ews", ew), ("issuer_inhouse", inhouse))}
        fs_hash = D.feature_set_hash()
        out = []
        for i in range(len(req)):
            reasons = explain.top_reasons(r["contributions"][i], vals[i])
            if plant == "drop_reasons" and i % 10 == 9:
                reasons = []
            row = rows[i]
            # Rounded before encoding: full-precision floats carry 13+ digit runs T7 flags (t7safe).
            out.append(contract.encode(t7safe.rounded({
                "authorization_id": int(aid[i]), "segment_code": codes[i],
                "scores": [
                    {"source": "network_di", "score": float(ndi[i]), "score_band": str(bands["network_di"][i]),
                     "reason_code": str(req["network_di_reason_code"].iloc[i]), "simulated": True},
                    {"source": "plaid", "score": float(pl[i]), "score_band": str(bands["plaid"][i]), "reason_code": str(pl_r[i]),
                     "simulated": True},
                    {"source": "ews", "score": float(ew[i]), "score_band": str(bands["ews"][i]), "reason_code": str(ew_r[i]),
                     "simulated": True},
                    {"source": "issuer_inhouse", "score": float(inhouse[i]), "score_band": str(bands["issuer_inhouse"][i]),
                     "reason_code": reasons[0]["feature"] if reasons else None, "simulated": False},
                ],
                "inhouse_reasons": reasons, "inhouse_base_value": float(r["base_value"][i]),
                "inhouse_margin": float(r["margin"][i]), "deciding_source": row["deciding_source"],
                "decline_threshold": float(row["decline_threshold"]), "review_threshold": float(row["review_threshold"]),
                "recommendation": decided[i], "rule_version_id": int(row["rule_version_id"]),
                "routing_version": str(row["version_number"]), "model_version": self.model_version,
                "feature_set_hash": fs_hash, "feature_source": str(meta["feature_source"][i]),
                "feature_age_ms": int(meta["feature_age_ms"][i]), "timing_ms": timing, "disclaimer": contract.DISCLAIMER,
                **({contract.FULL_CONTRIBUTIONS: [{"feature": f, "contribution": float(c)}
                                                  for f, c in zip(D.MODEL_FEATURE_NAMES, r["contributions"][i])]} if full else {}),
            })))
        return out


mlflow.models.set_model(ScoringService())
