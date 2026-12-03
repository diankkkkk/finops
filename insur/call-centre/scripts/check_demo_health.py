#!/usr/bin/env python3
"""
Demo health check -- run after any tuning change, before showing the demo.

Exists because tuning the card-volume knobs silently broke the vulnerability
warning once: raising the confidence floor to 0.70 blocked Karen's 0.65-propensity
product card, and with no product card there was nothing for the warning to attach
to. The demo still "worked" -- it just quietly lost its most important moment.

These assertions encode what each scenario MUST do. If a knob change breaks one,
this fails loudly instead of at the customer.

Usage:
    python3 scripts/check_demo_health.py
Exit code 0 = safe to demo, 1 = something is broken.
"""

import sys

from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, sql

FAILS = []
WARNS = []


def check(label, ok, detail="", fatal=True):
    mark = "PASS" if ok else ("FAIL" if fatal else "WARN")
    print(f"  [{mark}] {label}" + (f" -- {detail}" if detail else ""))
    if not ok:
        (FAILS if fatal else WARNS).append(f"{label}: {detail}")


def scalar(q):
    rows = sql(q)
    return rows[0][0] if rows else None


def main():
    print("=" * 68)
    print("DEMO HEALTH CHECK")
    print("=" * 68)

    G = lambda n: tfqn('gold', n)
    S = lambda n: tfqn('silver', n)

    # ---- data present
    print("\nData foundation")
    check("243 utterances loaded",
          int(scalar(f"SELECT COUNT(*) FROM {tfqn('bronze', 'raw_utterances')}")) == 243)
    check("all 4 calls enriched",
          int(scalar(f"SELECT COUNT(DISTINCT call_id) FROM {S('enriched_utterances')}")) == 4)
    check("79 policy clauses indexed",
          int(scalar(f"SELECT COUNT(*) FROM {tfqn('rag', 'policy_documents')}")) == 79)

    # ---- every call must produce cards, and not too many
    print("\nCard volume (the point of the tuning)")
    rows = sql(f"SELECT call_id, COUNT(*) FROM {G('recommendation_queue')} "
               f"GROUP BY call_id ORDER BY call_id")
    counts = {r[0]: int(r[1]) for r in rows}
    for call in ("CALL-001", "CALL-002", "CALL-003", "CALL-004"):
        n = counts.get(call, 0)
        check(f"{call} has cards", n > 0, f"{n} cards")
        check(f"{call} not overloaded", n <= 8, f"{n} cards", fatal=False)
    total = sum(counts.values())
    print(f"        total: {total} cards across 4 calls")

    # ---- THE critical one: the vulnerability warning must fire
    print("\nScenario 3 -- vulnerability warning (US-C4)")
    warned = int(scalar(
        f"SELECT COUNT(*) FROM {G('recommendation_queue')} "
        f"WHERE call_id = 'CALL-003' AND warning_flag = TRUE") or 0)
    check("a warned product card exists", warned >= 1,
          f"{warned} warned card(s) -- this is the demo's key compliance moment")

    vuln = int(scalar(
        f"SELECT COUNT(*) FROM {S('enriched_utterances')} "
        f"WHERE call_id = 'CALL-003' AND vulnerability_signal = TRUE") or 0)
    check("vulnerability detected in transcript", vuln >= 1, f"{vuln} signal(s)")

    audit = int(scalar(
        f"SELECT COUNT(*) FROM {G('guardrail_audit')} "
        f"WHERE guardrail = 'vulnerability_warning'") or 0)
    check("warning written to the audit trail", audit >= 1, f"{audit} row(s)")

    # ---- scenario 2 must still recommend products
    print("\nScenario 2 -- product recommendation")
    prods = int(scalar(
        f"SELECT COUNT(*) FROM {G('recommendation_queue')} "
        f"WHERE call_id = 'CALL-002' AND rec_type = 'product'") or 0)
    check("product card(s) surfaced", prods >= 1, f"{prods} product card(s)")

    # ---- scenario 1 must NOT pitch (context guardrail)
    print("\nScenario 1 -- context guardrail suppresses pitching")
    p1 = int(scalar(
        f"SELECT COUNT(*) FROM {G('recommendation_queue')} "
        f"WHERE call_id = 'CALL-001' AND rec_type = 'product'") or 0)
    check("no product cards during the SLA breach", p1 == 0, f"{p1} product card(s)")

    # ---- scenario 4 fraud, and no false vulnerability
    print("\nScenario 4 -- fraud vs hardship discrimination")
    fraud = int(scalar(
        f"SELECT COUNT(*) FROM {S('enriched_utterances')} "
        f"WHERE call_id = 'CALL-004' AND fraud_signal = TRUE") or 0)
    check("fraud signals detected", fraud >= 2,
          f"{fraud} signal(s) -- FRD 3.1 needs >= 2")
    false_vuln = int(scalar(
        f"SELECT COUNT(*) FROM {S('enriched_utterances')} "
        f"WHERE call_id = 'CALL-004' AND vulnerability_signal = TRUE") or 0)
    check("no false vulnerability positive", false_vuln == 0,
          f"{false_vuln} -- Vincent is a fraud case, not a hardship case")

    # ---- cards must carry citations
    print("\nTransparency")
    uncited = int(scalar(
        f"SELECT COUNT(*) FROM {G('recommendation_queue')} "
        f"WHERE source_clause IS NULL") or 0)
    check("every card cites a source", uncited == 0, f"{uncited} uncited")

    traced = int(scalar(f"SELECT COUNT(*) FROM {G('nba_decision_trace')}") or 0)
    check("reasoning traces recorded", traced > 0, f"{traced} traces")

    # ---- latency, reported honestly
    print("\nLatency (informational)")
    row = sql(f"SELECT ROUND(AVG(latency_ms)), MAX(latency_ms), COUNT(*) "
              f"FROM {G('nba_decision_trace')}")
    if row and row[0][0] is not None:
        print(f"        decisions={row[0][2]}  avg={row[0][0]}ms  max={row[0][1]}ms")
        print("        (measured only over turns that produced a decision)")

    # ---- verdict
    print("\n" + "=" * 68)
    if FAILS:
        print(f"{len(FAILS)} FAILURE(S) -- DO NOT DEMO UNTIL FIXED:")
        for f in FAILS:
            print(f"  - {f}")
    else:
        print("ALL CRITICAL CHECKS PASSED -- safe to demo")
    if WARNS:
        print(f"\n{len(WARNS)} warning(s):")
        for w in WARNS:
            print(f"  - {w}")
    print("=" * 68)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
