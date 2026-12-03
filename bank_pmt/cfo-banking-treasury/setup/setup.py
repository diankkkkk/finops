#!/usr/bin/env python3
"""One-command, idempotent setup for the CFO Treasury Command Center demo.

Rebuilds everything from zero — and is safe to re-run over an existing install
(every step is CREATE ... IF NOT EXISTS / OR REPLACE, or a truncate-and-reseed
from data checked into this repo):

  1. Unity Catalog containers: catalog, schema, build_artifacts volume
  2. bronze/silver medallion + lineage_edges        (setup/seed_medallion.py)
  3. dashboard_sections from the checked-in snapshot (scripts/seed_dashboard_sections.py)
  4. gold/Genie tables + date-floating story layer   (scripts/seed_typed_tables.py)
  5. the Genie space, created or updated from genie_space_export.json
  6. optionally the app + jobs via the bundle        (--deploy TARGET)

Prerequisite: an authenticated Databricks CLI (``databricks auth login``) or,
inside a notebook/job, ambient SDK auth. Nothing else.

Examples:
  python3 setup/setup.py --profile fe-vm-naeem
  python3 setup/setup.py --profile my-ws --warehouse-id 1234abcd --deploy prod
  TREASURY_SCHEMA=treasury_cc_smoke python3 setup/setup.py   # sandbox rebuild
"""
import argparse
import os
import runpy
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def run_data_setup():
    """Steps 1–4: all governed UC data. Importable from the bundle job notebook."""
    from setup.common import sql, catalog, schema, fq
    print("== 1/4 Unity Catalog containers ==")
    try:
        sql("CREATE CATALOG IF NOT EXISTS %s" % catalog())
    except RuntimeError:
        # metastore may deny CREATE CATALOG; fine as long as it already exists
        sql("DESCRIBE CATALOG %s" % catalog())
        print("  catalog %s exists (no create permission needed)" % catalog())
    sql("CREATE SCHEMA IF NOT EXISTS %s COMMENT 'CFO Treasury Command Center — governed demo data'" % fq())
    sql("CREATE VOLUME IF NOT EXISTS %s.build_artifacts COMMENT 'scratch volume for remote frontend builds'" % fq())
    print("  %s + build_artifacts volume ready" % fq())

    print("== 2/4 bronze/silver medallion + lineage ==")
    from setup import seed_medallion
    seed_medallion.main()

    print("== 3/4 dashboard_sections (from checked-in snapshot) ==")
    runpy.run_path(os.path.join(ROOT, "scripts", "seed_dashboard_sections.py"), run_name="__main__")

    print("== 4/4 gold + story tables (Genie-facing) ==")
    runpy.run_path(os.path.join(ROOT, "scripts", "seed_typed_tables.py"), run_name="__main__")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", help="Databricks CLI profile (else DATABRICKS_CONFIG_PROFILE / default)")
    ap.add_argument("--warehouse-id", help="SQL warehouse id (else DATABRICKS_WAREHOUSE_ID / first available)")
    ap.add_argument("--catalog", help="target catalog (default bank_pmt)")
    ap.add_argument("--schema", help="target schema (default treasury_cc)")
    ap.add_argument("--genie-space-id", help="existing Genie space to update (else export id / create)")
    ap.add_argument("--skip-genie", action="store_true", help="skip the Genie space step")
    ap.add_argument("--deploy", metavar="TARGET", help="also `bundle deploy` + start the app (e.g. prod)")
    args = ap.parse_args()

    for env, val in (("DATABRICKS_CONFIG_PROFILE", args.profile),
                     ("DATABRICKS_WAREHOUSE_ID", args.warehouse_id),
                     ("TREASURY_CATALOG", args.catalog),
                     ("TREASURY_SCHEMA", args.schema)):
        if val:
            os.environ[env] = val

    run_data_setup()

    if not args.skip_genie:
        print("== Genie space ==")
        from setup import genie_space
        from setup.common import sql, fq
        sid = genie_space.create_or_update(space_id=args.genie_space_id)
        if sid:
            # record the id in the schema so teardown can delete the space even
            # while the Genie list API hasn't caught up with a fresh create
            sql("CREATE TABLE IF NOT EXISTS %s._setup_state (key STRING, value STRING) "
                "COMMENT 'ids recorded by setup.py so teardown.py can remove everything'" % fq())
            sql("DELETE FROM %s._setup_state WHERE key = 'genie_space_id'" % fq())
            sql("INSERT INTO %s._setup_state VALUES ('genie_space_id', :sid)" % fq(),
                params=[{"name": "sid", "value": sid, "type": "STRING"}])

    if args.deploy:
        print("== bundle deploy (%s) ==" % args.deploy)
        prof = (["-p", os.environ["DATABRICKS_CONFIG_PROFILE"]]
                if os.getenv("DATABRICKS_CONFIG_PROFILE") else [])
        subprocess.check_call(["databricks", "bundle", "deploy", "-t", args.deploy] + prof, cwd=ROOT)
        subprocess.check_call(["databricks", "bundle", "run", "cfo_treasury", "-t", args.deploy] + prof, cwd=ROOT)

    print("\nSETUP DONE — rerunning this script is always safe (idempotent).")
    if not args.deploy:
        print("App not deployed in this run: use --deploy prod (first time in the original"
              " workspace: `databricks bundle deployment bind cfo_treasury cfo-treasury -t prod`).")


if __name__ == "__main__":
    main()
