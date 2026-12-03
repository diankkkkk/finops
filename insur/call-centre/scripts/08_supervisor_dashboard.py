#!/usr/bin/env python3
"""
CUJ5 — standalone Lakeview supervisor dashboard (a real BI asset in Databricks).

Uses the skill's LakeviewDashboard builder so widget versions and the
query-field <-> encoding field-name matching are correct (an earlier hand-rolled
version rendered empty because tables were version 1 and aggregation field names
didn't match their encodings).

Views are created by 08a (create_views) below. Run:
    python3 scripts/08_supervisor_dashboard.py
"""

import json
import sys

from db import (CATALOG, SCHEMA_PREFIX as SP, WAREHOUSE_ID, WORKSPACE_HOST as HOST,
                WORKSPACE_USER, DASH_ID, api, grant_sp, ok, require, schema_fqn,
                sql, step, tfqn, warn)
from lib.lakeview_builder import LakeviewDashboard  # vendored, see scripts/lib/

PARENT = f"/Users/{WORKSPACE_USER}"      # where the dashboard is created
def G(name):
    return tfqn('gold', name)
def S(name):
    return tfqn('silver', name)


def create_views():
    step("Creating dashboard views")
    views = {
        "vs_reason_mix": f"""
            SELECT CASE intent
                     WHEN 'claim_status' THEN 'Claim status'
                     WHEN 'coverage_query' THEN 'Coverage question'
                     WHEN 'payment_query' THEN 'Payment / settlement'
                     WHEN 'complaint' THEN 'Complaint'
                     WHEN 'hardship_disclosure' THEN 'Financial hardship'
                     WHEN 'fraud_related' THEN 'Possible fraud'
                     WHEN 'product_enquiry' THEN 'Product enquiry'
                     ELSE initcap(replace(intent,'_',' ')) END AS call_reason,
                   COUNT(*) AS mentions
            FROM {S('enriched_utterances')}
            WHERE speaker = 'customer'
              AND intent NOT IN ('other','smalltalk','operator_turn','identity_verification')
            GROUP BY intent
        """,
        "vs_per_call": f"""
            SELECT call_id,
                   COUNT(*) AS utterances,
                   SUM(CASE WHEN is_question THEN 1 ELSE 0 END) AS questions,
                   ROUND(AVG(sentiment_score), 2) AS avg_sentiment,
                   ROUND(MIN(sentiment_score), 2) AS worst_sentiment,
                   SUM(CASE WHEN vulnerability_signal THEN 1 ELSE 0 END) AS vulnerability_signals,
                   SUM(CASE WHEN fraud_signal THEN 1 ELSE 0 END) AS fraud_signals
            FROM {S('enriched_utterances')} GROUP BY call_id
        """,
        "vs_effectiveness": f"""
            SELECT rec_type,
                   COUNT(*) AS shown,
                   SUM(CASE WHEN warning_flag THEN 1 ELSE 0 END) AS advisories,
                   ROUND(AVG(confidence), 2) AS avg_confidence
            FROM {G('recommendation_queue')} GROUP BY rec_type
        """,
        "vs_guardrails": f"""
            SELECT guardrail, COUNT(*) AS fired
            FROM {G('guardrail_audit')} GROUP BY guardrail
        """,
        "vs_kpi": f"""
            SELECT
              (SELECT COUNT(DISTINCT call_id) FROM {S('enriched_utterances')}) AS calls,
              (SELECT COUNT(*) FROM {S('enriched_utterances')} WHERE is_question) AS questions_asked,
              (SELECT COUNT(*) FROM {G('recommendation_queue')}
                 WHERE rec_type='resolution' AND source_clause IS NOT NULL) AS answered_with_citation,
              (SELECT COUNT(*) FROM {G('recommendation_queue')} WHERE warning_flag) AS advisories,
              (SELECT ROUND(AVG(latency_ms)) FROM {G('nba_decision_trace')}) AS avg_decision_ms
        """,
        "vs_outcomes": f"""
            SELECT disposition, COUNT(*) AS calls
            FROM {G('call_outcome')} GROUP BY disposition
        """,
        "vs_clauses": f"""
            SELECT source_clause, times_cited, avg_confidence
            FROM {G('v_clause_citations')}
        """,
    }
    for name, body in views.items():
        sql(f"CREATE OR REPLACE VIEW {G(name)} AS {body}")
        grant_sp(f"VIEW {G(name)}")
        ok(name)


