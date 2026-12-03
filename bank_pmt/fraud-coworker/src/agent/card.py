"""Proposal card and proposed rows (FR-8, Design Proposal card). The body of the UC Python function
fraud.draft_routing_proposal: src/schema/create_functions.py embeds this file, so it uses the standard
library only and reads no table. Every number on the card comes from the tool outputs passed in;
the model writes no card text.

pattern: read_segment_metrics('segment') rows: network_di rows for every segment, plus issuer_inhouse rows for the
hero segments (the card says why a hero segment was left out).
replay: replay_routing rows, one per segment plus 'ALL'.
current_rows: the active routing rows for the proposal's segments (RoutingRow shape).
"""
import json

INTERCHANGE_RATE = 0.02
# The proposal keeps a review band below the decline threshold (Demo PRD Rev 3 §4, Spencer 2026-10-26): scores in
# [decline - 50, decline) go to review, as today's network routing does (700 / 650). Declines, and so the replay's
# good customers declined, fraud caught and revenue kept, do not depend on it.
REVIEW_BAND = 50.0


def review_threshold(decline_threshold):
    return round(max(0.0, float(decline_threshold) - REVIEW_BAND), 2)
FOOTER = "Drafted for your review. Nothing changes until a person approves."
INTERCHANGE_LINE = "Assumes a 2% interchange rate."
SOURCE_LABEL = {"network_di": "network score", "network_di_rules": "network score", "plaid": "consortium score",
                "ews": "bureau score", "issuer_inhouse": "issuer model"}
TENURE = {"T1": "under 1 year", "T2": "1 to 5 year", "T3": "5+ year"}
CHANNEL = {"P": "in-store", "O": "online", "M": "mobile"}
BORDER = {"X": "cross-border", "D": "domestic"}
MCC = {"TRV": "travel", "GRO": "grocery", "DIG": "digital goods", "RET": "general retail"}
COUNT_WORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
RAILS = ("the_pattern", "the_change", "replay", "before_you_approve", "revenue_kept", "footer")


def _and(words):
    words = list(dict.fromkeys(words))
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def cohort_label(codes):
    """'5+ year cardholders on cross-border travel' for the three hero segments. A cohort that covers every
    channel carries no channel words (8e5bc23); 'cross-border online and mobile travel' for T3OXTRV and T3MXTRV."""
    parts = lambda i, m: _and(m[c[i:i + 1] if i < 4 else c[4:]] for c in codes)  # noqa: E731
    tenure = _and(TENURE[c[:2]] for c in codes)
    channel = "" if {c[2] for c in codes} == set(CHANNEL) else parts(2, CHANNEL) + " "
    return f"{tenure} cardholders on {parts(3, BORDER)} {channel}{parts(4, MCC)}"


def count(n):
    return f"{int(n):,}"


def usd(x):
    return f"${abs(float(x)):,.2f}"


def pct(x):
    """A rate as a percent: one decimal from 1% up (0.1283 -> '12.8%'), two below it (0.0026 -> '0.26%'), so the two
    printed rates reproduce the printed ratio (live audit 10/24: 12.2% / 0.3% read as 40.7, the card said 46.7x)."""
    v = float(x) * 100
    return f"{v:.2f}%" if 0 < v < 1 else f"{v:.1f}%"


def threshold(t):
    """A threshold printed exactly as it is written to the routing row."""
    t = float(t)
    return str(int(t)) if t == int(t) else repr(round(t, 2))


def pattern_ratio(pattern, codes):
    """Network score FDR of the routing segments over the FDR of every other segment, pooled by count."""
    rows = [r for r in pattern if r["score_source"] == "network_di"]
    inside = [r for r in rows if r["segment_code"] in codes]
    rest = [r for r in rows if r["segment_code"] not in codes]
    fdr = lambda rs: sum(r["declined_good"] for r in rs) / sum(r["n_good"] for r in rs)  # noqa: E731
    v = fdr(inside) / fdr(rest)
    # A ratio of 10 or more prints whole (46.7 -> 47), so it reproduces from the printed rates (12.2% / 0.26% = 46.9):
    # Demo PRD Rev 3 §4, every printed figure reproduces from the printed inputs. Under 10, one decimal (3.7).
    return (int(round(v)) if v >= 10 else round(v, 1)), fdr(inside), fdr(rest)


