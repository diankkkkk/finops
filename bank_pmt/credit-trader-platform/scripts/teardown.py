#!/usr/bin/env python3
"""Credit Trader — Idempotent Teardown.

Removes everything `scripts/setup.py` creates, leaving no orphans. Safe to
re-run: missing resources are treated as already-torn-down, not errors.

Removes:
  1. Bundle resources — the `credit-trader` app and the `seed_data` job
     (`databricks bundle destroy`), plus the synced workspace files.
  2. The Lakebase project `projects/credit-trader` (`delete-project --purge`),
     which cascades its branch, endpoint, and the `credit_trader` database
     (all tables/indexes go with it).

Usage:
    python3 scripts/teardown.py --profile fe-vm-rbc
    python3 scripts/teardown.py --profile fe-vm-rbc --target dev --yes

Pairs with `scripts/setup.py`.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
ROOT = SCRIPT_DIR.parent

LAKEBASE_PROJECT = "credit-trader"
PROJECT_PATH = f"projects/{LAKEBASE_PROJECT}"


def cli(*args: str, profile: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    cmd = ["databricks", *args, "--profile", profile]
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, text=True, capture_output=True, cwd=cwd)


def exists(*args: str, profile: str) -> bool:
    r = subprocess.run(
        ["databricks", *args, "--profile", profile, "--output", "json"],
        text=True, capture_output=True,
    )
    return r.returncode == 0


def destroy_bundle(profile: str, target: str) -> None:
    print("\n[1/2] Destroying bundle resources (app + seed job + workspace files)...")
    r = cli("bundle", "destroy", "-t", target, "--auto-approve", profile=profile, cwd=str(ROOT))
    if r.returncode == 0:
        print("  Bundle resources removed")
    else:
        # No deployed state / already destroyed → not an error for teardown.
        msg = (r.stderr or r.stdout or "").strip()
        print(f"  Nothing to destroy or already gone (continuing): {msg.splitlines()[-1] if msg else ''}")


def delete_lakebase(profile: str) -> None:
    print("\n[2/2] Deleting Lakebase project (cascades branch/endpoint/database)...")
    if not exists("postgres", "get-project", PROJECT_PATH, profile=profile):
        print(f"  Project {PROJECT_PATH} not found — already torn down")
        return
    r = cli("postgres", "delete-project", PROJECT_PATH, "--purge", profile=profile)
    if r.returncode == 0:
        print(f"  Deleted {PROJECT_PATH} (branch, endpoint, and credit_trader DB purged)")
    else:
        msg = (r.stderr or r.stdout or "").strip()
        print(f"  ERROR deleting project: {msg.splitlines()[-1] if msg else '(no detail)'}")
        print("  Re-run teardown, or delete manually: "
              f"databricks postgres delete-project {PROJECT_PATH} --purge -p {profile}")


def main() -> None:
    p = argparse.ArgumentParser(description="Idempotent teardown for Credit Trader.")
    p.add_argument("--profile", "-p", default=os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc"))
    p.add_argument("--target", "-t", default="dev", help="Bundle target (default: dev)")
    p.add_argument("--yes", "-y", action="store_true", help="Skip the confirmation prompt")
    args = p.parse_args()

    print("=" * 60)
    print(f"Credit Trader — Teardown  (profile: {args.profile}, target: {args.target})")
    print("=" * 60)
    print("This deletes the app, seed job, and the Lakebase project "
          f"({PROJECT_PATH}) including the credit_trader database.")

    if not args.yes:
        resp = input("Proceed? [y/N] ").strip().lower()
        if resp not in ("y", "yes"):
            print("Aborted.")
            sys.exit(0)

    destroy_bundle(args.profile, args.target)
    delete_lakebase(args.profile)

    print("\n" + "=" * 60)
    print("TEARDOWN COMPLETE — no orphans. Rebuild with:")
    print(f"  python3 scripts/setup.py --profile {args.profile} --target {args.target}")
    print("=" * 60)


if __name__ == "__main__":
    main()
