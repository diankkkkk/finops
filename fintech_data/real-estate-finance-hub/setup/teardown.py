"""Tear down everything the Finance Intelligence Hub setup created.

Mirror of setup/01_build_data.py + setup/02_build_dashboard.py. Idempotent and
safe to re-run: every drop uses IF EXISTS and the dashboard cleanup is
best-effort, so running this against an already-clean (or never-built) workspace
is a no-op that exits 0.

Removes:
  • the Lakeview dashboard(s) published by 02_build_dashboard.py
  • every table + the staging volume (one DROP SCHEMA … CASCADE)
  • the schema, and the catalog if the demo created it and it is now empty
    (soft: a non-CASCADE catalog drop only succeeds when nothing else lives in
     it, so pointing the demo at a shared catalog never nukes it)

NOT handled here — these are owned by the Databricks Asset Bundle, so remove
them with the bundle lifecycle instead:
      databricks bundle destroy -t dev -p <your-profile>
  (the app `real-estate-finance-hub` and the scheduled agent jobs).

Env-overridable so the SAME script runs against any workspace (same resolution
as setup):
    CATALOG ← RFH_CATALOG (default real_estate_finance_hub) · SCHEMA ← RFH_SCHEMA (default finance)

Usage:
    python teardown.py --catalog <catalog> --schema <schema> --warehouse-id <id>
    python teardown.py --keep-catalog      # drop the schema but leave the catalog
"""
import argparse
import os
import sys
from pathlib import Path


def _resolve_config():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--catalog")
    ap.add_argument("--schema")
    ap.add_argument("--warehouse-id")
    ap.add_argument("--keep-catalog", action="store_true",
                    help="drop the schema (and its tables/volume) but leave the catalog in place")
    args, _ = ap.parse_known_args()
    catalog = args.catalog or os.environ.get("RFH_CATALOG", "real_estate_finance_hub")
    schema = args.schema or os.environ.get("RFH_SCHEMA", "finance")
    warehouse = args.warehouse_id or os.environ.get("RFH_WAREHOUSE_ID", "")
    os.environ["RFH_CATALOG"] = catalog
    os.environ["RFH_SCHEMA"] = schema
    if warehouse:
        os.environ["RFH_WAREHOUSE_ID"] = warehouse
    return catalog, schema, args.keep_catalog


CATALOG, SCHEMA, KEEP_CATALOG = _resolve_config()

# Import AFTER _resolve_config so conn.py picks up RFH_WAREHOUSE_ID from env.
def _script_dir():
    """Locate this script's directory in both a normal run and a Databricks
    spark_python_task (which execs the file, so __file__ is undefined)."""
    try:
        return Path(__file__).resolve().parent
    except NameError:
        pass
    import inspect
    for fr in inspect.stack():
        if fr.filename.endswith("teardown.py"):
            return Path(fr.filename).resolve().parent
    return Path(os.getcwd())


# spark_python_task runs with a CWD that doesn't include this dir, so make it
# importable before `import conn`.
sys.path.insert(0, str(_script_dir()))
from conn import get_connection, get_workspace_client  # noqa: E402

CAT = CATALOG
SCH = f"{CATALOG}.{SCHEMA}"
# Must match 02_build_dashboard.py's display name.
DASH_NAME = "Finance Hub — Expense & Revenue Forecast"


def trash_dashboards():
    """Best-effort: trash every dashboard published under the demo's name."""
    try:
        w = get_workspace_client()
    except Exception as e:  # noqa
        print(f"  ~ dashboard cleanup skipped (no workspace client): {str(e)[:120]}")
        return
    trashed = 0
    try:
        for d in w.lakeview.list():
            if d.display_name == DASH_NAME and getattr(d, "lifecycle_state", None) != "TRASHED":
                w.lakeview.trash(dashboard_id=d.dashboard_id)
                trashed += 1
    except Exception as e:  # noqa
        print(f"  ~ dashboard cleanup partial: {str(e)[:120]}")
    print(f"  • trashed {trashed} '{DASH_NAME}' dashboard(s)")


def main():
    # 1. Dashboard (created outside SQL, via the Lakeview API).
    trash_dashboards()

    # 2. Schema CASCADE removes all derived/seed tables AND the staging volume in
    #    one shot; 3. the catalog goes last, soft (non-CASCADE → only drops if
    #    empty and we have the privilege).
    steps = [("drop schema (tables + volume)", f"DROP SCHEMA IF EXISTS {SCH} CASCADE")]
    if not KEEP_CATALOG:
        steps.append(("drop catalog:soft", f"DROP CATALOG IF EXISTS {CAT}"))

    conn = get_connection()
    cur = conn.cursor()
    failures = []
    try:
        for label, sql in steps:
            soft = label.endswith(":soft")
            disp = label[:-5] if soft else label
            try:
                print(f"  • {disp}")
                cur.execute(sql)
            except Exception as e:  # noqa
                if soft:
                    print(f"    ~ skipped ({disp}): {str(e)[:140]}")
                else:
                    print(f"    !! FAILED: {disp}: {e}")
                    failures.append((disp, str(e)))
    finally:
        cur.close()
        conn.close()

    print("\nTEARDOWN DONE." if not failures else f"\nTEARDOWN DONE with {len(failures)} failures.")
    print("  (app + scheduled jobs are bundle-managed — run `databricks bundle destroy` to remove them.)")
    if failures:
        for l, e in failures:
            print(f"  FAIL {l}: {e[:200]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
