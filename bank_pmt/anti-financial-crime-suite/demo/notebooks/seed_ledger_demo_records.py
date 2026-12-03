# Databricks notebook source
"""Curate the Agent Ledger demo dataset: prune stale traces and seed varied + quarantined records.

Keeps only recent real traces (agent_run_timestamp on/after keep_date) plus this notebook's own
DEMO-SEED-* rows, so the ledger list shows decision variance — agent/human divergence, an agent
decline, and an awaiting-human case — and the Quarantined tab is populated. Writes the governed
Delta tables in <catalog>.agent_ledger, then triggers the Lakebase synced-table pipelines the app
reads and verifies the result in Postgres. Idempotent: re-running replaces the DEMO-SEED-* rows.
"""

# COMMAND ----------
# MAGIC %pip install -U databricks-sdk "psycopg[binary]"

# COMMAND ----------
import time
import uuid
from datetime import datetime

from databricks.sdk import WorkspaceClient

dbutils.widgets.text("catalog", "afc_catalog", "Target catalog")
dbutils.widgets.text("keep_date", "2026-09-18", "Keep real traces on/after this date (YYYY-MM-DD)")
dbutils.widgets.text("ledger_db_instance", "afc-demo-agent-ledger-db", "Lakebase instance name")

catalog = dbutils.widgets.get("catalog").strip()
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

keep_date = dbutils.widgets.get("keep_date").strip()
instance = dbutils.widgets.get("ledger_db_instance").strip()
if not (catalog and keep_date and instance):
    raise ValueError("catalog, keep_date and ledger_db_instance are required")

schema = "agent_ledger"
SUMMARY = _fq(schema, "agent_summary")
DECISIONS = _fq(schema, "agent_decisions")
STEPS = _fq(schema, "agent_steps")
SEED_PREFIX = "DEMO-SEED-"
MODEL = "databricks-claude-sonnet-4-5"

# COMMAND ----------
# MAGIC %md ## 1 — Prune stale traces (keep only rows on/after keep_date, plus seed rows)

# COMMAND ----------
_stale = (
    f"SELECT session_id FROM {SUMMARY} "
    f"WHERE to_date(agent_run_timestamp) < DATE'{keep_date}' AND session_id NOT LIKE '{SEED_PREFIX}%'"
)
spark.sql(f"DELETE FROM {DECISIONS} WHERE session_id IN ({_stale})")
spark.sql(f"DELETE FROM {STEPS} WHERE session_id IN ({_stale})")
spark.sql(
    f"DELETE FROM {SUMMARY} "
    f"WHERE to_date(agent_run_timestamp) < DATE'{keep_date}' AND session_id NOT LIKE '{SEED_PREFIX}%'"
)

# COMMAND ----------
# MAGIC %md ## 2 — Remove any prior seed rows so the notebook is idempotent

# COMMAND ----------
for _tbl in (DECISIONS, STEPS, SUMMARY):
    spark.sql(f"DELETE FROM {_tbl} WHERE session_id LIKE '{SEED_PREFIX}%'")

# COMMAND ----------
# MAGIC %md ## 3 — Build the five demo traces (three varied outcomes + two quarantined)

# COMMAND ----------
from pyspark.sql.types import (
    ArrayType,
    DoubleType,
    IntegerType,
    LongType,
    MapType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)


# Seeded traces are dated the day before the retained real traces so the real
# cases sort to the top of the ledger list; the seed rows sit below them.
def _ts(hour, minute, second=0):
    return datetime(2026, 9, 17, hour, minute, second)


