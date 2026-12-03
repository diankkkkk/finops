#!/usr/bin/env python3
"""
Setup — build the entire demo from zero, in order. Safe to re-run.

Runs the numbered deploy scripts as a single idempotent sequence. Each underlying
script uses CREATE OR REPLACE / IF NOT EXISTS, so re-running setup (or running it
after a teardown) rebuilds cleanly with no manual pre-steps. Pairs with
scripts/teardown.py.

Config comes from .env (see .env.example) — nothing is hardcoded.

Usage:
    python3 scripts/setup.py                 # core build
    python3 scripts/setup.py --with-lakebase # also build the optional Lakebase layer
"""

import os
import subprocess
import sys

from db import CATALOG, SCHEMA_PREFIX as SP, SINGLE_SCHEMA, require, step

HERE = os.path.dirname(os.path.abspath(__file__))

# (script, args, human label). Order matters: data -> RAG -> pipeline -> analytics
# -> showcases -> dashboard.
STEPS = [
    ("01_deploy_data.py", [], "Schemas, Delta tables, synthetic data"),
    ("02_deploy_rag.py", [], "Clause corpus + Vector Search indexes"),
    ("03_run_pipeline.py", ["--fast"], "5 agents + NBA over all calls"),
    ("04_deploy_analytics.py", [], "Gold analytics views + Genie"),
    ("07_ai_functions_demo.py", [], "ai_* SQL functions showcase"),
    ("10_ai_transcribe.py", [], "ai_transcribe showcase (audio -> transcript)"),
    ("09_persona_dashboard.py", [], "Lakeview dashboard"),
]
LAKEBASE_STEP = ("05b_lakebase_direct.py", [], "Lakebase serving layer (optional)")


def run(script, args, label):
    step(f"{script} — {label}")
    rc = subprocess.run([sys.executable, os.path.join(HERE, script), *args]).returncode
    if rc != 0:
        print(f"\n!! setup FAILED at {script} (exit {rc}). Fix and re-run "
              f"`python3 scripts/setup.py` — it is idempotent.", flush=True)
        sys.exit(rc)


def main():
    require("CATALOG", "WAREHOUSE_ID")
    steps = list(STEPS)
    if "--with-lakebase" in sys.argv:
        steps.append(LAKEBASE_STEP)

    where = (f"schema {CATALOG}.{SINGLE_SCHEMA} (layer-prefixed tables)"
             if SINGLE_SCHEMA else f"{CATALOG} · schemas {SP}bronze/silver/gold/rag")
    print("=" * 64)
    print(f"SETUP: building demo in {where}")
    print("=" * 64)
    for script, args, label in steps:
        run(script, args, label)

    print("\n" + "=" * 64)
    print("SETUP COMPLETE. Verify with: python3 scripts/check_demo_health.py")
    print("Deploy the app with: databricks bundle deploy -t dev")
    print("Tear everything down with: python3 scripts/teardown.py")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
