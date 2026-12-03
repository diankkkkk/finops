"""Teardown for the Fund Operations Demo — removes everything setup creates.

Mirrors setup (bundle deploy + generate_data + post_deploy.py). Safe to re-run:
every step is best-effort and tolerates already-absent resources, so a clean
`setup -> teardown -> setup` cycle ends in a working state with no orphans.

Removes, in dependency order:
  1. Genie space         "Summit Harbor Fund Operations Assistant"
  2. Lakeview dashboard  "Fund Operations Dashboard"
  3. Bundle resources    app (${app_name}), job ("Fund Ops Data Generation"),
                         schema (${catalog}.${schema})  — via `databricks bundle destroy`
  4. Lakebase database   ${lakebase_database} (+ fund_ops_app_user role) inside the instance
  5. Lakebase instance   ${lakebase_instance_name}  — only if we created it and --keep-instance not set

The Lakebase INSTANCE is only deleted when --delete-instance is passed (it may be
shared / expensive to recreate); by default we drop just the demo database + role,
leaving the instance intact. Pass --delete-instance to remove it entirely.

Usage:
    python3 scripts/teardown.py [--profile PROFILE] [--delete-instance] [--yes]

Reuses config resolution from post_deploy.py (bundle YAML > env vars > CLI).
"""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# Reuse the exact config-building + CLI helpers setup uses, so teardown targets
# the same resources by the same names.
sys.path.insert(0, str(SCRIPT_DIR))
from post_deploy import run_cli, get_config  # noqa: E402

DASHBOARD_NAME = "Fund Operations Dashboard"
GENIE_NAME = "Summit Harbor Fund Operations Assistant"
APP_USER = "fund_ops_app_user"


def _confirm(config, delete_instance, assume_yes):
    print("=" * 60)
    print("Fund Operations Demo — Teardown")
    print("=" * 60)
    print(f"  Profile:   {config['profile']}")
    print(f"  Catalog:   {config['catalog_name']}.{config['schema_name']}")
    print(f"  App:       {config['app_name']}")
    print(f"  Lakebase:  {config['lakebase_instance_name']} / {config['lakebase_database']}")
    print(f"  Delete Lakebase instance: {'YES' if delete_instance else 'no (database only)'}")
    print("=" * 60)
    if assume_yes:
        return True
    resp = input("This removes the demo's resources. Continue? [y/N] ").strip().lower()
    return resp in ("y", "yes")


# ---------------------------------------------------------------------------
# 1. Genie space
# ---------------------------------------------------------------------------
def delete_genie_space(config):
    print("\n[1/5] Deleting Genie space...")
    listing = run_cli("api", "get", "/api/2.0/genie/spaces", profile=config["profile"])
    space_id = None
    if isinstance(listing, dict):
        for s in listing.get("spaces", []):
            if s.get("title") == GENIE_NAME:
                space_id = s.get("space_id")
                break
    if not space_id:
        print(f"  Genie space '{GENIE_NAME}' not found — skipping")
        return
    res = run_cli("api", "delete", f"/api/2.0/genie/spaces/{space_id}", profile=config["profile"])
    print(f"  Deleted Genie space {space_id}" if res is not None else f"  Could not delete Genie space {space_id} (may already be gone)")


# ---------------------------------------------------------------------------
# 2. Lakeview dashboard
# ---------------------------------------------------------------------------
def delete_dashboard(config):
    print("\n[2/5] Deleting Lakeview dashboard...")
    listing = run_cli("api", "get", "/api/2.0/lakeview/dashboards", profile=config["profile"])
    dash_id = None
    if isinstance(listing, dict):
        for d in listing.get("dashboards", []):
            if d.get("display_name") == DASHBOARD_NAME:
                dash_id = d.get("dashboard_id")
                break
    if not dash_id:
        print(f"  Dashboard '{DASHBOARD_NAME}' not found — skipping")
        return
    # Trash the dashboard (idempotent; ignore if already trashed).
    run_cli("api", "delete", f"/api/2.0/lakeview/dashboards/{dash_id}", profile=config["profile"])
    print(f"  Deleted dashboard {dash_id}")


