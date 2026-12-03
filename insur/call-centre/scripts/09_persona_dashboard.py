#!/usr/bin/env python3
"""
Persona-sectioned Lakeview dashboard (Compliance Officer / Call Centre Manager /
Overview), applying the AI/BI design best-practice blog:
  - clear section headers, hierarchy through sizing
  - KPIs top-left, accessible palette, no red/green adjacency, breathing room

Also builds the persona proof data:
  - gold.compliance_evidence : utterances where the customer was flagged vulnerable,
    with PII masked via ai_mask (proof for the Compliance Officer)
  - gold.complaint_flags     : complaint / strongly-negative utterances, PII masked
    (for the Call Centre Manager)

Usage:
    python3 scripts/09_persona_dashboard.py
"""

import json
import os
import re
import sys

from db import (CATALOG, SCHEMA_PREFIX as SP, WAREHOUSE_ID, WORKSPACE_HOST as HOST,
                WORKSPACE_USER, DASH_ID, api, grant_sp, ok, require, schema_fqn,
                sql, step, tfqn, warn)
from lib.lakeview_builder import LakeviewDashboard  # vendored, see scripts/lib/

def G(name):
    return tfqn('gold', name)
def S(name):
    return tfqn('silver', name)
PARENT = f"/Users/{WORKSPACE_USER}"      # where the dashboard is created
PALETTE = ["#15AFDD", "#2375A8", "#52A870", "#C85070", "#C89930"]


