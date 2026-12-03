#!/usr/bin/env python3
"""Idempotent, one-command setup for the Buy-Side CFO Demo Hub.

Rebuilds the hub from zero and is safe to re-run: (re)creates the governed demo_registry table
(CREATE OR REPLACE + INSERT), builds the frontend, and deploys the Databricks App bundle. No
manual pre-steps. The target workspace comes from your CLI profile — no host/id is hardcoded.

Usage:
  python3 setup/setup.py \
    --profile <profile> --warehouse-id <warehouse_id> --workspace-id <workspace_id> \
    [--catalog wam_altinv] [--schema buy_side_cfo_hub] [--app-name buy-side-cfo-hub] \
    [--skip-catalog] [--skip-app]

--workspace-id is the Databricks Apps workspace id used in each demo's app URL
(https://<app-name>-<workspace-id>.aws.databricksapps.com).
"""
from __future__ import annotations
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(cmd: list[str], cwd: str | None = None) -> None:
    print(f"\n$ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd or ROOT, check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Idempotent setup for the Buy-Side CFO Demo Hub.")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--workspace-id", required=True, help="Apps workspace id used in demo URLs")
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="buy_side_cfo_hub")
    ap.add_argument("--app-name", default="buy-side-cfo-hub")
    ap.add_argument("--skip-catalog", action="store_true")
    ap.add_argument("--skip-app", action="store_true")
    args = ap.parse_args()

    print(f"==> Setup: {args.catalog}.{args.schema} on profile '{args.profile}' (app '{args.app_name}')")

    # 1) Governed demo registry (schema + table). CREATE SCHEMA IF NOT EXISTS, CREATE OR REPLACE table.
    print("\n==> 1/3  Create the governed demo_registry table")
    if not args.skip_catalog:
        run([PY, "src/run_sql.py", "sql/00_schema.sql", "--profile", args.profile,
             "--warehouse", args.warehouse_id, "--catalog", args.catalog, "--schema", args.schema,
             "--workspace-id", args.workspace_id])
    run([PY, "src/run_sql.py", "sql/01_demo_registry.sql", "--profile", args.profile,
         "--warehouse", args.warehouse_id, "--catalog", args.catalog, "--schema", args.schema,
         "--workspace-id", args.workspace_id])

    if args.skip_app:
        print("\n==> Done (registry only; --skip-app set).")
        return

    # 2) Frontend
    print("\n==> 2/3  Build frontend")
    run(["npm", "install"], cwd=os.path.join(ROOT, "app", "frontend"))
    run(["npm", "run", "build"], cwd=os.path.join(ROOT, "app", "frontend"))

    # 3) Deploy the app (idempotent). catalog/schema/warehouse/app-name are bundle vars.
    print("\n==> 3/3  Deploy Databricks App (bundle)")
    var_flags = [f"--var=catalog={args.catalog}", f"--var=schema={args.schema}",
                 f"--var=warehouse_id={args.warehouse_id}", f"--var=app_name={args.app_name}"]
    run(["databricks", "bundle", "deploy", "-t", "dev", "-p", args.profile, *var_flags])
    run(["databricks", "bundle", "run", "hub_app", "-t", "dev", "-p", args.profile, *var_flags])

    print("\n==> Setup complete. Find the app URL via `databricks apps list`.")


if __name__ == "__main__":
    main()
