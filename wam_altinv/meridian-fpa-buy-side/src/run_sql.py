"""Run a .sql file against the target warehouse, substituting {{CATALOG}}/{{SCHEMA}}.

Splits on ';' at statement boundaries (naive but fine for our DDL — no semicolons inside
function bodies here except within strings, which we don't use).

Usage:
  .venv/bin/python src/run_sql.py sql/01_semantic_layer.sql \
      --profile <your-profile> --warehouse <your-warehouse-id> --catalog <catalog> --schema <schema>
"""
from __future__ import annotations
import argparse
import configparser
import os
import re
from databricks import sql as dbsql
from databricks.sdk.core import Config


def split_statements(text: str) -> list[str]:
    # strip full-line comments, then split on semicolons OUTSIDE string literals
    # (a naive split breaks on semicolons inside quoted strings, e.g. AI prompts).
    # strip inline comments too (-- to EOL), but not inside a string literal
    cleaned = []
    for ln in text.splitlines():
        if ln.strip().startswith("--"):
            continue
        out, in_s, i = [], False, 0
        while i < len(ln):
            c = ln[i]
            if c == "'":
                in_s = not in_s
                out.append(c)
            elif c == "-" and i + 1 < len(ln) and ln[i + 1] == "-" and not in_s:
                break  # rest of line is a comment
            else:
                out.append(c)
            i += 1
        cleaned.append("".join(out))
    body = "\n".join(cleaned)
    parts, buf, in_str = [], [], False
    i = 0
    while i < len(body):
        c = body[i]
        if c == "'":
            if in_str and i + 1 < len(body) and body[i + 1] == "'":
                buf.append("''"); i += 2; continue      # '' escape inside a string
            in_str = not in_str
            buf.append(c)
        elif c == ";" and not in_str:
            stmt = "".join(buf).strip()
            if stmt:
                parts.append(stmt)
            buf = []
        else:
            buf.append(c)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sqlfile")
    ap.add_argument("--profile", default="meridian")
    ap.add_argument("--warehouse", required=True)
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="meridian_fpa_buy_side")
    args = ap.parse_args()

    with open(args.sqlfile) as f:
        text = f.read()
    text = text.replace("{{CATALOG}}", args.catalog).replace("{{SCHEMA}}", args.schema)

    cfg = Config(profile=args.profile)
    host = cfg.host.replace("https://", "").rstrip("/")
    conn = dbsql.connect(server_hostname=host,
                         http_path=f"/sql/1.0/warehouses/{args.warehouse}",
                         credentials_provider=lambda: cfg.authenticate)
    cur = conn.cursor()
    stmts = split_statements(text)
    print(f"Running {len(stmts)} statements from {args.sqlfile}")
    for i, s in enumerate(stmts, 1):
        head = re.sub(r"\s+", " ", s)[:90]
        print(f"  [{i}/{len(stmts)}] {head}")
        cur.execute(s)
    cur.close(); conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
