#!/usr/bin/env python3
"""Fund Operations Demo — Post-Deploy Script.

Handles everything Databricks Asset Bundles cannot:
  1. Create Lakebase PG database + user, start app compute, add lakebase resource
  2. Sync UC tables to Lakebase (11 tables, 5 views)
  3. Create Lakeview dashboard (idempotent)
  4. Create Genie space (idempotent)
  5. Grant UC + Lakebase PG permissions (to fund_ops_app_user + app SP), enable dashboard embedding
  6. Generate app.yml with correct IDs, upload frontend dist, and redeploy app

Run AFTER: databricks bundle deploy + databricks bundle run generate_data

Usage:
    python3 scripts/post_deploy.py [--profile PROFILE]

Reads configuration from databricks.yml variables, env vars, and Databricks CLI.
"""

import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
MAX_WAIT_SECONDS = 600  # 10 min timeout for polling


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def check_prerequisites():
    """Verify required Python packages are installed."""
    missing = []
    for pkg in ["asyncpg", "databricks.sdk"]:
        if importlib.util.find_spec(pkg.split(".")[0]) is None:
            missing.append(pkg)
    if missing:
        print(f"ERROR: Missing Python packages: {', '.join(missing)}")
        print(f"  Install with: pip install {' '.join(p.replace('.', '-') for p in missing)}")
        sys.exit(1)


def run_cli(*args, profile=None):
    """Run a Databricks CLI command and return parsed JSON output."""
    cmd = ["databricks"] + list(args) + ["--output", "json"]
    if profile:
        cmd += ["--profile", profile]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return result.stdout.strip()


def read_bundle_config():
    """Read variables from databricks.yml."""
    yml_path = SCRIPT_DIR.parent / "databricks.yml"
    if not yml_path.exists():
        return {}
    # Simple YAML variable extraction (avoids pyyaml dependency)
    config = {}
    with open(yml_path) as f:
        in_variables = False
        current_var = None
        for line in f:
            stripped = line.strip()
            if stripped == "variables:":
                in_variables = True
                continue
            if in_variables:
                if stripped and not stripped.startswith("#") and not stripped.startswith("-"):
                    if line.startswith("  ") and not line.startswith("    "):
                        # Top-level variable name (e.g., "  catalog_name:")
                        current_var = stripped.rstrip(":")
                    elif line.startswith("    ") and current_var and stripped.startswith("default:"):
                        val = stripped.split(":", 1)[1].strip().strip('"').strip("'")
                        if val:
                            config[current_var] = val
                elif not stripped:
                    continue
                elif not line.startswith(" "):
                    in_variables = False
    return config


def get_config(profile):
    """Build configuration from bundle YAML + env vars + CLI."""
    bundle = read_bundle_config()

    config = {
        "profile": profile,
        "catalog_name": os.environ.get("CATALOG_NAME") or bundle.get("catalog_name", "fund_ops_demo_catalog"),
        "schema_name": os.environ.get("SCHEMA_NAME") or bundle.get("schema_name", "fund_ops_demo"),
        "warehouse_id": os.environ.get("WAREHOUSE_ID") or bundle.get("warehouse_id", ""),
        "app_name": os.environ.get("APP_NAME") or bundle.get("app_name", "fund-ops-portal"),
        "lakebase_instance_name": os.environ.get("LAKEBASE_INSTANCE_NAME") or bundle.get("lakebase_instance_name", "fund-ops-app"),
        "lakebase_database": os.environ.get("LAKEBASE_DATABASE") or bundle.get("lakebase_database", "fund_ops_app"),
    }

    # Auto-detect warehouse if not set
    if not config["warehouse_id"]:
        wh = run_cli("api", "get", "/api/2.0/sql/warehouses", profile=profile)
        if wh and isinstance(wh, dict):
            warehouses = wh.get("warehouses", [])
            if warehouses:
                config["warehouse_id"] = warehouses[0]["id"]
                print(f"  Auto-detected warehouse: {config['warehouse_id']}")

    # Get current user
    me = run_cli("current-user", "me", profile=profile)
    config["user_email"] = me.get("userName", "") if me else ""

    # Get app SP client ID
    app_info = run_cli("apps", "get", config["app_name"], profile=profile)
    if app_info and isinstance(app_info, dict):
        config["sp_client_id"] = app_info.get("service_principal_client_id", "")
    else:
        config["sp_client_id"] = ""

    return config


