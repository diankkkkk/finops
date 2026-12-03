"""Export DDL + CSV for all 14 tables from a source workspace via the SQL Statements API.

Usage: python3 setup/export_data.py --profile <p> --warehouse-id <id> --catalog <c> --schema <s>
"""
import argparse, csv, json, subprocess, pathlib, sys

p = argparse.ArgumentParser()
p.add_argument("--profile", required=True)
p.add_argument("--warehouse-id", required=True)
p.add_argument("--catalog", required=True)
p.add_argument("--schema", required=True)
args = p.parse_args()
PROFILE, WAREHOUSE, CATALOG, SCHEMA = args.profile, args.warehouse_id, args.catalog, args.schema
TABLES = ["region","product","supervisor","agent","customer","pi_customers",
          "pi_customers_hist","bi_customers","bi_customers_hist","policy",
          "request","assignment","agent_activity","social_event"]
DDL = pathlib.Path("data/ddl"); SEED = pathlib.Path("data/seed")
DDL.mkdir(parents=True, exist_ok=True); SEED.mkdir(parents=True, exist_ok=True)

def api(method, path, payload=None):
    cmd = ["databricks","api",method,path,"-p",PROFILE]
    if payload is not None:
        cmd += ["--json", json.dumps(payload)]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)

def run_sql(stmt):
    d = api("post", "/api/2.0/sql/statements",
            {"warehouse_id": WAREHOUSE, "statement": stmt, "wait_timeout": "50s"})
    if d.get("status",{}).get("state") != "SUCCEEDED":
        sys.exit(f"query failed: {d.get('status')}")
    cols = [c["name"] for c in d["manifest"]["schema"]["columns"]]
    res = d.get("result",{})
    rows = res.get("data_array", []) or []
    # Large results are split into chunks; follow them so no rows are silently dropped.
    while res.get("next_chunk_index") is not None:
        res = api("get", f"/api/2.0/sql/statements/{d['statement_id']}/result/chunks/{res['next_chunk_index']}")
        rows += res.get("data_array", []) or []
    expected = d["manifest"].get("total_row_count")
    if expected is not None and expected != len(rows):
        sys.exit(f"row count mismatch for '{stmt}': got {len(rows)}, expected {expected}")
    return cols, rows

for t in TABLES:
    # DDL: capture and template catalog/schema/table name
    _, ddl_rows = run_sql(f"SHOW CREATE TABLE {CATALOG}.{SCHEMA}.{t}")
    ddl = ddl_rows[0][0]
    ddl = ddl.replace(f"`{CATALOG}`.`{SCHEMA}`.`{t}`", "{catalog}.{schema}.{table}{suffix}")
    ddl = ddl.replace(f"{CATALOG}.{SCHEMA}.{t}", "{catalog}.{schema}.{table}{suffix}")
    (DDL/f"{t}.sql").write_text(ddl + "\n")
    # DATA: export exact rows to CSV (quote everything, preserve nulls as empty->handled on load)
    cols, rows = run_sql(f"SELECT * FROM {CATALOG}.{SCHEMA}.{t}")
    with open(SEED/f"{t}.csv","w",newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
    print(f"{t}: {len(rows)} rows, {len(cols)} cols")
