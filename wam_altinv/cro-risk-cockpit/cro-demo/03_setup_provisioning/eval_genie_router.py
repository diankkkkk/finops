"""eval_genie_router.py — Regression test for the multi-Genie router.

Hits `/api/chat` with N representative questions and verifies the LLM router
sends each to its expected space. Includes the keyword-overlap traps that
have bitten us in production (IRRBB-with-CET1-yardstick, CCAR-vs-credit-loss,
intraday-vs-FR2052a).

Usage:
  python eval_genie_router.py
  python eval_genie_router.py --host https://global-risk-cockpit-7474655815024512.aws.databricksapps.com

Exit code is the number of misroutes (0 = pass).
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
import ssl
import urllib.request
import urllib.error


DEFAULT_HOST = "https://global-risk-cockpit-7474655815024512.aws.databricksapps.com"

# (question, expected_space, why_it_could_trip_the_router)
CASES: list[tuple[str, str, str]] = [
    # — Market —
    ("Which fund has the largest VaR 95?",                          "market",    "happy path"),
    ("Top 5 CS01 issuers in this fund",                             "market",    "happy path"),
    ("Compare VaR by sector for SCOTIA_GBM_LATAM",                  "market",    "happy path"),
    ("Which ETF has the worst 1-day drawdown?",                     "market",    "ETF-only — must not go to capital"),
    ("Show the lineage of the Fed hawkish pivot signal",            "market",    "risk signal lineage"),

    # — Liquidity & ALM (including the trap that bit us in prod) —
    ("What is the current LCR for the bank?",                       "liquidity", "happy path"),
    ("Show NSFR trend for the last 30 days",                        "liquidity", "happy path"),
    ("Which IRRBB scenario has the worst ΔEVE % of CET1?",          "liquidity", "TRAP: CET1 is just the yardstick"),
    ("Show the NII projection for the parallel up scenario",        "liquidity", "NII → liquidity, not capital"),
    ("What is the repricing gap by bucket?",                        "liquidity", "repricing gap → liquidity"),
    ("Largest intraday peak gap by payment system this week",       "liquidity", "intraday → liquidity"),
    ("Top 10 unsecured wholesale funding counterparties",           "liquidity", "funding concentration"),
    ("FR 2052a HQLA composition for the most recent date",          "liquidity", "FR 2052a DATA → liquidity (not oprisk)"),

    # — Capital & CCAR —
    ("What is our current CET1 ratio and buffer headroom?",         "capital",   "bare CET1 ratio → capital"),
    ("What is the CET1 trough across the 3 CCAR scenarios?",        "capital",   "CCAR trough → capital"),
    ("Show RWA breakdown by business line",                         "capital",   "RWA → capital"),
    ("Show CET1 trajectory under Severely Adverse scenario",        "capital",   "CCAR scenario → capital"),
    ("What was the result of our last CCAR submission?",            "capital",   "CCAR history → capital"),

    # — Op Risk & Compliance —
    ("Which Basel 7 event type has the highest TTM losses?",        "oprisk",    "Basel 7 → oprisk"),
    ("Which KRI is closest to its red threshold?",                  "oprisk",    "KRI → oprisk"),
    ("Show op risk SMA capital trend for the last quarter",         "oprisk",    "SMA → oprisk"),
    ("What's our FR 2052a submission on-time rate?",                "oprisk",    "FR 2052a SUBMISSION TRACK RECORD → oprisk"),

    # — Cross-domain (should fall back to wide) —
    ("Compare CCAR trough CET1 against op risk loss trends",        "wide",      "explicit two-domain → mixed → wide"),
    ("How does our LCR move when CCAR Severely Adverse hits?",      "wide",      "explicit two-domain → mixed → wide"),

    # — Off-topic (should be low confidence → wide) —
    ("What is the weather forecast for tomorrow?",                  "wide",      "off-topic → low conf → wide"),
]


# Multi-turn cases: each is a list of (question, expected_space) pairs run in
# the same conv_id. The previous-turn pinning bug let one topic poison the next.
MULTITURN_CASES: list[tuple[str, list[tuple[str, str]]]] = [
    ("IRRBB then CS01 (the prod bug)", [
        ("Which IRRBB scenario has the worst ΔEVE % of CET1?", "liquidity"),
        ("Top 5 CS01 issuers",                                 "market"),
    ]),
    ("Capital then Op Risk", [
        ("What is our current CET1 ratio?",                    "capital"),
        ("Which KRI is closest to its red threshold?",         "oprisk"),
    ]),
    ("Market then Liquidity", [
        ("Which fund has the largest VaR 95?",                 "market"),
        ("What is the current LCR for the bank?",              "liquidity"),
    ]),
    ("Liquidity then Capital", [
        ("Show NSFR trend for the last 30 days",               "liquidity"),
        ("Show CET1 trajectory under Severely Adverse",        "capital"),
    ]),
]


def call_chat(host: str, question: str, token: str,
              conv_id: str = "", history: list | None = None) -> dict:
    body = json.dumps({
        "message": question,
        "fund_id": "GLOBAL_ALPHA",
        "history": history or [],
        "conv_id": conv_id,
    }).encode()
    req = urllib.request.Request(
        f"{host}/api/chat",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    # Corporate cert chain on the laptop fails strict verification; trust the host.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read()[:200]!r}"}
    except Exception as e:
        return {"error": str(e)}


def get_token() -> str:
    r = subprocess.run(
        ["databricks", "auth", "token", "--profile", "fevm-suresh"],
        capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0:
        sys.exit(f"databricks auth token failed: {r.stderr}")
    return json.loads(r.stdout)["access_token"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--limit", type=int, default=0, help="Only run first N cases (0 = all)")
    args = ap.parse_args()

    token = get_token()
    cases = CASES[: args.limit] if args.limit else CASES

    pass_n = 0
    fail_n = 0
    fails: list[tuple[str, str, str, dict]] = []

    print(f"\nRouting eval — {len(cases)} cases against {args.host}\n")
    print(f"  {'EXPECTED':10}  {'ACTUAL':10}  {'CONF':5}  {'OUTCOME':6}  QUESTION")
    print(f"  {'-'*10}  {'-'*10}  {'-'*5}  {'-'*6}  {'-'*60}")

    for q, expected, why in cases:
        res = call_chat(args.host, q, token)
        if res.get("error"):
            print(f"  {'?':10}  {'ERROR':10}  {'-':5}  {'ERR':6}  {q[:60]}")
            print(f"      → {res['error']}")
            fail_n += 1
            fails.append((q, expected, "ERROR", res))
            continue
        r = res.get("routing", {})
        actual = r.get("space", "?")
        conf = float(r.get("confidence", 0.0) or 0.0)
        ok = (actual == expected)
        marker = "PASS" if ok else "FAIL"
        if ok:
            pass_n += 1
        else:
            fail_n += 1
            fails.append((q, expected, actual, r))
        print(f"  {expected:10}  {actual:10}  {conf:.2f}   {marker:6}  {q[:60]}")

    print(f"\nSingle-turn: {pass_n}/{len(cases)} pass · {fail_n} fail")

    # ---- Multi-turn ----
    mt_pass = 0
    mt_fail = 0
    print(f"\nMulti-turn — {len(MULTITURN_CASES)} scenarios (topic-switch within one conv_id)\n")
    for label, turns in MULTITURN_CASES:
        print(f"  scenario: {label}")
        conv_id = ""
        for q, expected in turns:
            res = call_chat(args.host, q, token, conv_id=conv_id)
            if res.get("error"):
                print(f"    ERROR: {res['error']}")
                mt_fail += 1
                break
            r = res.get("routing", {})
            actual = r.get("space", "?")
            conf = float(r.get("confidence", 0.0) or 0.0)
            switched = r.get("switched", False)
            ok = (actual == expected)
            marker = "PASS" if ok else "FAIL"
            sw_tag = " (switched)" if switched else ""
            print(f"    {marker:4}  exp={expected:10}  got={actual:10}  conf={conf:.2f}{sw_tag}  | {q[:55]}")
            if ok:
                mt_pass += 1
            else:
                mt_fail += 1
                fails.append((q, expected, actual, r))
            conv_id = res.get("conv_id", "") or conv_id

    total_pass = pass_n + mt_pass
    total_fail = fail_n + mt_fail
    print(f"\nMulti-turn: {mt_pass}/{mt_pass+mt_fail} pass · {mt_fail} fail")
    print(f"\nOVERALL: {total_pass}/{total_pass+total_fail} pass · {total_fail} fail")

    if fails:
        print(f"\nFailures:")
        for q, exp, act, r in fails:
            reason = r.get("reason", "?") if isinstance(r, dict) else "?"
            print(f"  - [{exp} → {act}] {q}")
            print(f"      router said: {reason}")

    return total_fail


if __name__ == "__main__":
    sys.exit(main())