# ---------------------------------------------------------------------------
# Step 1: Lakebase DB + User
# ---------------------------------------------------------------------------

async def setup_lakebase_db(config):
    """Create PG database and fund_ops_app_user in Lakebase."""
    import asyncpg

    print("\n[1/5] Setting up Lakebase database...")

    inst_list = run_cli("database", "list-database-instances", profile=config["profile"])
    if inst_list is None:
        inst_list = []

    # Find our instance
    instance = None
    for i in (inst_list if isinstance(inst_list, list) else []):
        if i["name"] == config["lakebase_instance_name"]:
            instance = i
            break

    # Create instance if it doesn't exist
    if not instance:
        print(f"  Instance '{config['lakebase_instance_name']}' not found — creating...")
        cmd = ["databricks", "database", "create-database-instance",
               config["lakebase_instance_name"], "--capacity", "CU_1",
               "--profile", config["profile"]]
        create_result = subprocess.run(cmd + ["--no-wait"], capture_output=True, text=True)
        if create_result.returncode != 0 and "unknown flag" in create_result.stderr:
            # Older CLI doesn't support --no-wait
            create_result = subprocess.run(cmd, capture_output=True, text=True)
        if create_result.returncode != 0:
            print(f"  ERROR: Could not create instance: {create_result.stderr.strip()}")
            return None
        print(f"  Instance creation initiated")

    # Wait for AVAILABLE (poll from list since instance may have just been created)
    host = instance.get("read_write_dns", "") if instance else ""
    state = instance.get("state", "") if instance else "STARTING"
    waited = 0
    while state != "AVAILABLE" and waited < MAX_WAIT_SECONDS:
        print(f"  Lakebase state: {state} (waiting...)")
        time.sleep(15)
        waited += 15
        inst = run_cli("database", "list-database-instances", profile=config["profile"])
        for i in (inst if isinstance(inst, list) else []):
            if i["name"] == config["lakebase_instance_name"]:
                state = i.get("state", "")
                host = i.get("read_write_dns", "")
                break

    if state != "AVAILABLE":
        print(f"  ERROR: Lakebase not available after {MAX_WAIT_SECONDS}s (state: {state})")
        return None

    # Ensure host is populated (may have been empty on first poll after creation)
    if not host:
        inst_list = run_cli("database", "list-database-instances", profile=config["profile"])
        for i in (inst_list if isinstance(inst_list, list) else []):
            if i["name"] == config["lakebase_instance_name"]:
                host = i.get("read_write_dns", "")
                break

    if not host:
        print("  ERROR: Lakebase is AVAILABLE but read_write_dns is empty")
        return None

    print(f"  Host: {host}")
    config["lakebase_host"] = host

    # Get OAuth credentials
    cred = run_cli("database", "generate-database-credential",
                   "--json", json.dumps({"request_id": "post_deploy", "instance_names": [config["lakebase_instance_name"]]}),
                   profile=config["profile"])
    if not cred or not isinstance(cred, dict):
        print("  ERROR: Could not generate Lakebase credentials")
        return None
    token = cred["token"]

    # Create database
    try:
        conn = await asyncpg.connect(host=host, port=5432, database="postgres",
                                     user=config["user_email"], password=token, ssl="require")
        try:
            await conn.execute(f'CREATE DATABASE {config["lakebase_database"]}')
            print(f"  Created database: {config['lakebase_database']}")
        except Exception as e:
            if "already exists" in str(e):
                print(f"  Database {config['lakebase_database']} already exists")
            else:
                raise
        await conn.close()
    except Exception as e:
        print(f"  Note: DB creation: {e}")

    # Create user
    try:
        conn = await asyncpg.connect(host=host, port=5432, database=config["lakebase_database"],
                                     user=config["user_email"], password=token, ssl="require")
        try:
            await conn.execute("CREATE USER fund_ops_app_user WITH PASSWORD 'fund_ops_2026'")
            print("  Created user: fund_ops_app_user")
        except Exception as e:
            if "already exists" in str(e):
                print("  User fund_ops_app_user already exists")
            else:
                raise
        await conn.close()
    except Exception as e:
        print(f"  Note: User creation: {e}")

    return host