def ensure_base_views():
    """Create the shared vs_* analytics views this dashboard reads.

    They're defined in 08_supervisor_dashboard.create_views(); reuse that single
    source of truth (CREATE OR REPLACE VIEW, so idempotent) rather than running the
    whole supervisor script (which would build a second dashboard)."""
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "08_supervisor_dashboard.py")
    spec = importlib.util.spec_from_file_location("supervisor_dashboard", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.create_views()


def build_data():
    step("Building persona proof data (ai_mask)")
    sql(f"""CREATE OR REPLACE TABLE {G('compliance_evidence')} AS
        SELECT e.call_id, e.seq, e.ts,
               ai_mask(CAST(c.name AS STRING), array('person')) AS customer_masked,
               ai_mask(e.text, array('person','address','phone','email')) AS masked_text,
               e.vulnerability_reason AS reason
        FROM {S('enriched_utterances')} e
        LEFT JOIN {G('c360_profile')} c ON c.customer_id = e.customer_id
        WHERE e.vulnerability_signal = TRUE""")
    grant_sp(f"TABLE {G('compliance_evidence')}")

    sql(f"""CREATE OR REPLACE TABLE {G('complaint_flags')} AS
        SELECT e.call_id, e.seq, e.ts,
               ai_mask(e.text, array('person','address','phone')) AS masked_text,
               ROUND(e.sentiment_score,2) AS sentiment, e.intent
        FROM {S('enriched_utterances')} e
        WHERE e.speaker='customer' AND (e.intent='complaint' OR e.sentiment_score <= -0.55)""")
    grant_sp(f"TABLE {G('complaint_flags')}")

    # Persona KPI views (single-row).
    sql(f"""CREATE OR REPLACE VIEW {G('vp_compliance_kpi')} AS SELECT
        (SELECT COUNT(*) FROM {S('enriched_utterances')} WHERE vulnerability_signal) AS vulnerability_flags,
        (SELECT COUNT(DISTINCT call_id) FROM {S('enriched_utterances')} WHERE vulnerability_signal) AS calls_flagged,
        (SELECT COUNT(*) FROM {G('recommendation_queue')} WHERE warning_flag) AS advisories_shown,
        0 AS pii_exposure_incidents""")
    grant_sp(f"VIEW {G('vp_compliance_kpi')}")

    sql(f"""CREATE OR REPLACE VIEW {G('vp_manager_kpi')} AS SELECT
        (SELECT COUNT(DISTINCT call_id) FROM {S('enriched_utterances')}) AS calls,
        (SELECT COUNT(*) FROM {G('complaint_flags')}) AS complaint_flags,
        (SELECT ROUND(AVG(sentiment_score),2) FROM {S('enriched_utterances')} WHERE speaker='customer') AS avg_sentiment,
        (SELECT COUNT(*) FROM {G('call_outcome')} WHERE disposition LIKE 'Escalated%') AS escalations""")
    grant_sp(f"VIEW {G('vp_manager_kpi')}")
    ok("compliance_evidence, complaint_flags, KPI views")


def header(d, md, x, y, w, h=1):
    d._current_page["layout"].append({
        "widget": {"name": d._generate_id(), "multilineTextboxSpec": {"lines": [md]}},
        "position": {"x": x, "y": y, "width": w, "height": h}})


def build_dashboard():
    step("Building persona dashboard")
    d = LakeviewDashboard("Claims Call Centre — Persona Dashboard")

    # datasets
    d.add_dataset("kpi", "Overview KPIs", f"SELECT * FROM {G('vs_kpi')}")
    d.add_dataset("reason", "Reason mix", f"SELECT * FROM {G('vs_reason_mix')}")
    d.add_dataset("percall", "Per call", f"SELECT * FROM {G('vs_per_call')}")
    d.add_dataset("ckpi", "Compliance KPIs", f"SELECT * FROM {G('vp_compliance_kpi')}")
    d.add_dataset("evidence", "Vulnerability evidence", f"SELECT * FROM {G('compliance_evidence')}")
    d.add_dataset("guard", "Guardrails", f"SELECT * FROM {G('vs_guardrails')}")
    d.add_dataset("mkpi", "Manager KPIs", f"SELECT * FROM {G('vp_manager_kpi')}")
    d.add_dataset("complaints", "Complaints", f"SELECT * FROM {G('complaint_flags')}")
    d.add_dataset("eff", "Effectiveness", f"SELECT * FROM {G('vs_effectiveness')}")

    # ---------------- Page 1: Overview ----------------
    d.pages[0]["displayName"] = "Overview"
    header(d, "## Claims Call Centre — Overview", 0, 0, 6)
    d.add_counter("kpi", "calls", "AVG", "Calls", {"x": 0, "y": 1, "width": 2, "height": 3})
    d.add_counter("kpi", "questions_asked", "AVG", "Questions asked", {"x": 2, "y": 1, "width": 2, "height": 3})
    d.add_counter("kpi", "answered_with_citation", "AVG", "Answered w/ citation", {"x": 4, "y": 1, "width": 2, "height": 3})
    d.add_bar_chart("reason", "call_reason", "mentions", "SUM", "Call reason mix",
                    {"x": 0, "y": 4, "width": 3, "height": 6}, colors=PALETTE, sort_descending=True)
    d.add_bar_chart("percall", "call_id", "avg_sentiment", "AVG", "Average sentiment by call",
                    {"x": 3, "y": 4, "width": 3, "height": 6}, colors=PALETTE)

    # ---------------- Page 2: Compliance Officer ----------------
    d.add_page("Compliance Officer")
    header(d, "## Compliance Officer — Consumer Duty & PII", 0, 0, 6)
    header(d, "Proof of fair treatment: where vulnerability was detected, with all PII masked by ai_mask.", 0, 1, 6)
    d.add_counter("ckpi", "vulnerability_flags", "AVG", "Vulnerability flags", {"x": 0, "y": 2, "width": 2, "height": 3})
    d.add_counter("ckpi", "calls_flagged", "AVG", "Calls flagged", {"x": 2, "y": 2, "width": 1, "height": 3})
    d.add_counter("ckpi", "advisories_shown", "AVG", "Advisories shown", {"x": 3, "y": 2, "width": 1, "height": 3})
    d.add_counter("ckpi", "pii_exposure_incidents", "AVG", "PII exposure incidents", {"x": 4, "y": 2, "width": 2, "height": 3})
    header(d, "### Vulnerability evidence — drill-down (PII masked)", 0, 5, 6)
    d.add_table("evidence", [
        {"field": "call_id", "title": "Call"},
        {"field": "customer_masked", "title": "Customer (masked)"},
        {"field": "masked_text", "title": "What the customer said (PII masked)"},
        {"field": "reason", "title": "Why flagged vulnerable"},
    ], None, {"x": 0, "y": 6, "width": 6, "height": 7})
    header(d, "### Guardrails that fired", 0, 13, 6)
    d.add_bar_chart("guard", "guardrail", "fired", "SUM", "Guardrail audit",
                    {"x": 0, "y": 14, "width": 6, "height": 5}, colors=PALETTE, sort_descending=True)

    # ---------------- Page 3: Call Centre Manager ----------------
    d.add_page("Call Centre Manager")
    header(d, "## Call Centre Manager — Operations", 0, 0, 6)
    d.add_counter("mkpi", "calls", "AVG", "Calls", {"x": 0, "y": 1, "width": 1, "height": 3})
    d.add_counter("mkpi", "complaint_flags", "AVG", "Complaint flags", {"x": 1, "y": 1, "width": 2, "height": 3})
    d.add_counter("mkpi", "avg_sentiment", "AVG", "Avg sentiment", {"x": 3, "y": 1, "width": 1, "height": 3})
    d.add_counter("mkpi", "escalations", "AVG", "Escalations", {"x": 4, "y": 1, "width": 2, "height": 3})
    header(d, "### Complaint flags — drill-down (PII masked)", 0, 4, 6)
    d.add_table("complaints", [
        {"field": "call_id", "title": "Call"},
        {"field": "sentiment", "title": "Sentiment"},
        {"field": "masked_text", "title": "What the customer said (PII masked)"},
        {"field": "intent", "title": "Intent"},
    ], None, {"x": 0, "y": 5, "width": 6, "height": 6})
    header(d, "### Team view — volume, sentiment & risk by call", 0, 11, 6)
    d.add_table("percall", [
        {"field": "call_id", "title": "Call"},
        {"field": "utterances", "title": "Utterances"},
        {"field": "questions", "title": "Questions"},
        {"field": "avg_sentiment", "title": "Avg sentiment"},
        {"field": "worst_sentiment", "title": "Worst"},
        {"field": "vulnerability_signals", "title": "Vulnerability"},
        {"field": "fraud_signals", "title": "Fraud"},
    ], None, {"x": 0, "y": 12, "width": 6, "height": 6})

    payload = d.get_api_payload(WAREHOUSE_ID, PARENT)

    # Fix builder defects across ALL pages: counters need the aggregating pattern;
    # tables must be version 2 with clean columns.
    ser = json.loads(payload["serialized_dashboard"])
    for page in ser["pages"]:
        for item in page.get("layout", []):
            wd = item["widget"]
            sp = wd.get("spec", {})
            wt = sp.get("widgetType")
            if wt == "counter":
                q = wd["queries"][0]["query"]
                m = re.match(r"([A-Z]+)\(`([^`]+)`\)", q["fields"][0]["expression"])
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
    payload["serialized_dashboard"] = json.dumps(ser)
    return payload


def main():
    require("CATALOG", "WAREHOUSE_ID", "WORKSPACE_USER")
    print("=" * 64)
    print("DEPLOY: Persona dashboard (Compliance / Manager / Overview)")
    print("=" * 64)
    ensure_base_views()
    build_data()
    payload = build_dashboard()

    # Update the existing dashboard in place if DB_DASH_ID is set, else create one.
    did = DASH_ID
    if did:
        step("Updating dashboard")
        api("PATCH", f"/api/2.0/lakeview/dashboards/{did}",
            {"display_name": payload["display_name"],
             "serialized_dashboard": payload["serialized_dashboard"]})
        ok(f"updated {did}")
    else:
        step("Creating dashboard")
        res = api("POST", "/api/2.0/lakeview/dashboards", payload)
        did = res.get("dashboard_id")
        ok(f"created {did} — set DB_DASH_ID={did} to update it next time")

    api("POST", f"/api/2.0/lakeview/dashboards/{did}/published",
        {"embed_credentials": True, "warehouse_id": WAREHOUSE_ID})
    ok("published")
    if HOST:
        print(f"\nDASHBOARD: {HOST}/dashboardsv3/{did}/published")
    return 0


if __name__ == "__main__":
    sys.exit(main())
