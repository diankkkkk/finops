#!/usr/bin/env python3
"""Run a .sql file (or inline SQL) statement-by-statement against the
demo serverless warehouse via the Databricks SQL Statement API.

SQL text may use placeholders ({{ns}}, {{vol}}, {{demo_as_of}}, {{start_date}})
which are substituted from data/config.py before execution.

Usage:
  python3 data/run_sql.py data/sql/d1_dim_issuer.sql
  python3 data/run_sql.py -e "SELECT count(*) FROM {{ns}}.dim_issuer"
"""
import json, subprocess, sys, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

PROFILE = config.PROFILE
WAREHOUSE_ID = config.WAREHOUSE_ID


def run_statement(sql: str):
    payload = {
        "warehouse_id": WAREHOUSE_ID,
        "statement": sql,
        "wait_timeout": "50s",
    }
    p = subprocess.run(
        ["databricks", "api", "post", "/api/2.0/sql/statements",
         "-p", PROFILE, "--json", json.dumps(payload)],
        capture_output=True, text=True,
    )
    if p.returncode != 0:
        return {"state": "API_ERROR", "error": p.stderr.strip()}
    d = json.loads(p.stdout)
    state = d.get("status", {}).get("state")
    out = {"state": state}
    if state == "FAILED":
        out["error"] = d.get("status", {}).get("error", {}).get("message")
    res = d.get("result", {})
    if res.get("data_array"):
        out["rows"] = res["data_array"]
        out["columns"] = [c["name"] for c in d.get("manifest", {})
                          .get("schema", {}).get("columns", [])]
    return out


def split_statements(text: str):
    # strip full-line comments, then split on semicolons that are NOT inside a
    # single-quoted string literal (our COMMENTs contain ';').
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("--")]
    body = "\n".join(lines)
    stmts, buf, in_str = [], [], False
    for ch in body:
        if ch == "'":
            in_str = not in_str
        if ch == ";" and not in_str:
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        stmts.append("".join(buf).strip())
    return stmts


def main():
    if sys.argv[1] == "-e":
        stmts = [config.apply(sys.argv[2])]
    else:
        with open(sys.argv[1]) as f:
            stmts = split_statements(config.apply(f.read()))
    for i, stmt in enumerate(stmts, 1):
        label = re.sub(r"\s+", " ", stmt)[:70]
        r = run_statement(stmt)
        st = r.get("state")
        mark = "OK " if st in ("SUCCEEDED",) else "ERR"
        print(f"[{mark}] ({i}/{len(stmts)}) {label}")
        if r.get("error"):
            print("       ! " + r["error"])
        for row in r.get("rows", []):
            print("       " + " | ".join(str(c) for c in row))
        if st not in ("SUCCEEDED",):
            sys.exit(1)


if __name__ == "__main__":
    main()
