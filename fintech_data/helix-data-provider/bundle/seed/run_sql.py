"""
Run a .sql file statement-by-statement against a SQL warehouse. Handles
Databricks `$$ ... $$` dollar-quoted bodies (used by metric-view DDL) and
single-quoted strings, and strips full-line `--` comments. Substitutes
__CATALOG__/__SCHEMA__ placeholders if present.

Usage:
    python bundle/seed/run_sql.py docs/bundle/metric-views.sql \
        --profile <profile> --warehouse <warehouse-id>

Env: HELIX_SEED_CATALOG, HELIX_SEED_SCHEMA (required; scripts/setup.sh sets them).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState


def split_statements(sqltext: str) -> list[str]:
    # Drop full-line comments first (their apostrophes break quote tracking).
    sqltext = "\n".join(l for l in sqltext.splitlines() if not l.lstrip().startswith("--"))
    stmts, buf, dollar, sq = [], [], False, False
    i = 0
    while i < len(sqltext):
        if sqltext[i:i + 2] == "$$" and not sq:
            dollar = not dollar; buf.append("$$"); i += 2; continue
        ch = sqltext[i]
        if ch == "'" and not dollar:
            sq = not sq
        if ch == ";" and not dollar and not sq:
            s = "".join(buf).strip(); buf = []
            if s:
                stmts.append(s)
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sql_file")
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    raw = Path(args.sql_file).read_text().replace("__CATALOG__", catalog).replace("__SCHEMA__", schema)
    stmts = split_statements(raw)
    w = WorkspaceClient(profile=args.profile)
    print(f"[run_sql] {len(stmts)} statements from {args.sql_file}")
    failed = 0
    for n, s in enumerate(stmts, 1):
        head = " ".join(s.split())[:64]
        r = w.statement_execution.execute_statement(warehouse_id=args.warehouse, statement=s, wait_timeout="50s")
        st = r.status.state
        while st in (StatementState.RUNNING, StatementState.PENDING):
            r = w.statement_execution.get_statement(r.statement_id); st = r.status.state
        ok = st == StatementState.SUCCEEDED
        failed += 0 if ok else 1
        err = "" if ok else (r.status.error.message if r.status and r.status.error else "")
        print(f"  [{n}] {'OK' if ok else 'FAIL'}  {head}  {err[:120]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
