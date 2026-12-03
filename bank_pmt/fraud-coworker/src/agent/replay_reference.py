"""Python reference for fraud.replay_routing (FR-6). tests/unit/test_replay_reference.py pins the
two equal on fixed inputs, and AC-9 calls both on the workspace.

One row per authorization in the window, as the SQL reads it from idm_ext.v_authorization_enriched
joined to idm_ext.v_score_wide: segment_code, request_timestamp, amount_requested, is_fraud,
fraud_score (authorization.fraud_score: network DI plus static rules under routing version 1) and
the four <source>_score columns.

Current decision: the segment's active fraud.rule_version row. network_di_rules decides on
authorization.fraud_score (equal to auth_status under version 1, gate 1 AC-6); any other source
decides on its own score. Declined means score at or above decline_threshold. The window is
half-open, [window_start, window_end), so day 90 ends at window_end = day 91 00:00 UTC.
"""
from decimal import ROUND_HALF_UP, Decimal

PROPOSED_SOURCES = ("issuer_inhouse", "plaid", "ews", "network_di")
CURRENT_SCORE = {"network_di_rules": "fraud_score", **{s: f"{s}_score" for s in PROPOSED_SOURCES}}
INTERCHANGE_RATE = Decimal("0.02")
ALL = "ALL"
COLUMNS = ("segment_code", "n_auth", "n_good", "n_fraud", "declined_good_current", "declined_good_proposed",
           "approvals_recovered", "newly_declined_good", "net_good_declines_avoided", "fraud_caught_current",
           "fraud_caught_proposed", "fraud_loss_current", "fraud_loss_proposed", "fraud_loss_delta", "avg_ticket",
           "revenue_kept", "avg_fraud_amount")


def money(x):
    """Round half up to cents, as Spark round(x, 2) does."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def check_args(deciding_source, decline_threshold, review_threshold):
    if deciding_source not in PROPOSED_SOURCES:
        raise ValueError(f"deciding_source must be one of {PROPOSED_SOURCES}")
    if not (0 <= review_threshold <= decline_threshold <= 999):
        raise ValueError("thresholds must satisfy 0 <= review_threshold <= decline_threshold <= 999")


def _at_or_above(score, threshold):
    return score is not None and float(score) >= float(threshold)


def _summary(code, rows):
    good = [r for r in rows if not r["is_fraud"]]
    fraud = [r for r in rows if r["is_fraud"]]
    dg_cur = sum(r["cur_declined"] for r in good)
    dg_prop = sum(r["prop_declined"] for r in good)
    loss_cur = sum(Decimal(str(r["amount_requested"])) for r in fraud if not r["cur_declined"])
    loss_prop = sum(Decimal(str(r["amount_requested"])) for r in fraud if not r["prop_declined"])
    # Revenue kept (DEMO-PRD S14-S16, Spencer 10/21): fewer good customers declined x the mean recovered
    # ticket x 2%, minus the fraud-loss change. Recovered = good, declined today, not declined as proposed.
    recovered = [Decimal(str(r["amount_requested"])) for r in good if r["cur_declined"] and not r["prop_declined"]]
    avg_ticket = money(sum(recovered) / len(recovered)) if recovered else None
    net = dg_cur - dg_prop
    return {
        "segment_code": code, "n_auth": len(rows), "n_good": len(good), "n_fraud": len(fraud),
        "declined_good_current": dg_cur, "declined_good_proposed": dg_prop,
        "approvals_recovered": sum(r["cur_declined"] and r["prop_approved"] for r in good),
        "newly_declined_good": sum(not r["cur_declined"] and r["prop_declined"] for r in good),
        "net_good_declines_avoided": net,
        "fraud_caught_current": sum(r["cur_declined"] for r in fraud),
        "fraud_caught_proposed": sum(r["prop_declined"] for r in fraud),
        "fraud_loss_current": money(loss_cur), "fraud_loss_proposed": money(loss_prop),
        "fraud_loss_delta": money(loss_prop - loss_cur),
        "avg_ticket": avg_ticket,
        "revenue_kept": (money(Decimal(net) * Decimal(str(avg_ticket or 0)) * INTERCHANGE_RATE - (loss_prop - loss_cur))
                         if good else None),
        "avg_fraud_amount": money(sum(Decimal(str(r["amount_requested"])) for r in fraud) / len(fraud)) if fraud else None,
    }


def replay(authorizations, current_rows, segment_codes, deciding_source, decline_threshold, review_threshold,
           window_start, window_end):
    """Rows in COLUMNS order: one per segment that has authorizations in the window (sorted), then 'ALL'.
    current_rows maps segment_code to its active row {deciding_source, decline_threshold}."""
    check_args(deciding_source, decline_threshold, review_threshold)
    wanted = set(segment_codes)
    scored = []
    for a in authorizations:
        code = a["segment_code"]
        if code not in wanted or code not in current_rows or not (window_start <= a["request_timestamp"] < window_end):
            continue
        cur = current_rows[code]
        prop_score = a[f"{deciding_source}_score"]
        scored.append({**a,
                       "cur_declined": _at_or_above(a[CURRENT_SCORE[cur["deciding_source"]]], cur["decline_threshold"]),
                       "prop_declined": _at_or_above(prop_score, decline_threshold),
                       "prop_approved": prop_score is not None and float(prop_score) < float(review_threshold)})
    out = [_summary(code, [r for r in scored if r["segment_code"] == code])
           for code in sorted({r["segment_code"] for r in scored})]
    return out + [_summary(ALL, scored)]