def build():
    step("Building dashboard with the validated builder")
    d = LakeviewDashboard("Claims Call Centre — Supervisor Dashboard")

    d.add_dataset("kpi", "KPIs", f"SELECT * FROM {G('vs_kpi')}")
    d.add_dataset("reason", "Reason mix", f"SELECT * FROM {G('vs_reason_mix')}")
    d.add_dataset("percall", "Per call", f"SELECT * FROM {G('vs_per_call')}")
    d.add_dataset("eff", "Effectiveness", f"SELECT * FROM {G('vs_effectiveness')}")
    d.add_dataset("guard", "Guardrails", f"SELECT * FROM {G('vs_guardrails')}")
    d.add_dataset("outc", "Outcomes", f"SELECT * FROM {G('vs_outcomes')}")
    d.add_dataset("clause", "Clauses", f"SELECT * FROM {G('vs_clauses')}")

    # The builder auto-creates a default "Overview" page and makes it current.
    # Reuse it (rename) rather than adding a second page -- a second page left the
    # empty default loading first, which read as "no data".
    d.pages[0]["displayName"] = "Supervisor & Compliance"

    # KPI counters (vs_kpi is a single row -> AVG/first collapses it fine).
    d.add_counter("kpi", "calls", "AVG", "Calls", {"x": 0, "y": 0, "width": 1, "height": 3})
    d.add_counter("kpi", "questions_asked", "AVG", "Questions asked", {"x": 1, "y": 0, "width": 1, "height": 3})
    d.add_counter("kpi", "answered_with_citation", "AVG", "Answered w/ citation", {"x": 2, "y": 0, "width": 1, "height": 3})
    d.add_counter("kpi", "advisories", "AVG", "Advisories shown", {"x": 3, "y": 0, "width": 1, "height": 3})
    d.add_counter("kpi", "avg_decision_ms", "AVG", "Avg decision ms", {"x": 4, "y": 0, "width": 1, "height": 3})
    d.add_counter("percall", "utterances", "SUM", "Utterances", {"x": 5, "y": 0, "width": 1, "height": 3})

    # Charts
    d.add_bar_chart("reason", "call_reason", "mentions", "SUM",
                    "Call reason mix", {"x": 0, "y": 3, "width": 3, "height": 6},
                    sort_descending=True)
    d.add_bar_chart("percall", "call_id", "avg_sentiment", "AVG",
                    "Average sentiment by call", {"x": 3, "y": 3, "width": 3, "height": 6})

    # Tables
    d.add_table("percall", [
        {"field": "call_id", "title": "Call"},
        {"field": "utterances", "title": "Utterances"},
        {"field": "questions", "title": "Questions"},
        {"field": "avg_sentiment", "title": "Avg sentiment"},
        {"field": "worst_sentiment", "title": "Worst"},
        {"field": "vulnerability_signals", "title": "Vulnerability"},
        {"field": "fraud_signals", "title": "Fraud"},
    ], "Per call — volume, sentiment & risk", {"x": 0, "y": 9, "width": 6, "height": 6})

    d.add_bar_chart("guard", "guardrail", "fired", "SUM",
                    "Guardrail audit — what fired", {"x": 0, "y": 15, "width": 3, "height": 6},
                    sort_descending=True)
    d.add_table("eff", [
        {"field": "rec_type", "title": "Type"},
        {"field": "shown", "title": "Shown"},
        {"field": "advisories", "title": "Advisories"},
        {"field": "avg_confidence", "title": "Avg conf"},
    ], "Suggestion effectiveness", {"x": 3, "y": 15, "width": 3, "height": 6})

    d.add_table("outc", [
        {"field": "disposition", "title": "Disposition"},
        {"field": "calls", "title": "Calls"},
    ], "Outcomes", {"x": 0, "y": 21, "width": 3, "height": 5})
    d.add_table("clause", [
        {"field": "source_clause", "title": "Clause"},
        {"field": "times_cited", "title": "Cited"},
        {"field": "avg_confidence", "title": "Avg conf"},
    ], "Policy clauses cited", {"x": 3, "y": 21, "width": 3, "height": 5})

    # Patch two builder defects that cause "no fields selected":
    #   1. Counters render only with the AGGREGATING pattern (disaggregated=false
    #      + an aggregation whose field name matches the encoding) -- same as the
    #      bars that work. The raw/disaggregated pattern did not bind here.
    #   2. Tables are emitted as version 1; Lakeview requires version 2, and the
    #      columns only need fieldName + displayName.
    import re
    for item in d.pages[0]["layout"]:
        wd = item["widget"]
        sp = wd.get("spec", {})
        wt = sp.get("widgetType")
        if wt == "counter":
            q = wd["queries"][0]["query"]
            expr = q["fields"][0]["expression"]                 # e.g. AVG(`calls`)
            m = re.match(r"([A-Z]+)\(`([^`]+)`\)", expr)
            agg, col = (m.group(1), m.group(2)) if m else ("AVG", q["fields"][0]["name"])
            fname = f"{agg.lower()}({col})"
            q["fields"] = [{"name": fname, "expression": f"{agg}(`{col}`)"}]
            q["disaggregated"] = False
            sp["encodings"]["value"]["fieldName"] = fname
        elif wt == "table":
            sp["version"] = 2
            for c in sp["encodings"]["columns"]:
                for k in list(c.keys()):
                    if k not in ("fieldName", "displayName"):
                        c.pop(k)

    return d.get_api_payload(WAREHOUSE_ID, PARENT)


def main():
    require("CATALOG", "WAREHOUSE_ID", "WORKSPACE_USER")
    print("=" * 64)
    print("DEPLOY: Supervisor Lakeview dashboard (validated builder)")
    print("=" * 64)
    create_views()

    payload = build()
    # Update the dashboard named by DB_DASH_ID in place, else create a new one.
    did = DASH_ID
    if did:
        step("Updating dashboard")
        try:
            api("PATCH", f"/api/2.0/lakeview/dashboards/{did}",
                {"display_name": payload["display_name"],
                 "serialized_dashboard": payload["serialized_dashboard"]})
            ok(f"updated {did}")
        except Exception as exc:
            warn(f"patch failed ({str(exc)[:80]}), creating new")
            did = ""
    if not did:
        step("Creating dashboard")
        res = api("POST", "/api/2.0/lakeview/dashboards", payload)
        did = res.get("dashboard_id")
        ok(f"created {did} — set DB_DASH_ID={did} to update it next time")

    try:
        api("POST", f"/api/2.0/lakeview/dashboards/{did}/published",
            {"embed_credentials": True, "warehouse_id": WAREHOUSE_ID})
        ok("published")
    except Exception as exc:
        warn(f"publish: {str(exc)[:160]}")

    print("\n" + "=" * 64)
    if HOST:
        print(f"DASHBOARD: {HOST}/dashboardsv3/{did}/published")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
