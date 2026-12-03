"""Presenter card (PRESENTER, 2026-10-23): one read-only page of the live values the call will show, each with
the row it came from. Run from a laptop with the CLI profile: scripts/presenter_card.sh.

Reads only: GET routes of the live app (as you), fraud_ops.gate_run and fraud_ops.injector_pick on the SQL warehouse, and
the committed Genie space config. The FAIL banner is src/demo/preflight.run_checks itself (grants and Genie
skipped here: the grants check runs a job and the Genie check posts a question). Nothing here writes.

Sections:
- Beat 1: the newest hero-cohort false decline in the feed, opened through GET /api/auth/{id}.
- Beat 2: the T4 source matrix (GET /api/source-matrix) and its pooled hero tiles (GET /api/comparison/cohort),
  with the fraud_ops.gate_run row of that T4 run and the basis line the screen prints.
- Beat 3: the one pending proposal (GET /api/proposals): segments, good declines avoided, fraud caught before
  and after, revenue kept, the issuer threshold.
- Beat 4: the latest fraud_ops.injector_pick row, and whether it sits in a segment the pending proposal routes.
- Close: the six trusted Genie questions, word for word from src/genie/space.json.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.demo import preflight  # noqa: E402

SPACE_CONFIG = ROOT / "src" / "genie" / "space.json"
CLOSE_QUESTIONS = 6
NETWORK, ISSUER = "network_di", "issuer_inhouse"
SOURCE_NAMES = {"network_di": "Network score", "plaid": "Consortium score", "ews": "Bureau score",
                "issuer_inhouse": "Issuer model"}


class Unavailable(Exception):
    """A section that could not be read; the card says why instead of printing a number."""


def _get(p, path):
    try:
        return p.api("GET", path)
    except Exception as e:  # an older app build may not serve a route yet
        raise Unavailable(f"GET {path}: {type(e).__name__}: {e}") from e


def _pct(x):
    return "n/a" if x is None else f"{float(x) * 100:.1f}%"


def _money(x, currency="USD"):
    return f"{currency} {float(x):,.2f}"


def _score(x):
    """The 0 to 999 display the app uses (contract.ts scoreText): below 0.5 but above 0 reads "<1"."""
    x = float(x)
    return "<1" if 0 < x < 0.5 else f"{x:.0f}"


def close_questions(path=SPACE_CONFIG, n=CLOSE_QUESTIONS):
    space = json.loads(path.read_text())
    serialized = space["serialized_space"]
    serialized = json.loads(serialized) if isinstance(serialized, str) else serialized
    return [q["question"][0] for q in serialized["config"]["sample_questions"]][:n]


def beat1(p):
    items = _get(p, f"/api/feed?limit={preflight.FEED_ROWS}").get("items") or []
    heroes = [x for x in items if x["context"]["is_hero_cohort"] and not x["context"]["is_fraud"]
              and x["response"]["recommendation"] == "decline"]
    if not heroes:
        raise Unavailable(f"no hero-cohort false decline in the last {len(items)} feed rows")
    auth_id = heroes[0]["request"]["authorization_id"]
    a = _get(p, f"/api/auth/{auth_id}")
    req, resp, ctx = a["request"], a["response"], a["context"]
    return {"authorization_id": auth_id, "cardholder": ctx.get("cardholder_name"), "merchant": ctx.get("merchant_name"),
            "city": ctx.get("merchant_city"), "amount": _money(req["amount_requested"], req.get("currency_code", "USD")),
            "network_score": _score(req["network_di_score"]), "threshold": _score(resp["decline_threshold"]),
            "segment": resp["segment_code"], "tier": ctx.get("account_tier"), "tenure_days": ctx.get("tenure_days"),
            "received_at": ctx.get("received_at") or req.get("request_timestamp"),
            "source": f"GET /api/auth/{auth_id} (newest hero false decline of GET /api/feed)"}


def gate_row(p, run_id):
    rows = p.sql(f"SELECT gate_id, run_id, git_sha, plant, passed, run_ts FROM {p.t('fraud_ops', 'gate_run')} "
                 "WHERE run_id = :run_id", run_id=run_id)
    if not rows:
        raise Unavailable(f"no fraud_ops.gate_run row for {run_id}")
    r = rows[0]
    return f"fraud_ops.gate_run {r['gate_id']} {r['run_id']} at {str(r['git_sha'])[:7]}, plant {r['plant']}, passed {r['passed']}"


def beat2(p):
    m = _get(p, "/api/source-matrix")
    catch, window = float(m["matrix_catch"]), m["window"]
    window = window if window.startswith("the ") else f"the {window}"  # the app sends "last 15 days"
    hero = [r for r in m["rows"] if r["segment_code"] in m["hero_segments"]]
    by_seg = {}
    for r in hero:
        by_seg.setdefault(r["segment_code"], {})[r["source"]] = r
    segments = [{"segment": s, "network_fdr": _pct(v.get(NETWORK, {}).get("fdr")),
                 "issuer_fdr": _pct(v.get(ISSUER, {}).get("fdr")),
                 "lowest": SOURCE_NAMES.get(next((k for k, r in v.items() if r["is_lowest_fdr"]), ""), "none")}
                for s, v in sorted(by_seg.items())]
    out = {"t4_run_id": m["t4_run_id"], "matrix_source": m["source"], "gate": gate_row(p, m["t4_run_id"]),
           "basis": (f"Each source at {catch * 100:.0f}% fraud catch on validation, segment by segment, "
                     f"then measured on {window}."),
           "segments": segments, "source": f"GET /api/source-matrix ({m['source']} run {m['t4_run_id']})"}
    try:
        c = _get(p, "/api/comparison/cohort")
        tiles = {t["score_source"]: t for t in c["sources"]}
        out["tiles"] = {"network_fdr": _pct(tiles.get(NETWORK, {}).get("false_decline_rate")),
                        "issuer_fdr": _pct(tiles.get(ISSUER, {}).get("false_decline_rate")),
                        "same_run": c.get("t4_run_id") == m["t4_run_id"],
                        "source": f"GET /api/comparison/cohort (run {c.get('t4_run_id', 'not stated')})"}
    except (Unavailable, KeyError) as e:
        out["tiles"] = {"unavailable": str(e)}
    return out


def pending_proposal(p):
    body = _get(p, "/api/proposals")
    pending = [x for x in preflight._items(body, "proposals") if x.get("status") == "pending_approval"]
    if len(pending) != 1:
        raise Unavailable(f"{len(pending)} pending proposals in the app, need exactly 1 (run scripts/demo_reset.sh)")
    return pending[0]


def beat3(prop):
    r = prop["replay"]
    thresholds = sorted({float(x["decline_threshold"]) for x in prop["proposed_rows"]})
    segs = list(prop["segment_codes"])
    return {"proposal_id": prop["proposal_id"], "segment_count": len(segs), "segments": segs,
            "good_declines_avoided": r["approvals_recovered"],
            "fraud_caught": f"{r['fraud_caught_baseline']} before, {r['fraud_caught_proposed']} after",
            "revenue_kept": _money(r["revenue_kept"]), "window": r["window"],
            "threshold": ", ".join(_score(t) for t in thresholds),
            "source": f"GET /api/proposals {prop['proposal_id']} (hash {str(prop['proposal_hash'])[:12]})"}


def beat4(p, prop):
    rows = p.sql(f"SELECT pick_id, authorization_id, picked_at, get_json_object(response, '$.segment_code') AS segment_code "
                 f"FROM {p.t('fraud_ops', 'injector_pick')} ORDER BY picked_at DESC LIMIT 1")
    if not rows:
        raise Unavailable("no fraud_ops.injector_pick row")
    r = rows[0]
    routed = list(prop["segment_codes"]) if prop else []
    return {"authorization_id": r["authorization_id"], "segment": r["segment_code"], "routed": routed,
            "in_routed_segment": r["segment_code"] in routed,
            "source": f"fraud_ops.injector_pick {r['pick_id']} at {r['picked_at']}"}


def gather(p, *, expect_sha):
    checks = preflight.run_checks(p, expect_sha=expect_sha, skip_grants=True, skip_genie=True)
    card = {"checks": checks}
    for name, fn in (("beat1", lambda: beat1(p)), ("beat2", lambda: beat2(p))):
        try:
            card[name] = fn()
        except Unavailable as e:
            card[name] = {"unavailable": str(e)}
    try:
        prop = pending_proposal(p)
        card["beat3"] = beat3(prop)
    except Unavailable as e:
        prop, card["beat3"] = None, {"unavailable": str(e)}
    try:
        card["beat4"] = beat4(p, prop)
    except Unavailable as e:
        card["beat4"] = {"unavailable": str(e)}
    card["close"] = close_questions()
    return card


def _section(lines, title, d, fields):
    lines.append(f"## {title}")
    if "unavailable" in d:
        lines.append(f"- NOT AVAILABLE: {d['unavailable']}")
    else:
        lines += [f"- {label}: {d[key]}" for label, key in fields if d.get(key) is not None]
        lines.append(f"- Source: {d['source']}")
    lines.append("")


def render(card, when):
    failed = [c for c in card["checks"] if not c.ok]
    lines = [f"# Presenter card, {when:%Y-%m-%d %H:%M}Z", ""]
    if failed:
        lines.append(f"> **PREFLIGHT FAIL ({len(failed)})**: do not present until scripts/preflight.sh passes.")
        lines += [f"> - {c.name}: {c.detail}" for c in failed]
    else:
        lines.append("> Preflight: all run checks PASS (grants and Genie not run by the card; run scripts/preflight.sh).")
    lines.append("")
    _section(lines, "Beat 1: a good customer just got declined", card["beat1"],
             [("Authorization", "authorization_id"), ("Cardholder", "cardholder"), ("Tier", "tier"),
              ("Tenure (days)", "tenure_days"), ("Merchant", "merchant"), ("City", "city"), ("Amount", "amount"),
              ("Network score", "network_score"), ("Decline threshold", "threshold"), ("Segment", "segment"),
              ("Received", "received_at")])
    b2 = card["beat2"]
    lines.append("## Beat 2: no single source wins everywhere")
    if "unavailable" in b2:
        lines += [f"- NOT AVAILABLE: {b2['unavailable']}", ""]
    else:
        lines += [f"- Basis (on screen): {b2['basis']}", f"- T4 run: {b2['gate']}", "",
                  "| Hero segment | Network score FDR | Issuer model FDR | Fewest false declines |", "|---|---|---|---|"]
        lines += [f"| {s['segment']} | {s['network_fdr']} | {s['issuer_fdr']} | {s['lowest']} |" for s in b2["segments"]]
        t = b2["tiles"]
        lines.append("")
        if "unavailable" in t:
            lines.append(f"- Hero tiles: NOT AVAILABLE ({t['unavailable']})")
        else:
            same = "" if t["same_run"] else " (WARNING: not the matrix's T4 run)"
            lines.append(f"- Hero tiles: network score {t['network_fdr']}, issuer model {t['issuer_fdr']}{same}. Source: {t['source']}")
        lines += [f"- Source: {b2['source']}", ""]
    _section(lines, "Beat 3: the agent found the pattern", card["beat3"],
             [("Proposal", "proposal_id"), ("Segments routed", "segment_count"), ("Segment codes", "segments"),
              ("Good declines avoided", "good_declines_avoided"), ("Fraud caught", "fraud_caught"),
              ("Revenue kept (net)", "revenue_kept"), ("Issuer decline threshold", "threshold"), ("Window", "window")])
    b4 = dict(card["beat4"])
    if "in_routed_segment" in b4:
        b4["routed_check"] = "yes" if b4["in_routed_segment"] else f"NO: proposal routes {b4['routed']}"
    _section(lines, "Beat 4: a person approves", b4,
             [("Next authorization (injector pick)", "authorization_id"), ("Segment", "segment"),
              ("In a routed segment", "routed_check")])
    lines.append("## Close: Genie (about 20 s per answer; ask one while talking)")
    lines += [f"{i}. {q}" for i, q in enumerate(card["close"], 1)]
    lines += ["", f"Source: {SPACE_CONFIG.relative_to(ROOT)} sample_questions 1 to {len(card['close'])}", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default="disputes")
    ap.add_argument("--profile", default="disputes-demo")
    ap.add_argument("--expect-sha", default=None, help="git SHA the deployed jobs must carry (default: HEAD)")
    ap.add_argument("--out", default=None, help="markdown path (default: docs/presenter-card-<date>.md)")
    args = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    card = gather(preflight.LiveProbe(args.target, args.profile), expect_sha=args.expect_sha or preflight.git_head())
    text = render(card, now)
    out = Path(args.out) if args.out else ROOT / "docs" / f"presenter-card-{now:%Y-%m-%d}.md"
    out.write_text(text)
    print(text)
    print(f"Wrote {out}")
    return 0 if all(c.ok for c in card["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
