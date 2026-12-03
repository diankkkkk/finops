#!/usr/bin/env python3
"""
load_upstream.py -- load the committed seed data into OUR schema.

Per DATA_CONTRACT.md Option B: a faithful local copy of the fund-ops (PRD 1)
tables, identical IDs and values, so LP figures reconcile exactly to them.
Idempotent (CREATE OR REPLACE), seeded from data/seed/*.json.

  python scripts/load_upstream.py
  python scripts/load_upstream.py --check   # row counts only
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED = REPO / "data" / "seed"
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")
BATCH = 200          # rows per INSERT; keeps statements well under limits

# type mapping: source type_text -> Delta type (kept explicit, no guessing)
TYPE_MAP = {
    "STRING": "STRING", "INT": "INT", "BIGINT": "BIGINT",
    "DOUBLE": "DOUBLE", "FLOAT": "DOUBLE", "DECIMAL": "DOUBLE",
    "DATE": "DATE", "TIMESTAMP": "TIMESTAMP", "BOOLEAN": "BOOLEAN",
}


def sql(statement: str):
    payload = json.dumps({
        "warehouse_id": CONFIG.warehouse_id,
        "statement": statement,
        "wait_timeout": "50s",
    })
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=300,
    ).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:300]}")
    return d.get("result", {}).get("data_array") or []


def ddl_type(t: str) -> str:
    base = t.upper().split("(")[0].strip()
    return TYPE_MAP.get(base, "STRING")


def lit(v, dtype: str) -> str:
    if v is None:
        return "NULL"
    d = ddl_type(dtype)
    if d in ("INT", "BIGINT", "DOUBLE"):
        return str(v)
    if d == "BOOLEAN":
        return "true" if str(v).lower() in ("true", "1") else "false"
    if d == "DATE":
        return f"DATE'{v}'"
    if d == "TIMESTAMP":
        return f"TIMESTAMP'{v}'"
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def load(table: str) -> int:
    payload = json.loads((SEED / f"{table}.json").read_text())
    cols = payload["columns"]
    rows = payload["rows"]
    fq = CONFIG.table(table)

    coldefs = ", ".join(f"`{c['name']}` {ddl_type(c['type'])}" for c in cols)
    src = payload["source"]
    comment = (f"Faithful copy of {src} (PRD 1 / fund-ops). "
               "Owned upstream; consumed here. See plans/DATA_CONTRACT.md.")
    sql(f"CREATE OR REPLACE TABLE {fq} ({coldefs}) COMMENT '{comment}'")

    colnames = ", ".join(f"`{c['name']}`" for c in cols)
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        values = ",\n".join(
            "(" + ", ".join(lit(v, cols[j]["type"]) for j, v in enumerate(r)) + ")"
            for r in chunk
        )
        sql(f"INSERT INTO {fq} ({colnames}) VALUES\n{values}")
    return len(rows)


VIEWS = {
    # recreated over OUR copies, matching the upstream definitions we rely on
    "vw_lp_positions": """
        SELECT c.account_id, c.fund_id, f.fund_name, f.strategy, f.portfolio_manager,
               c.investor_id, i.investor_name, i.investor_type, i.domicile,
               c.ownership_pct, c.commitment_usd, c.contributed_usd, c.distributed_usd,
               c.current_nav_usd,
               (c.distributed_usd + c.current_nav_usd) AS total_value_usd,
               c.as_of_date
        FROM {s}.lp_commitments c
        JOIN {s}.funds f USING (fund_id)
        JOIN {s}.lp_investors i USING (investor_id)
    """,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tables = sorted(p.stem for p in SEED.glob("*.json"))
    print(f"load_upstream.py  target={CONFIG.fq_schema}  tables={len(tables)}\n")

    if args.check:
        for t in tables:
            try:
                n = sql(f"SELECT COUNT(*) FROM {CONFIG.table(t)}")[0][0]
                print(f"  {t:22} {n:>6} rows")
            except Exception as e:
                print(f"  {t:22} MISSING ({type(e).__name__})")
        return 0

    total = 0
    for t in tables:
        n = load(t)
        total += n
        print(f"  loaded {t:22} {n:>6} rows")

    for name, body in VIEWS.items():
        sql(f"CREATE OR REPLACE VIEW {CONFIG.table(name)} AS " + body.format(s=CONFIG.fq_schema))
        print(f"  created view {name}")

    print(f"\n  {total} rows loaded into {CONFIG.fq_schema}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
