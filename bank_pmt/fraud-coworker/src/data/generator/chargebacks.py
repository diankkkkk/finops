"""Chargeback rows derived from approved fraud (Spencer 2026-10-21).

Fraud chargebacks become IDM dispute_case rows and training labels for approved transactions.
Two clocks, no regenerate: authorizations are not regenerated; chargebacks use a separate lag
and filing window (120 days, sourced from Chargebacks911 / Visa 10.x / Mastercard rules).
Network assignment is deterministic per pan_record_id (seeded), per ASSUMPTION network_share config.
Reason codes derive from network + channel: Visa CNP->10.4, Visa CP->10.3, Mastercard->4837.
"""
import math

import numpy as np
import pandas as pd

from src.common import ids


def dispute_cases(cfg, a, f, chunk, rng):
    """Create dispute_case rows from approved fraud.

    Args:
      cfg: generator config with chargebacks block.
      a: authorizations dataframe (needed for is_card_present).
      f: fraud_case dataframe (approved fraud only, must have pan_record_id, is_card_present).
      chunk: chunk number for id generation.
      rng: numpy random generator.

    Returns:
      DataFrame with columns for dispute_case table, NULLs for columns not in scope.
    """
    n = len(f)
    if n == 0:
        return pd.DataFrame()

    chb_cfg = cfg.get("chargebacks", {})
    max_lag_days = chb_cfg.get("max_filing_window_days", 120)
    reason_codes = chb_cfg.get("reason_codes", {})
    network_share = chb_cfg.get("network_share", {"visa": 0.6, "mastercard": 0.4})

    # Derive network deterministically per pan_record_id (seeded).
    # ASSUMPTION: network share (Spencer 2026-10-21). Hash pan_record_id for deterministic assignment.
    pan_ids = f["pan_record_id"].to_numpy().astype(np.int64)
    # Modular hash, identical in Spark (derive_chargebacks.py): uniform over sequential ids, no overflow.
    network_rand = ((pan_ids % 1000003) * 7919 % 1000003) / 1000003
    visa_threshold = network_share.get("visa", 0.6)
    networks = np.where(network_rand < visa_threshold, "visa", "mastercard")

    # Derive reason codes from network + channel.
    # Channel: is_card_present -> cp (card-present), else cnp (card-not-present).
    is_card_present = f.get("is_card_present", pd.Series(False, index=f.index)).to_numpy()
    channels = np.where(is_card_present, "cp", "cnp")

    # Reason code per network + channel.
    reason_code_lookup = {
        ("visa", "cnp"): reason_codes.get("visa_cnp", "10.4"),
        ("visa", "cp"): reason_codes.get("visa_cp", "10.3"),
        ("mastercard", "cnp"): reason_codes.get("mastercard", "4837"),
        ("mastercard", "cp"): reason_codes.get("mastercard", "4837"),
    }
    chargeback_reason_codes = np.array([reason_code_lookup.get((net, ch), "10.4") for net, ch in zip(networks, channels)])

    # Chargeback filing window: lognormal-like distribution with median ~35 days, capped at max.
    # ASSUMPTION: capture rate 1.0 (every approved fraud is eventually charged back).
    med, sig = float(chb_cfg.get("lag_median_days", 35)), float(chb_cfg.get("lag_sigma", 0.8))
    lag_days = np.array([truncated_lag_days(x, med, sig, max_lag_days) for x in rng.random(n)], dtype=np.int64)

    # Derive filed timestamps from authorization ts + lag.
    filed_ts = f["ts"].to_numpy() + lag_days.astype("timedelta64[D]")

    return pd.DataFrame({
        "dispute_case_id": ids.chunk_ids("dispute_case", chunk, n),
        "authorization_id": f["authorization_id"].to_numpy(),
        "payment_txn_id": f["payment_txn_id"].to_numpy(),
        "cardholder_account_id": f["cardholder_account_id"].to_numpy(),
        "cardholder_profile_id": f["cardholder_profile_id"].to_numpy(),
        "merchant_id": f["merchant_id"].to_numpy(),
        "chargeback_filing_date": filed_ts.astype("datetime64[D]"),
        "chargeback_reason_code": chargeback_reason_codes,
        "dispute_amount": f["amount_requested"].to_numpy(),
        "original_transaction_amount": f["amount_requested"].to_numpy(),
        "original_transaction_currency_code": "USD",  # ASSUMPTION: demo is all USD.
        "dispute_type": "fraud",
        "dispute_channel": "scheme_portal",  # ASSUMPTION: chargebacks come through the scheme.
        "case_status": "closed",
        "lifecycle_stage": "closed",
        "open_timestamp": filed_ts,
        "created_timestamp": np.datetime64("now"),
    })

def truncated_lag_days(u, median=35.0, sigma=0.8, max_days=120):
    """Filing lag in whole days from a uniform u in (0, 1): lognormal(median, sigma) truncated to 1..max_days by
    inverting the normal CDF over that band (Spencer 2026-10-21: redraw, not clip, so no spike on the last day).
    Pure stdlib, so the Spark job (derive_chargebacks.py) and this generator compute the same value."""
    from statistics import NormalDist
    nd = NormalDist()
    mu = math.log(median)
    lo, hi = nd.cdf((math.log(1.0) - mu) / sigma), nd.cdf((math.log(max_days + 1.0) - mu) / sigma)
    p = min(max(lo + float(u) * (hi - lo), 1e-12), 1 - 1e-12)
    return int(min(max(math.floor(math.exp(mu + sigma * nd.inv_cdf(p))), 1), max_days))
