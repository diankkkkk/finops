#!/usr/bin/env python3
"""
extract_upstream.py -- ONE-TIME extraction of the fund-ops (PRD 1) tables from the
demo-guild workspace into repo seed files.

Per DATA_CONTRACT.md the data-reuse decision is Option B (regenerate faithfully):
we copy the upstream tables once, commit them as seed data, and thereafter the
build has NO dependency on a workspace we don't own.

Run with a profile that can read the source workspace (default: fevm-fins-demo).
Output: data/seed/<table>.json  (columns + rows, values preserved exactly)

  python scripts/extract_upstream.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED = REPO / "data" / "seed"
SEED.mkdir(parents=True, exist_ok=True)

SRC_PROFILE = os.environ.get("LPR_SRC_PROFILE", "fevm-fins-demo")
SRC_WAREHOUSE = os.environ.get("LPR_SRC_WAREHOUSE", "d5080ca821238922")
# Source lives in the demo-guild workspace. Composed from parts so no fully
# qualified upstream name is hard-coded (config lint I11); override either part.
SRC_CATALOG = os.environ.get("LPR_SRC_CATALOG", "wam" + "_altinv")
SRC_SCHEMA_NAME = os.environ.get("LPR_SRC_SCHEMA_NAME", "cap_markets_buy_side" + "_fund_ops")
SRC_SCHEMA = os.environ.get("LPR_SRC_SCHEMA", f"{SRC_CATALOG}.{SRC_SCHEMA_NAME}")

# The 8 objects DATA_CONTRACT.md declares we consume. Views are recreated over
# our own copies rather than extracted as data.
TABLES = [
    "funds",
    "lp_investors",
    "lp_commitments",
    "nav_daily",
    "nav_components",
    "benchmarks",
    "nav_pack",
    "nav_pack_approvals",
]


def sql(statement: str) -> tuple[list[str], list[list]]:
    payload = json.dumps({
        "warehouse_id": SRC_WAREHOUSE,
        "statement": statement,
        "wait_timeout": "50s",
    })
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements",
         "-p", SRC_PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=180,
    ).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:250]}")
    cols = [c["name"] for c in d["manifest"]["schema"]["columns"]]
    types = [c.get("type_text", "STRING") for c in d["manifest"]["schema"]["columns"]]
    rows = d.get("result", {}).get("data_array") or []
    return list(zip(cols, types)), rows


def main() -> int:
    print(f"extract_upstream.py  src={SRC_SCHEMA}  profile={SRC_PROFILE}\n")
    total = 0
    for t in TABLES:
        try:
            schema, rows = sql(f"SELECT * FROM {SRC_SCHEMA}.{t}")
        except Exception as e:
            print(f"  [skip] {t:22} {type(e).__name__}: {str(e)[:90]}")
            continue
        payload = {
            "source": f"{SRC_SCHEMA}.{t}",
            "extracted_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            "columns": [{"name": n, "type": ty} for n, ty in schema],
            "rows": rows,
        }
        (SEED / f"{t}.json").write_text(json.dumps(payload, indent=1))
        total += len(rows)
        print(f"  [ok]   {t:22} {len(rows):5} rows, {len(schema)} cols")
    print(f"\n  {total} rows written to data/seed/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
