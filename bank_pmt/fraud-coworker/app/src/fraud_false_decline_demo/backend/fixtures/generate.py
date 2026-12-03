"""Generate the mock fixtures from the gate 1 Interface. Deterministic: same seed, same bytes.

    uv run python -m fraud_false_decline_demo.backend.fixtures.generate

Every authorization is validated through `contract.ScoringRequest` / `contract.ScoringResponse`
before it is written, so a fixture can't drift from the Interface. Score shapes follow gate 1's
simulators (`src/common/vendor_sim.py`, `src/data/config/generator.yml`): the network score carries
the planted XB_TRAVEL penalty that ignores tenure, and routing version 1 is network DI plus static
rules at decline 700 / review 650.

The stream over-samples the hero cohort (a declined good customer every 11th authorization after
the hero) so beats 1 and 4 land on cue. The comparison counts are synthetic at gate 1's scale
(test window, days 76 to 90), not computed from these 2,000 rows.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ..contract import DISCLAIMER, SOURCES, ScoringRequest, ScoringResponse
from ..routing import (
    ALL_SEGMENTS,
    AUTH_STATUS,
    HERO_SEGMENTS,
    NETWORK_RULES,
    RESPONSE_CODE,
    decide,
    is_hero_cohort,
    mcc_group,
    rules_fired,
    score_band,
    segment_code,
)

SEED = 20261020
N_AUTHS = 2000
HERO_INDEX = 39  # the newest row when the feed first loads (initial cursor 40)
HERO_CADENCE = 11  # a hero-cohort good customer every 11th authorization after the hero
INITIAL_CURSOR = HERO_INDEX + 1
STREAM_START = datetime(2026, 10, 21, 14, 0, 0, tzinfo=UTC)
# The stream is shifted so the hero lands at 21:14 local in Lisbon (WEST, UTC+1), as in the demo script.
HERO_TS = datetime(2026, 10, 21, 20, 14, 0, tzinfo=UTC)
HERO_PRESENTATION = {"cardholder_name": "Sam K.", "merchant_name": "Hotel Avenida", "merchant_city": "Lisbon", "merchant_utc_offset_min": 60}
NO_PRESENTATION = {"cardholder_name": None, "merchant_name": None, "merchant_city": None, "merchant_utc_offset_min": 0}
OUT = Path(__file__).parent

ROUTING_V1 = {
    "deciding_source": NETWORK_RULES,
    "decline_threshold": 700.0,
    "review_threshold": 650.0,
    "static_rules": [
        {"name": "cnp_high_amount", "when": {"is_card_present": False, "amount_gte": 1500}, "points": 60},
        {"name": "digital_goods_cnp", "when": {"is_card_present": False, "mcc_group_in": ["DIG"], "amount_gte": 200}, "points": 40},
    ],
}
# The proposal routes the hero segments to the in-house model at t*, chosen on validation (gate 1 T4 method).
ROUTING_PROPOSED = {"deciding_source": "issuer_inhouse", "decline_threshold": 600.0, "review_threshold": 450.0, "static_rules": []}

MCCS = {
    "TRV": ["3001", "3005", "3501", "4511", "4722", "7011"],
    "GRO": ["5411", "5422", "5441", "5451"],
    "DIG": ["5815", "5816", "5817", "5818"],
    "RET": ["5311", "5651", "5732", "5912", "5999"],
}
AMOUNT_MU = {"TRV": math.log(620), "GRO": math.log(65), "DIG": math.log(30), "RET": math.log(95)}
TIERS = (("standard", 0.55), ("gold", 0.25), ("platinum", 0.15), ("enterprise", 0.05))
TIER_ORD = {"standard": 0, "gold": 1, "platinum": 2, "enterprise": 3}
INHOUSE_BASE = -3.2
MODEL_VERSION = "1"


def _weighted(rng: random.Random, pairs: tuple[tuple[str, float], ...]) -> str:
    return rng.choices([k for k, _ in pairs], weights=[w for _, w in pairs])[0]


def _clip(x: float) -> float:
    return round(min(max(x, 0.0), 999.0), 2)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def routing_rows(version: str, rule_version_base: int, spec: dict[str, Any], segments: tuple[str, ...]) -> list[dict[str, Any]]:
    """Rows shaped like Lakebase `routing.segment_routing_active`."""
    return [
        {
            "segment_code": seg,
            "deciding_source": spec["deciding_source"],
            "decline_threshold": spec["decline_threshold"],
            "review_threshold": spec["review_threshold"],
            "static_rules": spec["static_rules"],
            "fraud_rule_id": 1001 + ALL_SEGMENTS.index(seg),
            "rule_version_id": rule_version_base + ALL_SEGMENTS.index(seg),
            "version_number": version,
            "updated_at": "2026-10-19T00:00:00Z" if version == "1" else None,
        }
        for seg in segments
    ]


def _inhouse(rng: random.Random, is_fraud: bool, tenure_days: float, tier: str, xb_travel: bool, amount: float) -> tuple[float, float, list[dict[str, Any]]]:
    """In-house score from TreeSHAP-shaped contributions: margin = base + sum(contributions)."""
    feats: list[tuple[str, float, float]] = []
    u = rng.uniform
    feats.append(("tenure_days", round(tenure_days), -u(0.5, 1.1) if tenure_days >= 1826 else u(0.1, 0.7)))
    feats.append(("account_tier_ord", TIER_ORD[tier], -u(0.2, 0.6) if TIER_ORD[tier] >= 2 else u(0.0, 0.2)))
    nd = 1 if (is_fraud and rng.random() < 0.9) or (not is_fraud and rng.random() < 0.04) else 0
    feats.append(("new_device_7d", nd, u(1.6, 2.6) if nd else -u(0.3, 0.7)))
    xb30 = rng.randint(2, 7) if xb_travel and not is_fraud else rng.randint(0, 1)
    feats.append(("xb_travel_count_30d", xb30, -u(0.4, 0.9) if xb30 >= 2 else u(0.0, 0.3)))
    ratio = round(u(2.5, 6.0) if is_fraud else u(0.4, 1.8), 2)
    feats.append(("amount_to_avg_30d", ratio, u(0.6, 1.4) if ratio > 2 else -u(0.05, 0.4)))
    c1h = rng.randint(2, 6) if is_fraud else rng.randint(0, 1)
    feats.append(("txn_count_1h", c1h, u(0.5, 1.0) if c1h >= 2 else -u(0.05, 0.3)))
    secs = rng.randint(60, 1800) if is_fraud else rng.randint(3600, 400000)
    feats.append(("seconds_since_last_txn", secs, u(0.3, 0.8) if secs < 1800 else -u(0.05, 0.35)))
    feats.append(("log_amount", round(math.log(amount), 3), u(0.05, 0.4) if amount > 500 else -u(0.0, 0.2)))
    ews = round(u(0.5, 0.95) if is_fraud else u(0.0, 0.3), 3)
    feats.append(("ews_signal", ews, u(0.3, 0.7) if ews > 0.5 else -u(0.0, 0.2)))
    plaid = round(u(0.4, 0.9) if is_fraud else u(0.0, 0.3), 3)
    feats.append(("plaid_signal", plaid, u(0.2, 0.6) if plaid > 0.4 else -u(0.0, 0.2)))
    contribs = [(f, float(v), round(c, 4)) for f, v, c in feats]
    margin = round(INHOUSE_BASE + sum(c for _, _, c in contribs), 4)
    top = sorted(contribs, key=lambda t: abs(t[2]), reverse=True)[:5]
    reasons = [
        {"feature": f, "value": v, "contribution": c, "direction": "raises_risk" if c > 0 else "lowers_risk"}
        for f, v, c in top
    ]
    return _clip(999.0 * _sigmoid(margin)), margin, reasons


def _authorization(rng: random.Random, i: int, ts: datetime) -> dict[str, Any]:
    hero_slot = i == HERO_INDEX or (i > HERO_INDEX and (i - HERO_INDEX) % HERO_CADENCE == 0)
    if hero_slot:
        tenure_days = rng.uniform(2200, 5200)
        channel = rng.choice(["online", "online", "online", "mobile"])  # card-not-present; 4 items keep the RNG stream
        xb, group, tier, is_fraud = True, "TRV", rng.choice(["platinum", "platinum", "enterprise"]), False
    else:
        tenure_days = rng.choice([rng.uniform(0, 365), rng.uniform(365, 1826), rng.uniform(1826, 6000)])
        channel = _weighted(rng, (("pos", 0.5), ("online", 0.35), ("mobile", 0.15)))
        xb = rng.random() < 0.15
        group = _weighted(rng, (("TRV", 0.15 if not xb else 0.55), ("GRO", 0.3), ("DIG", 0.15), ("RET", 0.4)))
        tier = _weighted(rng, TIERS)
        is_fraud = rng.random() < 0.025
    mcc = rng.choice(MCCS[group])
    amount = round(math.exp(rng.gauss(AMOUNT_MU[group] + (0.6 if is_fraud else 0.0), 0.55)), 2)
    cp = channel == "pos"
    xb_travel = xb and mcc_group(mcc) == "TRV"

    if i == HERO_INDEX:  # the PRD example authorization, beat 1 and 2
        auth_id, pan, acct, amount, mcc, channel, cp, card = 4100231, 210044, 110044, 842.00, "3001", "online", False, "credit"
        tenure_days = 3800.0  # cardholder since 2016
        network = 812.0
    else:
        auth_id, pan, acct = 4100003 + i * 7, 200001 + i * 13, 100001 + i * 11
        card = _weighted(rng, (("credit", 0.55), ("debit", 0.35), ("prepaid", 0.04), ("commercial", 0.04), ("corporate", 0.02)))
        raw = 170 + 28 * math.log(amount) + (0 if cp else 35) + (250 if xb_travel else 0) + rng.gauss(0, 70)
        raw += 330 * rng.uniform(0.25, 1.0) if is_fraud else 0
        network = _clip(rng.uniform(705, 880) if hero_slot else raw)
    net_reason = "XB_TRAVEL" if xb_travel else ("RISK_PATTERN" if is_fraud and rng.random() < 0.7 else "BASELINE")

    plaid = _clip(180 + rng.gauss(0, 55) + (0 if cp else 25) + (rng.uniform(150, 360) if is_fraud else 0))
    plaid_reason = "LINK_FRESH" if is_fraud and rng.random() < 0.5 else ("ACCOUNT_SIGNAL" if plaid > 270 else "BASELINE")
    ews = _clip(170 + rng.gauss(0, 55) + (rng.uniform(150, 340) if is_fraud else 0) + (120 if tenure_days < 120 else 0))
    ews_reason = "NEW_ACCOUNT" if tenure_days < 120 else ("ACCOUNT_SIGNAL" if ews > 260 else "BASELINE")
    inhouse, margin, reasons = _inhouse(rng, is_fraud, tenure_days, tier, xb_travel, amount)
    if i == HERO_INDEX:
        inhouse = round(min(inhouse, 64.0), 2)

    currency = rng.choice(["EUR", "GBP", "JPY"]) if xb else "USD"
    if i == HERO_INDEX:
        currency = "EUR"
    request = {
        "authorization_id": auth_id,
        "pan_record_id": pan,
        "cardholder_account_id": acct,
        "request_timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "amount_requested": amount,
        "currency_code": currency,
        "merchant_category_code": mcc,
        "payment_channel": channel,
        "is_card_present": cp,
        "is_cross_border": xb,
        "card_type": card,
        "network_di_score": network,
        "network_di_reason_code": net_reason,
    }
    seg = segment_code(tenure_days, channel, xb, mcc)
    row = routing_rows("1", 2001, ROUTING_V1, (seg,))[0]
    by_source = {"network_di": network, "plaid": plaid, "ews": ews, "issuer_inhouse": inhouse}
    _, rec = decide(row, by_source, request)
    reason_codes = {"network_di": net_reason, "plaid": plaid_reason, "ews": ews_reason, "issuer_inhouse": reasons[0]["feature"]}
    lookup, model, routing_ms = round(rng.uniform(1.8, 5.5), 2), round(rng.uniform(2.5, 7.5), 2), round(rng.uniform(0.08, 0.4), 2)
    response = {
        "authorization_id": auth_id,
        "segment_code": seg,
        "scores": [
            {"source": s, "score": by_source[s], "score_band": score_band(by_source[s]), "reason_code": reason_codes[s], "simulated": s != "issuer_inhouse"}
            for s in SOURCES
        ],
        "inhouse_reasons": reasons,
        "inhouse_base_value": INHOUSE_BASE,
        "inhouse_margin": margin,
        "deciding_source": row["deciding_source"],
        "decline_threshold": row["decline_threshold"],
        "review_threshold": row["review_threshold"],
        "recommendation": rec,
        "rule_version_id": row["rule_version_id"],
        "routing_version": "1",
        "model_version": MODEL_VERSION,
        "feature_set_hash": hashlib.sha256(f"{auth_id}:{pan}:{acct}".encode()).hexdigest()[:16],
        "feature_source": "batch_seed",
        "feature_age_ms": rng.randint(40_000, 3_600_000),
        "timing_ms": {"feature_lookup": lookup, "model": model, "routing": routing_ms, "server_total": round(lookup + model + routing_ms + rng.uniform(0.3, 1.2), 2)},
        "disclaimer": DISCLAIMER,
    }
    ScoringRequest.model_validate(request)
    ScoringResponse.model_validate(response)
    context = {
        "account_tier": tier,
        "tenure_days": round(tenure_days),
        "is_hero_cohort": is_hero_cohort(seg, tier),
        "is_fraud": is_fraud,
        "label_source": "simulator",
        "auth_status": AUTH_STATUS[rec],
        "response_code": RESPONSE_CODE[rec],
        "rules_fired": rules_fired(row, request),
        **(HERO_PRESENTATION if i == HERO_INDEX else NO_PRESENTATION),
    }
    return {"request": request, "response": response, "context": context}


def _segment_metrics(rng: random.Random) -> list[dict[str, Any]]:
    rows = []
    for seg in ALL_SEGMENTS:
        hero = seg in HERO_SEGMENTS
        n_auth = rng.randint(9000, 14000) if hero else rng.randint(3000, 22000)
        n_fraud = round(n_auth * rng.uniform(0.004, 0.015))
        n_good = n_auth - n_fraud
        xb_travel = seg[3] == "X" and seg.endswith("TRV")
        net_fdr = rng.uniform(0.09, 0.13) if hero else (rng.uniform(0.05, 0.08) if xb_travel else rng.uniform(0.015, 0.035))
        net_catch = rng.uniform(0.92, 0.95) if hero else rng.uniform(0.84, 0.93)
        spec = {
            "network_di": (net_fdr, net_catch),
            "plaid": (rng.uniform(0.03, 0.05), rng.uniform(0.70, 0.80)),
            "ews": (rng.uniform(0.03, 0.05), rng.uniform(0.72, 0.82)),
            "issuer_inhouse": (rng.uniform(0.02, 0.03) if hero else rng.uniform(0.008, 0.02), min(net_catch + rng.uniform(0.005, 0.03), 0.99)),
        }
        for src in SOURCES:
            fdr, catch = spec[src]
            dg, df = round(fdr * n_good), round(catch * n_fraud)
            rows.append({
                "segment_code": seg,
                "score_source": src,
                "n_auth": n_auth,
                "n_good": n_good,
                "n_fraud": n_fraud,
                "declined_good": dg,
                "declined_fraud": df,
                "false_decline_rate": round(dg / n_good, 4),
                "fraud_catch": round(df / n_fraud, 4) if n_fraud else 0.0,
                "approval_rate": round(1 - (dg + df) / n_auth, 4),
                "is_hero_segment": hero,
            })
    return rows


def _proposal(metrics: list[dict[str, Any]], auths: list[dict[str, Any]]) -> dict[str, Any]:
    def total(src: str, key: str) -> int:
        return sum(r[key] for r in metrics if r["segment_code"] in HERO_SEGMENTS and r["score_source"] == src)

    def fdr(hero: bool) -> float:
        rows = [r for r in metrics if (r["segment_code"] in HERO_SEGMENTS) == hero and r["score_source"] == "network_di"]
        return sum(r["declined_good"] for r in rows) / sum(r["n_good"] for r in rows)

    recovered = total("network_di", "declined_good") - total("issuer_inhouse", "declined_good")
    caught_base, caught_new = total("network_di", "declined_fraud"), total("issuer_inhouse", "declined_fraud")
    avg_fraud_amount = 1100.0  # gate 1 cross_border_cashout median
    # The mean recovered ticket (DEMO-PRD section 4, S14-S16): hero-cohort good authorizations that version 1
    # declined and the proposed routing approves.
    recovered_tickets = [a["request"]["amount_requested"] for a in auths if _recovered(a)]
    avg_ticket = round(sum(recovered_tickets) / len(recovered_tickets), 2)
    fraud_loss_delta = round((caught_base - caught_new) * avg_fraud_amount, 2)
    hashes = [hashlib.sha256(f"prop-0001:{k}".encode()).hexdigest()[:12] for k in range(3)]
    return {
        "proposal_id": "prop-0001",
        "created_at": "2026-10-21T13:45:00Z",
        "proposed_by": "fraud-portfolio-agent",
        "title": "Route 5+ year cardholders on cross-border travel to the issuer model",
        "finding": (
            f"Good customers who have been with the issuer 5+ years and buy travel abroad are declined {fdr(True) / fdr(False):.1f}x more often than everyone else. "
            "The network score adds a travel penalty that ignores tenure."
        ),
        "segment_codes": list(HERO_SEGMENTS),
        "current_rows": routing_rows("1", 2001, ROUTING_V1, HERO_SEGMENTS),
        "proposed_rows": routing_rows("2", 3001, ROUTING_PROPOSED, HERO_SEGMENTS),
        "replay": {
            "window": "the last 15 days",
            "approvals_recovered": recovered,
            "fraud_caught_baseline": caught_base,
            "fraud_caught_proposed": caught_new,
            "fraud_loss_delta": fraud_loss_delta,
            "avg_fraud_amount": avg_fraud_amount,
            "avg_ticket": avg_ticket,
            "interchange_rate": 0.02,
            # Gross interchange on the fewer good-customer declines, net of the fraud-loss change (S14-S16).
            "revenue_kept": round(recovered * avg_ticket * 0.02 - fraud_loss_delta, 2),
            "representative": True,
        },
        "agent_trail": [
            {"seq": 1, "event": "segment_metrics_read", "source": "fraud.segment_metrics", "time": "13:44:02", "content_hash": hashes[0]},
            {"seq": 2, "event": "replay_computed", "source": "fraud.replay_routing", "time": "13:44:31", "content_hash": hashes[1]},
            {"seq": 3, "event": "proposal_drafted", "source": "model call", "time": "13:45:00", "content_hash": hashes[2]},
        ],
        "status": "pending_approval",
    }


def _recovered(a: dict[str, Any]) -> bool:
    """A hero-cohort good authorization that version 1 declined and the proposed routing approves."""
    req, resp, ctx = a["request"], a["response"], a["context"]
    if not ctx["is_hero_cohort"] or ctx["is_fraud"] or resp["recommendation"] != "decline":
        return False
    row = routing_rows("2", 3001, ROUTING_PROPOSED, (resp["segment_code"],))[0]
    return decide(row, {s["source"]: s["score"] for s in resp["scores"]}, req)[1] == "approve"


def _injector_pick(auths: list[dict[str, Any]]) -> int:
    """The FR-4 injector record, mirroring the live pick rule: a hero-cohort good authorization that version 1
    declined and the proposed routing approves. The newest one, so it is not already on screen."""
    for a in reversed(auths):
        if _recovered(a):
            return a["request"]["authorization_id"]
    raise ValueError("no injector record in the fixtures")


def _shift_to_hero(auths: list[dict[str, Any]]) -> None:
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    hero = datetime.strptime(auths[HERO_INDEX]["request"]["request_timestamp"], fmt).replace(tzinfo=UTC)
    delta = HERO_TS - hero
    for a in auths:
        t = datetime.strptime(a["request"]["request_timestamp"], fmt).replace(tzinfo=UTC) + delta
        a["request"]["request_timestamp"] = t.strftime(fmt)


def _t4_offline_result(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mock `fraud_ops.t4_offline_result` in the gate 1 column shape: per-segment test rows plus the hero row,
    baseline from the network score rows and in-house from the issuer model rows of the same metrics."""
    by = {(r["segment_code"], r["score_source"]): r for r in metrics}

    def row(scope: str, segs: list[str]) -> dict[str, Any]:
        base = [by[(s, "network_di")] for s in segs]
        inh = [by[(s, "issuer_inhouse")] for s in segs]
        n_good, n_fraud = sum(r["n_good"] for r in base), sum(r["n_fraud"] for r in base)
        fdr_b, fdr_i = sum(r["declined_good"] for r in base) / n_good, sum(r["declined_good"] for r in inh) / n_good
        return {
            "run_id": "t4-mock-20261020", "run_ts": "2026-10-20T12:00:00Z", "plant": "none", "scope": scope, "split": "test",
            "n_good": n_good, "n_fraud": n_fraud, "fdr_baseline": round(fdr_b, 6), "fdr_inhouse": round(fdr_i, 6),
            "catch_baseline": round(sum(r["declined_fraud"] for r in base) / n_fraud, 6),
            "catch_inhouse": round(sum(r["declined_fraud"] for r in inh) / n_fraud, 6),
            "t_star": ROUTING_PROPOSED["decline_threshold"], "relative_reduction": round(1 - fdr_i / fdr_b, 6),
            "ci_low": None, "ci_high": None, "passed": True if scope == "hero" else None,
        }

    return [row("hero", list(HERO_SEGMENTS))] + [row(s, [s]) for s in ALL_SEGMENTS]


