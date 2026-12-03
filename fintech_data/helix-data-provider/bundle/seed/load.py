"""
Load the seed.sql file into the target Databricks workspace.

Usage:
    python bundle/seed/load.py --profile <profile> --warehouse <warehouse-id>   (after synthetic_data.py)

Runs each statement in seed.sql sequentially against the chosen SQL warehouse.
Designed to be idempotent: seed.sql uses CREATE OR REPLACE TABLE so re-running
is safe. The DAB ships this script as a Job task so a fresh workspace deploy
runs it once after the bundle's catalog/schemas/volumes are in place.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementState
except ImportError as e:
    sys.stderr.write(
        "databricks-sdk not installed. Install with: pip install databricks-sdk\n"
    )
    raise

SEED_FILE = Path(__file__).parent / "out" / "seed.sql"


def split_statements(sql: str) -> list[str]:
    """Split SQL on semicolons that aren't inside string literals.

    Naive but sufficient for seed.sql, which only uses single-quoted strings
    (escaped as '' in SQL). Per statement: strip leading comment lines (so a
    statement like '-- header\\nCREATE TABLE ...' becomes 'CREATE TABLE ...'),
    then drop anything that ends up empty.
    """
    raw: list[str] = []
    buf: list[str] = []
    in_str = False
    for ch in sql:
        if ch == "'":
            in_str = not in_str
            buf.append(ch)
        elif ch == ";" and not in_str:
            stmt = "".join(buf).strip()
            if stmt:
                raw.append(stmt)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        raw.append(tail)

    statements: list[str] = []
    for s in raw:
        # Strip leading -- comment lines and /* */ blocks one at a time.
        while True:
            s_stripped = s.lstrip()
            if s_stripped.startswith("--"):
                # drop everything up to and including the next newline
                nl = s_stripped.find("\n")
                if nl < 0:
                    s = ""
                    break
                s = s_stripped[nl + 1 :]
            elif s_stripped.startswith("/*"):
                end = s_stripped.find("*/")
                if end < 0:
                    s = ""
                    break
                s = s_stripped[end + 2 :]
            else:
                s = s_stripped
                break
        s = s.strip()
        if s:
            statements.append(s)
    return statements


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True,
                   help="Databricks CLI profile.")
    p.add_argument("--warehouse", required=True,
                   help="SQL warehouse id.")
    p.add_argument("--seed", default=str(SEED_FILE),
                   help=f"Path to seed.sql (default: {SEED_FILE.name}).")
    args = p.parse_args()

    seed_path = Path(args.seed)
    if not seed_path.exists():
        sys.stderr.write(
            f"seed file not found: {seed_path}\n"
            f"Did you run `python bundle/seed/synthetic_data.py` first?\n"
        )
        return 2

    sql = seed_path.read_text()
    statements = split_statements(sql)
    print(f"[load] {len(statements)} statements to run from {seed_path}")
    print(f"[load] profile={args.profile} warehouse={args.warehouse}")

    w = WorkspaceClient(profile=args.profile)

    failed = 0
    for i, stmt in enumerate(statements, 1):
        preview = re.sub(r"\s+", " ", stmt)[:90]
        print(f"[load] [{i}/{len(statements)}] {preview}...")
        result = w.statement_execution.execute_statement(
            warehouse_id=args.warehouse,
            statement=stmt,
            wait_timeout="50s",
        )
        state = result.status.state if result.status else None
        if state in (StatementState.SUCCEEDED, StatementState.RUNNING):
            # Poll if not yet succeeded
            while state == StatementState.RUNNING:
                result = w.statement_execution.get_statement(result.statement_id)
                state = result.status.state if result.status else None
            if state != StatementState.SUCCEEDED:
                msg = result.status.error.message if result.status and result.status.error else "unknown"
                print(f"  ✗ {state}: {msg}")
                failed += 1
            else:
                # Show row counts when present (CREATE returns nothing; INSERT returns counts)
                row_summary = ""
                if result.result and result.result.data_array:
                    row_summary = f" → {result.result.data_array[0]}"
                print(f"  ✓ {state}{row_summary}")
        else:
            msg = result.status.error.message if result.status and result.status.error else "unknown"
            print(f"  ✗ {state}: {msg}")
            failed += 1

    print(f"[load] done. {len(statements) - failed} succeeded, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
