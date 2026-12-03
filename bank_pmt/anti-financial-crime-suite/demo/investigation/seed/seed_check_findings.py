#!/usr/bin/env python3
"""Seed the supplementary EDD check findings so all 8 agent-check cards read REAL rows.

The case-view redesign (§11) shows 8 agent-check cards. Six are already backed by live tool reads
(UBO / identity / network / adverse media / transaction-structuring come from analyse_network,
resolve_identity, gather_data + the existing tables). This seeds the two that had no dedicated
substrate yet, so no card is a fake grey box:

  - Sanctions & PEP screening   -> screening_findings
  - Source of funds / wealth    -> sof_findings

Geographic/jurisdiction risk reads the existing transactions.originator_country/beneficiary_country
live, so it needs no seed. All rows are deterministic fixtures consistent with the seeded world (the
Blue Sky Trust charity flowing USD to Guatemala/Honduras clinics, the sub-$10k ramp). Writes ONLY into
investigations_demo (a schema we own); idempotent (CREATE OR REPLACE).

Run: python3 demo/investigation/seed/seed_check_findings.py --profile afc
"""
from __future__ import annotations
import os

import argparse
import json
import subprocess

CATALOG = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG") or "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
CASE_ID = "CASE-2026-04417"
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


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(stmt: str, *, quiet: bool = False):
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(stmt, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(stmt.split())[:88])
    return rows


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="afc")
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    _PROFILE = a.profile
    CATALOG = a.catalog
    WAREHOUSE_ID = a.warehouse_id
    os.environ["SCHEMA_MODE"] = a.schema_mode
    os.environ["DEMO_SCHEMA"] = a.demo_schema
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE

    print(f"seed supplementary check findings in {FQ}")

    # ── Sanctions & PEP screening — the clean-screen result that makes the structuring the story ──
    sql(f"CREATE OR REPLACE TABLE {T('screening_findings')} ("
        f"case_id STRING, check_type STRING, list_name STRING, list_version STRING, "
        f"subject_checked STRING, result STRING, match_score DOUBLE, detail STRING)")
    rows = [
        ("sanctions", "OFAC SDN", "ofac-demo-2026.08-v1", "Walter Hartwell White", "no_match", 0.0,
         "No match against the OFAC Specially Designated Nationals list."),
        ("sanctions", "OFAC SDN", "ofac-demo-2026.08-v1", "A1A Car Wash LLC", "no_match", 0.0,
         "Entity screened, no sanctions match."),
        ("pep", "PEP (enhanced)", "pep-demo-2026.08", "Walter Hartwell White", "no_match", 0.62,
         "Below the 0.75 PEP match threshold; not a politically exposed person."),
        ("watchlist", "Internal fraud watchlist", "wl-2026.08", "A1A Car Wash LLC", "no_match", 0.0,
         "No prior fraud watchlist entry."),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{r[0]}','{r[1]}','{r[2]}','{r[3]}','{r[4]}',{r[5]},'{r[6]}')"
        for r in rows
    )
    sql(f"INSERT OVERWRITE {T('screening_findings')} VALUES {values}", quiet=True)
    print(f"    screening_findings: {len(rows)} rows (all clean — the absence is part of the narrative)")

    # ── Source of funds / wealth — stated vs observed, the heart of the SoF discrepancy ──
    sql(f"CREATE OR REPLACE TABLE {T('sof_findings')} ("
        f"case_id STRING, item STRING, stated STRING, observed STRING, assessment STRING)")
    sof = [
        ("Seed funding", "$18,000 from founder (onboarding)", "$18,000 confirmed",
         "Consistent with the stated source."),
        ("Expected monthly inflow", "$4,000-6,000/month, family and friends",
         "$66,600/month, 91% ($60,600) from a related party the customer controls",
         "Order-of-magnitude discrepancy against the stated source of funds."),
        ("Wealth basis", "Small cash-intensive car wash", "Closed-loop flow across 3 controlled accounts",
         "Observed flow inconsistent with a single small operating business."),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{r[0]}','{r[1]}','{r[2]}','{r[3]}')" for r in sof
    )
    sql(f"INSERT OVERWRITE {T('sof_findings')} VALUES {values}", quiet=True)
    print(f"    sof_findings: {len(sof)} rows (stated vs observed source of funds)")

    # ── Geographic / jurisdiction risk — the charity's stated foreign corridor (Guatemala/Honduras) ──
    # The structuring loop itself is domestic; the geographic risk is the charity's stated cross-border
    # disbursement corridor via USD correspondent banking, captured at onboarding.
    sql(f"CREATE OR REPLACE TABLE {T('geography_findings')} ("
        f"case_id STRING, country STRING, corridor STRING, risk_tier STRING, basis STRING)")
    geo = [
        ("GT", "USD correspondent banking to partner oncology clinics", "high",
         "Stated charitable disbursement corridor; high-risk for value diversion."),
        ("HN", "USD correspondent banking to referred low-income patients", "high",
         "Stated charitable disbursement corridor; limited downstream visibility."),
        ("US", "Domestic closed-loop between the three controlled accounts", "medium",
         "Where the structuring pattern sits; every leg below the CTR threshold."),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{r[0]}','{r[1]}','{r[2]}','{r[3]}')" for r in geo
    )
    sql(f"INSERT OVERWRITE {T('geography_findings')} VALUES {values}", quiet=True)
    print(f"    geography_findings: {len(geo)} rows (charity foreign corridor + domestic loop)")

    print("done.")


if __name__ == "__main__":
    main()
