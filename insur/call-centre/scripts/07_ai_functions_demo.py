#!/usr/bin/env python3
"""
CUJ6 — "AI functions in action" showcase (Liam / James).

Runs the real Databricks SQL AI functions on representative call utterances and
stores input -> function -> output -> the SQL itself, so the console can show
HOW triage, sentiment, extraction, redaction and summarisation are done — as
plain SQL, not a black box.

Precomputed (not run live in the app) so the panel is instant and reliable on
stage; the outputs are genuine function results, captured here.

Usage:
    python3 scripts/07_ai_functions_demo.py
"""

import sys

from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, esc, grant_sp, insert_rows, ok, sql, step

TABLE = f"{tfqn('gold', 'ai_function_demo')}"


def q1(statement):
    """Run a scalar SQL and return the single value as text."""
    rows = sql(statement)
    return rows[0][0] if rows and rows[0] else ""


def main():
    print("=" * 64)
    print("BUILD: AI functions showcase (CUJ6)")
    print("=" * 64)

    # Representative utterances drawn from the scenarios.
    u_flooring = ("Can I ask something else as well — am I covered for the flooring? "
                  "The water's got under the laminate and it's all lifting.")
    u_id = "Rachel Whitfield, my postcode is B S six seven Q T, 14 Ashcombe Road."
    u_hardship = ("I lost my job at the end of January and I'm behind on the council "
                  "tax and electricity, and I'm worried about the insurance premium.")
    u_fraud = ("I need to change the bank account the money goes into, and I need "
               "this paid this week.")

    # Each entry: (label, function, purpose, input_text, sql_template)
    specs = [
        ("Triage / routing", "ai_classify",
         "Classify why the customer is calling, to route the contact.",
         u_flooring,
         "SELECT ai_classify({t}, ARRAY('claim status','coverage question',"
         "'payment','complaint','fraud'))"),
        ("Sentiment", "ai_analyze_sentiment",
         "Score how the customer feels, live.",
         u_hardship,
         "SELECT ai_analyze_sentiment({t})"),
        ("Entity extraction", "ai_extract",
         "Pull structured fields (claim ref, postcode) from free speech.",
         u_id,
         "SELECT ai_extract({t}, ARRAY('customer_name','postcode','address'))"),
        ("PII redaction", "ai_mask",
         "Mask personal data before it is stored — Consumer Duty.",
         u_id,
         "SELECT ai_mask({t}, ARRAY('person','address'))"),
        ("Summarisation", "ai_summarize",
         "Draft the after-call wrap note automatically.",
         u_fraud,
         "SELECT ai_summarize({t}, 25)"),
    ]

    step("Running each ai_* function for real")
    rows = []
    for i, (label, fn, purpose, text, tmpl) in enumerate(specs):
        stmt = tmpl.format(t=esc(text))
        out = q1(stmt)
        # The SQL we show the audience uses a readable placeholder, not the escaped literal.
        display_sql = tmpl.format(t="<utterance>")
        rows.append({
            "ord": i,
            "label": label,
            "function_name": fn,
            "purpose": purpose,
            "input_text": text,
            "output_text": str(out),
            "sql": display_sql,
        })
        print(f"    {fn:<22} -> {str(out)[:70]}")

    step("Writing showcase table")
    sql(f"DROP TABLE IF EXISTS {TABLE}")
    sql(f"""CREATE TABLE {TABLE} (
        ord INT, label STRING, function_name STRING, purpose STRING,
        input_text STRING, output_text STRING, sql STRING)""")
    insert_rows(TABLE, ["ord", "label", "function_name", "purpose",
                        "input_text", "output_text", "sql"], rows, label="functions")

    # Grant the app service principal (no-op if DB_APP_SP_ID is unset).
    grant_sp(f"TABLE {TABLE}")
    ok("granted app SP")

    print("\n" + "=" * 64)
    print(f"AI FUNCTIONS SHOWCASE READY — {len(rows)} functions")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
