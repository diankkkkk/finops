"""Publish the Screening payments as a Unity Catalog table for the "prove it in Databricks" link.

The live payment stream sinks to Lakebase (`payments_live`, autoscaling Postgres). This mirrors a
recent, faithful sample of it into `<catalog>.silver.payment_messages` so the Screening scene's
"payment_messages (Unity Catalog)" citation opens a real governed table in THIS workspace — no
dependency on the full-suite synthetic seed. Reads the Lakebase branch endpoint with a per-connection
OAuth credential (same pattern as seed_subject.py); writes via the SQL Statements API in batches.

Run locally:  python demo/payment_network/notebooks/mirror_payment_messages.py \
                  --profile fevm-afc --catalog afc_catalog --warehouse-id <id> [--limit 25000]
Idempotent (CREATE OR REPLACE).
"""
from __future__ import annotations

import argparse
import json
import subprocess

import psycopg

PROFILE, PROJECT, DB = "afc", "afc-screening-rt", "afc_demo"
CATALOG, SCHEMA, WAREHOUSE_ID = "afc_catalog", "silver", ""
LIMIT = 25000

COLS = [
    ("payment_id", "STRING"), ("customer_id", "STRING"), ("account_id", "STRING"), ("book", "STRING"),
    ("rail", "STRING"), ("message_standard", "STRING"), ("amount", "DECIMAL(18,2)"), ("currency", "STRING"),
    ("debtor_name", "STRING"), ("creditor_name", "STRING"), ("origin_state", "STRING"), ("dest_state", "STRING"),
    ("aml_score", "DOUBLE"), ("sanctions_score", "DOUBLE"), ("fraud_score", "DOUBLE"),
    ("screening_status", "STRING"), ("verdict", "STRING"), ("event_ts", "TIMESTAMP"),
]


def _cli(args):
    return json.loads(subprocess.run(["databricks", *args, "--profile", PROFILE, "-o", "json"],
                                     capture_output=True, text=True, check=True).stdout)


def _lakebase_rows():
    branch = f"projects/{PROJECT}/branches/production"
    host = _cli(["postgres", "list-endpoints", branch])[0]["status"]["hosts"]["host"]
    token = _cli(["postgres", "generate-database-credential", f"{branch}/endpoints/primary"])["token"]
    user = _cli(["current-user", "me"])["userName"]
    names = [c[0] for c in COLS]
    with psycopg.connect(host=host, port=5432, dbname=DB, user=user, password=token, sslmode="require") as conn, \
            conn.cursor() as cur:
        cur.execute(f"SELECT {', '.join(names)} FROM payments_live ORDER BY screened_at DESC LIMIT {LIMIT}")
        return cur.fetchall()


def _sql(statement: str):
    payload = {"warehouse_id": WAREHOUSE_ID, "catalog": CATALOG, "wait_timeout": "50s", "statement": statement}
    r = subprocess.run(["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE,
                        "--json", json.dumps(payload)], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    if d.get("status", {}).get("state") != "SUCCEEDED":
        raise SystemExit(f"SQL failed: {d.get('status')}")


def _lit(value, sql_type: str) -> str:
    if value is None:
        return "NULL"
    if sql_type.startswith(("DECIMAL", "DOUBLE")):
        return str(value)
    if sql_type == "TIMESTAMP":
        return f"TIMESTAMP '{value}'"
    return "'" + str(value).replace("'", "''") + "'"


def main():
    global PROFILE, CATALOG, WAREHOUSE_ID, LIMIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--limit", type=int, default=LIMIT)
    a = ap.parse_args()
    PROFILE, CATALOG, WAREHOUSE_ID, LIMIT = a.profile, a.catalog, a.warehouse_id, a.limit

    rows = _lakebase_rows()
    fq = f"{CATALOG}.{SCHEMA}.payment_messages"
    _sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    _sql(f"CREATE OR REPLACE TABLE {fq} ({', '.join(f'{n} {t}' for n, t in COLS)}) "
         f"COMMENT 'Screening payment messages (sample mirrored from the live Lakebase stream)'")
    types = [t for _, t in COLS]
    batch = 1000
    for i in range(0, len(rows), batch):
        chunk = rows[i:i + batch]
        values = ",\n".join("(" + ",".join(_lit(v, types[j]) for j, v in enumerate(r)) + ")" for r in chunk)
        _sql(f"INSERT INTO {fq} VALUES\n{values}")
    print(f"mirrored {len(rows)} payments into {fq}")


if __name__ == "__main__":
    main()