def _rate(rows, code, source, num, den):
    rs = [r for r in rows if r["segment_code"] == code and r["score_source"] == source]
    d = sum(r[den] for r in rs)
    return sum(r[num] for r in rs) / d if d else None


def _count_of(rows, code, source, key):
    return sum(r[key] for r in rows if r["segment_code"] == code and r["score_source"] == source)


def segment_check(rows, code, fdr_rest):
    """Why one segment on its own does not qualify for routing to the issuer model, or None. The order is the
    triage rule's: the pattern, then fewer good customers declined, then no less fraud caught."""
    fdr_n = _rate(rows, code, "network_di", "declined_good", "n_good")
    fdr_i = _rate(rows, code, "issuer_inhouse", "declined_good", "n_good")
    catch_n = _rate(rows, code, "network_di", "declined_fraud", "n_fraud")
    catch_i = _rate(rows, code, "issuer_inhouse", "declined_fraud", "n_fraud")
    if None in (fdr_n, fdr_i, catch_n, catch_i):
        return "no_metrics"
    if fdr_n < 2 * fdr_rest:
        return "pattern_below_2x"
    if fdr_i >= fdr_n:
        return "issuer_declines_more_good"
    if catch_i < catch_n:
        return "issuer_catches_less_fraud"
    return None


def left_out(pattern, codes):
    """The hero segments the proposal does not route, each with its reason and the counts behind it."""
    _, _, fdr_rest = pattern_ratio(pattern, codes)
    hero = sorted({r["segment_code"] for r in pattern if r.get("is_hero_segment") in (True, "true")} - set(codes))
    out = []
    for c in hero:
        why = segment_check(pattern, c, fdr_rest)
        if why in (None, "no_metrics"):
            continue
        out.append({"segment_code": c, "reason": why,
                    "n_fraud": _count_of(pattern, c, "network_di", "n_fraud"),
                    "network_caught": _count_of(pattern, c, "network_di", "declined_fraud"),
                    "issuer_caught": _count_of(pattern, c, "issuer_inhouse", "declined_fraud"),
                    "network_declined_good": _count_of(pattern, c, "network_di", "declined_good"),
                    "issuer_declined_good": _count_of(pattern, c, "issuer_inhouse", "declined_good")})
    return out


def left_out_text(item):
    who = cohort_label([item["segment_code"]])
    if item["reason"] == "issuer_catches_less_fraud":
        return (f"Left out: {who}, where the issuer model caught {count(item['issuer_caught'])} of "
                f"{count(item['n_fraud'])} frauds and the network score {count(item['network_caught'])}.")
    if item["reason"] == "issuer_declines_more_good":
        return (f"Left out: {who}, where the issuer model would decline {count(item['issuer_declined_good'])} good "
                f"customers and the network score {count(item['network_declined_good'])}.")
    return f"Left out: {who}, where good customers are not declined much more often than everyone else."


def segments(n):
    """'two segments', 'one segment'."""
    return f"{COUNT_WORD.get(n, count(n))} segment{'' if n == 1 else 's'}"


def proposed_rows(current_rows, deciding_source, decline_threshold):
    out = []
    for c in current_rows:
        version = int(c["version_number"]) + 1
        out.append({"segment_code": c["segment_code"], "deciding_source": deciding_source,
                    "decline_threshold": float(decline_threshold), "review_threshold": review_threshold(decline_threshold),
                    "static_rules": [], "fraud_rule_id": c["fraud_rule_id"],
                    "rule_version_id": int(c["fraud_rule_id"]) * 1000 + version, "version_number": str(version),
                    "updated_at": None})
    return out


