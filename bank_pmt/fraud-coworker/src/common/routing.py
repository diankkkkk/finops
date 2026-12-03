"""Routing semantics (PRD Design, Interface). One implementation for history (auth_status
under routing version 1), the AC-6 re-check, T4 and the scoring endpoint.

For a segment's active row: take the deciding source's score; when deciding_source is
network_di_rules, first add the points of every matching static rule to the network score
(capped at 999). At or above decline_threshold gives decline, at or above review_threshold
gives review, else approve. Thresholds are integers and scores have 2 decimals, so the
decision recomputed from stored DECIMAL(18,2) values is exact.
"""
import numpy as np

NETWORK_RULES = "network_di_rules"
AUTH_STATUS = {"decline": "declined", "review": "referral", "approve": "approved"}
DECISION = {"decline": "declined", "review": "reviewed", "approve": "approved"}
RESPONSE = {"decline": ("59", "suspected_fraud"), "review": ("01", None), "approve": ("00", None)}


def rule_matches(rule, amount, payment_channel, is_card_present, is_cross_border, mcc_group):
    when = rule["when"]
    m = np.ones(np.shape(amount), dtype=bool)
    if "amount_gte" in when:
        m &= np.asarray(amount, dtype=float) >= when["amount_gte"]
    if "is_card_present" in when:
        m &= np.asarray(is_card_present, dtype=bool) == when["is_card_present"]
    if "is_cross_border" in when:
        m &= np.asarray(is_cross_border, dtype=bool) == when["is_cross_border"]
    if "payment_channel_in" in when:
        m &= np.isin(np.asarray(payment_channel), when["payment_channel_in"])
    if "mcc_group_in" in when:
        m &= np.isin(np.asarray(mcc_group), when["mcc_group_in"])
    return m


def network_with_rules(network_score, static_rules, amount, payment_channel, is_card_present, is_cross_border, mcc_group):
    points = np.zeros(np.shape(network_score), dtype=float)
    for rule in static_rules:
        points += rule["points"] * rule_matches(rule, amount, payment_channel, is_card_present, is_cross_border, mcc_group)
    return np.round(np.minimum(np.asarray(network_score, dtype=float) + points, 999.0), 2)


def recommend(score, decline_threshold, review_threshold):
    score = np.asarray(score, dtype=float)
    return np.where(score >= decline_threshold, "decline", np.where(score >= review_threshold, "review", "approve"))


def apply(row, scores, amount, payment_channel, is_card_present, is_cross_border, mcc_group):
    """Return (deciding score, recommendation) for one routing row and arrays of request fields.
    `scores` maps source name to an array of scores."""
    if row["deciding_source"] == NETWORK_RULES:
        s = network_with_rules(scores["network_di"], row["static_rules"], amount, payment_channel,
                               is_card_present, is_cross_border, mcc_group)
    else:
        s = np.asarray(scores[row["deciding_source"]], dtype=float)
    return s, recommend(s, row["decline_threshold"], row["review_threshold"])
