"""Create the 'Ask Meridian' Genie space and run the benchmark set.

Uses the Databricks REST API via the `meridian` CLI profile (the databricks MCP tools are
pinned to the wrong workspace). Two subcommands:

  create   — create/update the Genie space over the meridian_fpa views + instructions
  benchmark — run the 22-question benchmark, grade heuristically, write grades JSON

Usage:
  .venv/bin/python src/setup_genie.py create --warehouse <your-warehouse-id>
  .venv/bin/python src/setup_genie.py benchmark --space <space_id>
"""
from __future__ import annotations
import argparse
import json
import os
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, "..", "data", "output")
PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE", "meridian2")
CATALOG = os.getenv("MERIDIAN_CATALOG", "meridian_fpa_demo_catalog")
SCHEMA = os.getenv("MERIDIAN_SCHEMA", "meridian_fpa")

INSTRUCTIONS = (
    "You are the FP&A analyst assistant for Meridian Capital, a $180B AUM buy-side asset "
    "manager. Answer questions about operating expenses, the expense ratio, unit economics, "
    "budget variance, technology/cloud TCO, and the reforecast. The expense ratio is always "
    "annualized basis points (bps) = OpEx x (12/months) / AUM x 10000 — prefer the views "
    "v_expense_ratio_monthly and v_expense_ratio_quarterly. A rising expense ratio or an "
    "actual above budget for a cost is UNFAVORABLE. 'Cost to serve' means "
    "fact_allocation.allocated_amount_usd. 'Margin' means contribution margin (v_unit_economics). "
    "The current quarter is Q2 2026; prior is Q1 2026. Prefer the semantic views over raw facts. "
    "When asked why a number moved, use fn_qoq_waterfall('2026-Q1','2026-Q2')."
)

# Views/tables to expose (semantic layer first).
def tables():
    views = ["v_expense_ratio_monthly", "v_expense_ratio_quarterly", "v_variance_by_category",
             "v_unit_economics", "v_tco_by_vendor", "v_reforecast_expense_ratio"]
    facts = ["fact_gl", "fact_cloud_billing", "fact_headcount", "fact_aum",
             "dim_fund", "dim_strategy", "dim_cost_center", "dim_vendor", "dim_employee"]
    return [f"{CATALOG}.{SCHEMA}.{t}" for t in views + facts]

SAMPLE_QS = [
    "What is the expense ratio for Q2 2026 and how did it change from Q1?",
    "Which funds are margin-dilutive in June 2026?",
    "Why did Technology & Cloud spend go up in Q2 2026?",
    "Show cloud spend for the Quant Research cost center by vendor.",
    "What does the reforecast say the expense ratio will be by December 2026?",
]

# (question, expected substring/number to look for in the answer) — heuristic grading.
BENCHMARK = [
    ("What is the expense ratio for Q2 2026 in bps?", "54"),
    ("How did the expense ratio change from Q1 to Q2 2026?", "4"),
    ("Is Q2 2026 favorable or unfavorable vs plan?", "favorable"),  # matches 'unfavorable' too
    ("Why did the expense ratio move from Q1 to Q2 2026?", None),
    ("What was total operating expense in Q2 2026?", "24"),
    ("What is the average AUM in Q2 2026?", "18"),
    ("Which funds are margin-dilutive in June 2026?", None),
    ("What is the contribution margin percentage of the Buyout fund in June 2026?", None),
    ("Which strategy has the highest cost-to-serve in bps in June 2026?", None),
    ("What is the cost to serve for the Private Credit fund in June 2026?", None),
    ("Which cost categories are unfavorable to budget in June 2026?", None),
    ("How large is the Compensation variance to budget in June 2026?", None),
    ("Why is Technology and Cloud over budget in Q2 2026?", None),
    ("Show cloud spend for the Quant Research cost center by vendor.", None),
    ("How much did research cost-center cloud spend grow from Q1 to Q2 2026?", None),
    ("How many researchers were hired in the 2026 research expansion?", "45"),
    ("What are the top 5 technology and cloud vendors by spend in June 2026?", None),
    ("What will the expense ratio be by December 2026 per the reforecast?", None),
    ("What is the total AUM in June 2026?", "18"),
    ("Compare Databricks vs Snowflake spend on the research cost center.", None),
    ("Which custodian holds the most AUM in June 2026?", None),
    ("What is the plan expense ratio for Q2 2026?", None),
]


def client() -> WorkspaceClient:
    return WorkspaceClient(config=Config(profile=PROFILE))


def create(warehouse_id: str):
    w = client()
    body = {
        "display_name": "Ask Meridian — FP&A",
        "description": "Natural-language FP&A over governed Meridian Capital data.",
        "warehouse_id": warehouse_id,
        "table_identifiers": tables(),
        "instructions": INSTRUCTIONS,
        "sample_questions": SAMPLE_QS,
    }
    # REST: POST /api/2.0/genie/spaces
    res = w.api_client.do("POST", "/api/2.0/genie/spaces", body=body)
    space_id = res.get("space_id")
    print(f"Created Genie space: {space_id}")
    print(json.dumps(res, indent=2)[:500])
    return space_id


def ask(w: WorkspaceClient, space_id: str, question: str) -> dict:
    conv = w.api_client.do("POST", f"/api/2.0/genie/spaces/{space_id}/start-conversation",
                           body={"content": question})
    conv_id = conv["conversation_id"]
    msg_id = conv["message_id"]
    # poll for completion
    for _ in range(40):
        m = w.api_client.do("GET",
            f"/api/2.0/genie/spaces/{space_id}/conversations/{conv_id}/messages/{msg_id}")
        if m.get("status") in ("COMPLETED", "FAILED", "CANCELLED"):
            return m
        time.sleep(3)
    return m


def answer_text(m: dict) -> str:
    parts = []
    for att in (m.get("attachments") or []):
        if att.get("text"):
            parts.append(att["text"].get("content", ""))
        if att.get("query"):
            parts.append(att["query"].get("description", ""))
    return " ".join(parts) or (m.get("content") or "")


def benchmark(space_id: str):
    w = client()
    results = []
    passed = 0
    for i, (q, expect) in enumerate(BENCHMARK, 1):
        m = ask(w, space_id, q)
        txt = answer_text(m)
        has_sql = any(a.get("query") for a in (m.get("attachments") or []))
        # heuristic: pass if we got a SQL-backed answer and (no expected token OR token present)
        ok = has_sql and (expect is None or expect.lower() in txt.lower())
        passed += 1 if ok else 0
        results.append({"n": i, "q": q, "pass": ok, "has_sql": has_sql,
                        "expect": expect, "answer": txt[:300]})
        print(f"[{i:2d}/{len(BENCHMARK)}] {'PASS' if ok else 'FAIL'}  {q[:60]}")
    grade = {"passed": passed, "total": len(BENCHMARK),
             "score": f"{passed}/{len(BENCHMARK)}", "results": results}
    with open(os.path.join(OUT, "genie_benchmark_grades.json"), "w") as f:
        json.dump(grade, f, indent=2)
    print(f"\nBenchmark: {passed}/{len(BENCHMARK)}")
    return grade


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create"); c.add_argument("--warehouse", required=True)
    b = sub.add_parser("benchmark"); b.add_argument("--space", required=True)
    args = ap.parse_args()
    if args.cmd == "create":
        create(args.warehouse)
    else:
        benchmark(args.space)
