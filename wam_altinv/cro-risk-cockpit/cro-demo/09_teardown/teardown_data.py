"""teardown_data.py — Drop the Global Risk Cockpit demo data (tables + schema).

Removes ALL Delta tables / materialized views by dropping the demo schema with
CASCADE. Run locally with the Databricks CLI configured.

Safety: DRY-RUN by default — it lists what would be dropped and prints the
statement, but changes nothing. Pass --confirm to actually execute (irreversible).

Config (env-overridable defaults — no hardcoded IDs required):
  CATALOG                 (default: serverless_stable_suresh_catalog)
  SCHEMA                  (default: global_risk_cockpit)
  DATABRICKS_WAREHOUSE_ID (default: cf2f0bfeff1b2c61)
  DATABRICKS_PROFILE      (default: fevm-serverless)

Usage:
  python teardown_data.py            # dry run (lists tables + shows DROP stmt)
  python teardown_data.py --confirm  # actually DROP SCHEMA ... CASCADE
"""
from __future__ import annotations
import json
import os
import subprocess
import sys

CATALOG   = os.environ.get("CATALOG", "serverless_stable_suresh_catalog")
SCHEMA    = os.environ.get("SCHEMA", "global_risk_cockpit")
WAREHOUSE = os.environ.get("DATABRICKS_WAREHOUSE_ID", "cf2f0bfeff1b2c61")
PROFILE   = os.environ.get("DATABRICKS_PROFILE", "fevm-serverless")
FQN       = f"{CATALOG}.{SCHEMA}"


def exec_sql(sql: str) -> dict:
    """Run one SQL statement via the Databricks SQL Statement Execution API (CLI)."""
    payload = json.dumps({
        "statement": sql,
        "warehouse_id": WAREHOUSE,
        "format": "JSON_ARRAY",
        "wait_timeout": "50s",
    })
    r = subprocess.run(
        ["databricks", "api", "post", "/api/2.0/sql/statements/",
         "--profile", PROFILE, "--json", payload],
        capture_output=True, text=True, timeout=180,
    )
    if not r.stdout.strip():
        raise RuntimeError(f"CLI returned no stdout. stderr:\n{r.stderr}")
    out = json.loads(r.stdout)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed ({state}): {out.get('status')}\nSQL: {sql[:200]}")
    return out


def list_tables() -> list[str]:
    try:
        out = exec_sql(f"SHOW TABLES IN {FQN}")
        rows = out.get("result", {}).get("data_array", []) or []
        # SHOW TABLES columns: database, tableName, isTemporary
        return [r[1] for r in rows if len(r) > 1]
    except Exception as e:
        print(f"  (could not list tables — schema may not exist: {e})")
        return []


def main() -> None:
    confirm = "--confirm" in sys.argv
    print(f"Target schema : {FQN}")
    print(f"Warehouse     : {WAREHOUSE}")
    print(f"Profile       : {PROFILE}")
    print()

    tables = list_tables()
    print(f"Tables/views that will be DROPPED ({len(tables)}):")
    for t in tables:
        print(f"  - {FQN}.{t}")

    drop_stmt = f"DROP SCHEMA IF EXISTS {FQN} CASCADE"
    if not confirm:
        print("\n[dry-run] would execute:")
        print(f"  {drop_stmt}")
        print("\nRe-run with --confirm to actually drop the schema (IRREVERSIBLE).")
        return

    print(f"\nExecuting: {drop_stmt}")
    exec_sql(drop_stmt)
    print(f"✓ Dropped schema {FQN} (CASCADE) — all tables/views removed.")


if __name__ == "__main__":
    main()
