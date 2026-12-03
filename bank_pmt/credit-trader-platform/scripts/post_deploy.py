#!/usr/bin/env python3
"""Credit Trader — Post-Deploy Script.

Runs AFTER `databricks bundle deploy`. Handles everything DABs cannot:
  1. Attach the Lakebase project endpoint as a `lakebase` resource on the app
  2. Start app compute
  3. Grant SELECT on Lakebase tables to the app SP

Lakebase here uses the new model: `projects/credit-trader/branches/production/
endpoints/primary`. The DABs `database_instances` resource doesn't manage this
model, so we attach it via the Apps API directly.

Usage:
    python3 scripts/post_deploy.py --profile fe-vm-rbc

Optionally also run the data seed locally afterwards:
    python3 scripts/post_deploy.py --profile fe-vm-rbc --seed
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
ROOT = SCRIPT_DIR.parent

LAKEBASE_PROJECT = "credit-trader"
LAKEBASE_BRANCH = "production"
LAKEBASE_ENDPOINT = "primary"
LAKEBASE_DATABASE = "credit_trader"
APP_NAME = "credit-trader"
MAX_WAIT_S = 300


def cli(*args: str, profile: str, capture: bool = True) -> dict | list | str | None:
    cmd = ["databricks", *args, "--profile", profile]
    if capture:
        cmd += ["--output", "json"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            return None
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return r.stdout.strip()
    return subprocess.run(cmd).returncode


def get_app_sp(profile: str) -> tuple[str, str]:
    info = cli("apps", "get", APP_NAME, profile=profile)
    if not isinstance(info, dict):
        print(f"  ERROR: could not get app '{APP_NAME}'")
        sys.exit(1)
    sp = info.get("service_principal_client_id", "") or ""
    url = info.get("url", "") or ""
    return sp, url


def attach_lakebase(profile: str) -> None:
    print("\n[1/3] Attaching Lakebase resource to app...")
    branch_path = f"projects/{LAKEBASE_PROJECT}/branches/{LAKEBASE_BRANCH}"
    endpoint_path = f"{branch_path}/endpoints/{LAKEBASE_ENDPOINT}"

    endpoints = cli("postgres", "list-endpoints", branch_path, profile=profile)
    if not isinstance(endpoints, list) or not endpoints:
        print(f"  ERROR: no endpoints under {branch_path}")
        print("  Confirm the Lakebase project/branch/endpoint exist on this workspace.")
        sys.exit(1)
    host = endpoints[0].get("status", {}).get("hosts", {}).get("host", "")
    print(f"  Endpoint: {endpoint_path}")
    print(f"  Host:     {host}")

    info = cli("apps", "get", APP_NAME, profile=profile)
    existing = (info or {}).get("resources", []) if isinstance(info, dict) else []
    serving_resource = next(
        (r for r in existing if r.get("name") == "serving-endpoint"), None
    )

    desired = []
    if serving_resource:
        desired.append(serving_resource)
    else:
        desired.append({
            "name": "serving-endpoint",
            "serving_endpoint": {"name": "databricks-claude-sonnet-4-5", "permission": "CAN_QUERY"},
        })

    desired.append({
        "name": "lakebase",
        "database": {
            "database_name": LAKEBASE_DATABASE,
            "instance_name": endpoint_path,
            "permission": "CAN_CONNECT_AND_CREATE",
        },
    })

    result = cli(
        "apps", "update", APP_NAME,
        "--json", json.dumps({"resources": desired}),
        profile=profile,
    )
    if result is None:
        print("  ERROR: apps update failed. Inspect with: databricks apps get credit-trader")
        sys.exit(1)
    print("  Resources updated: serving-endpoint + lakebase")


def start_app(profile: str) -> None:
    print("\n[2/3] Starting app compute...")
    subprocess.run(
        ["databricks", "apps", "start", APP_NAME, "--profile", profile],
        capture_output=True, text=True,
    )
    waited = 0
    while waited < MAX_WAIT_S:
        info = cli("apps", "get", APP_NAME, profile=profile)
        state = (info or {}).get("compute_status", {}).get("state", "") if isinstance(info, dict) else ""
        if state == "ACTIVE":
            print(f"  Compute ACTIVE after {waited}s")
            return
        if state == "ERROR":
            print(f"  ERROR: compute entered ERROR state")
            return
        time.sleep(10)
        waited += 10
    print(f"  WARNING: compute not ACTIVE after {MAX_WAIT_S}s (current poll loop ended)")


def grant_pg_select(profile: str, sp_client_id: str) -> None:
    print("\n[3/3] Granting Lakebase SELECT to app SP...")
    if not sp_client_id:
        print("  Skipping (app SP not yet provisioned — re-run after first deploy)")
        return

    try:
        import psycopg
    except ImportError:
        print("  ERROR: psycopg not installed. pip install 'psycopg[binary]'")
        return

    branch_path = f"projects/{LAKEBASE_PROJECT}/branches/{LAKEBASE_BRANCH}"
    endpoint_path = f"{branch_path}/endpoints/{LAKEBASE_ENDPOINT}"

    endpoints = cli("postgres", "list-endpoints", branch_path, profile=profile)
    host = endpoints[0]["status"]["hosts"]["host"]
    cred = cli("postgres", "generate-database-credential", endpoint_path, profile=profile)
    token = cred["token"]
    me = cli("current-user", "me", profile=profile)
    user = me["userName"]

    try:
        with psycopg.connect(
            host=host, port=5432, dbname=LAKEBASE_DATABASE, user=user,
            password=token, sslmode="require",
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                tables = [r[0] for r in cur.fetchall()]
                cur.execute(f'GRANT USAGE ON SCHEMA public TO "{sp_client_id}"')
                for t in tables:
                    cur.execute(f'GRANT SELECT ON "{t}" TO "{sp_client_id}"')
                cur.execute(
                    f'ALTER DEFAULT PRIVILEGES IN SCHEMA public '
                    f'GRANT SELECT ON TABLES TO "{sp_client_id}"'
                )
            conn.commit()
            print(f"  Granted SELECT on {len(tables)} tables to SP ({sp_client_id[:12]}...)")
    except psycopg.errors.UndefinedObject:
        print(f"  SP role not yet in Lakebase. Hit the app once, then re-run.")
    except Exception as e:
        print(f"  ERROR granting: {e}")


def run_local_seed(profile: str) -> None:
    print("\n[seed] Running data/seed_lakebase.py locally...")
    seed_script = ROOT / "data" / "seed_lakebase.py"
    if not seed_script.exists():
        print(f"  Skipping — {seed_script} not found")
        return
    r = subprocess.run(
        [sys.executable, str(seed_script), "--profile", profile],
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        print("  Seed failed — re-run manually with: python data/seed_lakebase.py --profile " + profile)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--profile", "-p", default=os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc"))
    p.add_argument("--seed", action="store_true", help="Also run data seed locally")
    p.add_argument("--skip-grants", action="store_true", help="Skip PG GRANT step")
    args = p.parse_args()

    print("=" * 60)
    print(f"Credit Trader — Post-Deploy  (profile: {args.profile})")
    print("=" * 60)

    sp, url = get_app_sp(args.profile)
    print(f"  App:  {APP_NAME}")
    print(f"  URL:  {url}")
    print(f"  SP:   {sp[:12] + '...' if sp else '(not yet provisioned)'}")
    print(f"  LB:   projects/{LAKEBASE_PROJECT}/branches/{LAKEBASE_BRANCH}/endpoints/{LAKEBASE_ENDPOINT}")

    attach_lakebase(args.profile)
    start_app(args.profile)
    if not args.skip_grants:
        grant_pg_select(args.profile, sp)
    if args.seed:
        run_local_seed(args.profile)

    print("\n" + "=" * 60)
    print("POST-DEPLOY COMPLETE")
    print(f"  App URL: {url}")
    print("=" * 60)


if __name__ == "__main__":
    main()
