#!/usr/bin/env python3
"""
Phase 1 / Epic F -- Gold analytics views, Lakeview dashboard and Genie space.

Builds the supervisor/compliance/CX analytics layer (US-F1/F2, US-E5) over the
same tables the live console reads, which is the "one platform, two latencies"
proof point.

Usage:
    python3 scripts/04_deploy_analytics.py
"""

import json
import sys

from db import schema_fqn, tfqn
from db import (CATALOG, SCHEMA_PREFIX as SP, WAREHOUSE_ID, api, esc, ok, sql,
                step, warn)


def create_views():
    step("Creating Gold analytics views")

    views = {
        # Suggestion effectiveness -- shown vs accepted vs dismissed by type.
        "v_suggestion_effectiveness": f"""
            SELECT r.rec_type,
                   r.call_id,
                   COUNT(*)                                                   AS shown,
                   SUM(CASE WHEN r.status = 'accepted'  THEN 1 ELSE 0 END)     AS accepted,
                   SUM(CASE WHEN r.status = 'dismissed' THEN 1 ELSE 0 END)     AS dismissed,
                   SUM(CASE WHEN r.warning_flag         THEN 1 ELSE 0 END)     AS warned,
                   ROUND(AVG(r.confidence), 3)                                 AS avg_confidence
            FROM {tfqn('gold', 'recommendation_queue')} r
            GROUP BY r.rec_type, r.call_id
        """,
        # Guardrail audit -- what fired and what the operator then did.
        "v_guardrail_audit": f"""
            SELECT g.guardrail,
                   g.call_id,
                   COUNT(*)                                                        AS fired,
                   SUM(CASE WHEN g.operator_action = 'dismissed' THEN 1 ELSE 0 END) AS then_dismissed,
                   SUM(CASE WHEN g.operator_action = 'accepted'  THEN 1 ELSE 0 END) AS then_accepted,
                   SUM(CASE WHEN g.operator_action = 'pending'   THEN 1 ELSE 0 END) AS awaiting
            FROM {tfqn('gold', 'guardrail_audit')} g
            GROUP BY g.guardrail, g.call_id
        """,
        # Call-level summary for the manager view.
        "v_call_summary": f"""
            SELECT e.call_id,
                   MIN(e.customer_id)                                          AS customer_id,
                   COUNT(*)                                                    AS utterances,
                   SUM(CASE WHEN e.is_question           THEN 1 ELSE 0 END)     AS questions,
                   SUM(CASE WHEN e.vulnerability_signal  THEN 1 ELSE 0 END)     AS vulnerability_signals,
                   SUM(CASE WHEN e.fraud_signal          THEN 1 ELSE 0 END)     AS fraud_signals,
                   ROUND(AVG(e.sentiment_score), 3)                            AS avg_sentiment,
                   ROUND(MIN(e.sentiment_score), 3)                            AS worst_sentiment
            FROM {tfqn('silver', 'enriched_utterances')} e
            GROUP BY e.call_id
        """,
        # Complaint / topic trends for the CX persona.
        "v_intent_trends": f"""
            SELECT e.intent,
                   COUNT(*)                          AS mentions,
                   COUNT(DISTINCT e.call_id)         AS calls,
                   ROUND(AVG(e.sentiment_score), 3)  AS avg_sentiment
            FROM {tfqn('silver', 'enriched_utterances')} e
            WHERE e.speaker = 'customer' AND e.intent NOT IN ('operator_turn', 'smalltalk')
            GROUP BY e.intent
        """,
        # NBA decision latency -- the empirical answer to PDR risk R7.
        "v_nba_latency": f"""
            SELECT t.call_id,
                   COUNT(*)                        AS decisions,
                   ROUND(AVG(t.latency_ms))        AS avg_ms,
                   MAX(t.latency_ms)               AS max_ms,
                   ROUND(PERCENTILE(t.latency_ms, 0.95)) AS p95_ms
            FROM {tfqn('gold', 'nba_decision_trace')} t
            GROUP BY t.call_id
        """,
        # Cited clauses -- shows retrieval is grounded, not invented.
        "v_clause_citations": f"""
            SELECT r.source_clause,
                   r.source_doc,
                   COUNT(*)                    AS times_cited,
                   ROUND(AVG(r.confidence), 3) AS avg_confidence
            FROM {tfqn('gold', 'recommendation_queue')} r
            WHERE r.source_clause IS NOT NULL
            GROUP BY r.source_clause, r.source_doc
        """,
        # Outcome loop input (US-C8) -- the retraining dataset.
        "v_outcome_training_set": f"""
            SELECT r.rec_id, r.call_id, r.rec_type, r.trigger_intent,
                   r.confidence, r.warning_flag, r.source_clause,
                   r.status                                  AS operator_action,
                   f.rating,
                   c.vulnerability_flag, c.segment, c.tenure_years
            FROM {tfqn('gold', 'recommendation_queue')} r
            LEFT JOIN {tfqn('gold', 'suggestion_feedback')} f ON f.rec_id = r.rec_id
            LEFT JOIN {tfqn('gold', 'c360_profile')} c       ON c.customer_id = r.customer_id
        """,
    }

    for name, body in views.items():
        sql(f"CREATE OR REPLACE VIEW {tfqn('gold', name)} AS {body}")
        ok(name)
    return list(views)


