#!/usr/bin/env python3
"""
Phase 1 -- the real-time enrichment + NBA pipeline (PDR Epic B, C, F).

Replays a scripted call utterance-by-utterance, runs the specialist agents,
orchestrates the NBA decision, applies guardrails, and writes:
  cc_silver.enriched_utterances   per-utterance enrichment
  cc_gold.recommendation_queue    surfaced cards (what the App renders)
  cc_gold.nba_decision_trace      reasoning trace (transparency)
  cc_gold.guardrail_audit         every guardrail firing

This is the batch/replay implementation of the loop. It uses the same agent code
the app calls live, so behaviour is identical -- what differs is only the clock.

Usage:
    python3 scripts/03_run_pipeline.py            # all 4 scenarios
    python3 scripts/03_run_pipeline.py 3          # one scenario
    python3 scripts/03_run_pipeline.py 3 --fast   # skip per-utterance sleeps
"""

import json
import sys
import time
import uuid
from datetime import datetime, timezone

from agents import nba_decide, operator_ask, run_perception_agents
from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, esc, load_generated, ok, sql, step, warn

NOW = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_profile(customer_id):
    """Assemble the C360 context the agents need."""
    rows = sql(f"""
        SELECT customer_id, name, tenure_years, segment, policies, open_claims,
               vulnerability_flag, vulnerability_status, sentiment_trend, arrears,
               multi_policy
        FROM {tfqn('gold', 'c360_profile')}
        WHERE customer_id = {esc(customer_id)}
    """)
    if not rows:
        raise RuntimeError(f"no C360 profile for {customer_id}")
    r = rows[0]
    policies = json.loads(r[4]) if r[4] else []
    open_claims = json.loads(r[5]) if r[5] else []

    claim_rows = sql(f"""
        SELECT claim_reference, claim_type, status, sla_breach, excess, value_estimate
        FROM {tfqn('gold', 'claims')}
        WHERE customer_id = {esc(customer_id)} AND is_open = TRUE
    """)
    sla_breach = any(str(c[3]).lower() == "true" for c in claim_rows)

    return {
        "customer_id": r[0],
        "name": r[1],
        "tenure_years": float(r[2]) if r[2] else 0.0,
        "segment": r[3],
        "policy_summary": "; ".join(
            f"{p['policy_type']} {p['cover_level']} ({p['policy_number']})"
            for p in policies) or "none",
        "cover_level": policies[0]["cover_level"] if policies else "unknown",
        "open_claim_summary": "; ".join(
            f"{c['claim_reference']} {c['claim_type']} status={c['status']}"
            for c in open_claims) or "none",
        "vulnerability_flag": str(r[6]).lower() == "true",
        "vulnerability_status": r[7],
        "sentiment_trend": r[8],
        "arrears": str(r[9]).lower() == "true",
        "multi_policy": str(r[10]).lower() == "true",
        "sla_breach": sla_breach,
    }


def clear_run(call_id):
    """Make re-runs idempotent."""
    for layer, name in [
        ("silver", "enriched_utterances"),
        ("gold", "recommendation_queue"),
        ("gold", "nba_decision_trace"),
        ("gold", "guardrail_audit"),
        ("gold", "operator_queries"),
    ]:
        sql(f"DELETE FROM {tfqn(layer, name)} WHERE call_id = {esc(call_id)}")