# session_id, use_case, application_id, status, retry, run_ts, created_ts, in/out/total tokens,
# llm_calls, duration_ms, summary
summaries = [
    ("DEMO-SEED-001", "Onboarding — Business", "BUS-9001", "COMPLETED", 0, _ts(9, 12), _ts(9, 14, 30),
     4180, 2020, 6200, 5, 142000,
     "Business current-account onboarding for Cascade Provisions LLC (application BUS-9001). The agent "
     "extracted incorporation documents, resolved the ownership chain to its ultimate beneficial owners "
     "and ran sanctions, PEP and adverse-media screening, then recommended onboarding. Second-line review "
     "overturned the recommendation and rejected the application over an unresolved beneficial-owner "
     "discrepancy against the filed register."),
    ("DEMO-SEED-002", "Onboarding — Personal", "PERS-9002", "COMPLETED", 0, _ts(10, 5), _ts(10, 6, 10),
     3120, 1460, 4580, 4, 88000,
     "Personal checking onboarding for Marcus Delgado (application PERS-9002), applying via mobile. The "
     "agent parsed the identity document, but the photo-page verification failed against the selfie check "
     "and an adverse-media hit could not be cleared, so the agent declined onboarding at intake."),
    ("DEMO-SEED-003", "Onboarding — Business", "BUS-9003", "COMPLETED", 0, _ts(11, 20), _ts(11, 22, 0),
     5240, 2360, 7600, 6, 176000,
     "Business onboarding for Northwind Logistics Group (application BUS-9003). Screening and document "
     "checks were clean, but the customer's cross-border payment profile placed it in a medium-risk tier "
     "that requires human sign-off. The agent recommended onboarding and escalated the file; it is "
     "awaiting a reviewer's decision."),
    ("DEMO-SEED-004", "Onboarding — Personal", "PERS-9004", "QUARANTINED", 1, _ts(12, 40), _ts(12, 41, 15),
     2760, 1180, 3940, 4, 71000,
     "Personal onboarding for Priya Nair (application PERS-9004). Document extraction returned low "
     "confidence on the address field and the trace failed automated validation, so it was quarantined "
     "for human review before any decision is relied upon."),
    ("DEMO-SEED-005", "Onboarding — Business", "BUS-9005", "QUARANTINED", 2, _ts(13, 55), _ts(13, 57, 40),
     6010, 2790, 8800, 7, 231000,
     "Business onboarding for Harborpoint Trading Co (application BUS-9005). The screening tool timed out "
     "on repeated attempts and the sanctions result could not be confirmed. The trace was quarantined "
     "after exhausting retries; a human must complete the screening before onboarding."),
]

summary_schema = StructType([
    StructField("session_id", StringType()),
    StructField("parent_run_id", StringType()),
    StructField("trace_ids", ArrayType(StringType())),
    StructField("use_case_name", StringType()),
    StructField("agent_run_timestamp", TimestampType()),
    StructField("summary", StringType()),
    StructField("app_link", StringType()),
    StructField("model_name", StringType()),
    StructField("total_input_tokens", LongType()),
    StructField("total_output_tokens", LongType()),
    StructField("total_tokens", LongType()),
    StructField("llm_call_count", IntegerType()),
    StructField("total_duration_ms", LongType()),
    StructField("created_at", TimestampType()),
    StructField("status", StringType()),
    StructField("retry_count", IntegerType()),
])

summary_rows = [
    (sid, sid, [f"demo-trace-{sid[-3:]}"], uc, run_ts, summary, None, MODEL,
     tin, tout, ttot, calls, dur, created_ts, status, retry)
    for (sid, uc, app, status, retry, run_ts, created_ts, tin, tout, ttot, calls, dur, summary) in summaries
]

# session_id, event_seq, actor, outcome, confidence, supersedes, attributes, decided_at, extracted_at
def _attr(app, requires_human, is_terminal):
    return {"application_id": app, "requires_human": requires_human, "is_terminal": is_terminal}


decisions = [
    # 001 — agent recommends onboard, human overturns to reject (divergence, resolved)
    ("DEMO-SEED-001", 1, "agent", "onboard", 0.78, None, _attr("BUS-9001", "true", "false"), _ts(9, 13, 40)),
    ("DEMO-SEED-001", 2, "human", "reject", None, 1, {"application_id": "BUS-9001", "is_terminal": "true"}, _ts(9, 51, 0)),
    # 002 — agent declines at intake (no human needed)
    ("DEMO-SEED-002", 1, "agent", "reject", 0.90, None, _attr("PERS-9002", "false", "true"), _ts(10, 5, 50)),
    # 003 — agent recommends onboard, awaiting human sign-off
    ("DEMO-SEED-003", 1, "agent", "onboard", 0.71, None, _attr("BUS-9003", "true", "false"), _ts(11, 21, 30)),
    # 004 — quarantined; agent reached a tentative onboard, needs human
    ("DEMO-SEED-004", 1, "agent", "onboard", 0.55, None, _attr("PERS-9004", "true", "false"), _ts(12, 40, 55)),
    # 005 — quarantined; agent could not complete screening
    ("DEMO-SEED-005", 1, "agent", "onboard", 0.60, None, _attr("BUS-9005", "true", "false"), _ts(13, 56, 20)),
]

