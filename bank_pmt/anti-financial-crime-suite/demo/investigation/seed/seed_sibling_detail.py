#!/usr/bin/env python3
"""Put every sibling case 'on rails' so a presenter can open any of them and see a plausible, fully
worked case, not empty greyed cards (and never the hero's data). Only the hero case (CASE-2026-04417)
runs the live agent; the siblings are static, pre-resolved states seeded here (subject + a compact set
of resolved check findings + a disposition), matched to each case's typology. Fictional by construction.

Writes ONLY into investigations_demo (a schema we own); idempotent (CREATE OR REPLACE).
Keep the case-id roster in sync with seed_sibling_cases.py.
Run:  python3 demo/investigation/seed/seed_sibling_detail.py --profile afc \
          --catalog anti_financial_crime_catalog --warehouse-id <id>
"""
from __future__ import annotations
import os

import argparse
import json
import subprocess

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

# Per sibling: subject, jurisdiction, resolved recommendation + risk, and 3-5 resolved check findings.
# Content matches each case's typology. Card ids are the same set the hero uses (ubo/identity/network/
# screening/adverse_media/structuring/sof/geography/shell/related_scheme).
SIBLINGS = {
    "CASE-2026-04390": {
        "subject": "Rio Verde Logistics LLC", "juris": "TX", "type": "entity",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "3.10",
        "checks": [
            ("network", "Freight-forwarder cluster", "green", "4 counterparties sharing one mailbox address"),
            ("structuring", "Rapid movement of funds", "green", "Funds in and out within 48h, 22 cycles"),
            ("screening", "Sanctions & PEP", "green", "No match across OFAC / PEP / watchlist"),
            ("geography", "Cross-border corridor", "green", "US-MX freight corridor, medium risk"),
        ],
    },
    "CASE-2026-04402": {
        "subject": "Sunbelt Property Holdings LLC", "juris": "AZ", "type": "entity",
        "recommendation": "file_sar", "risk_band": "SEVERE", "risk_score": "3.71",
        "checks": [
            ("ubo", "Beneficial ownership", "green", "31% BO through a single holding layer, undeclared"),
            ("structuring", "Round-tripping", "green", "Closed loop across 2 controlled accounts"),
            ("adverse_media", "Adverse media", "green", "1 article, regional outlet"),
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("sof", "Source of funds", "green", "Real-estate proceeds inconsistent with declared income"),
        ],
    },
    "CASE-2026-04411": {
        "subject": "Marisol Fuentes", "juris": "US", "type": "individual",
        "recommendation": "proceed", "risk_band": "MEDIUM", "risk_score": "2.40",
        "checks": [
            ("structuring", "Unusual cash pattern", "green", "Cash deposits clustered near month-end"),
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("sof", "Source of funds", "green", "Consistent with stated small-business income"),
        ],
    },
    "CASE-2026-04419": {
        "subject": "Cascade Import Group LLC", "juris": "WA", "type": "entity",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "2.95",
        "checks": [
            ("structuring", "Dormant-then-active", "green", "18 months dormant, then high-velocity turnover"),
            ("network", "Linked entities", "green", "2 newly-linked import entities"),
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("geography", "Cross-border corridor", "green", "Trans-Pacific import corridor, high risk"),
        ],
    },
    "CASE-2026-04425": {
        "subject": "Pinnacle Freight Solutions LLC", "juris": "NV", "type": "entity",
        "recommendation": "file_sar", "risk_band": "SEVERE", "risk_score": "3.58",
        "checks": [
            ("structuring", "Round-tripping", "green", "Closed loop, 17 cycles across 3 accounts"),
            ("ubo", "Beneficial ownership", "green", "Two-layer holding structure, 29% undeclared"),
            ("screening", "Sanctions & PEP", "green", "No match"),
        ],
    },
    "CASE-2026-04428": {
        "subject": "Devon R. Marsh", "juris": "US", "type": "individual",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "3.02",
        "checks": [
            ("structuring", "Rapid movement of funds", "green", "Pass-through within 24h, 9 counterparties"),
            ("adverse_media", "Adverse media", "green", "No adverse coverage"),
            ("screening", "Sanctions & PEP", "green", "No match"),
        ],
    },
    "CASE-2026-04431": {
        "subject": "Coastal Trade Partners LLC", "juris": "FL", "type": "entity",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "3.15",
        "checks": [
            ("screening", "Sanctions & PEP", "green", "Secondary-sanctions nexus reviewed, no listed party"),
            ("geography", "Cross-border corridor", "green", "US-Caribbean corridor, high risk"),
            ("network", "Linked entities", "green", "1 shared director with a prior alert"),
        ],
    },
    "CASE-2026-04435": {
        "subject": "Lucia Herrera", "juris": "US", "type": "individual",
        "recommendation": "proceed", "risk_band": "MEDIUM", "risk_score": "2.30",
        "checks": [
            ("structuring", "Dormant-then-active", "green", "Reactivated after 14 months, low value"),
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("sof", "Source of funds", "green", "Consistent with declared salary"),
        ],
    },
    "CASE-2026-04440": {
        "subject": "Summit Metals Trading LLC", "juris": "IL", "type": "entity",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "3.06",
        "checks": [
            ("structuring", "Rapid movement of funds", "green", "In-and-out within 72h across 14 legs"),
            ("network", "Linked entities", "green", "3 counterparties in a single cluster"),
            ("screening", "Sanctions & PEP", "green", "No match"),
        ],
    },
    "CASE-2026-04443": {
        "subject": "Aaron Kwon", "juris": "US", "type": "individual",
        "recommendation": "proceed", "risk_band": "LOW", "risk_score": "1.85",
        "checks": [
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("sof", "Source of funds", "green", "KYC refresh complete, documents on file"),
        ],
    },
    "CASE-2026-04447": {
        "subject": "Desert Star Hospitality LLC", "juris": "AZ", "type": "entity",
        "recommendation": "proceed", "risk_band": "MEDIUM", "risk_score": "2.45",
        "checks": [
            ("structuring", "Unusual cash pattern", "green", "Cash-intensive, consistent with hospitality"),
            ("screening", "Sanctions & PEP", "green", "No match"),
            ("sof", "Source of funds", "green", "Seasonal revenue explains the pattern"),
        ],
    },
    "CASE-2026-04450": {
        "subject": "Priya Nandakumar", "juris": "US", "type": "individual",
        "recommendation": "file_sar", "risk_band": "SEVERE", "risk_score": "3.62",
        "checks": [
            ("structuring", "Round-tripping", "green", "Continuation of a prior SAR pattern, still active"),
            ("adverse_media", "Adverse media", "green", "2 articles, regional outlets"),
            ("screening", "Sanctions & PEP", "green", "No match"),
        ],
    },
    "CASE-2026-04455": {
        "subject": "Harbor Point Ventures LLC", "juris": "MA", "type": "entity",
        "recommendation": "escalate", "risk_band": "HIGH", "risk_score": "2.98",
        "checks": [
            ("related_scheme", "Related scheme", "green", "Overlaps a live typology-022 investigation"),
            ("network", "Linked entities", "green", "2 shared counterparties"),
            ("screening", "Sanctions & PEP", "green", "No match"),
        ],
    },
}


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