# ---------------------------------------------------------------------------
# Step 2: Sync to Lakebase
# ---------------------------------------------------------------------------

def sync_to_lakebase(config):
    """Run sync_to_lakebase.py with proper env vars."""
    print("\n[2/5] Syncing data to Lakebase...")

    env = os.environ.copy()
    env["DATABRICKS_PROFILE"] = config["profile"]
    env["CATALOG_NAME"] = config["catalog_name"]
    env["SCHEMA_NAME"] = config["schema_name"]
    env["WAREHOUSE_ID"] = config["warehouse_id"]
    env["LAKEBASE_INSTANCE_NAME"] = config["lakebase_instance_name"]
    env["LAKEBASE_DATABASE"] = config["lakebase_database"]
    # Do NOT set LAKEBASE_USER/PASSWORD — force OAuth mode
    env.pop("LAKEBASE_USER", None)
    env.pop("LAKEBASE_PASSWORD", None)
    env.pop("LAKEBASE_HOST", None)

    result = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "sync_to_lakebase.py")],
        env=env, cwd=str(SCRIPT_DIR.parent),
    )
    if result.returncode != 0:
        print("  ERROR: Lakebase sync failed")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Step 3: Create Dashboard
# ---------------------------------------------------------------------------

def create_dashboard(config):
    """Run create_dashboard.py and return the dashboard ID."""
    print("\n[3/5] Creating Lakeview dashboard...")

    env = os.environ.copy()
    env["DATABRICKS_PROFILE"] = config["profile"]
    env["CATALOG_NAME"] = config["catalog_name"]
    env["SCHEMA_NAME"] = config["schema_name"]
    env["WAREHOUSE_ID"] = config["warehouse_id"]

    result = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "create_dashboard.py")],
        env=env, cwd=str(SCRIPT_DIR.parent),
        capture_output=True, text=True,
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)

    # Extract DASHBOARD_ID from output
    for line in result.stdout.splitlines():
        if line.startswith("DASHBOARD_ID="):
            return line.split("=", 1)[1].strip()

    print("  WARNING: Could not extract DASHBOARD_ID from output")
    return ""


# ---------------------------------------------------------------------------
# Step 4: Create Genie Space
# ---------------------------------------------------------------------------

def create_genie_space(config):
    """Run create_genie_space.py and return the space ID."""
    print("\n[4/5] Creating Genie space...")

    env = os.environ.copy()
    env["DATABRICKS_PROFILE"] = config["profile"]
    env["CATALOG_NAME"] = config["catalog_name"]
    env["SCHEMA_NAME"] = config["schema_name"]
    env["WAREHOUSE_ID"] = config["warehouse_id"]

    result = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "create_genie_space.py")],
        env=env, cwd=str(SCRIPT_DIR.parent),
        capture_output=True, text=True,
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)

    # Extract GENIE_SPACE_ID from output
    for line in result.stdout.splitlines():
        if line.startswith("GENIE_SPACE_ID="):
            return line.split("=", 1)[1].strip()

    print("  WARNING: Could not extract GENIE_SPACE_ID from output")
    return ""


# ---------------------------------------------------------------------------
# Step 5: Grant Lakebase Permissions
# ---------------------------------------------------------------------------