def run_call(call, fast=False, max_utterances=None):
    call_id = call["call_id"]
    scenario = call["scenario"]
    profile = load_profile(call["customer_id"])

    step(f"{call_id} | scenario {scenario} | {call['customer_name']}")
    print(f"    profile: {profile['policy_summary']}")
    print(f"    open claim: {profile['open_claim_summary']}")
    print(f"    vulnerability_flag={profile['vulnerability_flag']} "
          f"sla_breach={profile['sla_breach']}")
    clear_run(call_id)

    # Per-call state the guardrails read.
    state = {
        "vulnerability_flag": False,
        "fraud_signal_count": 0,
        "declined_products": set(),
        "shown_products": set(),
        "cards_this_call": 0,
        "last_coverage_seq": -99,
        "open_card_count": 0,   # informational only
    }
    rolling = ""
    stats = {"utterances": 0, "questions": 0, "cards": 0, "warned": 0,
             "vuln": 0, "fraud": 0, "latencies": []}

    utterances = call["utterances"]
    if max_utterances:
        utterances = utterances[:max_utterances]

    enriched_rows, rec_rows, trace_rows, audit_rows = [], [], [], []

    for u in utterances:
        rolling += f"{u['speaker']}: {u['text']}\n"
        stats["utterances"] += 1

        # ---- specialist agents (run concurrently -- they are independent)
        intent, csat, risk, docs = run_perception_agents(u, rolling, prefetch_docs=True)

        if risk.get("vulnerability"):
            state["vulnerability_flag"] = True
            stats["vuln"] += 1
        if risk.get("fraud"):
            state["fraud_signal_count"] += 1
            stats["fraud"] += 1
        if intent.get("is_question"):
            stats["questions"] += 1

        enriched_rows.append({
            "call_id": call_id, "seq": u["seq"], "ts": u["ts"].replace("Z", ""),
            "speaker": u["speaker"], "text": u["text"],
            "customer_id": call["customer_id"],
            "sentiment": csat["sentiment"], "sentiment_score": csat["score"],
            "intent": intent["intent"], "is_question": intent["is_question"],
            "trigger_intent": intent["intent"] if intent["is_question"] else None,
            "entities": intent.get("entities", {}),
            "vulnerability_signal": risk.get("vulnerability", False),
            "vulnerability_reason": risk.get("vulnerability_reason"),
            "fraud_signal": risk.get("fraud", False),
            "fraud_reason": risk.get("fraud_reason"),
            "enriched_at": NOW(),
        })

        # ---- NBA orchestration
        decision = nba_decide(u, intent, csat, risk, profile, state, docs=docs)
        stats["latencies"].append(decision["latency_ms"])

        selected_rec_id = None
        for cand in decision["selected"]:
            rec_id = f"REC-{uuid.uuid4().hex[:12]}"
            selected_rec_id = selected_rec_id or rec_id
            state["open_card_count"] += 1
            if cand.get("product_id"):
                state["shown_products"].add(cand["product_id"])
            if cand.get("once_key"):
                state[cand["once_key"]] = True
            stats["cards"] += 1
            if cand.get("warning_flag"):
                stats["warned"] += 1

            rec_rows.append({
                "rec_id": rec_id, "call_id": call_id,
                "customer_id": call["customer_id"],
                "utterance_seq": u["seq"], "utterance_ts": u["ts"].replace("Z", ""),
                "rec_type": cand["rec_type"], "action_text": cand["action_text"],
                "source_doc": cand.get("source_doc"),
                "source_clause": cand.get("source_clause"),
                "confidence": cand["confidence"],
                "trigger_intent": decision["trigger_intent"],
                "warning_flag": bool(cand.get("warning_flag")),
                "warning_reason": cand.get("warning_reason"),
                "status": "surfaced", "created_at": NOW(),
            })

            icon = "[WARN]" if cand.get("warning_flag") else "[card]"
            print(f"      {icon} {cand['rec_type']:<10} conf={cand['confidence']:.2f} "
                  f"{cand['action_text'][:78]}")
            if cand.get("warning_reason"):
                print(f"             -> {cand['warning_reason'][:88]}")

        if decision["candidates_evaluated"]:
            trace_rows.append({
                "decision_id": decision["decision_id"], "call_id": call_id,
                "utterance_seq": u["seq"],
                "trigger_intent": decision["trigger_intent"],
                "candidates": decision["candidates_evaluated"],
                "guardrails_fired": decision["guardrails_fired"],
                "selected_rec_id": selected_rec_id,
                "reasoning": decision["reasoning"],
                "latency_ms": decision["latency_ms"],
                "created_at": NOW(),
            })

        # Audit every non-pass verdict. The guardrail name comes from the fired
        # list rather than being parsed out of the human-readable reason, so the
        # audit table groups cleanly (the warning reason is prose, not an id).
        for c in decision["candidates_evaluated"]:
            if c["verdict"] == "pass":
                continue
            reason = c.get("guardrail_reason") or ""
            if c["verdict"] == "warn":
                guardrail = "vulnerability_warning"
            elif ":" in reason:
                guardrail = reason.split(":")[0].strip()
            else:
                guardrail = "unknown"
            audit_rows.append({
                "audit_id": f"AUD-{uuid.uuid4().hex[:12]}", "call_id": call_id,
                "rec_id": selected_rec_id,
                "guardrail": guardrail,
                "fired": True, "reason": reason,
                "operator_action": "pending" if c["verdict"] == "warn" else "n/a",
                "ts": NOW(),
            })

        if not fast:
            time.sleep(0.15)

    # ---- persist
    print(f"\n    writing {len(enriched_rows)} enriched, {len(rec_rows)} recs, "
          f"{len(trace_rows)} traces, {len(audit_rows)} audit rows")

    from db import insert_rows
    if enriched_rows:
        insert_rows(f"{tfqn('silver', 'enriched_utterances')}",
                    ["call_id", "seq", "ts", "speaker", "text", "customer_id",
                     "sentiment", "sentiment_score", "intent", "is_question",
                     "trigger_intent", "entities", "vulnerability_signal",
                     "vulnerability_reason", "fraud_signal", "fraud_reason",
                     "enriched_at"],
                    enriched_rows, batch_size=30, label="  enriched")
    if rec_rows:
        insert_rows(f"{tfqn('gold', 'recommendation_queue')}",
                    ["rec_id", "call_id", "customer_id", "utterance_seq",
                     "utterance_ts", "rec_type", "action_text", "source_doc",
                     "source_clause", "confidence", "trigger_intent",
                     "warning_flag", "warning_reason", "status", "created_at"],
                    rec_rows, batch_size=25, label="  recs")
    if trace_rows:
        insert_rows(f"{tfqn('gold', 'nba_decision_trace')}",
                    ["decision_id", "call_id", "utterance_seq", "trigger_intent",
                     "candidates", "guardrails_fired", "selected_rec_id",
                     "reasoning", "latency_ms", "created_at"],
                    trace_rows, batch_size=20, label="  traces")
    if audit_rows:
        insert_rows(f"{tfqn('gold', 'guardrail_audit')}",
                    ["audit_id", "call_id", "rec_id", "guardrail", "fired",
                     "reason", "operator_action", "ts"],
                    audit_rows, batch_size=25, label="  audit")

    lat = stats["latencies"]
    p95 = sorted(lat)[int(len(lat) * 0.95)] if lat else 0
    print(f"\n    SUMMARY {call_id}: {stats['utterances']} utterances, "
          f"{stats['questions']} questions, {stats['cards']} cards "
          f"({stats['warned']} warned), vuln={stats['vuln']}, fraud={stats['fraud']}")
    print(f"    NBA latency: avg={sum(lat)//max(len(lat),1)}ms p95={p95}ms "
          f"max={max(lat) if lat else 0}ms")
    return stats


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fast = "--fast" in sys.argv
    limit = None
    for a in sys.argv[1:]:
        if a.startswith("--limit="):
            limit = int(a.split("=")[1])

    calls = load_generated("transcripts.json")
    if args:
        want = {int(a) for a in args}
        calls = [c for c in calls if c["scenario"] in want]

    print("=" * 70)
    print(f"PIPELINE RUN -- {len(calls)} call(s){' [fast]' if fast else ''}")
    print("=" * 70)

    all_stats = []
    for call in calls:
        all_stats.append(run_call(call, fast=fast, max_utterances=limit))

    print("\n" + "=" * 70)
    tot_lat = [l for s in all_stats for l in s["latencies"]]
    print(f"TOTAL: {sum(s['utterances'] for s in all_stats)} utterances, "
          f"{sum(s['cards'] for s in all_stats)} cards, "
          f"{sum(s['warned'] for s in all_stats)} warned")
    if tot_lat:
        print(f"NBA latency across all calls: avg={sum(tot_lat)//len(tot_lat)}ms "
              f"p95={sorted(tot_lat)[int(len(tot_lat)*0.95)]}ms")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
