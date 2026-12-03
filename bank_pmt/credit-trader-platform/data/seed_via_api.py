"""Seed UC tables via the SQL Statement Execution REST API — stdlib only.

This is an alternative to data/generate.py that avoids needing the
databricks-sql-connector pip package (useful when PyPI is degraded).

Auth: reads token via `databricks auth token --profile <profile>`.

Usage:
    python data/seed_via_api.py --profile fevm-fins-demo
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, date
from pathlib import Path

from builders import (
    CLIENTS, DEALERS, build_securities, build_rfqs, build_trades,
    build_briefings, build_citations, values_clause, chunked,
)

# Env-overridable defaults (set DATABRICKS_HOST / WAREHOUSE_ID to override).
DEFAULT_HOST = os.environ.get("DATABRICKS_HOST", "https://e2-demo-field-eng.cloud.databricks.com")
DEFAULT_WAREHOUSE = os.environ.get("WAREHOUSE_ID", "e9b34f7a2e4b0561")  # Serverless Starter Warehouse


def get_token(profile: str) -> str:
    out = subprocess.check_output(["databricks", "auth", "token", "--profile", profile], text=True)
    return json.loads(out)["access_token"]


def execute_sql(host: str, token: str, warehouse_id: str, statement: str) -> dict:
    body = json.dumps({
        "warehouse_id": warehouse_id,
        "statement": statement,
        "wait_timeout": "50s",
        "on_wait_timeout": "CONTINUE",
    }).encode()
    req = urllib.request.Request(
        url=f"{host}/api/2.0/sql/statements/",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code}: {e.read().decode()}")

    # Poll until terminal
    statement_id = result.get("statement_id")
    state = result.get("status", {}).get("state")
    while state in ("PENDING", "RUNNING"):
        time.sleep(1.5)
        req = urllib.request.Request(
            url=f"{host}/api/2.0/sql/statements/{statement_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode())
        state = result.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise SystemExit(f"Statement failed: state={state} result={json.dumps(result, indent=2)[:1000]}")
    return result


def insert_rows(host, token, warehouse_id, table, rows, columns, batch=400):
    print(f"  loading {len(rows)} rows into {table}...")
    execute_sql(host, token, warehouse_id, f"TRUNCATE TABLE {table}")
    n = len(rows)
    for i, batch_rows in enumerate(chunked(rows, batch)):
        values = ",\n".join(values_clause(r, columns) for r in batch_rows)
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES {values}"
        execute_sql(host, token, warehouse_id, sql)
        done = min((i + 1) * batch, n)
        print(f"    {done}/{n}")


def run(profile: str, host: str, warehouse_id: str, schema_path: Path,
        num_rfqs: int, num_clients: int, num_dealers: int, num_securities: int,
        seed: int) -> None:
    random.seed(seed)
    print(f"Auth via profile '{profile}'...")
    token = get_token(profile)

    print("Creating catalog/schema/tables via SQL API...")
    ddl = schema_path.read_text()
    for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
        first_line = stmt.splitlines()[0][:80]
        print(f"  {first_line}...")
        execute_sql(host, token, warehouse_id, stmt)

    clients_data = [{"id": i + 1, "name": n, "segment": s, "region": r, "tier": t}
                    for i, (n, s, r, t) in enumerate(CLIENTS[:num_clients])]
    dealers_data = [{"id": i + 1, "name": n, "region": r}
                    for i, (n, r) in enumerate(DEALERS[:num_dealers])]
    print(f"Generating {num_securities} securities, {num_rfqs} RFQs (seed={seed})...")
    securities = build_securities(num_securities)
    rfqs = build_rfqs(num_rfqs, clients_data, dealers_data, securities)
    trades = build_trades(rfqs)
    briefings = build_briefings()
    citations = build_citations()

    insert_rows(host, token, warehouse_id, "nasir.trades.clients", clients_data,
                ["id", "name", "segment", "region", "tier"])
    insert_rows(host, token, warehouse_id, "nasir.trades.dealers", dealers_data,
                ["id", "name", "region"])
    insert_rows(host, token, warehouse_id, "nasir.trades.securities", securities,
                ["cusip", "issuer", "security_name", "sector", "rating_bucket",
                 "rating", "coupon", "maturity_years", "product_type"])
    insert_rows(host, token, warehouse_id, "nasir.trades.rfqs", rfqs,
                ["id", "rfq_id", "trade_date", "client_id", "dealer_id", "cusip",
                 "security_name", "side", "notional", "quoted_spread_bps", "status",
                 "trader_name", "product_category", "venue", "rating_bucket", "sector"])
    insert_rows(host, token, warehouse_id, "nasir.trades.trades", trades,
                ["id", "rfq_id_fk", "trade_date", "cusip", "side", "notional",
                 "exec_spread_bps", "pnl_bps"])
    insert_rows(host, token, warehouse_id, "nasir.trades.briefings", briefings,
                ["id", "persona", "briefing_date", "headline", "body", "generated_at"])
    insert_rows(host, token, warehouse_id, "nasir.trades.citations", citations,
                ["id", "source", "ref_id", "snippet", "venue"])

    print("\n[OK] Seed complete.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default=os.environ.get("DATABRICKS_PROFILE", "e2-demo-west"))
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--warehouse-id", default=DEFAULT_WAREHOUSE)
    p.add_argument("--num-rfqs", type=int, default=int(os.environ.get("NUM_RFQS", "4000")))
    p.add_argument("--num-clients", type=int, default=int(os.environ.get("NUM_CLIENTS", "40")))
    p.add_argument("--num-dealers", type=int, default=int(os.environ.get("NUM_DEALERS", "18")))
    p.add_argument("--num-securities", type=int, default=int(os.environ.get("NUM_SECURITIES", "250")))
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    schema_path = Path(__file__).parent / "schema.sql"
    run(args.profile, args.host, args.warehouse_id, schema_path,
        args.num_rfqs, args.num_clients, args.num_dealers, args.num_securities, args.seed)


if __name__ == "__main__":
    main()