async def grant_lakebase_permissions(config):
    """Grant SELECT to gl_app_user and app SP on all Lakebase tables/views."""
    import asyncpg

    print("\n[5/5] Granting permissions...")

    # --- UC permissions (USE CATALOG, USE SCHEMA, SELECT) ---
    if config.get("sp_client_id") and config.get("warehouse_id"):
        print("  Granting Unity Catalog permissions to app SP...")
        try:
            from databricks.sdk import WorkspaceClient
            w = WorkspaceClient(profile=config["profile"])
            sp = config["sp_client_id"]
            cat = config["catalog_name"]
            schema = config["schema_name"]
            for sql in [
                f"GRANT USE CATALOG ON CATALOG {cat} TO `{sp}`",
                f"GRANT USE SCHEMA ON SCHEMA {cat}.{schema} TO `{sp}`",
                f"GRANT SELECT ON SCHEMA {cat}.{schema} TO `{sp}`",
            ]:
                label = sql.split(" ON ")[0].replace("GRANT ", "")
                try:
                    result = w.statement_execution.execute_statement(
                        warehouse_id=config["warehouse_id"], statement=sql, wait_timeout="30s"
                    )
                    if result.status.state.value == "SUCCEEDED":
                        print(f"    {label}: OK")
                    else:
                        err = result.status.error.message[:80] if result.status.error else "unknown"
                        print(f"    {label}: FAILED — {err}")
                except Exception as e:
                    print(f"    {label}: ERROR — {e}")
        except Exception as e:
            print(f"  WARNING: Could not grant UC permissions: {e}")
            print("  You may need to grant manually: USE CATALOG, USE SCHEMA, SELECT")
    else:
        print("  Skipping UC grants (no SP or warehouse ID)")

    # --- Lakebase PG permissions ---
    host = config.get("lakebase_host", "")
    if not host:
        print("  Skipping (no Lakebase host)")
        return

    cred = run_cli("database", "generate-database-credential",
                   "--json", json.dumps({"request_id": "perms", "instance_names": [config["lakebase_instance_name"]]}),
                   profile=config["profile"])
    if not cred:
        print("  ERROR: Could not get credentials")
        return
    token = cred["token"]

    try:
        conn = await asyncpg.connect(host=host, port=5432, database=config["lakebase_database"],
                                     user=config["user_email"], password=token, ssl="require")
    except Exception as e:
        print(f"  ERROR: Could not connect: {e}")
        return

    tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    views = await conn.fetch("SELECT viewname FROM pg_views WHERE schemaname = 'public'")

    users_to_grant = ["fund_ops_app_user"]
    if config["sp_client_id"]:
        users_to_grant.append(config["sp_client_id"])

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
                print(f"  Skipped {pg_user[:20]}... (role not in Lakebase yet — will exist after first app request)")
            else:
                print(f"  ERROR granting to {pg_user[:20]}...: {e}")

    # --- Feedback table: create once (outside the UC sync, which drops non-UC
    # tables) and grant INSERT/SELECT so the app can persist user feedback. ---
    try:
        await conn.execute(
            """CREATE TABLE IF NOT EXISTS feedback (
                   feedback_id BIGSERIAL PRIMARY KEY,
                   created_at TIMESTAMPTZ DEFAULT now(),
                   rating INT,
                   comment TEXT,
                   page_context TEXT,
                   user_email TEXT
               )"""
        )
        for pg_user in users_to_grant:
            try:
                await conn.execute(f'GRANT INSERT, SELECT ON feedback TO "{pg_user}"')
                await conn.execute(f'GRANT USAGE, SELECT ON SEQUENCE feedback_feedback_id_seq TO "{pg_user}"')
            except Exception as e:
                if "does not exist" not in str(e):
                    print(f"  Feedback grant note for {pg_user[:20]}...: {e}")
        print("  Feedback table ready (INSERT/SELECT granted)")
    except Exception as e:
        print(f"  WARNING: Could not set up feedback table: {e}")

    await conn.close()


# ---------------------------------------------------------------------------
# Step 5b: Enable dashboard embedding workspace setting
# ---------------------------------------------------------------------------

