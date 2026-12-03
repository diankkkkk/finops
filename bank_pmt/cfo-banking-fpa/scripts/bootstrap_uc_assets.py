#!/usr/bin/env python3
"""Run medallion SQL scripts in order against a SQL warehouse (requires valid Databricks auth).

Usage:
  export DATABRICKS_CONFIG_PROFILE=<your-databricks-profile>
  uv run python scripts/bootstrap_uc_assets.py <warehouse_id>

Requires CREATE CATALOG privilege or run sections manually if catalog exists.

Note: Statement Execution wait_timeout is capped at 50s; long DDL polls until complete.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementResponse, StatementState

_WAIT = "50s"
_POLL_INTERVAL_S = 2.0
_POLL_MAX_EXTRA_S = 300.0


def _poll_until_terminal(ws: WorkspaceClient, resp: StatementResponse) -> StatementResponse:
    if not resp.statement_id:
        return resp
    deadline = time.monotonic() + _POLL_MAX_EXTRA_S
    while resp.status and resp.status.state in (
        StatementState.PENDING,
        StatementState.RUNNING,
    ):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Statement {resp.statement_id} still running")
        time.sleep(_POLL_INTERVAL_S)
        resp = ws.statement_execution.get_statement(resp.statement_id)
    return resp


def run_statement(ws: WorkspaceClient, warehouse_id: str, sql: str) -> None:
    resp = ws.statement_execution.execute_statement(
        statement=sql,
        warehouse_id=warehouse_id,
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
        wait_timeout=_WAIT,
    )
    resp = _poll_until_terminal(ws, resp)
    if resp.status is None or resp.status.state != StatementState.SUCCEEDED:
        msg = resp.status.error.message if resp.status and resp.status.error else "failed"
        raise RuntimeError(msg)


def _strip_sql_comments(sql: str) -> str:
    """Remove line comments so splits don't leave dangling `--` fragments."""
    lines = []
    for line in sql.split("\n"):
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _split_sql_statements(sql: str) -> list[str]:
    """Split on `;` only outside single-quoted strings (Spark SQL `''` escape)."""
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_string = False
    while i < n:
        c = sql[i]
        if in_string:
            buf.append(c)
            if c == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    buf.append(sql[i + 1])
                    i += 2
                    continue
                in_string = False
            i += 1
            continue
        if c == "'":
            in_string = True
            buf.append(c)
            i += 1
            continue
        if c == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("warehouse_id", help="SQL warehouse GUID")
    parser.add_argument(
        "--infra-dir",
        default=Path(__file__).resolve().parent.parent / "infra" / "fpa_demo",
        type=Path,
    )
    args = parser.parse_args()

    ws = WorkspaceClient()

    ordered = sorted(
        args.infra_dir.glob("[0-9][0-9]_*.sql"),
        key=lambda p: p.name,
    )
    if not ordered:
        print(f"No numbered SQL files under {args.infra_dir}", file=sys.stderr)
        sys.exit(1)

    for path in ordered:
        raw = _strip_sql_comments(path.read_text())
        statements = _split_sql_statements(raw)
        print(f"=== {path.name} ({len(statements)} statements) ===")
        for stmt in statements:
            # Skip empty / comment-only fragments
            compact = re.sub(r"\s+", " ", stmt).strip()
            if len(compact) < 8:
                continue
            preview = compact[:120]
            print(f"  -> {preview}...")
            run_statement(ws, args.warehouse_id, stmt)

    print("Done. Grant privileges per infra/fpa_demo/06_grants.sql if needed.")


if __name__ == "__main__":
    main()