def render(pattern, replay, current_rows, deciding_source, decline_threshold):
    codes = [c["segment_code"] for c in current_rows]
    total = next(r for r in replay if r["segment_code"] == "ALL")
    first = pattern[0]
    ratio, fdr_in, fdr_rest = pattern_ratio(pattern, codes)
    n_days = int(first["window_label"].split()[-2])  # "the last 15 days"
    label = cohort_label(codes)
    delta = float(total["fraud_loss_delta"])
    loss = "unchanged" if delta == 0 else f"{'up' if delta > 0 else 'down'} {usd(delta)}"
    net = total["net_good_declines_avoided"]
    skipped = left_out(pattern, codes)
    card = {
        "title": f"Route {label} to the {SOURCE_LABEL[deciding_source]}",
        "the_pattern": " ".join([f"Today's routing declines {pct(fdr_in)} of good customers among {label}, "
                                 f"{ratio}x the rate for everyone else ({pct(fdr_rest)}, all card tiers, last "
                                 f"{n_days} days)."] + [left_out_text(x) for x in skipped]),
        "the_change": (f"Route the {segments(len(codes))} for {label} to the "
                       f"{SOURCE_LABEL[deciding_source]}, with a decline threshold of {threshold(decline_threshold)}."),
        "replay": (f"{count(net)} fewer good customers declined ({count(total['approvals_recovered'])} approved, "
                   f"{count(total['newly_declined_good'])} newly declined). Fraud caught: "
                   f"{count(total['fraud_caught_proposed'])} of {count(total['n_fraud'])}, was "
                   f"{count(total['fraud_caught_current'])}. Fraud loss: {loss}."),
        "before_you_approve": (f"Applies to new authorizations in {segments(len(codes))} only. "
                               "Reversible by approving a new version."),
        "revenue_kept": (f"{usd(total['revenue_kept'])} over the replay window, from {count(net)} fewer good-customer "
                         f"declines at an average recovered ticket of {usd(total['avg_ticket'])}, net of the "
                         f"fraud-loss change. {INTERCHANGE_LINE}"),
        "footer": FOOTER,
        "rail_labels": {"replay": f"Replay, last {n_days} days"},
    }
    numbers = {"ratio": ratio, "fdr_routing_segments": fdr_in, "fdr_other_segments": fdr_rest, "n_days": n_days,
               "decline_threshold": float(decline_threshold), "segment_count": len(codes), "left_out": skipped,
               **{k: v for k, v in total.items() if k != "segment_code"}}
    # The app's Replay model (frozen with the mock contract). approvals_recovered carries the net count, as the
    # mock does, so the revenue arithmetic on screen holds; the gross pair stays on the card and in replay_rows.
    app_replay = {"window": first["window_label"], "approvals_recovered": net,
                  "fraud_caught_baseline": total["fraud_caught_current"],
                  "fraud_caught_proposed": total["fraud_caught_proposed"], "fraud_loss_delta": delta,
                  "avg_fraud_amount": total["avg_fraud_amount"], "avg_ticket": total["avg_ticket"],
                  "interchange_rate": INTERCHANGE_RATE, "revenue_kept": total["revenue_kept"], "representative": True}
    return {"title": card.pop("title"), "card": card, "numbers": numbers, "replay_rows": replay,
            "proposed_rows": proposed_rows(current_rows, deciding_source, decline_threshold), "replay": app_replay}


def draft_routing_proposal(pattern_json, replay_json, current_rows_json, deciding_source, decline_threshold):
    """UC function entry point: JSON strings in, JSON string out."""
    return json.dumps(render(json.loads(pattern_json), json.loads(replay_json), json.loads(current_rows_json),
                             deciding_source, decline_threshold), sort_keys=True)