def enable_dashboard_embedding(config):
    """Enable ALLOW_ALL_DOMAINS for dashboard embedding via SDK."""
    print("\n  Enabling dashboard embedding...")
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.settings import (
            AibiDashboardEmbeddingAccessPolicySetting,
            AibiDashboardEmbeddingAccessPolicy,
            AibiDashboardEmbeddingAccessPolicyAccessPolicyType,
        )
        w = WorkspaceClient(profile=config["profile"])
        current = w.settings.aibi_dashboard_embedding_access_policy.get()
        current_type = current.aibi_dashboard_embedding_access_policy.access_policy_type.value

        if current_type == "ALLOW_ALL_DOMAINS":
            print(f"  Dashboard embedding already enabled ({current_type})")
            return

        w.settings.aibi_dashboard_embedding_access_policy.update(
            allow_missing=True,
            field_mask='aibi_dashboard_embedding_access_policy.access_policy_type',
            setting=AibiDashboardEmbeddingAccessPolicySetting(
                aibi_dashboard_embedding_access_policy=AibiDashboardEmbeddingAccessPolicy(
                    access_policy_type=AibiDashboardEmbeddingAccessPolicyAccessPolicyType.ALLOW_ALL_DOMAINS
                ),
                etag=current.etag,
                setting_name='default',
            )
        )
        print("  Dashboard embedding enabled (ALLOW_ALL_DOMAINS)")
    except ImportError:
        print("  WARNING: databricks-sdk too old for settings API (need >=0.36.0)")
        print("  Upgrade with: pip install 'databricks-sdk>=0.36.0'")
        print("  Or manually enable: Settings → External access → Embed dashboards → Allow")
    except Exception as e:
        print(f"  WARNING: Could not enable dashboard embedding: {e}")
        print("  Manually enable: Settings → External access → Embed dashboards → Allow")


# ---------------------------------------------------------------------------
# Step 6: Generate app.yml, upload, and redeploy
# ---------------------------------------------------------------------------

