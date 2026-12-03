#!/usr/bin/env python3
"""Seed the Scene 5 reporting world + create the REAL Delta Share, via the SQL warehouse.

Same transparent warehouse-SQL path as the investigation seed (one statement, one result, fail loud) —
no notebook job. Writes ONLY into ``${catalog}.reporting_demo`` (a schema we own). Reads the
investigation schema (``investigations_demo``) for the case + the real transaction figures the SAR
files on, and shares two of its tables (evidence_manifest, the OTEL decision trace) read-only.

What is REAL here (not seeded display):
  - the approval state machine rows (steps 1-4 complete, 5 awaiting, 6-7 pending)
  - the Delta Share ``afc_occ_examiner_share`` + its 5 objects + the recipient + the grant
  - the SAR total suspicious amount, computed from the real seeded transactions

Run:  python3 demo/reporting/seed/setup_reporting.py --profile afc [--share|--tables|--reset]
Default (no flag) runs tables + share.
"""
from __future__ import annotations
import os

import argparse
import datetime as dt
import json
import subprocess

CATALOG = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG") or "anti_financial_crime_catalog"
SCHEMA = "reporting_demo"
INV_SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
SHARE = "afc_occ_examiner_share"
RECIPIENT = "occ_ews_examiner"
CASE_ID = "CASE-2026-04417"
FQ = f"{CATALOG}.{SCHEMA}"
FQ_INV = f"{CATALOG}.{INV_SCHEMA}"
_PROFILE = "afc"

import sys as _sys
_af_libs = os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "."))), "..", "..", "..", "libs")
if _af_libs not in _sys.path:
    _sys.path.insert(0, _af_libs)
from agent_framework.schema import fq as _fqn, is_single as _is_single


def T(table: str) -> str:
    """Fully-qualified name of a reporting_demo table (single-mode aware)."""
    return _fqn(CATALOG, SCHEMA, table)


def INV_T(table: str) -> str:
    """Fully-qualified name of an investigations_demo table read by reporting (single-mode aware)."""
    return _fqn(CATALOG, INV_SCHEMA, table)

# business-day anchor: the same convention as the investigation seed (day N counts back from today)
ANCHOR = dt.date.today()
def bday(n: int) -> str:
    return (ANCHOR - dt.timedelta(days=(186 - n))).strftime("%Y-%m-%d")
def bts(n: int, hour: int = 10) -> str:
    d = ANCHOR - dt.timedelta(days=(186 - n))
    return dt.datetime.combine(d, dt.time(hour, 0)).strftime("%Y-%m-%d %H:%M:%S")


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(stmt: str, *, quiet: bool = False) -> list[list]:
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(stmt, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(stmt.split())[:88])
    return rows


# ── the 8-step approval swimlane (spec §Scene 5) ──────────────────────────────────────────────────
# lane, step, role, reset-state, business_day, sla_hours. Steps 1-4 complete, 5 awaiting, 6-7 pending,
# 8 continuous. Branches are metadata (drawn, not taken).
STEPS = [
    (1, "Line 1 — Operations",  "Alert triage",             "AML Analyst",         "complete",   169, 0.4),
    (2, "Line 2 — BSA / AML",   "EDD investigation",        "Investigator",        "complete",   171, None),
    (3, "Line 2 — BSA / AML",   "Quality control review",   "AFC Quality Control", "complete",   171, 1.2),
    (4, "Line 2 — BSA / AML",   "BSA Officer review",       "BSA Officer",         "complete",   172, 0.8),
    (5, "Governance",           "SAR Review Committee",     "Committee (3 members)", "awaiting", 172, None),
    (6, "Governance",           "File SAR to FinCEN",       "BSA Officer",         "pending",    172, None),
    (7, "Line 1 — Operations",  "Exit decision & sequencing", "Relationship Ops",  "pending",    172, None),
    (8, "Line 3 — Internal audit", "Assurance sample (observer)", "Internal Audit", "continuous", 169, None),
]


