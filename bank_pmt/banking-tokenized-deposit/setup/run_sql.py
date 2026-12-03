#!/usr/bin/env python3
"""Execute a .sql file statement-by-statement against a Databricks SQL warehouse.

Usage: python setup/run_sql.py <file.sql> [more.sql ...]
Env:   DATABRICKS_CONFIG_PROFILE (default fe-vm-naeem-serverless-demo)
       WAREHOUSE_ID (default 19878da49c41243d)
"""
import os
import re
import sys
from databricks.sdk import WorkspaceClient

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
DEFAULT_CATALOG = "tokenized_deposits_demo"
CATALOG = os.environ.get("TD_CATALOG", DEFAULT_CATALOG)


def split_statements(sql: str):
    # strip whole-line comments, then split on ';' that are NOT inside single-quoted strings
    lines = []
    for ln in sql.splitlines():
        if ln.strip().startswith("--"):
            continue
        lines.append(ln)
    body = "\n".join(lines)
    stmts, cur, in_str = [], [], False
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "'":
            # handle escaped '' inside string
            if in_str and i + 1 < len(body) and body[i + 1] == "'":
                cur.append("''")
                i += 2
                continue
            in_str = not in_str
            cur.append(ch)
        elif ch == ";" and not in_str:
            s = "".join(cur).strip()
            if s:
                stmts.append(s)
            cur = []
        else:
            cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        stmts.append(tail)
    # drop bare USE statements (session context is set via catalog/schema params)
    return [s for s in stmts if not s.upper().startswith("USE ")]


def main():
    w = WorkspaceClient(profile=PROFILE)
    files = sys.argv[1:]
    if not files:
        print("no sql files given")
        sys.exit(2)
    total_ok = 0
    total_err = 0
    for f in files:
        sql = open(f).read()
        # Redirect the hardcoded catalog to ${TD_CATALOG} so setup is catalog-parametrized
        # (no-op when TD_CATALOG is the default). Lets setup/teardown target a scratch catalog.
        if CATALOG != DEFAULT_CATALOG:
            sql = sql.replace(DEFAULT_CATALOG, CATALOG)
        stmts = split_statements(sql)
        print(f"\n=== {f} : {len(stmts)} statement(s) ===")
        for i, stmt in enumerate(stmts, 1):
            label = re.sub(r"\s+", " ", stmt)[:90]
            up = stmt.lstrip().upper()
            # don't set session catalog for CREATE/DROP CATALOG (catalog may not exist yet)
            cat = None if up.startswith(("CREATE CATALOG", "DROP CATALOG")) else CATALOG
            try:
                r = w.statement_execution.execute_statement(
                    warehouse_id=WAREHOUSE_ID, statement=stmt, wait_timeout="50s",
                    catalog=cat,
                )
                state = r.status.state.value if r.status and r.status.state else "?"
                if state == "SUCCEEDED":
                    total_ok += 1
                    print(f"  [{i:>2}] OK   {label}")
                else:
                    total_err += 1
                    msg = r.status.error.message if r.status and r.status.error else state
                    print(f"  [{i:>2}] FAIL {label}\n        -> {msg}")
            except Exception as e:
                total_err += 1
                print(f"  [{i:>2}] ERR  {label}\n        -> {e}")
    print(f"\n=== done: {total_ok} ok, {total_err} error(s) ===")
    sys.exit(1 if total_err else 0)


if __name__ == "__main__":
    main()
