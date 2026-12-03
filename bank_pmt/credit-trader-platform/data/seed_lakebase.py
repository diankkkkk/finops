"""Seed the Lakebase Postgres database for Credit Trader.

Provisions the `credit_trader` database (if missing), runs schema_pg.sql,
and inserts synthetic data using batched COPY/INSERT via psycopg.

Auth: uses Databricks CLI profile to mint a 1-hour OAuth token for the
Lakebase endpoint (Autoscaling tier).

Usage:
    python data/seed_lakebase.py \
      --profile fe-vm-rbc \
      --project credit-trader \
      --branch production \
      --endpoint primary \
      --database credit_trader

Requires: psycopg[binary] >= 3.2 (pip install 'psycopg[binary]')
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql

from builders import (  # type: ignore[import-not-found]
    CLIENTS, DEALERS, build_securities, build_rfqs, build_trades,
    build_briefings, build_citations,
)


def _databricks(args: list[str], profile: str) -> dict | list:
    out = subprocess.check_output(
        ["databricks", *args, "--profile", profile, "--output", "json"],
        text=True,
    )
    return json.loads(out)


def get_connection_params(project: str, branch: str, endpoint: str, profile: str) -> tuple[str, str, str]:
    branch_path = f"projects/{project}/branches/{branch}"
    endpoint_path = f"{branch_path}/endpoints/{endpoint}"
    endpoints = _databricks(["postgres", "list-endpoints", branch_path], profile)
    host = endpoints[0]["status"]["hosts"]["host"]
    cred = _databricks(["postgres", "generate-database-credential", endpoint_path], profile)
    token = cred["token"]
    me = _databricks(["current-user", "me"], profile)
    email = me["userName"]
    return host, email, token


def connect(host: str, user: str, token: str, dbname: str = "postgres"):
    return psycopg.connect(
        host=host, port=5432, dbname=dbname, user=user,
        password=token, sslmode="require",
    )


def ensure_database(host: str, user: str, token: str, dbname: str) -> None:
    print(f"Ensuring database '{dbname}' exists...")
    with connect(host, user, token, "postgres") as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
            if cur.fetchone():
                print(f"  '{dbname}' already exists.")
                return
            cur.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname))
            )
            print(f"  Created '{dbname}'.")


def run_schema(host: str, user: str, token: str, dbname: str, schema_path: Path) -> None:
    print("Running schema_pg.sql...")
    ddl = schema_path.read_text()
    with connect(host, user, token, dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
        conn.commit()


def truncate_all(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "TRUNCATE clients, dealers, securities, rfqs, trades, briefings, citations RESTART IDENTITY CASCADE"
        )


def insert_many(conn, table: str, columns: list[str], rows: list[dict]) -> None:
    if not rows:
        return
    placeholders = ", ".join(["%s"] * len(columns))
    cols_sql = ", ".join(f'"{c}"' for c in columns)
    stmt = f"INSERT INTO {table} ({cols_sql}) VALUES ({placeholders})"
    with conn.cursor() as cur:
        cur.executemany(stmt, [tuple(r.get(c) for c in columns) for r in rows])
    print(f"  {table}: {len(rows)} rows")


def run(args: argparse.Namespace) -> None:
    random.seed(args.seed)
    schema_path = Path(__file__).parent / "schema_pg.sql"

    print(f"Auth via profile '{args.profile}'...")
    host, user, token = get_connection_params(
        args.project, args.branch, args.endpoint, args.profile
    )
    print(f"  host={host}\n  user={user}")

    ensure_database(host, user, token, args.database)
    run_schema(host, user, token, args.database, schema_path)

    clients_data = [
        {"id": i + 1, "name": n, "segment": s, "region": r, "tier": t}
        for i, (n, s, r, t) in enumerate(CLIENTS[: args.num_clients])
    ]
    dealers_data = [
        {"id": i + 1, "name": n, "region": r}
        for i, (n, r) in enumerate(DEALERS[: args.num_dealers])
    ]
    print(f"Generating {args.num_securities} securities, {args.num_rfqs} RFQs (seed={args.seed})...")
    securities = build_securities(args.num_securities)
    rfqs = build_rfqs(args.num_rfqs, clients_data, dealers_data, securities)
    trades = build_trades(rfqs)
    briefings = build_briefings()
    citations = build_citations()

    print("Inserting...")
    with connect(host, user, token, args.database) as conn:
        truncate_all(conn)
        insert_many(conn, "clients", ["id", "name", "segment", "region", "tier"], clients_data)
        insert_many(conn, "dealers", ["id", "name", "region"], dealers_data)
        insert_many(
            conn, "securities",
            ["cusip", "issuer", "security_name", "sector", "rating_bucket",
             "rating", "coupon", "maturity_years", "product_type"],
            securities,
        )
        insert_many(
            conn, "rfqs",
            ["id", "rfq_id", "trade_date", "client_id", "dealer_id", "cusip",
             "security_name", "side", "notional", "quoted_spread_bps", "status",
             "trader_name", "product_category", "venue", "rating_bucket", "sector"],
            rfqs,
        )
        insert_many(
            conn, "trades",
            ["id", "rfq_id_fk", "trade_date", "cusip", "side", "notional",
             "exec_spread_bps", "pnl_bps"],
            trades,
        )
        insert_many(
            conn, "briefings",
            ["id", "persona", "briefing_date", "headline", "body", "generated_at"],
            briefings,
        )
        insert_many(
            conn, "citations",
            ["id", "source", "ref_id", "snippet", "venue"],
            citations,
        )
        conn.commit()

    print("\n[OK] Lakebase seed complete.")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", default=os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc"))
    p.add_argument("--project", default="credit-trader")
    p.add_argument("--branch", default="production")
    p.add_argument("--endpoint", default="primary")
    p.add_argument("--database", default="credit_trader")
    p.add_argument("--num-rfqs", type=int, default=int(os.environ.get("NUM_RFQS", "4000")))
    p.add_argument("--num-clients", type=int, default=int(os.environ.get("NUM_CLIENTS", "40")))
    p.add_argument("--num-dealers", type=int, default=int(os.environ.get("NUM_DEALERS", "18")))
    p.add_argument("--num-securities", type=int, default=int(os.environ.get("NUM_SECURITIES", "250")))
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    run(args)


if __name__ == "__main__":
    main()