def do_tables():
    print(f"tables in {_fqn(CATALOG, SCHEMA)}")
    if not _is_single():
        sql(f"CREATE SCHEMA IF NOT EXISTS {FQ} COMMENT 'Scene 5 reporting demo — owned by Bart'")

    # 1 · approval_steps (state table — mutable, single-writer = us; the swimlane state machine)
    sql(f"CREATE OR REPLACE TABLE {T('approval_steps')} ("
        f"case_id STRING, step_seq INT, lane STRING, step_name STRING, role STRING, "
        f"step_state STRING, actor STRING, decision STRING, business_ts TIMESTAMP, wall_ts TIMESTAMP, "
        f"sla_hours DOUBLE) COMMENT 'Approval swimlane state machine (spec §Scene 5)'")
    for seq, lane, name, role, st, day, sla in STEPS:
        done = st == "complete"
        actor = f"'{role}'" if done else "NULL"
        decision = "'approved'" if done else "NULL"
        bt = f"TIMESTAMP'{bts(day)}'" if done else "NULL"
        wt = "current_timestamp()" if done else "NULL"
        sla_v = str(sla) if sla is not None else "NULL"
        sql(f"INSERT INTO {T('approval_steps')} VALUES ('{CASE_ID}',{seq},'{lane}','{name}','{role}',"
            f"'{st}',{actor},{decision},{bt},{wt},{sla_v})", quiet=True)
    print(f"    seeded {len(STEPS)} approval steps (1-4 complete, 5 awaiting, 6-7 pending, 8 continuous)")

    # 2 · model_card (feeds share.model_card) — v7 with lineage + challenger comparison
    sql(f"CREATE OR REPLACE TABLE {T('model_card')} ("
        f"model_name STRING, model_version STRING, training_lineage STRING, validation_summary STRING, "
        f"challenger_comparison STRING, governing_standard STRING, effective_date DATE) "
        f"COMMENT 'Model card shared to the OCC (OCC 2011-12 / SR 11-7)'")
    sql(f"INSERT INTO {T('model_card')} VALUES ('afc_risk_model','v7',"
        f"'Trained on 4.2M historic dispositions; features versioned; lineage in MLflow registry',"
        f"'AUC 0.94 holdout; calibration ECE 0.03; per-segment fairness within tolerance',"
        f"'Champion v7 vs challenger v8-rc: +1.2pt recall, deferred pending 90-day shadow',"
        f"'OCC 2011-12 / SR 11-7', DATE'{bday(150)}')", quiet=True)

    # 3 · policy_version (feeds share.policy_version) — the governing prompt registry version
    sql(f"CREATE OR REPLACE TABLE {T('policy_version')} ("
        f"policy_name STRING, policy_version STRING, effective_date DATE, approver STRING, notes STRING) "
        f"COMMENT 'Governing prompt registry version at decision time'")
    sql(f"INSERT INTO {T('policy_version')} VALUES ('prompt_registry','v4.2',DATE'{bday(140)}',"
        f"'BSA Officer','Autonomy floors: identity 0.95, ownership 0.90, actions always human')", quiet=True)

    # 4 · feature_snapshot (feeds share.feature_snapshot) — feature values AT decision time, not now.
    #     The "at decision time" is the whole point, so this is a frozen row, not a live view.
    sql(f"CREATE OR REPLACE TABLE {T('feature_snapshot')} ("
        f"case_id STRING, customer_id STRING, feature_name STRING, feature_value STRING, "
        f"captured_at_business_day INT) COMMENT 'Feature values at decision time (business day 171)'")
    feats = [
        ("residual_risk_score", "3.64"), ("inherent_risk", "4.00"), ("controls_quality", "3.60"),
        ("beneficial_ownership_pct", "27.40"), ("declared_at_onboarding", "false"),
        ("monthly_related_party_inflow_pct", "0.91"), ("alias_confidence", "0.91"),
        ("ctr_count_on_relationship", "0"),
    ]
    for name, val in feats:
        sql(f"INSERT INTO {T('feature_snapshot')} VALUES ('{CASE_ID}','CUST-US-4471902',"
            f"'{name}','{val}',171)", quiet=True)

    # 5 · sar_filing — the Form 111 facts. TotalSuspiciousAmount computed from the REAL seeded ramp
    #     (real-numbers rule). CTR count is genuinely 0 (every deposit < $10,000).
    agg = sql(f"SELECT CAST(round(sum(amount)) AS BIGINT), count(*), CAST(round(max(amount)) AS BIGINT) "
              f"FROM {INV_T('transactions')}", quiet=True)
    total, txn_ct, max_single = (agg[0] if agg else [0, 0, 0])
    print(f"    SAR total suspicious amount (real, from {txn_ct} txns): ${total}  (max single ${max_single})")
    sql(f"CREATE OR REPLACE TABLE {T('sar_filing')} ("
        f"case_id STRING, form_type STRING, filing_institution STRING, activity_from_day INT, "
        f"activity_to_day INT, activity_category STRING, activity_subtype STRING, "
        f"total_suspicious_amount BIGINT, ctr_count BIGINT, ack_state STRING, bsa_tracking_id STRING, "
        f"retention_years INT, recordkeeping_ref STRING) COMMENT 'FinCEN SAR Form 111 facts for the case'")
    sql(f"INSERT INTO {T('sar_filing')} VALUES ('{CASE_ID}','FinCEN Form 111',"
        f"'MERIDIAN NATIONAL BANK NA',71,169,'Structuring','Transaction(s) below CTR threshold',"
        f"{total},0,'batch acknowledgement pending',NULL,5,'31 CFR 1010.430')", quiet=True)
    print("  tables done.")


