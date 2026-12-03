#!/usr/bin/env python3
"""Provision Lakebase from zero — idempotent. Creates the instance if absent,
ensures the target database, applies the schema, and seeds operational state.

Reads the instance endpoint dynamically (from the instance itself), so it works for
any instance name — no hardcoded host. Safe to re-run (instance/db/schema use
exists-checks; seed truncates + reloads deterministically).

    python setup/lakebase_setup.py
    LAKEBASE_INSTANCE=td-ci-lakebase python setup/lakebase_setup.py   # isolated

Env: DATABRICKS_CONFIG_PROFILE, LAKEBASE_INSTANCE, LAKEBASE_CAPACITY (CU_1),
     PGDATABASE (atlas_control_tower), PGUSER (default = current user).
Requires `psql` on PATH.
"""
import json
import os
import subprocess
import sys
import time
from databricks.sdk import WorkspaceClient

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "cfo-treasury-tokens-db")
CAPACITY = os.environ.get("LAKEBASE_CAPACITY", "CU_1")
DB = os.environ.get("PGDATABASE", "atlas_control_tower")
BOOTSTRAP_DB = os.environ.get("LAKEBASE_BOOTSTRAP_DB", "databricks_postgres")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_SQL = os.path.join(ROOT, "src", "lakebase", "schema.sql")

W = WorkspaceClient(profile=PROFILE)
USER = os.environ.get("PGUSER") or W.current_user.me().user_name


def cli(*args, check=True):
    return subprocess.run(["databricks", *args, "-p", PROFILE],
                          capture_output=True, text=True, check=check)


def ensure_instance():
    r = cli("database", "get-database-instance", INSTANCE, "-o", "json", check=False)
    if r.returncode == 0:
        print(f"instance '{INSTANCE}' exists")
    else:
        print(f"creating instance '{INSTANCE}' ({CAPACITY}) — waiting for AVAILABLE ...")
        cli("database", "create-database-instance", INSTANCE, "--capacity", CAPACITY)
    return json.loads(cli("database", "get-database-instance", INSTANCE, "-o", "json").stdout)["read_write_dns"]


def psql(host, dbname, args):
    cred = W.database.generate_database_credential(request_id=str(time.time()), instance_names=[INSTANCE])
    env = dict(os.environ, PGPASSWORD=cred.token)
    conn = f"host={host} port=5432 dbname={dbname} user={USER} sslmode=require"
    return subprocess.run(["psql", conn, "-v", "ON_ERROR_STOP=1", *args],
                          env=env, capture_output=True, text=True)


def ensure_database(host):
    chk = psql(host, BOOTSTRAP_DB, ["-tAc", f"SELECT 1 FROM pg_database WHERE datname = '{DB}'"])
    if chk.stdout.strip() == "1":
        print(f"database '{DB}' exists")
        return
    print(f"creating database '{DB}' ...")
    r = psql(host, BOOTSTRAP_DB, ["-c", f'CREATE DATABASE "{DB}"'])
    if r.returncode != 0:
        print(r.stderr[-800:], file=sys.stderr)
        sys.exit(1)


def main():
    host = ensure_instance()
    os.environ["PGHOST"] = host  # schema/seed connect to the resolved endpoint
    ensure_database(host)
    print("applying schema (CREATE TABLE IF NOT EXISTS) ...")
    r = psql(host, DB, ["-f", SCHEMA_SQL])
    if r.returncode != 0:
        print(r.stderr[-800:], file=sys.stderr)
        sys.exit(1)
    print("seeding operational state ...")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "src", "lakebase", "seed.py")],
                       cwd=ROOT, env=os.environ.copy())
    if r.returncode != 0:
        sys.exit(r.returncode)
    print(f"Lakebase '{INSTANCE}' / db '{DB}' ready at {host}")


if __name__ == "__main__":
    main()