# ---------------------------------------------------------------------------
# 3. Bundle resources (app, job, schema)
# ---------------------------------------------------------------------------
def destroy_bundle(config, assume_yes):
    print("\n[3/5] Destroying bundle resources (app, job, schema)...")
    cmd = ["databricks", "bundle", "destroy", "-t", "dev"]
    if config["profile"]:
        cmd += ["--profile", config["profile"]]
    if assume_yes:
        cmd += ["--auto-approve"]
    # Pass the same vars setup uses so the bundle resolves identically.
    cmd += [f"--var=catalog_name={config['catalog_name']}",
            f"--var=schema_name={config['schema_name']}",
            f"--var=app_name={config['app_name']}",
            f"--var=lakebase_instance_name={config['lakebase_instance_name']}",
            f"--var=lakebase_database={config['lakebase_database']}"]
    if config.get("warehouse_id"):
        cmd.append(f"--var=warehouse_id={config['warehouse_id']}")
    result = subprocess.run(cmd, cwd=str(SCRIPT_DIR.parent), text=True)
    if result.returncode == 0:
        print("  Bundle resources destroyed")
    else:
        print("  WARNING: bundle destroy returned non-zero — some resources may remain")

    # Safety net: ensure the schema (and its tables/views) is gone even if the
    # bundle couldn't drop it because the notebook created tables it doesn't track.
    fq = f"{config['catalog_name']}.{config['schema_name']}"
    drop = run_cli("api", "post", "/api/2.0/sql/statements",
                   "--json", json.dumps({
                       "warehouse_id": config.get("warehouse_id", ""),
                       "statement": f"DROP SCHEMA IF EXISTS {fq} CASCADE",
                       "wait_timeout": "30s",
                   }), profile=config["profile"])
    if drop is not None:
        print(f"  Ensured schema dropped: {fq}")


# ---------------------------------------------------------------------------
# 4/5. Lakebase database (+ role) and optionally the instance
# ---------------------------------------------------------------------------
async def _drop_lakebase(config, delete_instance):
    print("\n[4/5] Dropping Lakebase database + role...")
    try:
        import asyncpg
    except ImportError:
        print("  asyncpg not installed — skipping Lakebase cleanup (pip install asyncpg)")
        return

    # Locate the instance.
    inst_list = run_cli("database", "list-database-instances", profile=config["profile"])
    instance = None
    for i in (inst_list if isinstance(inst_list, list) else []):
        if i.get("name") == config["lakebase_instance_name"]:
            instance = i
            break
    if not instance:
        print(f"  Instance '{config['lakebase_instance_name']}' not found — skipping database drop")
    else:
        host = instance.get("read_write_dns", "")
        cred = run_cli("database", "generate-database-credential",
                       "--json", json.dumps({"request_id": "teardown",
                                              "instance_names": [config["lakebase_instance_name"]]}),
                       profile=config["profile"])
        token = cred.get("token") if isinstance(cred, dict) else None
        if host and token:
            # Connect to the default 'postgres' db to drop the demo db + role.
            try:
                conn = await asyncpg.connect(host=host, port=5432, database="postgres",
                                             user=config["user_email"], password=token, ssl="require")
                try:
                    # Terminate connections, then drop the database.
                    await conn.execute(
                        f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        f"WHERE datname = '{config['lakebase_database']}' AND pid <> pg_backend_pid()")
                    await conn.execute(f'DROP DATABASE IF EXISTS {config["lakebase_database"]}')
                    print(f"  Dropped database: {config['lakebase_database']}")
                    # Drop the app role (owns nothing after the db is gone).
                    try:
                        await conn.execute(f'DROP ROLE IF EXISTS {APP_USER}')
                        print(f"  Dropped role: {APP_USER}")
                    except Exception as e:
                        print(f"  Note: could not drop role {APP_USER}: {e}")
                finally:
                    await conn.close()
            except Exception as e:
                print(f"  Note: Lakebase database drop skipped: {e}")
        else:
            print("  Could not obtain Lakebase host/credential — skipping database drop")

    print("\n[5/5] Lakebase instance...")
    if not delete_instance:
        print("  Keeping instance (default). Pass --delete-instance to remove it.")
        return
    if not instance:
        print("  Instance already absent — nothing to delete")
        return
    res = run_cli("database", "delete-database-instance", config["lakebase_instance_name"],
                  "--force", profile=config["profile"])
    print(f"  Deleted instance: {config['lakebase_instance_name']}"
          if res is not None else "  Instance delete returned non-zero (may already be gone)")


def main():
    parser = argparse.ArgumentParser(description="Tear down the Fund Operations Demo")
    parser.add_argument("--profile", default=None, help="Databricks CLI profile")
    parser.add_argument("--delete-instance", action="store_true",
                        help="Also delete the Lakebase instance (default: drop the demo database only)")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt / auto-approve")
    args = parser.parse_args()

    config = get_config(args.profile)
    if not _confirm(config, args.delete_instance, args.yes):
        print("Aborted.")
        sys.exit(0)

    # Order: Genie + dashboard first (independent), then bundle (app/job/schema),
    # then Lakebase (after the app that references it is gone).
    delete_genie_space(config)
    delete_dashboard(config)
    destroy_bundle(config, args.yes)
    asyncio.run(_drop_lakebase(config, args.delete_instance))

    print("\n" + "=" * 60)
    print("TEARDOWN COMPLETE")
    print("  Re-run setup with: python3 scripts/setup.py --profile <profile>")
    print("=" * 60)


if __name__ == "__main__":
    main()