def do_share():
    """Create the REAL Delta Share + recipient + grant. Idempotent.

    Delta Sharing is a metastore-admin capability (CREATE SHARE / CREATE RECIPIENT live on the
    metastore, not on tables the deploy identity owns). Where the deploy identity lacks it — a
    bank-provisioned metastore — this degrades LOUDLY: the SAR + approval tables above are the scene's
    core and are seeded regardless; the examiner share is an add-on an admin enables separately.
    """
    print(f"delta share {SHARE}")
    try:
        sql(f"CREATE SHARE IF NOT EXISTS {SHARE} "
            f"COMMENT 'AFC examiner share to the OCC — case evidence, feature snapshot, model card, "
            f"decision trace, policy version (OCC 2011-12 / SR 11-7, 31 CFR 1010.430)'")
        # the 5 objects the spec + mockup name — aliased to the share.* names the examiner sees
        objects = [
            (f"{INV_T('evidence_manifest')}", "case_evidence"),
            (f"{T('feature_snapshot')}", "feature_snapshot"),
            (f"{T('model_card')}", "model_card"),
            (f"{INV_T('demo_inv_otel_spans')}", "decision_trace"),
            (f"{T('policy_version')}", "policy_version"),
        ]
        for table, alias in objects:
            # ALTER SHARE ... ADD TABLE is not idempotent (errors if present) — remove-then-add is.
            sql(f"ALTER SHARE {SHARE} REMOVE TABLE {table}", quiet=True) if _has_object(table) else None
            sql(f"ALTER SHARE {SHARE} ADD TABLE {table} AS {CATALOG}.share.{alias}")
        # real open-sharing recipient (TOKEN auth → activation link). Idempotent guard.
        if not _has_recipient():
            sql(f"CREATE RECIPIENT {RECIPIENT} "
                f"COMMENT 'OCC Early Warning System examiner (open sharing, activation link)'")
        else:
            print(f"  ok: recipient {RECIPIENT} already exists")
        sql(f"GRANT SELECT ON SHARE {SHARE} TO RECIPIENT {RECIPIENT}")
        print("  share done. verify: databricks shares get", SHARE, "-p", _PROFILE)
    except RuntimeError as e:
        if any(k in str(e) for k in ("PERMISSION_DENIED", "CREATE SHARE", "does not have",
                                     "UNAUTHORIZED_ACCESS", "CREATE RECIPIENT")):
            print(f"  WARNING: the examiner Delta Share was NOT created — the deploy identity lacks "
                  f"CREATE SHARE/RECIPIENT on the metastore (a metastore-admin capability). The SAR and "
                  f"approval tables are seeded and the filing scene works; to enable the share, an admin "
                  f"runs `setup_reporting.py --share` or grants CREATE SHARE on the metastore. ({str(e)[:120]})")
        else:
            raise


def _has_object(table: str) -> bool:
    rows = sql(f"SHOW ALL IN SHARE {SHARE}", quiet=True)
    # rows are [name, type, shared_object, ...]; shared_object holds the source table name
    return any(table.lower() in " ".join(str(c).lower() for c in r) for r in rows)


def _has_recipient() -> bool:
    try:
        _ws().recipients.get(RECIPIENT)
        return True
    except Exception:  # noqa: BLE001
        return False


def do_reset():
    """Restore the pre-committee state: steps 1-4 complete, 5 awaiting, 6-7 pending."""
    print(f"reset {CASE_ID} approval chain to pre-committee")
    sql(f"UPDATE {T('approval_steps')} SET step_state=CASE WHEN step_seq<=4 THEN 'complete' "
        f"WHEN step_seq=5 THEN 'awaiting' WHEN step_seq=8 THEN 'continuous' ELSE 'pending' END, "
        f"actor=CASE WHEN step_seq<=4 THEN role ELSE NULL END, "
        f"decision=CASE WHEN step_seq<=4 THEN 'approved' ELSE NULL END "
        f"WHERE case_id='{CASE_ID}'")
    print("  reset done.")


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, FQ, FQ_INV
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="afc")
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--tables", action="store_true")
    ap.add_argument("--share", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    os.environ["SCHEMA_MODE"] = a.schema_mode
    os.environ["DEMO_SCHEMA"] = a.demo_schema
    _PROFILE = a.profile
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    CATALOG = a.catalog
    WAREHOUSE_ID = a.warehouse_id
    FQ = f"{CATALOG}.{SCHEMA}"
    FQ_INV = f"{CATALOG}.{INV_SCHEMA}"
    any_flag = a.tables or a.share or a.reset
    if a.reset:
        do_reset(); print("done."); return
    if a.tables or not any_flag:
        do_tables()
    if a.share or not any_flag:
        do_share()
    print("done.")


if __name__ == "__main__":
    main()