def finalize_app(config, dashboard_id: str, genie_space_id: str):
    """Generate app.yml with workspace-specific values, upload, and redeploy."""
    print("\n[6/6] Generating app.yml and redeploying app...")

    if not dashboard_id and not genie_space_id:
        print("  WARNING: Both dashboard_id and genie_space_id are empty.")
        print("  The app will deploy but dashboard embed and Genie links will not work.")
        print("  Re-run post_deploy.py after fixing dashboard/genie creation.")

    # Derive the numeric workspace ID (needed by the AIBI dashboard embed).
    # The app URL embeds it: e.g. fund-ops-portal-<WORKSPACE_ID>.aws.databricksapps.com
    workspace_id = ""
    app_info0 = run_cli("apps", "get", config["app_name"], profile=config["profile"])
    app_url0 = (app_info0 or {}).get("url", "") if isinstance(app_info0, dict) else ""
    import re as _re
    m = _re.search(r"-(\d{6,})\.", app_url0 or "")
    if m:
        workspace_id = m.group(1)
    if not workspace_id:
        ws = run_cli("api", "get", "/api/2.0/preview/scim/v2/Me", profile=config["profile"])  # best-effort; ignored if fails
        # Fallback: leave blank — embed will degrade to a link.
    config["workspace_id"] = workspace_id

    app_yml_content = f"""command:
  - python
  - app.py
env:
  - name: DATABRICKS_WAREHOUSE_ID
    valueFrom: sql-warehouse
  - name: USE_LAKEBASE
    value: "true"
  - name: LAKEBASE_DATABASE
    value: "{config['lakebase_database']}"
  - name: CATALOG_NAME
    value: "{config['catalog_name']}"
  - name: SCHEMA_NAME
    value: "{config['schema_name']}"
  - name: DASHBOARD_ID
    value: "{dashboard_id}"
  - name: GENIE_SPACE_ID
    value: "{genie_space_id}"
  - name: WORKSPACE_ID
    value: "{workspace_id}"
"""

    # Write locally
    app_yml_path = SCRIPT_DIR.parent / "app" / "app.yml"
    with open(app_yml_path, "w") as f:
        f.write(app_yml_content)
    print(f"  Generated app.yml (catalog={config['catalog_name']}, dashboard={dashboard_id[:12] + '...' if dashboard_id else 'EMPTY'}, genie={genie_space_id[:12] + '...' if genie_space_id else 'EMPTY'}, workspace_id={workspace_id or 'EMPTY'})")

    # Find the workspace app path — check active deployment first, then default, then bundle path
    app_info = run_cli("apps", "get", config["app_name"], profile=config["profile"])
    app_path = ""
    if app_info and isinstance(app_info, dict):
        # Try active deployment source path first
        app_path = (app_info.get("active_deployment") or {}).get("source_code_path", "")
        if not app_path:
            app_path = app_info.get("default_source_code_path", "")

    if not app_path:
        # Fallback: construct the DABs bundle path
        me = run_cli("current-user", "me", profile=config["profile"])
        email = me.get("userName", "") if me and isinstance(me, dict) else ""
        app_path = f"/Workspace/Users/{email}/.bundle/fund-operations-demo/dev/files/app"

    # Verify the path exists
    verify = subprocess.run(
        ["databricks", "workspace", "list", app_path, "--profile", config["profile"]],
        capture_output=True, text=True,
    )
    if verify.returncode != 0:
        # Try the bundle path as final fallback
        me = run_cli("current-user", "me", profile=config["profile"])
        email = me.get("userName", "") if me and isinstance(me, dict) else ""
        app_path = f"/Workspace/Users/{email}/.bundle/fund-operations-demo/dev/files/app"
    print(f"  App source path: {app_path}")

    # Upload the new app.yml
    upload_result = subprocess.run(
        ["databricks", "workspace", "import", f"{app_path}/app.yml",
         "--file", str(app_yml_path), "--profile", config["profile"],
         "--overwrite", "--format", "AUTO"],
        capture_output=True, text=True,
    )
    if upload_result.returncode != 0:
        print(f"  ERROR: Failed to upload app.yml: {upload_result.stderr.strip()[:150]}")
        print(f"  Manually upload {app_yml_path} to {app_path}/app.yml and redeploy")
        return

    # Upload built frontend (dist/ is gitignored so DABs doesn't upload it)
    dist_path = SCRIPT_DIR.parent / "app" / "frontend" / "dist"
    if dist_path.exists():
        print("  Uploading frontend dist...")
        dist_upload = subprocess.run(
            ["databricks", "workspace", "import-dir",
             str(dist_path), f"{app_path}/frontend/dist",
             "--profile", config["profile"], "--overwrite"],
            capture_output=True, text=True,
        )
        if dist_upload.returncode != 0:
            print(f"  WARNING: Failed to upload dist/: {dist_upload.stderr.strip()[:150]}")
            print(f"  The app will start but serve 'Frontend not built yet' message")
        else:
            print("  Frontend dist uploaded")
    else:
        print(f"  WARNING: {dist_path} not found — run 'npm run build' in app/frontend/ first")

    # Redeploy the app
    print("  Redeploying app...")
    deploy_result = subprocess.run(
        ["databricks", "apps", "deploy", config["app_name"],
         "--source-code-path", app_path, "--profile", config["profile"]],
        capture_output=True, text=True,
        timeout=180,
    )
    if deploy_result.returncode == 0:
        print("  App redeployed with correct configuration")
    else:
        print(f"  Note: {deploy_result.stderr.strip()[:150]}")
        print(f"  You may need to redeploy manually: databricks apps deploy {config['app_name']} --source-code-path {app_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Fund Operations Demo — Post-Deploy")
    parser.add_argument("--profile", "-p", default=os.environ.get("DATABRICKS_PROFILE", ""),
                        help="Databricks CLI profile")
    args = parser.parse_args()

    if not args.profile:
        # Try to read from deploy.config.sh or env
        profile = os.environ.get("DATABRICKS_PROFILE", "")
        if not profile:
            print("ERROR: No profile specified. Use --profile or set DATABRICKS_PROFILE")
            sys.exit(1)
        args.profile = profile

    print("=" * 60)
    print("Fund Operations Demo — Post-Deploy")
    print("=" * 60)

    check_prerequisites()

    config = get_config(args.profile)
    print(f"  Profile:  {config['profile']}")
    print(f"  Catalog:  {config['catalog_name']}.{config['schema_name']}")
    print(f"  Warehouse: {config['warehouse_id']}")
    print(f"  App:      {config['app_name']} (SP: {config['sp_client_id'][:12]}...)" if config['sp_client_id'] else f"  App:      {config['app_name']} (no SP yet)")
    print(f"  Lakebase: {config['lakebase_instance_name']} / {config['lakebase_database']}")

    # Step 1: Lakebase DB + user
    host = asyncio.run(setup_lakebase_db(config))
    if host:
        config["lakebase_host"] = host

    # Step 1b: Add lakebase resource to app, then start compute
    # The resource must be added BEFORE the app starts so the PGHOST/PGUSER
    # env vars are available when the app process initializes the Lakebase pool.
    if config.get("lakebase_host") and config.get("app_name"):
        # Add lakebase resource first (works even when compute is stopped)
        print("\n  Adding lakebase-db resource to app...")
        update_result = run_cli("apps", "update", config["app_name"],
                                "--json", json.dumps({
                                    "resources": [
                                        {"name": "sql-warehouse", "sql_warehouse": {"id": config["warehouse_id"], "permission": "CAN_USE"}},
                                        {"name": "lakebase-db", "database": {"instance_name": config["lakebase_instance_name"], "database_name": config["lakebase_database"], "permission": "CAN_CONNECT_AND_CREATE"}},
                                    ]
                                }),
                                profile=config["profile"])
        if update_result:
            print("  App resources updated (warehouse + lakebase)")
        else:
            print("  WARNING: Could not update app resources — Lakebase may not be available in the app")

        # Now start app compute (it will see the lakebase resource on startup)
        print("  Starting app compute...")
        start_cmd = ["databricks", "apps", "start", config["app_name"],
                     "--profile", config["profile"]]
        start_result = subprocess.run(start_cmd + ["--no-wait"], capture_output=True, text=True)
        if start_result.returncode != 0 and "unknown flag" in start_result.stderr:
            subprocess.run(start_cmd, capture_output=True, text=True)
        # Wait for compute to be active
        for _ in range(40):
            app_info = run_cli("apps", "get", config["app_name"], profile=config["profile"])
            compute_state = (app_info or {}).get("compute_status", {}).get("state", "") if isinstance(app_info, dict) else ""
            if compute_state == "ACTIVE":
                break
            time.sleep(10)

    # Step 2: Sync
    sync_to_lakebase(config)

    # Step 3: Dashboard
    dashboard_id = create_dashboard(config)

    # Step 4: Genie
    genie_space_id = create_genie_space(config)

    # Step 5: Permissions + dashboard embedding
    asyncio.run(grant_lakebase_permissions(config))
    enable_dashboard_embedding(config)

    # Step 6: Generate app.yml with correct values, upload, and redeploy
    finalize_app(config, dashboard_id or "", genie_space_id or "")

    # Summary
    print("\n" + "=" * 60)
    print("POST-DEPLOY COMPLETE")
    print("=" * 60)
    app_info = run_cli("apps", "get", config["app_name"], profile=config["profile"])
    app_url = (app_info or {}).get("url", "") if isinstance(app_info, dict) else ""
    print(f"\n  App URL:        {app_url}")
    print(f"  Dashboard ID:   {dashboard_id}")
    print(f"  Genie Space ID: {genie_space_id}")
    print("=" * 60)


if __name__ == "__main__":
    main()
