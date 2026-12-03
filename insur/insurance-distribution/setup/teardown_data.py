"""Remove the Unity Catalog objects setup created (the bundle destroy handles everything else).

Usage: python3 setup/teardown_data.py <target> <profile>

Idempotent: every statement uses IF EXISTS, and a missing app or schema is skipped.
  1. Revoke the app service principal's catalog/schema grants (table grants go with the tables)
  2. DROP TABLE IF EXISTS for each table in data/ddl
  3. DROP SCHEMA IF EXISTS (RESTRICT, so anything setup didn't create is never deleted),
     unless teardown_drop_schema is "false" (e.g. a schema provisioned for you by the Gateway)
"""
import json, pathlib, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bundle_vars import bundle_vars, resolve_warehouse_id, table_names

if len(sys.argv) != 3:
    sys.exit(__doc__)
target, profile = sys.argv[1:]
v = bundle_vars(target)
catalog, schema, suffix = v["catalog_name"], v["schema_name"], v.get("table_suffix") or ""
warehouse_id = resolve_warehouse_id(target, profile)

def cli(*args, check=True):
    r = subprocess.run(["databricks", *args, "-p", profile, "-o", "json"], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"databricks {' '.join(args)} failed: {r.stderr.strip()}")
    return r

def sql(stmt, allow_fail=False):
    payload = {"warehouse_id": warehouse_id, "statement": stmt, "wait_timeout": "50s"}
    d = json.loads(cli("api", "post", "/api/2.0/sql/statements", "--json", json.dumps(payload)).stdout)
    while d["status"]["state"] in ("PENDING", "RUNNING"):  # serverless warehouse may be starting
        time.sleep(5)
        d = json.loads(cli("api", "get", f"/api/2.0/sql/statements/{d['statement_id']}").stdout)
    ok = d["status"]["state"] == "SUCCEEDED"
    if not ok and not allow_fail:
        sys.exit(f"FAILED: {stmt}\n  {d['status'].get('error', {}).get('message')}")
    print(f"{'ok  ' if ok else 'WARN'} {stmt}" + ("" if ok else f"\n     {d['status'].get('error', {}).get('message')}"))
    return ok

schema_exists = cli("schemas", "get", f"{catalog}.{schema}", check=False).returncode == 0
app = cli("apps", "get", v["app_name"], check=False)
principal = json.loads(app.stdout).get("service_principal_client_id") if app.returncode == 0 else None

if principal:
    # REVOKE succeeds even if the privilege was never granted.
    sql(f"REVOKE USE CATALOG ON CATALOG {catalog} FROM `{principal}`", allow_fail=True)
    if schema_exists:
        sql(f"REVOKE USE SCHEMA ON SCHEMA {catalog}.{schema} FROM `{principal}`", allow_fail=True)
else:
    print(f"skip grants: app {v['app_name']} not found")

if schema_exists:
    for t in table_names():
        sql(f"DROP TABLE IF EXISTS {catalog}.{schema}.{t}{suffix}")
    if str(v.get("teardown_drop_schema", "true")).lower() == "true":
        sql(f"DROP SCHEMA IF EXISTS {catalog}.{schema} RESTRICT", allow_fail=True)
    else:
        print(f"keep schema {catalog}.{schema} (teardown_drop_schema=false)")
else:
    print(f"skip tables: schema {catalog}.{schema} not found")
