#!/usr/bin/env python3
"""Credit Trader — Idempotent Setup (from zero).

Rebuilds the entire demo from scratch on a clean workspace, with no manual
pre-steps. Safe to re-run: every step is get-or-create / OR REPLACE.

Steps:
  1. Create the Lakebase project / branch / endpoint (idempotent)
  2. `databricks bundle deploy`  (registers the app + seed job)
  3. `scripts/post_deploy.py`    (attach Lakebase resource, start app, grant SP)
  4. `databricks bundle run seed_data`  (create DB + schema + synthetic rows)

Usage:
    python3 scripts/setup.py --profile fe-vm-rbc
    python3 scripts/setup.py --profile fe-vm-rbc --target dev

Pairs with `scripts/teardown.py`, which removes everything this creates.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
ROOT = SCRIPT_DIR.parent

LAKEBASE_PROJECT = "credit-trader"
LAKEBASE_BRANCH = "production"
LAKEBASE_ENDPOINT = "primary"

PROJECT_PATH = f"projects/{LAKEBASE_PROJECT}"
BRANCH_PATH = f"{PROJECT_PATH}/branches/{LAKEBASE_BRANCH}"
ENDPOINT_PATH = f"{BRANCH_PATH}/endpoints/{LAKEBASE_ENDPOINT}"


def run(*args: str, profile: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    cmd = ["databricks", *args, "--profile", profile]
    print(f"  $ {' '.join(cmd)}")
    r = subprocess.run(cmd, text=True, capture_output=capture)
    if check and r.returncode != 0:
        if capture and r.stderr:
            print(r.stderr, file=sys.stderr)
        print(f"  ERROR: command failed ({r.returncode})")
        sys.exit(r.returncode)
    return r


def exists(*args: str, profile: str) -> bool:
    """Return True if a `get-*` command succeeds (resource exists)."""
    r = subprocess.run(
        ["databricks", *args, "--profile", profile, "--output", "json"],
        text=True, capture_output=True,
    )
    return r.returncode == 0


def create_lakebase(profile: str) -> None:
    print("\n[1/4] Ensuring Lakebase project / branch / endpoint exist...")

    # Project — no --replace-existing flag, so get-or-create.
    if exists("postgres", "get-project", PROJECT_PATH, profile=profile):
        print(f"  Project {PROJECT_PATH} already exists")
    else:
        run("postgres", "create-project", LAKEBASE_PROJECT, profile=profile)
        print(f"  Created project {PROJECT_PATH}")

    # Branch + endpoint support --replace-existing → naturally idempotent.
    run("postgres", "create-branch", PROJECT_PATH, LAKEBASE_BRANCH,
        "--replace-existing", profile=profile)
    print(f"  Branch {BRANCH_PATH} ready")

    run("postgres", "create-endpoint", BRANCH_PATH, LAKEBASE_ENDPOINT,
        "--replace-existing", profile=profile)
    print(f"  Endpoint {ENDPOINT_PATH} ready")


def deploy_bundle(profile: str, target: str) -> None:
    print("\n[2/4] Deploying bundle (app + seed job)...")
    run("bundle", "deploy", "-t", target, profile=profile)


def post_deploy(profile: str) -> None:
    print("\n[3/4] Running post-deploy (attach Lakebase, start app, grant SP)...")
    r = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "post_deploy.py"), "--profile", profile],
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        print("  WARNING: post_deploy reported an issue — see output above.")


def seed(profile: str, target: str) -> None:
    print("\n[4/4] Seeding Lakebase (create DB + schema + synthetic data)...")
    run("bundle", "run", "seed_data", "-t", target, profile=profile)


def main() -> None:
    p = argparse.ArgumentParser(description="Idempotent from-zero setup for Credit Trader.")
    p.add_argument("--profile", "-p", default=os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc"))
    p.add_argument("--target", "-t", default="dev", help="Bundle target (default: dev)")
    p.add_argument("--skip-seed", action="store_true", help="Skip the data seed step")
    args = p.parse_args()

    print("=" * 60)
    print(f"Credit Trader — Setup  (profile: {args.profile}, target: {args.target})")
    print("=" * 60)

    create_lakebase(args.profile)
    deploy_bundle(args.profile, args.target)
    post_deploy(args.profile)
    if not args.skip_seed:
        seed(args.profile, args.target)

    print("\n" + "=" * 60)
    print("SETUP COMPLETE — re-runnable. Tear down with:")
    print(f"  python3 scripts/teardown.py --profile {args.profile} --target {args.target}")
    print("=" * 60)


if __name__ == "__main__":
    main()
