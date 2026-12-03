#!/usr/bin/env python3
"""
One command: from nothing to a running app.

Runs the full data/infra setup, builds the frontend, creates the Databricks App,
grants the app's service principal every access it needs, syncs the code, deploys,
and waits until the app reports RUNNING — then prints its URL.

Usage:
    python setup/deploy_all.py \
        --profile   <cli-profile> \
        --warehouse <sql-warehouse-id> \
        --catalog   <catalog> \
        --schema    <schema> \
        --lakebase  <instance-name> \
        --app       <app-name>

Only the Databricks CLI + Node/npm are required. Idempotent — safe to re-run.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import setup as S  # reuse the validated setup logic (DB, ensure_lakebase, etc.)

HERE = Path(__file__).parent
APP_DIR = HERE.parent / "app"

# Files the deployed app needs (backend + built frontend). node_modules excluded.
DEPLOY_FILES = ["api.py", "detection.py", "serve.py", "server.js",
                "app.yaml", "requirements.txt", "index.html"]


def run(cmd, cwd=None, check=True):
    print("   $", " ".join(cmd), flush=True)
    p = subprocess.run(cmd, cwd=cwd, text=True)
    if check and p.returncode != 0:
        raise SystemExit(f"\n!! command failed: {' '.join(cmd)}")
    return p


def cli_json(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return json.loads(p.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def api(method, path, profile, body=None):
    cmd = ["databricks", "api", method, path, "-p", profile]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    return cli_json(cmd)


def current_user(profile):
    return cli_json(["databricks", "current-user", "me", "-p", profile]).get("userName")


# ----------------------------- phases -----------------------------

def phase_setup(db, a):
    print("\n=== 1/7  Data + infra setup ===")
    if a.lakebase:
        S.ensure_lakebase(db, a.lakebase, a.lakebase_capacity)
    S.create_tables(db, a.catalog, a.schema)
    print("==> Loading data...")
    for t in S.LOAD_ORDER:
        S.load_table(db, a.catalog, a.schema, t, a.force)
    if a.skip_vector_search:
        print("(skipped Vector Search)")
    else:
        S.setup_vector_search(db, a.catalog, a.schema, a.vs_endpoint, a.embedding_model)
    print("==> Verifying model endpoints...")
    S.verify_serving(db, a.embedding_model, "Embedding")
    S.verify_serving(db, a.ai_model, "AI model")
    mapping = {"UC_CATALOG": a.catalog, "UC_SCHEMA": a.schema,
               "DATABRICKS_WAREHOUSE_ID": a.warehouse, "PG_SCHEMA": a.pg_schema,
               "AI_MODEL": a.ai_model}
    if a.lakebase:
        mapping["PG_INSTANCE_NAME"] = a.lakebase
    S.update_app_yaml(mapping)
    print("==> app.yaml written.")


def phase_frontend(a):
    """The frontend is committed pre-built (app/dist) and is workspace-agnostic,
    so deploying needs NO npm. Only rebuild when the frontend source changed
    (--build), which is the one step that needs a working npm registry."""
    print("\n=== 2/7  Frontend bundle ===", flush=True)
    dist = APP_DIR / "dist"
    if a.build:
        node_modules = APP_DIR / "node_modules"
        if not node_modules.exists() or a.reinstall:
            cmd = ["npm", "install", "--legacy-peer-deps", "--no-audit", "--no-fund"]
            if a.npm_registry:
                cmd += ["--registry", a.npm_registry]
            run(cmd, cwd=APP_DIR)
        else:
            print("   node_modules present — skipping npm install")
        run(["npm", "run", "build"], cwd=APP_DIR)
    else:
        if not dist.exists() or not any(dist.rglob("*")):
            raise SystemExit("!! app/dist not found. It should be committed; or pass --build to build it (needs npm).")
        print("   using committed pre-built app/dist (no npm needed)")


def phase_create_app(a):
    print("\n=== 3/7  Ensure the app exists ===")
    got = cli_json(["databricks", "apps", "get", a.app, "-p", a.profile])
    if got.get("name") == a.app:
        print(f"    app '{a.app}' already exists.")
    else:
        print(f"    creating app '{a.app}'...")
        run(["databricks", "apps", "create", a.app, "-p", a.profile])
        got = cli_json(["databricks", "apps", "get", a.app, "-p", a.profile])
    sp = got.get("service_principal_client_id")
    if not sp:
        raise SystemExit("!! could not resolve the app's service principal id")
    print(f"    service principal: {sp}")
    return sp


def phase_resources(a):
    """Bind the app's resources: the SQL warehouse and — crucially — the Lakebase
    DATABASE resource. The database binding provisions the app service principal's
    Postgres role; without it the app 500s trying to connect (a UC-level grant is
    NOT enough). Sent via raw REST because older CLIs reject the `database` type."""
    print("\n=== 4/7  Bind app resources (warehouse + Lakebase) ===")
    resources = [
        {"name": "sql-warehouse", "description": "SQL warehouse",
         "sql_warehouse": {"id": a.warehouse, "permission": "CAN_USE"}},
    ]
    if a.lakebase:
        resources.append({"name": "lakebase", "description": "Lakebase",
                          "database": {"database_name": a.pg_database, "instance_name": a.lakebase,
                                       "permission": "CAN_CONNECT_AND_CREATE"}})
    d = api("patch", f"/api/2.0/apps/{a.app}", a.profile, {"resources": resources})
    print(f"    bound: {[r.get('name') for r in (d.get('resources') or [])]}")


def phase_grants(db, a, sp):
    print("\n=== 5/7  Grant UC access to the service principal ===")
    db.sql(f"GRANT USE CATALOG ON CATALOG {a.catalog} TO `{sp}`")
    db.sql(f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA {a.catalog}.{a.schema} TO `{sp}`")
    print(f"    UC: USE CATALOG + USE SCHEMA/SELECT/MODIFY on {a.catalog}.{a.schema}")


def phase_deploy(a):
    print("\n=== 6/7  Sync code + deploy ===")
    email = a.email or current_user(a.profile)
    if not email:
        raise SystemExit("!! could not resolve your workspace user; pass --email")
    wspath = a.source_path or f"/Workspace/Users/{email}/{a.app}"

    # Stage a clean bundle (backend + built dist, no node_modules).
    stage = Path(tempfile.mkdtemp(prefix="acwb-deploy-"))
    for f in DEPLOY_FILES:
        (stage / f).write_bytes((APP_DIR / f).read_bytes())
    dist_src = APP_DIR / "dist"
    for p in dist_src.rglob("*"):
        if p.is_file():
            dest = stage / "dist" / p.relative_to(dist_src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(p.read_bytes())

    # Wipe stale remote dist (Apps can otherwise serve an old bundle), then sync.
    subprocess.run(["databricks", "workspace", "delete", f"{wspath}/dist",
                    "--recursive", "-p", a.profile], capture_output=True, text=True)
    run(["databricks", "sync", str(stage), wspath, "--full", "-p", a.profile])
    run(["databricks", "apps", "deploy", a.app, "--source-code-path", wspath, "-p", a.profile])
    return wspath


def phase_wait(a):
    print("\n=== 7/7  Wait for the app to come up ===")
    url = None
    for _ in range(40):
        d = cli_json(["databricks", "apps", "get", a.app, "-p", a.profile])
        url = d.get("url")
        app_state = (d.get("app_status") or {}).get("state")
        comp_state = (d.get("compute_status") or {}).get("state")
        print(f"    app_status={app_state} compute={comp_state}")
        if app_state == "RUNNING" and comp_state == "ACTIVE":
            break
        time.sleep(15)
    return url


def main() -> int:
    ap = argparse.ArgumentParser(description="Set up + deploy the app end-to-end.")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--warehouse", required=True)
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument("--app", required=True, help="Databricks App name")
    ap.add_argument("--lakebase", default="rwa-recon-lakebase",
                    help="Lakebase instance name (PG_INSTANCE_NAME); created if it doesn't exist")
    ap.add_argument("--lakebase-capacity", default="CU_1")
    ap.add_argument("--pg-schema", default="rwa_recon_agentic")
    ap.add_argument("--pg-database", default="databricks_postgres",
                    help="Lakebase database name for the app resource binding")
    ap.add_argument("--ai-model", default="databricks-claude-sonnet-4-5")
    ap.add_argument("--vs-endpoint", default="rwa-recon-vs")
    ap.add_argument("--embedding-model", default="databricks-gte-large-en")
    ap.add_argument("--email", help="Workspace user for the deploy path (default: current user)")
    ap.add_argument("--source-path", help="Override the workspace source path")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip-vector-search", action="store_true")
    ap.add_argument("--build", action="store_true",
                    help="Rebuild the frontend (needs npm). Default: use the committed pre-built app/dist.")
    ap.add_argument("--npm-registry", help="npm registry for --build (e.g. a mirror when the public one is blocked)")
    ap.add_argument("--reinstall", action="store_true", help="With --build, force npm install even if node_modules exists")
    a = ap.parse_args()

    db = S.DB(a.profile, a.warehouse)
    print(f"Deploying '{a.app}' to {a.catalog}.{a.schema} (profile {a.profile})")

    phase_setup(db, a)
    phase_frontend(a)
    sp = phase_create_app(a)
    phase_resources(a)
    phase_grants(db, a, sp)
    phase_deploy(a)
    url = phase_wait(a)

    print("\n=====================================================")
    if url:
        print(f"Done. App: {url}")
    else:
        print("Done, but the app didn't report RUNNING yet — check `databricks apps get`.")
    print("If you see 'Failed to load data', give the grants a minute to propagate and reload.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
