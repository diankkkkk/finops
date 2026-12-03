"""Deterministic simulated vendor scores: network_di, plaid, ews (F2). SIMULATED, not vendor
output. One module for history and live traffic, so a score is the same wherever it is computed.

Noise comes from a keyed hash of authorization_id, not from an RNG stream, so the scoring
endpoint can recompute exactly the plaid and ews scores the generator stored.

Documented biases (BUILD-SPEC section 2):
- network_di adds a cross-border travel penalty that does not depend on tenure.
- plaid scores freshly linked bank accounts high (account-linkage freshness).
- ews scores young accounts high (new-account risk).
All scores are on 0 to 999, rounded to 2 decimals (score_event.fraud_score is DECIMAL(18,2)).
"""
from pathlib import Path

import numpy as np
import yaml

CONFIG = Path(__file__).resolve().parents[1] / "data" / "config" / "generator.yml"
SALTS = {"ndi_noise": 0x9E37, "ndi_signal": 0x85EB, "plaid_noise": 0xC2B2, "ews_noise": 0x27D4, "latency": 0x1656}
BANDS = ((300.0, "low"), (600.0, "medium"), (800.0, "high"))


def load_params(path=CONFIG):
    return yaml.safe_load(Path(path).read_text())["vendor_sim"]


def _mix64(x):
    """splitmix64 finalizer on uint64 arrays."""
    with np.errstate(over="ignore"):
        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        return x ^ (x >> np.uint64(31))


def uniform(ids, salt):
    """Uniform [0, 1) keyed by (id, salt). Same id and salt give the same value everywhere."""
    x = np.asarray(ids, dtype=np.int64).astype(np.uint64)
    with np.errstate(over="ignore"):
        x = _mix64(x * np.uint64(0x100000001B3) + np.uint64(SALTS[salt]))
    return (x >> np.uint64(11)).astype(np.float64) * 2.0**-53


def normal(ids, salt):
    u1 = np.maximum(uniform(ids, salt), 1e-12)
    u2 = uniform(np.asarray(ids, dtype=np.int64) ^ 0x5DEECE66D, salt)
    return np.sqrt(-2.0 * np.log(u1)) * np.cos(2.0 * np.pi * u2)


def _finish(raw):
    return np.round(np.clip(raw, 0.0, 999.0), 2)


def score_band(score):
    score = np.asarray(score)
    out = np.full(score.shape, "critical", dtype=object)
    for hi, name in reversed(BANDS):
        out[score < hi] = name
    return out


def network_signal(authorization_id, is_fraud, p):
    """What the network sees of a fraud: a strength in [signal_min, 1] for fraud, 0 otherwise."""
    q = p["network_di"]
    u = uniform(authorization_id, "ndi_signal")
    return np.where(np.asarray(is_fraud, dtype=bool), q["signal_min"] + (1.0 - q["signal_min"]) * u, 0.0)


def network_di(authorization_id, amount, mcc_group, is_cross_border, is_card_present, signal, p):
    """Simulated network DI score and reason code. The XB_TRAVEL penalty ignores tenure (the planted bias)."""
    q = p["network_di"]
    xb_travel = np.asarray(is_cross_border, dtype=bool) & (np.asarray(mcc_group) == "TRV")
    cnp = ~np.asarray(is_card_present, dtype=bool)
    # P2-18: cross-border travel has its own noise (xb_travel_noise_sd, default noise_sd), so the domestic
    # segments and the hero travel segments can be set apart.
    noise_sd = np.where(xb_travel, q.get("xb_travel_noise_sd", q["noise_sd"]), q["noise_sd"])
    risk = q["fraud_points"] * np.asarray(signal) + noise_sd * normal(authorization_id, "ndi_noise")
    raw = (q["base"] + q["amount_coef"] * np.log1p(np.asarray(amount, dtype=float)) + q["cnp_points"] * cnp
           + q["xb_travel_penalty"] * xb_travel + risk)
    reason = np.where(xb_travel, "XB_TRAVEL", np.where(risk > q["risk_reason_points"], "RISK_PATTERN",
                                                      np.where(cnp, "CNP", "BASELINE")))
    return _finish(raw), reason


def plaid(authorization_id, plaid_signal, plaid_link_age_days, payment_channel, p):
    """Simulated Plaid score. Fresh bank linkage scores high whatever the customer's history (the bias)."""
    q = p["plaid"]
    fresh = q["link_fresh_points"] * np.exp(-np.asarray(plaid_link_age_days, dtype=float) / q["link_tau_days"])
    signal = q["signal_points"] * np.asarray(plaid_signal, dtype=float)
    raw = (q["base"] + fresh + signal + q["cnp_points"] * (np.asarray(payment_channel) != "pos")
           + q["noise_sd"] * normal(authorization_id, "plaid_noise"))
    reason = np.where(fresh >= np.maximum(signal, q["reason_points"]), "LINK_FRESH",
                      np.where(signal >= q["reason_points"], "ACCOUNT_SIGNAL", "BASELINE"))
    return _finish(raw), reason


def ews(authorization_id, ews_signal, ews_account_age_days, amount, p):
    """Simulated EWS score. Young accounts score high whatever their behaviour (the bias)."""
    q = p["ews"]
    young = q["new_account_points"] * np.exp(-np.asarray(ews_account_age_days, dtype=float) / q["age_tau_days"])
    signal = q["signal_points"] * np.asarray(ews_signal, dtype=float)
    raw = (q["base"] + young + signal + q["amount_coef"] * np.log1p(np.asarray(amount, dtype=float))
           + q["noise_sd"] * normal(authorization_id, "ews_noise"))
    reason = np.where(young >= np.maximum(signal, q["reason_points"]), "NEW_ACCOUNT",
                      np.where(signal >= q["reason_points"], "ACCOUNT_SIGNAL", "BASELINE"))
    return _finish(raw), reason


def latency_ms(authorization_id, source, p):
    lo, hi = p["latency_ms"][source]
    return np.floor(lo + (hi - lo) * uniform(authorization_id, "latency")).astype(np.int64)
