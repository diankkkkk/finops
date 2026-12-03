"""Grant all required permissions to the Databricks App service principal.

Grants:
  1. Unity Catalog: USE CATALOG, USE SCHEMA, SELECT on the demo schema
  2. Lakebase: SELECT on all tables/views to both the SP and fund_ops_app_user

Run after app creation and after every Lakebase sync.

Usage:
    source deploy.config.sh
    python3 scripts/setup_app_permissions.py
"""

import asyncio
import json
import os
import subprocess
import sys

PROFILE = os.environ.get("DATABRICKS_PROFILE", "")
CATALOG = os.environ.get("CATALOG_NAME", "fund_ops_demo_catalog")
SCHEMA = os.environ.get("SCHEMA_NAME", "fund_ops_demo")
APP_NAME = os.environ.get("APP_NAME", "fund-ops-portal")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", os.environ.get("DATABRICKS_WAREHOUSE_ID", ""))
INSTANCE_NAME = os.environ.get("LAKEBASE_INSTANCE_NAME", "fund-ops-app")
DATABASE = os.environ.get("LAKEBASE_DATABASE", "fund_ops_app")


def run_cli(*args):
    cmd = ["databricks"] + list(args)
    if PROFILE:
        cmd += ["--profile", PROFILE]
    result = subprocess.run(cmd + ["--output", "json"], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return result.stdout.strip()


def main():
    if not PROFILE:
        print("ERROR: DATABRICKS_PROFILE not set. Run: source deploy.config.sh")
        sys.exit(1)

    print("=" * 60)
    print("Setting up App Permissions")
    print("=" * 60)

    # --- Get app SP client ID ---
    app_info = run_cli("apps", "get", APP_NAME)
    if not app_info or not isinstance(app_info, dict):
        print(f"ERROR: Could not get app info for '{APP_NAME}'")
        sys.exit(1)

    sp_client_id = app_info.get("service_principal_client_id", "")
    if not sp_client_id:
        print("ERROR: App has no service principal. Deploy the app first.")
        sys.exit(1)
    print(f"  App SP: {sp_client_id}")

    # --- 1. Unity Catalog permissions ---
    print(f"\n[1/2] Granting Unity Catalog permissions...")

    wh_id = WAREHOUSE_ID
    if not wh_id:
        wh_raw = run_cli("api", "get", "/api/2.0/sql/warehouses")
        if wh_raw and isinstance(wh_raw, dict):
            warehouses = wh_raw.get("warehouses", [])
            if warehouses:
                wh_id = warehouses[0]["id"]

    if not wh_id:
        print("  WARNING: No warehouse found. Skipping UC grants.")
        print("  Set WAREHOUSE_ID in deploy.config.sh and re-run.")
    else:
        grants = [
            f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{sp_client_id}`",
            f"GRANT USE SCHEMA ON SCHEMA {CATALOG}.{SCHEMA} TO `{sp_client_id}`",
            f"GRANT SELECT ON SCHEMA {CATALOG}.{SCHEMA} TO `{sp_client_id}`",
        ]
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient(profile=PROFILE)
        for sql in grants:
            label = sql.split(" ON ")[0].replace("GRANT ", "")
            try:
                result = w.statement_execution.execute_statement(
                    warehouse_id=wh_id, statement=sql, wait_timeout="30s"
                )
                status = result.status.state.value
                if status == "SUCCEEDED":
                    print(f"  {label}: OK")
                else:
                    err = result.status.error.message[:100] if result.status.error else "unknown"
                    print(f"  {label}: FAILED - {err}")
            except Exception as e:
                print(f"  {label}: ERROR - {e}")

    # --- 2. Lakebase permissions ---
    print(f"\n[2/2] Granting Lakebase permissions...")
    asyncio.run(_grant_lakebase(sp_client_id))

    print(f"\n{'=' * 60}")
    print("Permissions setup complete")
    print(f"{'=' * 60}")


async def _grant_lakebase(sp_client_id: str):
    try:
        import asyncpg
    except ImportError:
        print("  ERROR: asyncpg not installed. Run: pip install asyncpg")
        return

    # Get connection details
    inst_raw = run_cli("database", "get-database-instance", INSTANCE_NAME)
    if not inst_raw or not isinstance(inst_raw, dict):
        print(f"  WARNING: Lakebase instance '{INSTANCE_NAME}' not found. Skipping.")
        return
    host = inst_raw.get("read_write_dns", "")
    if not host:
        print("  WARNING: No read_write_dns found. Skipping.")
        return

    cred_raw = run_cli("database", "generate-database-credential",
                       "--json", json.dumps({"request_id": "perms", "instance_names": [INSTANCE_NAME]}))
    if not cred_raw or not isinstance(cred_raw, dict):
        print("  ERROR: Could not generate Lakebase credentials")
        return
    token = cred_raw.get("token", "")

    me_raw = run_cli("current-user", "me")
    if not me_raw or not isinstance(me_raw, dict):
        print("  ERROR: Could not get current user")
        return
    email = me_raw.get("userName", "")

    try:
        conn = await asyncpg.connect(
            host=host, port=5432, database=DATABASE,
            user=email, password=token, ssl="require",
        )
    except Exception as e:
        print(f"  ERROR: Could not connect to Lakebase: {e}")
        return

    tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    views = await conn.fetch("SELECT viewname FROM pg_views WHERE schemaname = 'public'")

    # Grant to both fund_ops_app_user and the app SP
    users_to_grant = ["fund_ops_app_user", sp_client_id]

    for pg_user in users_to_grant:
        try:
            await conn.execute(f'GRANT USAGE ON SCHEMA public TO "{pg_user}"')
            for t in tables:
                await conn.execute(f'GRANT SELECT ON "{t["tablename"]}" TO "{pg_user}"')
            for v in views:
                await conn.execute(f'GRANT SELECT ON "{v["viewname"]}" TO "{pg_user}"')
            await conn.execute(
                f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO "{pg_user}"'
            )
            label = "fund_ops_app_user" if pg_user == "fund_ops_app_user" else f"app-sp ({pg_user[:12]}...)"
            print(f"  Granted SELECT on {len(tables)} tables + {len(views)} views to {label}")
        except Exception as e:
            if "does not exist" in str(e):
                print(f"  Skipped {pg_user[:20]}... (role does not exist in Lakebase)")
            else:
                print(f"  ERROR granting to {pg_user[:20]}...: {e}")

    await conn.close()


if __name__ == "__main__":
    main()