decision_schema = StructType([
    StructField("session_id", StringType()),
    StructField("event_seq", IntegerType()),
    StructField("actor", StringType()),
    StructField("outcome", StringType()),
    StructField("confidence", DoubleType()),
    StructField("supersedes", IntegerType()),
    StructField("attributes", MapType(StringType(), StringType())),
    StructField("decided_at", TimestampType()),
    StructField("extracted_at", TimestampType()),
])

decision_rows = [
    (sid, seq, actor, outcome, conf, sup, attrs, dat, dat)
    for (sid, seq, actor, outcome, conf, sup, attrs, dat) in decisions
]

# session_id, step_number, step_name, step_type, inputs_summary, key_facts, output_summary, reasoning,
# data_sources, run_ts
steps = [
    ("DEMO-SEED-001", 1, "Assess screening and document evidence", "reasoning",
     "Incorporation documents, ownership register and screening results for Cascade Provisions LLC.",
     ["No sanctions or PEP hits on the entity", "Ownership register lists three beneficial owners"],
     "Evidence collected; one beneficial owner could not be matched to the filed register.",
     "Screening is clean but the register discrepancy is material and unresolved.",
     ["sanctions_lists", "pep_lists", "documents"], _ts(9, 13, 0)),
    ("DEMO-SEED-001", 2, "Recommend onboarding", "decision",
     "Assessed evidence for Cascade Provisions LLC.",
     ["Risk tier: standard", "One open beneficial-owner discrepancy"],
     "Recommend onboarding with a condition to resolve the register discrepancy.",
     "Residual risk judged acceptable pending the register match; flagged for human confirmation.",
     ["customer_risk_profiles"], _ts(9, 13, 40)),
    ("DEMO-SEED-002", 1, "Verify identity document", "tool",
     "Identity document and selfie for Marcus Delgado.",
     ["Photo-page verification failed", "Adverse-media match not cleared"],
     "Identity could not be verified; adverse-media hit remained open.",
     "Two independent failures on identity — verification cannot proceed.",
     ["documents", "adverse_media_lists"], _ts(10, 5, 20)),
    ("DEMO-SEED-002", 2, "Decline onboarding", "decision",
     "Failed identity verification for Marcus Delgado.",
     ["Identity unverified", "No mitigating evidence"],
     "Decline onboarding at intake.",
     "Fails the mandatory identity requirement; no path to clear within intake.",
     [], _ts(10, 5, 50)),
    ("DEMO-SEED-003", 1, "Assess screening evidence", "reasoning",
     "Screening and payment profile for Northwind Logistics Group.",
     ["Screening clean", "Cross-border payment profile elevates risk"],
     "Clean screening; risk profile sits in the medium tier.",
     "Automated checks pass but the risk tier crosses the human-review threshold.",
     ["sanctions_lists", "customer_risk_profiles"], _ts(11, 21, 0)),
    ("DEMO-SEED-003", 2, "Recommend escalation to human review", "decision",
     "Medium-risk business onboarding for Northwind Logistics Group.",
     ["Requires human sign-off", "Recommended outcome: onboard"],
     "Recommend onboarding and escalate for human sign-off.",
     "Policy requires a reviewer to confirm onboarding for this risk tier.",
     [], _ts(11, 21, 30)),
    ("DEMO-SEED-004", 1, "Extract identity and address", "tool",
     "Uploaded identity and proof-of-address documents for Priya Nair.",
     ["Address field extracted with low confidence", "Validation check failed"],
     "Extraction produced a low-confidence address; the trace failed validation.",
     "Confidence below threshold — the result cannot be relied upon without review.",
     ["documents"], _ts(12, 40, 30)),
    ("DEMO-SEED-005", 1, "Run sanctions screening", "tool",
     "Sanctions screening request for Harborpoint Trading Co.",
     ["Screening tool timed out on repeated attempts", "Sanctions result unconfirmed"],
     "Screening could not complete after retries.",
     "Cannot confirm a required screening result; fail closed and quarantine.",
     ["sanctions_lists"], _ts(13, 56, 0)),
]