def verify_views(names):
    step("Verifying views return data")
    for n in names:
        rows = sql(f"SELECT COUNT(*) FROM {tfqn('gold', n)}")
        cnt = int(rows[0][0])
        flag = "OK " if cnt else "!! "
        print(f"    {flag} {n:<28} {cnt} rows")


def create_dashboard():
    """Lakeview dashboard for the manager / compliance / CX personas."""
    step("Creating Lakeview dashboard")

    ds = lambda name, q: {"name": name, "displayName": name,
                          "queryLines": [q]}

    datasets = [
        ds("call_summary", f"SELECT * FROM {tfqn('gold', 'v_call_summary')}"),
        ds("effectiveness", f"SELECT * FROM {tfqn('gold', 'v_suggestion_effectiveness')}"),
        ds("guardrails", f"SELECT * FROM {tfqn('gold', 'v_guardrail_audit')}"),
        ds("intents", f"SELECT * FROM {tfqn('gold', 'v_intent_trends')}"),
        ds("latency", f"SELECT * FROM {tfqn('gold', 'v_nba_latency')}"),
        ds("clauses", f"SELECT * FROM {tfqn('gold', 'v_clause_citations')}"),
    ]

    def counter(name, dataset, field, title):
        return {
            "widget": {
                "name": name,
                "queries": [{
                    "name": "main",
                    "query": {"datasetName": dataset,
                              "fields": [{"name": field, "expression": f"`{field}`"}],
                              "disaggregated": False},
                }],
                "spec": {"version": 2, "widgetType": "counter",
                         "encodings": {"value": {"fieldName": field,
                                                 "displayName": title}}},
            },
        }

    def bar(name, dataset, x, y, title):
        return {
            "widget": {
                "name": name,
                "queries": [{
                    "name": "main",
                    "query": {"datasetName": dataset,
                              "fields": [{"name": x, "expression": f"`{x}`"},
                                         {"name": y, "expression": f"SUM(`{y}`)"}],
                              "disaggregated": False},
                }],
                "spec": {"version": 3, "widgetType": "bar",
                         "encodings": {
                             "x": {"fieldName": x, "scale": {"type": "categorical"},
                                   "displayName": x},
                             "y": {"fieldName": y, "scale": {"type": "quantitative"},
                                   "displayName": y}},
                         "frame": {"title": title, "showTitle": True}},
            },
        }

    def table(name, dataset, fields, title):
        return {
            "widget": {
                "name": name,
                "queries": [{
                    "name": "main",
                    "query": {"datasetName": dataset,
                              "fields": [{"name": f, "expression": f"`{f}`"} for f in fields],
                              "disaggregated": True},
                }],
                "spec": {"version": 1, "widgetType": "table",
                         "encodings": {"columns": [
                             {"fieldName": f, "displayName": f} for f in fields]},
                         "frame": {"title": title, "showTitle": True}},
            },
        }

    def pos(w, x, y, width, height):
        w = dict(w)
        w["position"] = {"x": x, "y": y, "width": width, "height": height}
        return w

    layout = [
        pos(bar("intents_bar", "intents", "intent", "mentions",
                "Customer intents across calls"), 0, 0, 3, 6),
        pos(bar("eff_bar", "effectiveness", "rec_type", "shown",
                "Suggestions shown by type"), 3, 0, 3, 6),
        pos(table("guardrail_tbl", "guardrails",
                  ["guardrail", "call_id", "fired", "then_dismissed", "then_accepted"],
                  "Guardrail audit — fired, and what the operator then did"), 0, 6, 6, 7),
        pos(table("call_tbl", "call_summary",
                  ["call_id", "utterances", "questions", "vulnerability_signals",
                   "fraud_signals", "avg_sentiment"],
                  "Call summary"), 0, 13, 6, 7),
        pos(table("latency_tbl", "latency",
                  ["call_id", "decisions", "avg_ms", "p95_ms", "max_ms"],
                  "NBA decision latency (empirical — PDR R7)"), 0, 20, 3, 6),
        pos(table("clause_tbl", "clauses",
                  ["source_clause", "times_cited", "avg_confidence"],
                  "Policy clauses cited"), 3, 20, 3, 6),
    ]

    serialized = {
        "datasets": datasets,
        "pages": [{
            "name": "main",
            "displayName": "Claims Call Centre — Supervisor & Compliance",
            "layout": layout,
        }],
    }

    payload = {
        "display_name": "Claims Call Centre — Real-Time Analytics",
        "warehouse_id": WAREHOUSE_ID,
        "serialized_dashboard": json.dumps(serialized),
    }

    try:
        res = api("POST", "/api/2.0/lakeview/dashboards", payload)
        did = res.get("dashboard_id")
        ok(f"dashboard created: {did}")
        try:
            api("POST", f"/api/2.0/lakeview/dashboards/{did}/published",
                {"embed_credentials": True, "warehouse_id": WAREHOUSE_ID})
            ok("published")
        except Exception as exc:
            warn(f"publish failed: {str(exc)[:160]}")
        return did
    except Exception as exc:
        warn(f"dashboard create failed: {str(exc)[:300]}")
        return None


