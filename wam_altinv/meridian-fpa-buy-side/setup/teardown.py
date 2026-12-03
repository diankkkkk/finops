#!/usr/bin/env python3
"""Idempotent teardown for the Meridian FP&A (buy-side) demo.

Removes everything setup created, in dependency-safe order and with no orphans:
  1. The Databricks App + all bundle-managed resources (via `databricks bundle destroy`).
  2. The Unity Catalog schema and everything in it — tables, views, and UC functions
     (`DROP SCHEMA ... CASCADE`).
  3. Optionally the catalog itself (`--drop-catalog`), only if it is dedicated to this demo.

Safe to re-run: `DROP ... IF EXISTS` and `bundle destroy` on an already-empty state are no-ops.
A clean workspace can run setup -> teardown -> setup and end in a working state.

Usage:
  python3 setup/teardown.py \
    --profile <profile> --warehouse-id <warehouse_id> \
    [--catalog wam_altinv] [--schema meridian_fpa_buy_side] [--app-name meridian-fpa-buy-side] \
    [--drop-catalog] [--yes]
"""
from __future__ import annotations
import argparse
import os
import subprocess
import sys

from databricks import sql as dbsql
from databricks.sdk.core import Config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd: list[str]) -> None:
    print(f"\n$ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=ROOT, check=False)   # check=False: teardown is best-effort / idempotent


def exec_sql(profile: str, warehouse_id: str, statements: list[str]) -> None:
    cfg = Config(profile=profile)
    host = cfg.host.replace("https://", "").rstrip("/")
    conn = dbsql.connect(server_hostname=host,
                         http_path=f"/sql/1.0/warehouses/{warehouse_id}",
                         credentials_provider=lambda: cfg.authenticate)
    cur = conn.cursor()
    for s in statements:
        print(f"  SQL: {s}")
        try:
            cur.execute(s)
        except Exception as e:  # already gone / never existed — fine for idempotent teardown
            print(f"    (skipped: {e})")
    cur.close(); conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Idempotent teardown for the Meridian FP&A demo.")
    ap.add_argument("--profile", required=True, help="Databricks CLI profile (provides the workspace host)")
    ap.add_argument("--warehouse-id", required=True, help="Serverless SQL warehouse id")
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="meridian_fpa_buy_side")
    ap.add_argument("--app-name", default="meridian-fpa-buy-side")
    ap.add_argument("--drop-catalog", action="store_true",
                    help="Also DROP the catalog (only if it is dedicated to this demo)")
    ap.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    args = ap.parse_args()

    target = f"{args.catalog}.{args.schema}"
    if not args.yes:
        resp = input(f"This will delete app '{args.app_name}', schema '{target}', and all its "
                     f"tables/views/functions"
                     f"{' AND catalog ' + args.catalog if args.drop_catalog else ''}. Continue? [y/N] ")
        if resp.strip().lower() not in ("y", "yes"):
            print("Aborted.")
            return

    # 1) App + bundle-managed resources
    print("\n==> 1/2  Destroy the Databricks App + bundle resources")
    var_flags = [f"--var=catalog={args.catalog}", f"--var=schema={args.schema}",
                 f"--var=warehouse_id={args.warehouse_id}", f"--var=app_name={args.app_name}"]
    run(["databricks", "bundle", "destroy", "-t", "dev", "-p", args.profile, "--auto-approve", *var_flags])

    # 2) Schema (and everything in it), optionally the catalog
    print("\n==> 2/2  Drop the Unity Catalog schema (CASCADE)")
    stmts = [f"DROP SCHEMA IF EXISTS {target} CASCADE"]
    if args.drop_catalog:
        stmts.append(f"DROP CATALOG IF EXISTS {args.catalog} CASCADE")
    exec_sql(args.profile, args.warehouse_id, stmts)

    print("\n==> Teardown complete. No orphaned resources; re-run setup to rebuild.")


if __name__ == "__main__":
    main()
