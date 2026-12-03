"""Run validate.sql against a deployed catalog.schema and print a pass/fail table.

validate.sql is committed with the demo qualifier
`solution_builder.demo_managed_services_incident_cockpit_d849bb` written in full
(so it also runs as-is in the SQL editor). This runner swaps it for the target
catalog.schema — same convention as src/deploy/run_sql_file.py.

Usage:
  python data_generation/run_validate.py --warehouse-id <id> \
      [--catalog solution_builder] [--schema <schema, incl. any dev_<user>_ prefix>]
Env fallbacks: VALIDATE_WAREHOUSE_ID / DATABRICKS_WAREHOUSE_ID, VALIDATE_CATALOG, VALIDATE_SCHEMA.
Exit codes: 0 all pass, 1 some check failed, 2 SQL error / bad arguments.
"""
import argparse, os, sys
from databricks.sdk import WorkspaceClient

SRC = "solution_builder.demo_managed_services_incident_cockpit_d849bb"
SRC_CATALOG, SRC_SCHEMA = SRC.split(".")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--warehouse-id", default=os.environ.get("VALIDATE_WAREHOUSE_ID") or os.environ.get("DATABRICKS_WAREHOUSE_ID"))
ap.add_argument("--catalog", default=os.environ.get("VALIDATE_CATALOG", SRC_CATALOG))
ap.add_argument("--schema", default=os.environ.get("VALIDATE_SCHEMA", SRC_SCHEMA))
a = ap.parse_args()
if not a.warehouse_id:
    print("ERROR: pass --warehouse-id (or set VALIDATE_WAREHOUSE_ID / DATABRICKS_WAREHOUSE_ID)"); sys.exit(2)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "validate.sql")) as f:
    sql = f.read().replace(SRC, f"{a.catalog}.{a.schema}")
print(f"Validating {a.catalog}.{a.schema} on warehouse {a.warehouse_id}\n")

w = WorkspaceClient()
r = w.statement_execution.execute_statement(warehouse_id=a.warehouse_id, statement=sql, wait_timeout="50s")
if r.status.error:
    print("ERROR:", r.status.error.message); sys.exit(2)
fails = 0
for name, val, lo, hi, ok in r.result.data_array:
    ok = ok == "true"; fails += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {name:34s} {str(val):>10s}   [{lo} .. {hi}]")
print(f"\n{len(r.result.data_array) - fails} passed, {fails} failed")
sys.exit(1 if fails else 0)