def create_genie_space():
    """Genie space for natural-language questions (US-F2)."""
    step("Creating Genie space")

    tables = [
        f"{tfqn('gold', 'v_call_summary')}",
        f"{tfqn('gold', 'v_suggestion_effectiveness')}",
        f"{tfqn('gold', 'v_guardrail_audit')}",
        f"{tfqn('gold', 'v_intent_trends')}",
        f"{tfqn('gold', 'v_clause_citations')}",
        f"{tfqn('gold', 'c360_profile')}",
        f"{tfqn('gold', 'claims')}",
        f"{tfqn('gold', 'recommendation_queue')}",
    ]

    instructions = (
        "This space covers a UK home-insurance claims call centre demo. "
        "Calls are CALL-001..CALL-004. rec_type is resolution, product or risk. "
        "warning_flag marks a product suggestion shown with a vulnerability advisory "
        "(the operator decides; both the warning and their decision are logged). "
        "vulnerability_flag marks a customer who has disclosed financial hardship. "
        "Sentiment runs from -1 (very negative) to +1 (very positive)."
    )

    payload = {
        "display_name": "Claims Call Centre Analytics",
        "description": "Ask questions about calls, suggestions, guardrails and sentiment.",
        "warehouse_id": WAREHOUSE_ID,
        "table_identifiers": tables,
        "instructions": instructions,
    }

    for path in ("/api/2.0/genie/spaces", "/api/2.0/data-rooms"):
        try:
            res = api("POST", path, payload)
            sid = res.get("space_id") or res.get("id")
            ok(f"genie space created via {path}: {sid}")
            return sid
        except Exception as exc:
            warn(f"{path}: {str(exc)[:140]}")
    return None


def main():
    print("=" * 64)
    print("DEPLOY: analytics layer")
    print("=" * 64)

    names = create_views()
    verify_views(names)
    did = create_dashboard()
    sid = create_genie_space()

    print("\n" + "=" * 64)
    print("ANALYTICS DEPLOYMENT COMPLETE")
    if did:
        print(f"  dashboard_id: {did}")
    if sid:
        print(f"  genie space:  {sid}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
