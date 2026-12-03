"""Simulated vendor scores per authorization and the score_event rows for them (F2). The
issuer_inhouse row is written later by batch scoring (FR-8). SIMULATED, not vendor output.
"""
import numpy as np
import pandas as pd

from src.common import ids, vendor_sim
from src.common.routing import DECISION

CHANNEL_TO_SCORE_EVENT = {"online": "web", "mobile": "mobile", "pos": "pos"}
SIM_SOURCES = ("network_di", "plaid", "ews")


def account_signals(cfg, hidden, auths, rng):
    """Account-level vendor inputs. Plaid flags linkage changes that come with takeovers; EWS
    sees a little of every victimised account. Both are weak, noisy and simulated."""
    s = cfg["vendor_sim"]["account_signals"]
    n = len(hidden)
    victim = np.zeros(n, dtype=bool)
    ato = np.zeros(n, dtype=bool)
    victim[auths.loc[auths["is_fraud"], "ch"].unique()] = True
    ato[auths.loc[auths["fraud_type"] == "account_takeover", "ch"].unique()] = True
    synth = np.zeros(n, dtype=bool)
    synth[auths.loc[auths["fraud_type"] == "synthetic_identity", "ch"].unique()] = True
    plaid = np.clip(rng.normal(s["plaid"]["mean"], s["plaid"]["sd"], n) + s["plaid"]["ato_victim_lift"] * ato
                    + s["plaid"].get("victim_lift", 0.0) * victim
                    + s["plaid"].get("synth_lift", 0.0) * synth, 0, 1)
    ews = np.clip(rng.normal(s["ews"]["mean"], s["ews"]["sd"], n) + s["ews"]["victim_lift"] * victim
                  + s["ews"].get("synth_lift", 0.0) * synth, 0, 1)
    return np.round(plaid, 4), np.round(ews, 4)


def vendor_scores(p, a):
    """network_di, plaid and ews for an authorization frame `a` that carries the vendor inputs."""
    aid = a["authorization_id"].to_numpy()
    signal = vendor_sim.network_signal(aid, a["is_fraud"].to_numpy(), p)
    if "fraud_type" in a:
        # Realism pass (Spencer 2026-10-20): the network sees little of first-party / synthetic-identity fraud,
        # where the account holder is the fraudster.
        mult = p["network_di"].get("synthetic_signal_mult", 1.0)
        signal = np.where(a["fraud_type"].to_numpy() == "synthetic_identity", signal * mult, signal)
        # Networks see card testing across issuers (BIN attack monitoring), so its signal is stronger (P2-18).
        ct = p["network_di"].get("card_testing_signal_mult", 1.0)
        signal = np.where(a["fraud_type"].to_numpy() == "card_testing", signal * ct, signal)
    ndi, ndi_r = vendor_sim.network_di(aid, a["amount_requested"].to_numpy(), a["mcc_group"].to_numpy(),
                                       a["is_cross_border"].to_numpy(), a["payment_channel"].to_numpy() == "pos", signal, p)
    pl, pl_r = vendor_sim.plaid(aid, a["plaid_signal"].to_numpy(), a["plaid_link_age_days"].to_numpy(),
                                a["payment_channel"].to_numpy(), p)
    ew, ew_r = vendor_sim.ews(aid, a["ews_signal"].to_numpy(), a["tenure_days"].to_numpy(), a["amount_requested"].to_numpy(), p)
    return {"network_di": (ndi, ndi_r), "plaid": (pl, pl_r), "ews": (ew, ew_r)}


def score_events(p, a, scores, recommendation):
    th = p["thresholds"]
    rows = []
    for src in SIM_SOURCES:
        score, reason = scores[src]
        lat = vendor_sim.latency_ms(a["authorization_id"].to_numpy(), src, p)
        action = np.where(score >= th["decline"], "decline", np.where(score >= th["review"], "review", "approve"))
        rows.append(pd.DataFrame({
            "score_event_id": ids.score_event_id(a["authorization_id"].to_numpy(), src),
            "authorization_id": a["authorization_id"].to_numpy(), "payment_txn_id": a["payment_txn_id"].to_numpy(),
            "cardholder_profile_id": a["cardholder_profile_id"].to_numpy(), "merchant_id": a["merchant_id"].to_numpy(),
            "fraud_rule_id": a["fraud_rule_id"].to_numpy(), "fraud_score": score,
            "score_band": vendor_sim.score_band(score), "recommended_action": action,
            # the issuer host's historical decision under routing v1, on the row of the deciding source
            "decision": pd.Series(recommendation).map(DECISION).to_numpy() if src == "network_di" else None,
            "reason_code": reason, "model_version": f"sim-{src}-v1",
            "latency_ms": lat.astype(str),
            "feature_set_hash": f"sim-{src}-v1", "event_source": "scoring_engine",
            "event_timestamp": a["ts"].to_numpy() + lat.astype("timedelta64[ms]"),
            "channel": a["payment_channel"].map(CHANNEL_TO_SCORE_EVENT).to_numpy(),
            "transaction_amount": a["amount_requested"].to_numpy(), "is_high_risk": score >= th["review"],
            "score_source": src}))
    return pd.concat(rows, ignore_index=True)
