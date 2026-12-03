"""One-command setup for the Fund Operations Demo — builds everything from zero.

Idempotent and safe to re-run: bundle deploy uses upserts, generate_all_data
overwrites its tables, and post_deploy.py creates-or-updates the Lakebase
database/user, dashboard, Genie space, and grants. Running this on a clean
workspace (or after teardown.py) produces a fully working demo with no manual steps.

Steps (same as the README's 4 commands, orchestrated):
  1. Build the frontend            (npm install && npm run build)
  2. Deploy the bundle             (schema, job, app)                — databricks bundle deploy
  3. Generate data                 (Delta tables + views, + Lakebase sync task) — bundle run generate_data
  4. Post-deploy                   (Lakebase db/user, dashboard, Genie, grants, app redeploy) — post_deploy.py

Usage:
    python3 scripts/setup.py --profile <profile> \
        --catalog <catalog> --warehouse-id <id> \
        --lakebase-instance fund-ops-<initials> [--skip-frontend]

Any value omitted falls back to env vars / databricks.yml defaults (see get_config).
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent


def run(cmd, cwd=None, env=None):
    print(f"\n$ {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd, env=env)
    if result.returncode != 0:
        print(f"ERROR: command failed ({result.returncode}): {' '.join(cmd)}")
        sys.exit(result.returncode)


def main():
    p = argparse.ArgumentParser(description="Set up the Fund Operations Demo from scratch")
    p.add_argument("--profile", default=None, help="Databricks CLI profile")
    p.add_argument("--catalog", default=None, help="Unity Catalog catalog name")
    p.add_argument("--schema", default=None, help="Schema name (default fund_ops_demo)")
    p.add_argument("--warehouse-id", default=None, help="SQL Warehouse ID")
    p.add_argument("--lakebase-instance", default=None, help="Lakebase instance name (unique per account)")
    p.add_argument("--lakebase-database", default="fund_ops_app", help="Lakebase database name")
    p.add_argument("--app-name", default="fund-ops-portal", help="Databricks App name")
    p.add_argument("--skip-frontend", action="store_true", help="Skip the npm build (use existing app/frontend/dist)")
    args = p.parse_args()

    profile_args = ["--profile", args.profile] if args.profile else []

    # Bundle --var args (only include provided values; the rest use yml defaults).
    var_args = []
    if args.catalog: var_args.append(f"--var=catalog_name={args.catalog}")
    if args.schema: var_args.append(f"--var=schema_name={args.schema}")
    if args.warehouse_id: var_args.append(f"--var=warehouse_id={args.warehouse_id}")
    if args.lakebase_instance: var_args.append(f"--var=lakebase_instance_name={args.lakebase_instance}")
    if args.lakebase_database: var_args.append(f"--var=lakebase_database={args.lakebase_database}")
    if args.app_name: var_args.append(f"--var=app_name={args.app_name}")

    print("=" * 60)
    print("Fund Operations Demo — Setup")
    print("=" * 60)

    # 1. Frontend build
    if not args.skip_frontend:
        fe = REPO_ROOT / "app" / "frontend"
        run(["npm", "install"], cwd=str(fe))
        run(["npm", "run", "build"], cwd=str(fe))
    else:
        print("\nSkipping frontend build (--skip-frontend)")

    # 2. Bundle deploy
    run(["databricks", "bundle", "deploy", "-t", "dev"] + profile_args + var_args, cwd=str(REPO_ROOT))

    # 3. Generate data (gen + Lakebase sync tasks)
    run(["databricks", "bundle", "run", "generate_data", "-t", "dev"] + profile_args + var_args, cwd=str(REPO_ROOT))

    # 4. Post-deploy — pass config via env (post_deploy reads env > yml).
    env = dict(os.environ)
    if args.catalog: env["CATALOG_NAME"] = args.catalog
    if args.schema: env["SCHEMA_NAME"] = args.schema
    if args.warehouse_id: env["WAREHOUSE_ID"] = args.warehouse_id
    if args.lakebase_instance: env["LAKEBASE_INSTANCE_NAME"] = args.lakebase_instance
    if args.lakebase_database: env["LAKEBASE_DATABASE"] = args.lakebase_database
    if args.app_name: env["APP_NAME"] = args.app_name
    run([sys.executable, str(SCRIPT_DIR / "post_deploy.py")] + profile_args, cwd=str(REPO_ROOT), env=env)

    print("\n" + "=" * 60)
    print("SETUP COMPLETE — demo is deployed and ready.")
    print("  Tear down with: python3 scripts/teardown.py --profile <profile>")
    print("=" * 60)


if __name__ == "__main__":
    main()
