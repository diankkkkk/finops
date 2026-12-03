"""Ground truth (E3) for every authorization and fraud.fraud_case rows for the fraud that
routing version 1 approved (the chargeback-visible subset).
"""
import numpy as np
import pandas as pd

from src.common import ids

CASE = {"card_testing": ("card_not_present", "cnp"), "account_takeover": ("account_takeover", "account_takeover"),
        "cross_border_cashout": ("card_not_present", "cnp"), "synthetic_identity": ("synthetic_identity", "synthetic")}


def ground_truth(a):
    return pd.DataFrame({"authorization_id": a["authorization_id"].to_numpy(), "is_fraud": a["is_fraud"].to_numpy(),
                         "label_source": "simulator"})


def fraud_cases(cfg, a, approved, chunk, rng):
    sel = a["is_fraud"].to_numpy() & approved
    f = a[sel]
    n = len(f)
    case_type = f["fraud_type"].map(lambda k: CASE[k][0]).to_numpy()
    category = f["fraud_type"].map(lambda k: CASE[k][1]).to_numpy()
    pos = (f["payment_channel"] == "pos").to_numpy()
    case_type = np.where(pos & (f["fraud_type"] == "cross_border_cashout").to_numpy(), "other", case_type)
    category = np.where(pos & (f["fraud_type"] == "cross_border_cashout").to_numpy(), "other", category)
    last = np.datetime64(cfg["start_date"], "s") + np.timedelta64((cfg["days"] + 6) * 86400, "s")
    detected = np.minimum(f["ts"].to_numpy() + rng.integers(2 * 86400, 30 * 86400, size=n).astype("timedelta64[s]"), last)
    return pd.DataFrame({
        "fraud_case_id": ids.chunk_ids("fraud_case", chunk, n), "authorization_id": f["authorization_id"].to_numpy(),
        "payment_txn_id": f["payment_txn_id"].to_numpy(), "is_fraudulent": True, "case_type": case_type,
        "fraud_category": category, "case_status": "closed", "detection_source": "external_alert",
        "detection_timestamp": detected, "exposure_amount": f["amount_requested"].to_numpy()})
