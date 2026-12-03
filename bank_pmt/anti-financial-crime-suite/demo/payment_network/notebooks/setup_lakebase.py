"""One-time infra setup for the Payment Network scene — previously run by hand, now reproducible.

Creates everything the RTM pipeline + app need, idempotently:
  1. Lakebase database `afc_demo` on the `afc-screening-rt` project (if absent).
  2. The serving schema in it — applies `lakebase_ddl.sql` (payments_live + pg_inserted_at column
     & index, subject_profile / subject_accounts / screening_thresholds).
  3. The RTM checkpoint UC volume the job writes to.

Not covered here: the app service-principal Postgres role + grants (run `lakebase_grant.py`) and the
subject/reference data (run `seed_subject.py`) — after this.

Run locally:  python demo/payment_network/notebooks/setup_lakebase.py   (Databricks CLI profile afc)
Idempotent: safe to re-run.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

import psycopg

PROFILE = "afc"
PROJECT = "afc-screening-rt"
DB = "afc_demo"
CHECKPOINT_CATALOG, CHECKPOINT_SCHEMA, CHECKPOINT_VOLUME = "anti_financial_crime_catalog", "silver", "_checkpoints"
SCHEMA_MODE = "multi"
DEMO_SCHEMA = ""
DDL_FILE = pathlib.Path(__file__).with_name("lakebase_ddl.sql")


def _cli(args):
    r = subprocess.run(["databricks", *args, "--profile", PROFILE, "-o", "json"],
                       capture_output=True, text=True)
    return r


def _cli_json(args):
    return json.loads(_cli(args).stdout)


def _branch():
    return f"projects/{PROJECT}/branches/production"


def _admin_conn(dbname):
    host = _cli_json(["postgres", "list-endpoints", _branch()])[0]["status"]["hosts"]["host"]
    token = _cli_json(["postgres", "generate-database-credential", f"{_branch()}/endpoints/primary"])["token"]
    user = _cli_json(["current-user", "me"])["userName"]
    return psycopg.connect(host=host, port=5432, dbname=dbname, user=user, password=token, sslmode="require")


def ensure_database():
    with _admin_conn("databricks_postgres") as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,))
            if cur.fetchone():
                print(f"  database {DB}: exists")
            else:
                cur.execute(f'CREATE DATABASE "{DB}"')
                print(f"  database {DB}: created")


def apply_ddl():
    sql = DDL_FILE.read_text()
    with _admin_conn(DB) as conn, conn.cursor() as cur:
        cur.execute(sql)          # all statements idempotent (CREATE TABLE/INDEX IF NOT EXISTS, ADD COLUMN IF NOT EXISTS)
        conn.commit()
    print(f"  schema: applied {DDL_FILE.name}")


def ensure_checkpoint_volume():
    # Single-schema mode has no per-layer `silver` schema to hold a `_checkpoints` volume, and the RTM
    # job already checkpoints into the one physical schema's existing `gold_artifacts` volume — so
    # there is nothing to create here. No-op in single mode; unchanged in the default multi mode.
    if SCHEMA_MODE == "single":
        print(f"  volume: single mode — RTM checkpoints into {CHECKPOINT_CATALOG}.{DEMO_SCHEMA}.gold_artifacts (no separate volume)")
        return
    full = f"{CHECKPOINT_CATALOG}.{CHECKPOINT_SCHEMA}.{CHECKPOINT_VOLUME}"
    got = _cli(["volumes", "read", full])
    if got.returncode == 0:
        print(f"  volume {full}: exists")
    else:
        r = _cli(["volumes", "create", CHECKPOINT_CATALOG, CHECKPOINT_SCHEMA, CHECKPOINT_VOLUME, "MANAGED"])
        print(f"  volume {full}: {'created' if r.returncode == 0 else 'FAILED — ' + r.stderr.strip()[:160]}")


def main():
    global PROFILE, PROJECT, CHECKPOINT_CATALOG, SCHEMA_MODE, DEMO_SCHEMA
    import os
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=PROFILE)
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--checkpoint-catalog", default=CHECKPOINT_CATALOG)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    PROFILE = a.profile
    PROJECT = a.project
    CHECKPOINT_CATALOG = a.checkpoint_catalog
    SCHEMA_MODE = a.schema_mode
    DEMO_SCHEMA = a.demo_schema
    print("Payment Network — Lakebase infra setup")
    ensure_database()
    apply_ddl()
    ensure_checkpoint_volume()
    print("done. next: python seed_subject.py")


if __name__ == "__main__":
    main()
