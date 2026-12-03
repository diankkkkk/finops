#!/usr/bin/env python3
"""Build the demo's Unity Catalog data from zero — idempotent, no manual pre-steps.

Runs the full ordered provisioning against ${TD_CATALOG} (default
`tokenized_deposits_demo`): catalog + schemas + tables (CREATE ... IF NOT EXISTS),
synthetic data generation + load, deterministic AML rebuild, metric views and
governance comments. Safe to re-run; every step is create-or-replace / overwrite.

    python setup/setup_all.py            # build the default catalog
    TD_CATALOG=scratch_ci python setup/setup_all.py   # build an isolated catalog

Also provisions Lakebase (instance + schema + seed) and the Genie space, so a clean
workspace goes to a working demo with no manual steps. Skip either for a fast UC-only
run: TD_SKIP_LAKEBASE=1 (also skips if `psql` is absent) or TD_SKIP_GENIE=1.

    python setup/setup_all.py
    TD_CATALOG=scratch_ci TD_SKIP_LAKEBASE=1 TD_SKIP_GENIE=1 python setup/setup_all.py

Env: DATABRICKS_CONFIG_PROFILE, WAREHOUSE_ID, TD_CATALOG, LAKEBASE_INSTANCE,
     GENIE_SPACE_TITLE (all have defaults). Lakebase needs `psql` on PATH.

Tear it all down with: python setup/teardown.py --yes  (+ `databricks bundle destroy`
for the App). The App itself deploys via the bundle: `databricks bundle deploy -t <target>`.
"""
import os
import shutil
import subprocess
import sys

SETUP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SETUP)  # repo root; scripts read data/ and use cwd-relative paths
PY = sys.executable
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")

# Ordered, idempotent build steps. Each entry is a command (argv) run from the repo root.
STEPS = [
    ("Catalog + schemas + tables (IF NOT EXISTS)",
     [PY, "setup/run_sql.py", "setup/00_create_catalog.sql",
      "setup/01_create_schemas.sql", "setup/02_create_tables.sql"]),
    ("Generate reference data -> UC reference.* (no CSV)", [PY, "setup/05_generate_reference_data.py"]),
    ("Generate bronze transactions -> UC bronze.* (no CSV)", [PY, "setup/06_generate_transactions.py"]),
    ("Build + load silver/gold from UC bronze — both rails (overwrite)", [PY, "setup/rebuild_silver_and_gold.py"]),
    ("Deterministic AML rebuild", [PY, "setup/rebuild_aml.py"]),
    ("Metric views + governance comments (OR REPLACE)",
     [PY, "setup/run_sql.py", "setup/03_create_metric_views.sql",
      "setup/04_table_comments_and_tags.sql"]),
]

# Lakebase needs psql; skip cleanly if unavailable or opted out (UC-only run).
if os.environ.get("TD_SKIP_LAKEBASE") != "1" and shutil.which("psql"):
    STEPS.append(("Lakebase instance + schema + seed", [PY, "setup/lakebase_setup.py"]))
elif os.environ.get("TD_SKIP_LAKEBASE") != "1":
    print("note: `psql` not found — skipping Lakebase. Install psql or set TD_SKIP_LAKEBASE=1.")

if os.environ.get("TD_SKIP_GENIE") != "1":
    STEPS.append(("Genie space (idempotent)", [PY, "setup/genie_setup.py"]))


def main():
    print(f"== Setup: building catalog '{CATALOG}' ==\n")
    for i, (label, cmd) in enumerate(STEPS, 1):
        print(f"\n----- Step {i}/{len(STEPS)}: {label} -----")
        r = subprocess.run(cmd, cwd=ROOT, env=os.environ.copy())
        if r.returncode != 0:
            print(f"\n!! Step {i} failed ({label}); stopping. Fix and re-run "
                  f"(setup is idempotent).", file=sys.stderr)
            sys.exit(r.returncode)
    print(f"\n== Setup complete for '{CATALOG}'. Verify with: python setup/verify.py ==")


if __name__ == "__main__":
    main()