# Gate 1 AC-25 source matrix (`src/gates/t4_offline_eval.py`): segments with at least 30 test fraud, every
# source held to the same 80% catch chosen on validation, compared on test.
MATRIX_MIN_FRAUD = 30


def _t4_source_matrix(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mock `fraud_ops.t4_source_matrix` in the gate 1 column shape. Own RNG, so the other fixtures keep their bytes.
    The network score carries the cross-border travel penalty; the issuer model wins the hero segments, and the
    other segments are won by whichever source the draw favours, as on the real run."""
    rng = random.Random(SEED + 25)
    counts = {r["segment_code"]: (r["n_good"], r["n_fraud"]) for r in metrics if r["score_source"] == "network_di"}
    out = []
    for seg in ALL_SEGMENTS:
        n_good, n_fraud = counts[seg]
        if n_fraud < MATRIX_MIN_FRAUD:
            continue
        hero, xb_travel = seg in HERO_SEGMENTS, seg[3] == "X" and seg.endswith("TRV")
        fdr_range = {
            "network_di": (0.05, 0.07) if hero else ((0.03, 0.05) if xb_travel else (0.008, 0.03)),
            "plaid": (0.01, 0.03), "ews": (0.01, 0.03),
            "issuer_inhouse": (0.006, 0.009) if hero else (0.008, 0.03),
        }
        rows = []
        for src in SOURCES:
            dg, caught = round(n_good * rng.uniform(*fdr_range[src])), round(n_fraud * rng.uniform(0.76, 0.85))
            rows.append({
                "run_id": "t4-mock-20261020", "run_ts": "2026-10-20T12:00:00Z", "plant": "none", "segment_code": seg,
                "source": src, "n_good": n_good, "n_fraud": n_fraud, "threshold_used": round(rng.uniform(420, 760), 1),
                "fdr": round(dg / n_good, 6), "catch": round(caught / n_fraud, 6),
            })
        best = min(r["fdr"] for r in rows)
        out += [{**r, "is_lowest_fdr": r["fdr"] == best} for r in rows]
    return out


def generate() -> dict[str, Any]:
    rng = random.Random(SEED)
    ts, auths = STREAM_START, []
    for i in range(N_AUTHS):
        auths.append(_authorization(rng, i, ts))
        ts += timedelta(seconds=rng.uniform(0.6, 2.4))
    _shift_to_hero(auths)
    metrics = _segment_metrics(rng)
    return {
        "authorizations": auths,
        "routing_v1": routing_rows("1", 2001, ROUTING_V1, ALL_SEGMENTS),
        "segment_metrics": metrics,
        "t4_offline_result": _t4_offline_result(metrics),
        "t4_source_matrix": _t4_source_matrix(metrics),
        "proposals": [_proposal(metrics, auths)],
        "meta": {"seed": SEED, "initial_cursor": INITIAL_CURSOR, "hero_authorization_id": 4100231, "hero_cadence": HERO_CADENCE,
                 "injector_authorization_id": _injector_pick(auths)},
    }


def main() -> None:
    for name, payload in generate().items():
        (OUT / f"{name}.json").write_text(json.dumps(payload, separators=(",", ":")) + "\n")
        print(f"wrote {name}.json ({len(payload) if isinstance(payload, list) else 'meta'})")


if __name__ == "__main__":
    main()
