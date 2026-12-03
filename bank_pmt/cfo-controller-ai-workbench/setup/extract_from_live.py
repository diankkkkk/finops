#!/usr/bin/env python3
"""
Snapshot every RWA demo table from a live workspace into setup/data/<table>.json.

This is a BUILD-TIME helper used to (re)capture the reference dataset that
`setup.py` then loads into a fresh workspace. It only READS from the source.

Usage:
    python setup/extract_from_live.py \
        --profile fe-vm-serverless-stable-7wiqr3 \
        --warehouse baaa70b3a1760612 \
        --catalog serverless_stable_7wiqr3_catalog \
        --schema rwa

Each file is a JSON object: {"columns": [...], "rows": [[...], ...]} with values
as returned by the SQL Statement Execution API (strings), so `setup.py` can
rebuild typed INSERTs deterministically.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

# Tables to snapshot (order irrelevant here; setup.py loads in dependency order).
TABLES = [
    "collateral_register", "collateral_register_seed",
    "counterparty_credit_status",
    "counterparty_master", "counterparty_master_seed",
    "facility_terms",
    "fx_rates", "fx_rates_seed",
    "gl_entries", "gl_positions",
    "payment_history",
    "reconciliation_break_trend", "reconciliation_breaks",
    "resolved_break_kb",
    "risk_positions",
    "risk_weight_config", "risk_weight_config_seed",
]


def query(profile: str, warehouse: str, sql: str) -> dict:
    payload = {
        "warehouse_id": warehouse, "statement": sql,
        "wait_timeout": "50s", "disposition": "INLINE", "format": "JSON_ARRAY",
    }
    p = subprocess.run(
        ["databricks", "api", "post", "/api/2.0/sql/statements",
         "-p", profile, "--json", json.dumps(payload)],
        capture_output=True, text=True,
    )
    d = json.loads(p.stdout)
    state = (d.get("status") or {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"query failed: {json.dumps(d.get('status') or d)[:800]}")
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--warehouse", required=True)
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--schema", required=True)
    args = ap.parse_args()

    out_dir = Path(__file__).parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    for t in TABLES:
        d = query(args.profile, args.warehouse,
                  f"SELECT * FROM {args.catalog}.{args.schema}.{t}")
        cols = [c["name"] for c in (d["manifest"]["schema"]["columns"])]
        types = [c["type_name"] for c in (d["manifest"]["schema"]["columns"])]
        rows = (d.get("result") or {}).get("data_array") or []
        (out_dir / f"{t}.json").write_text(json.dumps(
            {"columns": cols, "types": types, "rows": rows}, indent=0))
        print(f"  {t:34s} {len(rows):>6} rows -> data/{t}.json")

    print("Snapshot complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
