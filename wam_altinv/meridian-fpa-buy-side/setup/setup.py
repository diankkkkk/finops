#!/usr/bin/env python3
"""Idempotent, one-command setup for the Meridian FP&A (buy-side) demo.

Rebuilds the whole demo from zero and is safe to re-run: it generates synthetic data,
(re)creates the Unity Catalog schema and all tables (CREATE OR REPLACE), materializes the
semantic layer + AI narratives, builds the frontend, and deploys the Databricks App bundle.
Nothing here requires a manual pre-step.

All environment-specific values are flags (or env vars) — no workspace URL, warehouse id, or
user path is hardcoded. The target workspace comes from your Databricks CLI profile.

Usage:
  python3 setup/setup.py \
    --profile <profile> --warehouse-id <warehouse_id> \
    [--catalog wam_altinv] [--schema meridian_fpa_buy_side] [--app-name meridian-fpa-buy-side] \
    [--skip-catalog] [--skip-app]

Re-run safety: generate_data is deterministic; load_to_uc uses CREATE OR REPLACE TABLE; every
SQL file uses CREATE OR REPLACE VIEW/TABLE/FUNCTION; bundle deploy is idempotent.
"""
from __future__ import annotations
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

# SQL build files, in dependency order (semantic layer first, then everything that reads it).
SQL_FILES = [
    "01_semantic_layer.sql", "02_reforecast.sql", "03_ai_narratives.sql",
    "04_tech_value.sql", "05_prd_scenes.sql", "06_investor_day.sql",
    "07_investor_day_agent.sql", "08_command_center.sql", "09_monthly_pnl.sql",
    "10_reforecast_metrics.sql", "11_reforecast_ai.sql", "12_investor_day_ai.sql",
    "13_home_ai.sql",
]


def run(cmd: list[str], cwd: str | None = None, env: dict | None = None) -> None:
    print(f"\n$ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd or ROOT, env=env, check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Idempotent setup for the Meridian FP&A demo.")
    ap.add_argument("--profile", required=True, help="Databricks CLI profile (provides the workspace host)")
    ap.add_argument("--warehouse-id", required=True, help="Serverless SQL warehouse id")
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="meridian_fpa_buy_side")
    ap.add_argument("--app-name", default="meridian-fpa-buy-side")
    ap.add_argument("--skip-catalog", action="store_true",
                    help="Skip CREATE CATALOG (use when the catalog already exists / you lack the grant)")
    ap.add_argument("--skip-app", action="store_true",
                    help="Build data + tables only; skip the frontend build and bundle deploy")
    args = ap.parse_args()

    print(f"==> Setup: {args.catalog}.{args.schema} on profile '{args.profile}' (app '{args.app_name}')")

    # 1) Deterministic synthetic data (ties out to the cent; no external inputs)
    print("\n==> 1/5  Generate synthetic data")
    run([PY, "src/generate_data.py"])

    # 2) Load into UC — CREATE CATALOG IF NOT EXISTS + CREATE SCHEMA IF NOT EXISTS + CREATE OR REPLACE TABLE
    print("\n==> 2/5  Load tables into Unity Catalog")
    load_cmd = [PY, "src/load_to_uc.py", "--profile", args.profile,
                "--warehouse", args.warehouse_id, "--catalog", args.catalog, "--schema", args.schema]
    if args.skip_catalog:
        load_cmd.append("--skip-catalog")
    run(load_cmd)

    # 3) Semantic layer + reforecast + AI narratives (every file uses CREATE OR REPLACE)
    print("\n==> 3/5  Build semantic layer, reforecast, and AI narratives")
    for f in SQL_FILES:
        run([PY, "src/run_sql.py", os.path.join("sql", f), "--profile", args.profile,
             "--warehouse", args.warehouse_id, "--catalog", args.catalog, "--schema", args.schema])

    if args.skip_app:
        print("\n==> Done (data + tables only; --skip-app set).")
        return

    # 4) Build the frontend bundle
    print("\n==> 4/5  Build frontend")
    run(["npm", "install"], cwd=os.path.join(ROOT, "app", "frontend"))
    run(["npm", "run", "build"], cwd=os.path.join(ROOT, "app", "frontend"))

    # 5) Deploy the app via DABs (idempotent). Catalog/schema/warehouse/app-name are bundle vars.
    print("\n==> 5/5  Deploy Databricks App (bundle)")
    var_flags = [f"--var=catalog={args.catalog}", f"--var=schema={args.schema}",
                 f"--var=warehouse_id={args.warehouse_id}", f"--var=app_name={args.app_name}"]
    run(["databricks", "bundle", "deploy", "-t", "dev", "-p", args.profile, *var_flags])
    run(["databricks", "bundle", "run", "meridian_fpa_app", "-t", "dev", "-p", args.profile, *var_flags])

    print("\n==> Setup complete. The app is deployed; find its URL via `databricks apps list`.")


if __name__ == "__main__":
    main()
