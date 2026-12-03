#!/usr/bin/env python3
"""Seed the investigator backlog: sibling cases + matching alerts, mirroring the monitoring queue.

The investigations worklist shows the unassigned pool plus the current investigator's own cases
(same model as the monitoring queue), so the backlog must carry a realistic mix: mostly unassigned,
several assigned to the working investigator (L. Brandt), a few to other analysts. This populates
that. The hero case CASE-2026-04417 is left untouched (only it runs the live agent).

Idempotent: the siblings are deleted then re-inserted. Writes ONLY into investigations_demo.
Run:  python3 demo/investigation/seed/seed_sibling_cases.py --profile afc \
          --catalog anti_financial_crime_catalog --warehouse-id <id>
Keep the case-id roster in sync with seed_sibling_detail.py (which puts each on rails).
"""
from __future__ import annotations
import os

import argparse
import datetime as dt
import json
import subprocess
from decimal import Decimal

CATALOG = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG") or "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
FQ = f"{CATALOG}.{SCHEMA}"
import sys as _sys, os as _os
_af_libs = _os.path.join(_os.path.dirname(_os.path.abspath(globals().get("__file__", "."))), "..", "..", "..", "libs")
if _af_libs not in _sys.path:
    _sys.path.insert(0, _af_libs)
from agent_framework.schema import fq as _fqn, physical_schema as _pschema, physical_table as _ptable, is_single as _is_single


def T(table: str) -> str:
    """Fully-qualified name of an investigations_demo table (single-mode aware)."""
    return _fqn(CATALOG, SCHEMA, table)

_PROFILE = "afc"

ME = "L. Brandt"   # the working investigator — their own + unassigned cases are what the worklist shows

# case_id, case_type, customer_id, priority, status, assigned_to, age_days, typology, score
SIBLINGS = [
    ("CASE-2026-04390", "alert_triage",     "ORG-US-3301",     "high",     "open",        "Unassigned",       8,  "TYP-018", "0.87"),
    ("CASE-2026-04402", "full_edd",          "ORG-US-2208",     "critical", "in_review",   ME,                 6,  "TYP-042", "0.92"),
    ("CASE-2026-04411", "sar_continuation",  "CUST-US-5521140", "medium",   "open",        "Unassigned",       4,  "TYP-007", "0.79"),
    ("CASE-2026-04419", "edd_refresh",       "ORG-US-4471",     "low",      "open",        "Unassigned",       2,  "TYP-031", "0.65"),
    ("CASE-2026-04425", "full_edd",          "ORG-US-5540",     "critical", "open",        "Unassigned",       3,  "TYP-042", "0.90"),
    ("CASE-2026-04428", "alert_triage",      "CUST-US-6612030", "high",     "open",        ME,                 5,  "TYP-014", "0.83"),
    ("CASE-2026-04431", "sanctions_review",  "ORG-US-7781",     "high",     "open",        "Unassigned",       7,  "TYP-021", "0.88"),
    ("CASE-2026-04435", "edd_refresh",       "CUST-US-4409981", "medium",   "open",        "M. Ehrmantraut",   9,  "TYP-031", "0.61"),
    ("CASE-2026-04440", "full_edd",          "ORG-US-8802",     "high",     "open",        "Unassigned",       1,  "TYP-018", "0.81"),
    ("CASE-2026-04443", "kyc_remediation",   "CUST-US-3320077", "low",      "awaiting_qc", ME,                 11, "TYP-005", "0.58"),
    ("CASE-2026-04447", "alert_triage",      "ORG-US-9910",     "medium",   "awaiting_qc", "S. Goodman",       6,  "TYP-007", "0.72"),
    ("CASE-2026-04450", "sar_continuation",  "CUST-US-2218865", "high",     "open",        "Unassigned",       3,  "TYP-042", "0.86"),
    ("CASE-2026-04455", "full_edd",          "ORG-US-1130",     "medium",   "open",        ME,                 4,  "TYP-022", "0.77"),
]

ANCHOR = dt.date.today()


def bts(n: int, hour: int = 10) -> str:
    return dt.datetime.combine(ANCHOR - dt.timedelta(days=n), dt.time(hour, 0)).strftime("%Y-%m-%d %H:%M:%S")


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(statement: str, *, quiet: bool = False) -> list[list]:
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(statement, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(statement.split())[:88])
    return rows


def esc(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def values_clause(rows: list[tuple]) -> str:
    return ",\n".join("(" + ",".join(esc(c) for c in r) + ")" for r in rows)


def main() -> None:
    global _PROFILE, CATALOG, WAREHOUSE_ID, FQ
    ap = argparse.ArgumentParser(description="Seed sibling investigation cases for the demo backlog.")
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    args = ap.parse_args()
    os.environ["SCHEMA_MODE"] = args.schema_mode
    os.environ["DEMO_SCHEMA"] = args.demo_schema
    _PROFILE, CATALOG, WAREHOUSE_ID = args.profile, args.catalog, args.warehouse_id
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    FQ = f"{CATALOG}.{SCHEMA}"

    print(f"Seeding {FQ} sibling cases via warehouse {WAREHOUSE_ID} · anchor={ANCHOR}\n")
    sibling_ids = ",".join(f"'{s[0]}'" for s in SIBLINGS)

    print("1 · delete existing siblings (idempotent)")
    sql(f"DELETE FROM {T('cases')} WHERE case_id IN ({sibling_ids})")
    sql(f"DELETE FROM {T('alerts')} WHERE case_id IN ({sibling_ids})")

    print(f"\n2 · insert {len(SIBLINGS)} sibling cases")
    cases = [(cid, ctype, cust, prio, status, who, bts(age), bts(age))
             for (cid, ctype, cust, prio, status, who, age, _typ, _sc) in SIBLINGS]
    sql(f"INSERT INTO {T('cases')} VALUES\n{values_clause(cases)}")

    print("\n3 · insert matching alerts")
    alerts = [(f"ALT-TM-99312{10 + i:02d}", cust, cid, Decimal(sc), typ, "tm_ensemble_v7", f"fs_882{10 + i:02d}", bts(age))
              for i, (cid, _ct, cust, _p, _s, _w, age, typ, sc) in enumerate(SIBLINGS)]
    sql(f"INSERT INTO {T('alerts')} VALUES\n{values_clause(alerts)}")

    all_cases = sql(f"SELECT assigned_to, count(*) FROM {T('cases')} GROUP BY assigned_to ORDER BY assigned_to", quiet=True)
    total = sql(f"SELECT count(*) FROM {T('cases')}", quiet=True)[0][0]
    print(f"\n  Total cases (hero + siblings): {total}")
    for who, n in all_cases:
        print(f"    {who:20s} {n}")
    print(f"\nSeed complete. Worklist ready ({total} cases; visible = Unassigned + {ME}).")


if __name__ == "__main__":
    main()
