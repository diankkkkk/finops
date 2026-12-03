#!/usr/bin/env python3
"""Idempotently provision the "AI Spend Intelligence" Genie space over the
finance_hub.ai_tokenomics tables, with the 3 trusted queries from the wireframe.

Finds an existing space by exact title (so re-runs update in place), else creates.
Prints the space id; capture it into app.yaml / config (GENIE_SPACE_ID).
"""
import json
import os
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import api, fq, profile, warehouse_id  # noqa: E402


def cli_api(method, path, payload=None):
    """Call the workspace REST API via the CLI (serialized_space must stay a JSON string)."""
    args = ["databricks", "api", method.lower(), path]
    if profile():
        args += ["--profile", profile()]
    tmp = None
    if payload is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(payload, f)
            tmp = f.name
        args += ["--json", "@" + tmp]
    try:
        out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    finally:
        if tmp:
            os.unlink(tmp)
    if out.returncode != 0:
        raise RuntimeError("%s %s failed: %s" % (method.upper(), path, out.stderr.strip()[:800]))
    return json.loads(out.stdout) if out.stdout.strip() else {}

FQ = fq()
TITLE = "AI Spend Intelligence"

TABLES = [
    "ai_spend_by_entity", "ai_spend_trend", "cost_center_allocation", "group_opex",
    "group_revenue", "headcount_by_entity", "lob_financials", "model_provider_mix",
    "platform_surface_mix", "provider_concentration_risk",
]

INSTRUCTIONS = (
    "This space covers the group's AI spend (AI tokenomics) across Financial Services. "
    "Grain: ai_spend_by_entity has one row per line of business (kind='lob') or cost centre (kind='cc'); "
    "spend_k and budget_k are $K per month, frontier_pct is the share of that entity's spend on frontier models. "
    "Group AI spend = sum(spend_k) over ai_spend_by_entity. Budget utilization = spend_k / budget_k; "
    ">= 1.0 means at or over budget. Cost centres (kind='cc') carry no revenue and are reallocated to LOBs via "
    "cost_center_allocation (retail/commercial/institutional/payments/pc_life shares sum to 1). "
    "Frontier vs open-weight mix is in model_provider_mix (tier='frontier'|'open'); platform surface mix in "
    "platform_surface_mix. group_opex (value_m, $M) and group_revenue (revenue_m, $M) give the denominators for "
    "AI as % of opex / revenue. lob_financials has each LOB's revenue_m, opex_m and run_share. "
    "provider_concentration_risk lists single-provider dependencies per initiative. "
    "headcount_by_entity has one row per LOB/cost centre with hc_budget, hc_forecast and hc_actual (FTE), "
    "cost_per_fte_k (fully-loaded annual $K/FTE), people_cost_mo_k ($K/month) and ai_spend_k ($K/month) — "
    "use it for workforce leverage: FTE below plan is hc_budget - hc_actual, and AI as % of people is "
    "ai_spend_k / people_cost_mo_k. "
    "Always state the time period and any filters applied. Money in _k columns is $K/month, _m columns are $M/month."
)

EXAMPLES = [
    {"q": "Which cost centres drive the most AI spend before reallocation?",
     "sql": "SELECT name, spend_k, budget_k, round(spend_k/budget_k*100) AS utilization_pct\nFROM %s.ai_spend_by_entity\nWHERE kind = 'cc'\nORDER BY spend_k DESC" % FQ},
    {"q": "Where are we spending on frontier models that open-weight could cover?",
     "sql": "SELECT name, kind, spend_k, frontier_pct, round(spend_k * frontier_pct / 100, 1) AS frontier_spend_k\nFROM %s.ai_spend_by_entity\nORDER BY frontier_spend_k DESC" % FQ},
    {"q": "Which LOBs and cost centres are about to overrun their AI budget?",
     "sql": "SELECT name, kind, spend_k, budget_k, round(spend_k/budget_k*100) AS utilization_pct\nFROM %s.ai_spend_by_entity\nWHERE spend_k/budget_k >= 0.9\nORDER BY utilization_pct DESC" % FQ},
    {"q": "How does rising AI spend track against headcount and workforce cost by org unit?",
     "sql": "SELECT name, kind, hc_budget, hc_actual, (hc_budget - hc_actual) AS fte_below_plan,\n       people_cost_mo_k, ai_spend_k, round(ai_spend_k / people_cost_mo_k * 100, 1) AS ai_pct_of_people\nFROM %s.headcount_by_entity\nORDER BY ai_spend_k DESC" % FQ},
]


def _id():
    return uuid.uuid4().hex


def serialized_space():
    return {
        "version": 2,
        "instructions": {
            "text_instructions": [{"id": _id(), "content": [INSTRUCTIONS]}],
            "example_question_sqls": sorted(
                [{"id": _id(), "question": [e["q"]], "sql": e["sql"].split("\n")} for e in EXAMPLES],
                key=lambda x: x["id"]),
        },
        "data_sources": {"tables": [{"identifier": "%s.%s" % (FQ, t)} for t in sorted(TABLES)]},
    }


def find_by_title(title):
    token = None
    while True:
        path = "/api/2.0/genie/spaces?page_size=100" + (("&page_token=" + token) if token else "")
        r = api("get", path) or {}
        for s in r.get("spaces") or []:
            if s.get("title") == title:
                return s.get("space_id")
        token = r.get("next_page_token")
        if not token:
            return None


def main():
    body = {"title": TITLE, "warehouse_id": warehouse_id(),
            "serialized_space": json.dumps(serialized_space())}
    sid = os.getenv("GENIE_SPACE_ID") or find_by_title(TITLE)
    if sid:
        try:
            api("get", "/api/2.0/genie/spaces/%s" % sid)
        except RuntimeError:
            sid = None
    if sid:
        cli_api("patch", "/api/2.0/genie/spaces/%s" % sid, body)
        print("UPDATED %s" % sid)
    else:
        r = cli_api("post", "/api/2.0/genie/spaces", body)
        sid = r.get("space_id")
        print("CREATED %s" % sid)
    print("GENIE_SPACE_ID=%s" % sid)
    return sid


if __name__ == "__main__":
    main()
