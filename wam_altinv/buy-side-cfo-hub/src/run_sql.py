"""Run a .sql file against the target warehouse, substituting {{CATALOG}}/{{SCHEMA}}/{{WORKSPACE_ID}}.

Usage:
  python3 src/run_sql.py sql/01_demo_registry.sql \
      --profile <your-profile> --warehouse <your-warehouse-id> \
      --catalog <catalog> --schema <schema> --workspace-id <workspace-id>
"""
from __future__ import annotations
import argparse
import re
from databricks import sql as dbsql
from databricks.sdk.core import Config


def split_statements(text: str) -> list[str]:
    parts, buf, in_str = [], [], False
    for raw in text.splitlines():
        if raw.strip().startswith("--"):
            continue
        i = 0
        while i < len(raw):
            c = raw[i]
            if c == "'":
                in_str = not in_str
                buf.append(c)
            elif c == "-" and i + 1 < len(raw) and raw[i + 1] == "-" and not in_str:
                break
            elif c == ";" and not in_str:
                stmt = "".join(buf).strip()
                if stmt:
                    parts.append(stmt)
                buf = []
            else:
                buf.append(c)
            i += 1
        buf.append("\n")
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sqlfile")
    ap.add_argument("--profile", default="")
    ap.add_argument("--warehouse", required=True)
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="buy_side_cfo_hub")
    ap.add_argument("--workspace-id", default="", help="Databricks App workspace id used in demo URLs")
    args = ap.parse_args()

    with open(args.sqlfile) as f:
        text = f.read()
    text = (text.replace("{{CATALOG}}", args.catalog)
                .replace("{{SCHEMA}}", args.schema)
                .replace("{{WORKSPACE_ID}}", args.workspace_id))

    cfg = Config(profile=args.profile) if args.profile else Config()
    host = cfg.host.replace("https://", "").rstrip("/")
    conn = dbsql.connect(server_hostname=host,
                         http_path=f"/sql/1.0/warehouses/{args.warehouse}",
                         credentials_provider=lambda: cfg.authenticate)
    cur = conn.cursor()
    stmts = split_statements(text)
    print(f"Running {len(stmts)} statements from {args.sqlfile}")
    for i, s in enumerate(stmts, 1):
        print(f"  [{i}/{len(stmts)}] {re.sub(r'\\s+', ' ', s)[:90]}")
        cur.execute(s)
    cur.close(); conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
