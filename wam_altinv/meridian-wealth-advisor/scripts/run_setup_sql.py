#!/usr/bin/env python3
"""Run setup/setup.sql statement-by-statement via the Databricks Statement
Execution API (the API runs one statement per call).

Splits the SQL respecting single-quoted string literals (incl. '' escapes) and
-- line comments, then executes each statement sequentially on the warehouse,
stopping on the first error. Read-safe: it only runs what's in setup.sql.

Usage: python3 scripts/run_setup_sql.py [--dry-run]
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROFILE = os.environ["AWM_PROFILE"]
WAREHOUSE = os.environ["AWM_WAREHOUSE"]
SQL_FILE = os.environ.get("AWM_SQL_FILE", "setup/setup.sql")
CATALOG = os.environ.get("AWM_CATALOG", "demo")
SCHEMA = os.environ.get("AWM_SCHEMA", "awm")


def split_sql(sql: str) -> list[str]:
    stmts, buf = [], []
    i, n = 0, len(sql)
    in_str = False
    while i < n:
        c = sql[i]
        if in_str:
            buf.append(c)
            if c == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_str = False
            i += 1
            continue
        if c == "'":
            in_str = True
            buf.append(c)
            i += 1
            continue
        if c == "-" and i + 1 < n and sql[i + 1] == "-":
            j = sql.find("\n", i)
            if j == -1:
                j = n
            buf.append(sql[i:j])
            i = j
            continue
        if c == ";":
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)

    def meaningful(s: str) -> bool:
        return any(
            l.strip() and not l.strip().startswith("--") for l in s.splitlines()
        )

    return [s for s in stmts if meaningful(s)]


def first_line(s: str) -> str:
    for l in s.splitlines():
        if l.strip() and not l.strip().startswith("--"):
            return l.strip()[:70]
    return s[:70]


def run_statement(stmt: str) -> dict:
    payload = {
        "warehouse_id": WAREHOUSE,
        "catalog": CATALOG,
        "schema": SCHEMA,
        "statement": stmt,
        "wait_timeout": "50s",
    }
    p = subprocess.run(
        ["databricks", "api", "post", "/api/2.0/sql/statements",
         "--profile", PROFILE, "--json", json.dumps(payload)],
        capture_output=True, text=True,
    )
    if p.returncode != 0:
        return {"_cli_error": p.stderr.strip()}
    d = json.loads(p.stdout)
    # poll if still running
    sid = d.get("statement_id")
    while d.get("status", {}).get("state") in ("PENDING", "RUNNING"):
        time.sleep(2)
        pp = subprocess.run(
            ["databricks", "api", "get",
             f"/api/2.0/sql/statements/{sid}", "--profile", PROFILE],
            capture_output=True, text=True,
        )
        d = json.loads(pp.stdout)
    return d


def main():
    dry = "--dry-run" in sys.argv
    sql = open(SQL_FILE).read()
    # Materialize the schema token so the committed source stays schema-agnostic.
    from materialize_schema import materialize  # local import; scripts/ on sys.path
    sql = materialize(sql, CATALOG, SCHEMA)
    stmts = split_sql(sql)
    print(f"{len(stmts)} statements parsed from {SQL_FILE}")
    if dry:
        for k, s in enumerate(stmts):
            print(f"  [{k:2}] {first_line(s)}")
        return
    for k, s in enumerate(stmts):
        label = first_line(s)
        res = run_statement(s)
        if "_cli_error" in res:
            print(f"  [{k:2}] CLI-ERROR {label}\n        {res['_cli_error'][:300]}")
            sys.exit(1)
        state = res.get("status", {}).get("state")
        if state != "SUCCEEDED":
            err = res.get("status", {}).get("error", {})
            print(f"  [{k:2}] {state} {label}")
            print(f"        {json.dumps(err)[:400]}")
            sys.exit(1)
        print(f"  [{k:2}] OK  {label}")
    print("ALL STATEMENTS SUCCEEDED")


if __name__ == "__main__":
    main()
