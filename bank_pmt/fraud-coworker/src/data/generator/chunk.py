"""One chunk of history as pandas frames, one per table. Pure: the output depends only on
(config, chunk), so Spark partitions and the local determinism test (AC-8) agree.
"""
import numpy as np
import pandas as pd

from src.common import ids, routing, segments
from src.data.generator import authorizations, cardholders, labels, scores
from src.data.generator import routing as routing_seed

STREAMS = {"cardholders": 1, "authorizations": 2, "signals": 3, "labels": 4, "misc": 5}
CHUNK_TABLES = ("cardholder_profile", "cardholder_account", "pan_record", "payment_txn", "authorization",
                "authorization_ext", "auth_ground_truth", "score_event", "score_event_ext", "fraud_case",
                "account_vendor_inputs")
PAYMENT_CHANNEL_TYPE = {"pos": "POS", "online": "eCommerce", "mobile": "mobile_app"}
TXN_STATUS = {"approve": "authorized", "decline": "declined", "review": "pending"}
FRAUD_FLAG = {"approve": "low", "review": "medium", "decline": "high"}  # upstream enum low|medium|high


def rng_for(cfg, chunk, stream):
    return np.random.default_rng([cfg["seed"], chunk, STREAMS[stream]])


def generate_chunk(cfg, chunk):
    hidden, on_trip, trip_cur, out = cardholders.generate(cfg, chunk, rng_for(cfg, chunk, "cardholders"))
    lo, hi = cardholders.chunk_bounds(cfg, chunk)
    n_target = cfg["target_authorizations"] * (hi - lo) / cfg["n_cardholders"]
    a = authorizations.generate(cfg, hidden, on_trip, trip_cur, chunk, rng_for(cfg, chunk, "authorizations"), n_target)
    plaid_sig, ews_sig = scores.account_signals(cfg, hidden, a, rng_for(cfg, chunk, "signals"))
    hidden["plaid_signal"], hidden["ews_signal"] = plaid_sig, ews_sig

    h = hidden.iloc[a["ch"].to_numpy()].reset_index(drop=True)
    for col in ("cardholder_profile_id", "cardholder_account_id", "pan_record_id", "account_tier", "card_type",
                "network", "plaid_signal", "ews_signal"):
        a[col] = h[col].to_numpy()
    req_day = a["ts"].to_numpy().astype("datetime64[D]")
    a["tenure_days"] = (req_day - pd.to_datetime(h["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    a["plaid_link_age_days"] = (req_day - pd.to_datetime(h["plaid_link_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    a["segment_code"] = [segments.segment_code(t, c, x, m) for t, c, x, m in zip(
        a["tenure_days"], a["payment_channel"], a["is_cross_border"], a["merchant_category_code"])]
    a["payment_txn_id"] = ids.payment_txn_id(a["authorization_id"].to_numpy())
    rule_ids = routing_seed.rule_ids(cfg)
    a["fraud_rule_id"] = a["segment_code"].map(lambda s: rule_ids[s][0]).to_numpy()

    p = cfg["vendor_sim"]
    sc = scores.vendor_scores(p, a)
    row = routing_seed.active_row(cfg, "v1")  # version 1 is identical for every segment
    deciding, rec = routing.apply(row, {k: v[0] for k, v in sc.items()}, a["amount_requested"].to_numpy(),
                                  a["payment_channel"].to_numpy(), a["payment_channel"].to_numpy() == "pos",
                                  a["is_cross_border"].to_numpy(), a["mcc_group"].to_numpy())
    status = pd.Series(rec).map(routing.AUTH_STATUS).to_numpy()
    approved = rec == "approve"
    rng = rng_for(cfg, chunk, "misc")
    response_ms = rng.integers(60, 240, size=len(a))
    resp = [routing.RESPONSE[r] for r in rec]
    is_pos = (a["payment_channel"] == "pos").to_numpy()

    out["authorization"] = pd.DataFrame({
        "authorization_id": a["authorization_id"], "payment_txn_id": a["payment_txn_id"],
        "cardholder_account_id": a["cardholder_account_id"], "cardholder_profile_id": a["cardholder_profile_id"],
        "pan_record_id": a["pan_record_id"], "merchant_id": a["merchant_id"], "amount_requested": a["amount_requested"],
        "amount_authorized": np.where(approved, a["amount_requested"], 0.0), "auth_status": status,
        "merchant_category_code": a["merchant_category_code"], "payment_channel": a["payment_channel"],
        "is_card_present": is_pos, "card_type": a["card_type"], "currency_code": a["currency_code"],
        "request_timestamp": a["ts"], "response_timestamp": a["ts"].to_numpy() + response_ms.astype("timedelta64[ms]"),
        "token_used": True, "auth_source": "real_time", "fraud_score": deciding, "fraud_flag": pd.Series(rec).map(FRAUD_FLAG).to_numpy()})
    out["payment_txn"] = pd.DataFrame({
        "payment_txn_id": a["payment_txn_id"], "cardholder_account_id": a["cardholder_account_id"],
        "cardholder_profile_id": a["cardholder_profile_id"], "pan_record_id": a["pan_record_id"],
        "merchant_id": a["merchant_id"], "device_id": a["device_id"],
        "channel_type": a["payment_channel"].map(PAYMENT_CHANNEL_TYPE), "mcc": a["merchant_category_code"],
        "is_cross_border": a["is_cross_border"], "transaction_amount": a["amount_requested"],
        "original_currency_code": a["currency_code"], "transaction_timestamp": a["ts"],
        "payment_txn_status": pd.Series(rec).map(TXN_STATUS), "decline_reason": [r[1] for r in resp],
        "tokenization_flag": True, "network": a["network"]})
    out["authorization_ext"] = pd.DataFrame({"authorization_id": a["authorization_id"], "response_code": [r[0] for r in resp],
                                             "decline_reason": [r[1] for r in resp]})
    out["auth_ground_truth"] = labels.ground_truth(a)
    se = scores.score_events(p, a, sc, rec)
    out["score_event_ext"] = se[["score_event_id", "score_source"]].copy()
    out["score_event"] = se.drop(columns="score_source")
    out["fraud_case"] = labels.fraud_cases(cfg, a, approved, chunk, rng_for(cfg, chunk, "labels"))
    start = np.datetime64(cfg["start_date"], "D")
    out["account_vendor_inputs"] = pd.DataFrame({
        "cardholder_account_id": hidden["cardholder_account_id"], "plaid_signal": hidden["plaid_signal"],
        "plaid_link_date": hidden["plaid_link_date"], "ews_signal": hidden["ews_signal"],
        "signal_date": pd.Timestamp(start)})
    return out


def internals(cfg, chunk):
    """The authorization frame with hidden attributes (fraud type, segment, scores) for local analysis."""
    return generate_chunk(cfg, chunk)