step_schema = StructType([
    StructField("session_id", StringType()),
    StructField("trace_ids", ArrayType(StringType())),
    StructField("step_id", StringType()),
    StructField("step_number", IntegerType()),
    StructField("step_name", StringType()),
    StructField("step_type", StringType()),
    StructField("inputs_summary", StringType()),
    StructField("key_facts", ArrayType(StringType())),
    StructField("output_summary", StringType()),
    StructField("reasoning", StringType()),
    StructField("parent_steps", ArrayType(StringType())),
    StructField("source_span_ids", ArrayType(StringType())),
    StructField("data_sources", ArrayType(StringType())),
    StructField("evidence_quotes", StringType()),
    StructField("model_name", StringType()),
    StructField("step_run_timestamp", TimestampType()),
    StructField("extracted_at", TimestampType()),
])

step_rows = [
    (sid, [f"demo-trace-{sid[-3:]}"], f"{sid}-STEP-{num}", num, name, stype,
     inputs, facts, output, reasoning, [], [], sources, None, MODEL, run_ts, run_ts)
    for (sid, num, name, stype, inputs, facts, output, reasoning, sources, run_ts) in steps
]

# COMMAND ----------
# MAGIC %md ## 4 — Write the seed rows to the governed Delta tables

# COMMAND ----------
spark.createDataFrame(summary_rows, summary_schema).write.mode("append").saveAsTable(
    f"{_fq(schema, 'agent_summary')}"
)
spark.createDataFrame(decision_rows, decision_schema).write.mode("append").saveAsTable(
    f"{_fq(schema, 'agent_decisions')}"
)
spark.createDataFrame(step_rows, step_schema).write.mode("append").saveAsTable(
    f"{_fq(schema, 'agent_steps')}"
)

# COMMAND ----------
# MAGIC %md ## 5 — Trigger the Lakebase synced-table pipelines the app reads

# COMMAND ----------
w = WorkspaceClient()
synced = ["agent_summary", "agent_decisions", "agent_steps"]
for t in synced:
    stt = w.database.get_synced_database_table(name=f"{_fq('agent_ledger_pg', t)}")
    w.pipelines.start_update(pipeline_id=stt.data_synchronization_status.pipeline_id)
    print("triggered", t)

deadline = time.time() + 600
done = set()
while time.time() < deadline and len(done) < len(synced):
    for t in synced:
        if t in done:
            continue
        state = str(getattr(
            w.database.get_synced_database_table(name=f"{_fq('agent_ledger_pg', t)}").data_synchronization_status,
            "detailed_state", "",
        ))
        if "ONLINE_NO_PENDING_UPDATE" in state:
            done.add(t)
            print(t, "synced")
        elif "FAIL" in state.upper():
            raise RuntimeError(f"sync failed for {t}: {state}")
    if len(done) < len(synced):
        time.sleep(10)
if len(done) < len(synced):
    raise RuntimeError(f"sync did not complete in time: synced={done}")

# COMMAND ----------
# MAGIC %md ## 6 — Verify the result in Lakebase (fail loud on mismatch)

# COMMAND ----------
import psycopg
from psycopg.rows import dict_row

inst = w.database.get_database_instance(name=instance)
cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[instance])
conn = psycopg.connect(
    host=inst.read_write_dns,
    dbname="databricks_postgres",
    user=w.current_user.me().user_name,
    password=cred.token,
    sslmode="require",
    autocommit=True,
    row_factory=dict_row,
)


def _count(sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        return int(cur.fetchone()["n"])


seeded = _count("SELECT count(*) n FROM agent_ledger_pg.agent_summary WHERE session_id LIKE 'DEMO-SEED-%'")
quarantined = _count(
    "SELECT count(*) n FROM agent_ledger_pg.agent_summary WHERE COALESCE(status,'COMPLETED')='QUARANTINED'"
)
stale = _count(
    "SELECT count(*) n FROM agent_ledger_pg.agent_summary "
    f"WHERE to_char(agent_run_timestamp,'YYYY-MM-DD') < '{keep_date}' AND session_id NOT LIKE 'DEMO-SEED-%'"
)
conn.close()

print(f"Lakebase after seed: seeded={seeded} quarantined={quarantined} stale_remaining={stale}")
assert seeded == 5, f"expected 5 seed rows, found {seeded}"
assert quarantined == 2, f"expected 2 quarantined rows, found {quarantined}"
assert stale == 0, f"expected 0 stale real rows, found {stale}"
print("OK — ledger curated: 5 demo traces (2 quarantined), stale traces pruned.")