def esc(s: str) -> str:
    return str(s).replace("'", "''")


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, FQ
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    os.environ["SCHEMA_MODE"] = a.schema_mode
    os.environ["DEMO_SCHEMA"] = a.demo_schema
    _PROFILE, CATALOG, WAREHOUSE_ID = a.profile, a.catalog, a.warehouse_id
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    FQ = f"{CATALOG}.{SCHEMA}"

    print(f"seed sibling case detail in {FQ}")
    sql(f"CREATE OR REPLACE TABLE {T('sibling_detail')} ("
        f"case_id STRING, subject STRING, jurisdiction STRING, subject_type STRING, "
        f"recommendation STRING, risk_band STRING, risk_score STRING, "
        f"card_id STRING, card_label STRING, card_state STRING, card_summary STRING)")
    n = 0
    for cid, s in SIBLINGS.items():
        for (card_id, label, stt, summ) in s["checks"]:
            sql(f"INSERT INTO {T('sibling_detail')} VALUES ('{cid}','{esc(s['subject'])}','{s['juris']}',"
                f"'{s['type']}','{s['recommendation']}','{s['risk_band']}','{s['risk_score']}',"
                f"'{card_id}','{esc(label)}','{stt}','{esc(summ)}')", quiet=True)
            n += 1
    print(f"    seeded {n} resolved card rows across {len(SIBLINGS)} sibling cases")
    print("done.")


if __name__ == "__main__":
    main()
