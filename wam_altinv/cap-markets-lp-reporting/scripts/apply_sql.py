#!/usr/bin/env python3
"""
apply_sql.py -- run a .sql file with {{SCHEMA}} substituted from config.

Keeps SQL out of Python string soup while honouring CLAUDE.md rule 1: the schema
is never hard-coded, it is substituted at apply time.

  python scripts/apply_sql.py sql/02_uc_functions.sql
"""
from __future__ import annotations

import json, os, re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")


def sql(stmt: str):
    payload = json.dumps({"warehouse_id": CONFIG.warehouse_id, "statement": stmt,
                          "wait_timeout": "50s"})
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=300).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:400]}")
    return d.get("result", {}).get("data_array") or []


def split_statements(text: str) -> list[str]:
    """Split on semicolons at end of line, ignoring comment-only chunks."""
    text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    parts = [p.strip() for p in text.split(";")]
    return [p for p in parts if p and not p.isspace()]


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: apply_sql.py <file.sql> [more.sql ...]")
        return 2
    for path in sys.argv[1:]:
        text = (REPO / path).read_text() if not Path(path).is_absolute() else Path(path).read_text()
        text = text.replace("{{SCHEMA}}", CONFIG.fq_schema)
        stmts = split_statements(text)
        print(f"{path}: {len(stmts)} statement(s)")
        for i, s in enumerate(stmts, 1):
            head = " ".join(s.split())[:78]
            try:
                sql(s)
                print(f"  [ok]   {i:2}. {head}")
            except Exception as e:
                print(f"  [FAIL] {i:2}. {head}\n         {str(e)[:300]}")
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
