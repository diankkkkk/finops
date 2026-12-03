#!/usr/bin/env python3
"""
setup.py -- create the target schema for cap-markets-lp-reporting.

Idempotent: safe to run repeatedly. Creates only the schema; tables are the
data-generation phase's job (scripts/generate_data.py).

Prerequisites NOT created here (declared in .demo-guild/SETUP.md, per the
Demo Guild convention -- a shared Lakebase instance and Vector Search endpoint
are reused, not provisioned per demo):
  - a Lakebase database instance  (LPR_LAKEBASE_INSTANCE)
  - a Vector Search endpoint      (LPR_VS_ENDPOINT)
  - a SQL warehouse               (LPR_WAREHOUSE_ID)

Usage:
  python scripts/setup.py            # create schema
  python scripts/setup.py --check    # report only, change nothing
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")


def sql(statement: str):
    payload = json.dumps({
        "warehouse_id": CONFIG.warehouse_id,
        "statement": statement,
        "wait_timeout": "50s",
    })
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=120,
    ).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:250]}")
    return d.get("result", {}).get("data_array") or []


def prereq_report() -> list[str]:
    """Report on prerequisites we expect to already exist."""
    notes = []
    try:
        out = subprocess.check_output(
            ["databricks", "database", "list-database-instances", "-p", PROFILE],
            stderr=subprocess.STDOUT, timeout=60).decode()
        names = [i.get("name") for i in json.loads(out)]
        notes.append(
            f"lakebase '{CONFIG.lakebase_instance}': "
            + ("FOUND" if CONFIG.lakebase_instance in names else f"MISSING (have: {names})")
        )
    except Exception as e:
        notes.append(f"lakebase check failed: {type(e).__name__}")
    try:
        out = subprocess.check_output(
            ["databricks", "vector-search-endpoints", "list-endpoints", "-p", PROFILE],
            stderr=subprocess.STDOUT, timeout=60).decode()
        blob = json.loads(out)
        eps = blob if isinstance(blob, list) else blob.get("endpoints", [])
        names = [e.get("name") for e in eps]
        notes.append(
            f"vector-search '{CONFIG.vs_endpoint}': "
            + ("FOUND" if CONFIG.vs_endpoint in names else f"MISSING (have: {names})")
        )
    except Exception as e:
        notes.append(f"vector-search check failed: {type(e).__name__}")
    return notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="report only")
    args = ap.parse_args()

    print(f"setup.py  target={CONFIG.fq_schema}  profile={PROFILE}\n")
    print("prerequisites:")
    for n in prereq_report():
        print(f"  - {n}")
    print()

    rows = sql(f"SHOW SCHEMAS IN {CONFIG.catalog} LIKE '{CONFIG.schema}'")
    exists = len(rows) > 0

    if args.check:
        print(f"schema {CONFIG.fq_schema}: {'EXISTS' if exists else 'MISSING'}")
        return 0

    if exists:
        print(f"schema {CONFIG.fq_schema} already exists -- nothing to do")
    else:
        sql(
            f"CREATE SCHEMA {CONFIG.fq_schema} "
            f"COMMENT 'LP / Investor Reporting demo (PRD 2, CFO Demo Hub). "
            f"Consumes fund-ops NAV + LP entities. See .demo-guild/ for docs.'"
        )
        print(f"created {CONFIG.fq_schema}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
