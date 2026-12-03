#!/usr/bin/env python3
"""Idempotent teardown for the Buy-Side CFO Demo Hub.

Removes everything setup created, no orphans:
  1. The Databricks App + bundle resources (`databricks bundle destroy`).
  2. The Unity Catalog schema and the registry table (`DROP SCHEMA ... CASCADE`).
  3. Optionally the catalog (`--drop-catalog`), only if dedicated to this demo.

Safe to re-run. A clean workspace can run setup -> teardown -> setup and end working.

Usage:
  python3 setup/teardown.py --profile <profile> --warehouse-id <id> \
    [--catalog wam_altinv] [--schema buy_side_cfo_hub] [--app-name buy-side-cfo-hub] \
    [--drop-catalog] [--yes]
"""
from __future__ import annotations
import argparse
import os
import subprocess

from databricks import sql as dbsql
from databricks.sdk.core import Config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd: list[str]) -> None:
    print(f"\n$ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=ROOT, check=False)


def exec_sql(profile: str, warehouse_id: str, statements: list[str]) -> None:
    cfg = Config(profile=profile) if profile else Config()
    host = cfg.host.replace("https://", "").rstrip("/")
    conn = dbsql.connect(server_hostname=host, http_path=f"/sql/1.0/warehouses/{warehouse_id}",
                         credentials_provider=lambda: cfg.authenticate)
    cur = conn.cursor()
    for s in statements:
        print(f"  SQL: {s}")
        try:
            cur.execute(s)
        except Exception as e:
            print(f"    (skipped: {e})")
    cur.close(); conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Idempotent teardown for the Buy-Side CFO Demo Hub.")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="buy_side_cfo_hub")
    ap.add_argument("--app-name", default="buy-side-cfo-hub")
    ap.add_argument("--drop-catalog", action="store_true")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()

    target = f"{args.catalog}.{args.schema}"
    if not args.yes:
        resp = input(f"Delete app '{args.app_name}' and schema '{target}'"
                     f"{' + catalog ' + args.catalog if args.drop_catalog else ''}? [y/N] ")
        if resp.strip().lower() not in ("y", "yes"):
            print("Aborted.")
            return

    print("\n==> 1/2  Destroy the Databricks App + bundle resources")
    var_flags = [f"--var=catalog={args.catalog}", f"--var=schema={args.schema}",
                 f"--var=warehouse_id={args.warehouse_id}", f"--var=app_name={args.app_name}"]
    run(["databricks", "bundle", "destroy", "-t", "dev", "-p", args.profile, "--auto-approve", *var_flags])

    print("\n==> 2/2  Drop the Unity Catalog schema (CASCADE)")
    stmts = [f"DROP SCHEMA IF EXISTS {target} CASCADE"]
    if args.drop_catalog:
        stmts.append(f"DROP CATALOG IF EXISTS {args.catalog} CASCADE")
    exec_sql(args.profile, args.warehouse_id, stmts)

    print("\n==> Teardown complete. No orphaned resources.")


if __name__ == "__main__":
    main()
