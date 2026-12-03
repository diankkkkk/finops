#!/usr/bin/env python3
"""Execute a .sql file (semicolon-separated statements) against a SQL warehouse.

The .sql files are catalog-agnostic: they use `${catalog}` (and `${app_sp}` in
grants) as tokens that are substituted here before execution, so the same files
deploy to any workspace. Catalog resolution order: --catalog > $APP_CATALOG >
the default below.

Usage: python3 run_sql.py <file.sql> [--profile P] [--warehouse ID] [--catalog C] [--app-sp SP] [--schema S]
"""
import argparse, sys, re, time, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

DEFAULT_PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
DEFAULT_WAREHOUSE = os.environ.get("APP_WAREHOUSE_ID", "")
DEFAULT_CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
DEFAULT_SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
DEFAULT_APP_SP = os.environ.get("APP_SP")
DEFAULT_ADMIN_USER = os.environ.get("APP_ADMIN_USER")


def split_statements(sql: str):
    # Split on ';' and strip '--' line comments, both string-literal aware so that
    # '--' or '---' inside a quoted literal is preserved.
    parts, buf, in_str, q, i, n = [], [], False, "", 0, len(sql)
    while i < n:
        ch = sql[i]
        if in_str:
            buf.append(ch)
            if ch == q:
                in_str = False
            i += 1
        elif ch in ("'", '"'):
            in_str = True; q = ch; buf.append(ch); i += 1
        elif ch == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":   # skip line comment
                i += 1
        elif ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                parts.append(stmt)
            buf = []; i += 1
        else:
            buf.append(ch); i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--profile", default=DEFAULT_PROFILE)
    ap.add_argument("--warehouse", default=DEFAULT_WAREHOUSE)
    ap.add_argument("--catalog", default=DEFAULT_CATALOG)
    ap.add_argument("--app-sp", dest="app_sp", default=DEFAULT_APP_SP)
    ap.add_argument("--admin-user", dest="admin_user", default=DEFAULT_ADMIN_USER)
    ap.add_argument("--schema", default=DEFAULT_SCHEMA)
    args = ap.parse_args()

    with open(args.file) as f:
        raw = f.read()

    w = WorkspaceClient(profile=args.profile)

    # Substitute deployment tokens so the .sql files stay catalog/schema-agnostic.
    raw = raw.replace("${catalog}", args.catalog)
    raw = raw.replace("${schema}", args.schema)
    if "${app_sp}" in raw:
        if not args.app_sp:
            sys.exit(
                f"{args.file} needs the app service principal but none was given. "
                "Pass --app-sp <id> or set $APP_SP (the deployed app's "
                "service-principal application id)."
            )
        raw = raw.replace("${app_sp}", args.app_sp)
    if "${admin_user}" in raw:
        # The entitled principal who sees unmasked data. Defaults to whoever is
        # running the build (the deploying user) so governance works out of the box.
        admin = args.admin_user or w.current_user.me().user_name
        raw = raw.replace("${admin_user}", admin)

    statements = split_statements(raw)
    ok = 0
    for i, stmt in enumerate(statements, 1):
        label = " ".join(stmt.split())[:90]
        # Names are fully qualified (${catalog}.${schema}.obj), and the schema may
        # not exist yet on the first statement, so we don't pin a session schema.
        resp = w.statement_execution.execute_statement(
            warehouse_id=args.warehouse, statement=stmt,
            catalog=args.catalog, wait_timeout="50s",
        )
        # poll to terminal state for long-running statements (e.g. ai_query batches)
        while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(5)
            resp = w.statement_execution.get_statement(resp.statement_id)
        st = resp.status.state
        if st == StatementState.SUCCEEDED:
            ok += 1
            print(f"[{i}/{len(statements)}] OK   {label}")
        else:
            msg = resp.status.error.message if resp.status and resp.status.error else st
            print(f"[{i}/{len(statements)}] FAIL {label}\n     -> {msg}")
            sys.exit(1)
    print(f"\nDone: {ok}/{len(statements)} statements succeeded.")


if __name__ == "__main__":
    main()
