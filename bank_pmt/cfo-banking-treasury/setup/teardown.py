#!/usr/bin/env python3
"""Tear down everything setup/setup.py creates — no orphans.

Removes, in order (each step skips cleanly if the object is already gone):
  1. bundle-managed resources (app + jobs) via `databricks bundle destroy`
     when --bundle-target is given
  2. the app by name (default cfo-treasury) — covers a non-bundle install
  3. jobs by exact name (cfo-treasury-frontend-build, cfo-treasury-demo-setup)
  4. the Genie space (--genie-space-id / GENIE_SPACE_ID / the export's id when
     targeting the default schema)
  5. DROP SCHEMA ... CASCADE — all tables, views and the build_artifacts volume
  6. the catalog, only with --drop-catalog and only if no other schemas remain

Destructive by design; prints the plan and requires --yes to execute.

Examples:
  python3 setup/teardown.py --profile fe-vm-naeem --yes
  python3 setup/teardown.py --profile fe-vm-naeem --bundle-target prod --yes
  TREASURY_SCHEMA=treasury_cc_smoke python3 setup/teardown.py --yes   # sandbox
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

JOB_NAMES = ("cfo-treasury-frontend-build", "cfo-treasury-demo-setup")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", help="Databricks CLI profile")
    ap.add_argument("--warehouse-id", help="SQL warehouse id for the DROP statements")
    ap.add_argument("--catalog", help="target catalog (default bank_pmt)")
    ap.add_argument("--schema", help="target schema (default treasury_cc)")
    ap.add_argument("--genie-space-id", help="Genie space id to delete")
    ap.add_argument("--app-name", default="cfo-treasury", help="app to delete (default cfo-treasury)")
    ap.add_argument("--keep-app", action="store_true", help="leave the app (and jobs) in place")
    ap.add_argument("--bundle-target", metavar="TARGET", help="also run `bundle destroy -t TARGET`")
    ap.add_argument("--drop-catalog", action="store_true", help="drop the catalog too if empty afterwards")
    ap.add_argument("--yes", action="store_true", help="actually do it (otherwise just prints the plan)")
    args = ap.parse_args()

    for env, val in (("DATABRICKS_CONFIG_PROFILE", args.profile),
                     ("DATABRICKS_WAREHOUSE_ID", args.warehouse_id),
                     ("TREASURY_CATALOG", args.catalog),
                     ("TREASURY_SCHEMA", args.schema)):
        if val:
            os.environ[env] = val

    from setup.common import (DEFAULT_CATALOG, DEFAULT_SCHEMA, api, sql,
                              catalog, schema, fq, profile)

    # resolve the Genie space: explicit id → the id setup.py recorded in the
    # schema → export id (default schema) → find by title (last resort — the
    # Genie list API lags fresh creates, but this catches spaces whose schema
    # is already gone)
    space_id = args.genie_space_id or os.getenv("GENIE_SPACE_ID")
    if not space_id:
        try:
            rows = sql("SELECT value FROM %s._setup_state WHERE key = 'genie_space_id'" % fq())
            space_id = rows[0][0] if rows else None
        except RuntimeError:
            space_id = None  # schema or state table absent
    if not space_id and (catalog(), schema()) == (DEFAULT_CATALOG, DEFAULT_SCHEMA):
        import json
        try:
            with open(os.path.join(ROOT, "genie_space_export.json")) as f:
                space_id = json.load(f).get("space_id")
        except OSError:
            pass
    if not space_id:
        try:
            from setup import genie_space
            space_id = genie_space.find_space_by_title(genie_space.expected_title())
        except Exception:
            space_id = None

    plan = []
    if args.bundle_target:
        plan.append("bundle destroy -t %s (bundle-managed app + jobs)" % args.bundle_target)
    if not args.keep_app:
        plan.append("delete app %r if present" % args.app_name)
        plan.append("delete jobs named %s if present" % (JOB_NAMES,))
    plan.append("delete Genie space %s" % (space_id or "(none resolved — skipped)"))
    plan.append("DROP SCHEMA %s CASCADE (all tables, views, build_artifacts volume)" % fq())
    if args.drop_catalog:
        plan.append("DROP CATALOG %s (only if no other schemas remain)" % catalog())

    print("Teardown plan:")
    for p in plan:
        print("  -", p)
    if not args.yes:
        print("\nDry run only. Re-run with --yes to execute.")
        return

    if args.bundle_target:
        prof = ["-p", profile()] if profile() else []
        subprocess.call(["databricks", "bundle", "destroy", "-t", args.bundle_target,
                         "--auto-approve"] + prof, cwd=ROOT)

    if not args.keep_app:
        try:
            api("get", "/api/2.0/apps/%s" % args.app_name)
            api("delete", "/api/2.0/apps/%s" % args.app_name)
            print("  app deleted: %s" % args.app_name)
        except RuntimeError:
            print("  app absent: %s" % args.app_name)
        for name in JOB_NAMES:
            jobs = (api("get", "/api/2.2/jobs/list?name=%s" % name) or {}).get("jobs") or []
            for j in jobs:
                api("post", "/api/2.2/jobs/delete", {"job_id": j["job_id"]})
                print("  job deleted: %s (%s)" % (name, j["job_id"]))

    if space_id:
        try:
            api("delete", "/api/2.0/genie/spaces/%s" % space_id)
            print("  Genie space deleted: %s" % space_id)
        except RuntimeError as e:
            print("  Genie space %s: %s" % (space_id, str(e)[:120]))

    sql("DROP SCHEMA IF EXISTS %s CASCADE" % fq())
    print("  schema dropped: %s" % fq())

    if args.drop_catalog:
        left = sql("SELECT schema_name FROM %s.information_schema.schemata "
                   "WHERE schema_name NOT IN ('information_schema','default')" % catalog())
        if left:
            print("  catalog kept — other schemas remain: %s" % [r[0] for r in left])
        else:
            sql("DROP CATALOG IF EXISTS %s CASCADE" % catalog())
            print("  catalog dropped: %s" % catalog())

    # verify no orphans
    remaining = sql("SELECT COUNT(*) FROM %s.information_schema.tables WHERE table_schema = '%s'"
                    % (catalog(), schema())) if not args.drop_catalog else [[0]]
    print("\nTEARDOWN DONE — objects remaining in %s: %s" % (fq(), remaining[0][0]))


if __name__ == "__main__":
    main()
