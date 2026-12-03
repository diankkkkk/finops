#!/usr/bin/env python3
"""
One-shot setup for the Agentic Controller Workbench (CFO) demo data.

Recreates, on any workspace, the exact Unity Catalog objects the app needs:
  1. the schema + 17 source tables (setup/create_tables.sql)
  2. their data, snapshotted from the reference demo (setup/data/*.json)
  3. the Vector Search endpoint + DELTA_SYNC index that grounds AI proposals

The Lakebase/Postgres workflow tables are NOT created here — api.py creates and
seeds those automatically on the app's first startup.

Only the Databricks CLI is required (no pip installs). Auth via a CLI profile.

Example:
    python setup/setup.py \
        --profile fe-vm-serverless-stable-7wiqr3 \
        --warehouse baaa70b3a1760612 \
        --catalog  serverless_stable_7wiqr3_catalog \
        --schema   rwa

Re-runnable: tables use CREATE TABLE IF NOT EXISTS; data load skips a table that
already has rows unless you pass --force (which deletes + reloads that table).
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent

# Load data in an order that reads naturally; there are no FKs so order is cosmetic.
LOAD_ORDER = [
    "risk_weight_config", "risk_weight_config_seed",
    "fx_rates", "fx_rates_seed",
    "counterparty_master", "counterparty_master_seed", "counterparty_credit_status",
    "collateral_register", "collateral_register_seed",
    "facility_terms", "gl_entries", "payment_history",
    "gl_positions", "risk_positions",
    "reconciliation_break_trend", "reconciliation_breaks",
    "resolved_break_kb",
]

# Identity / generated columns that must NOT be written explicitly.
GENERATED_COLS = {"resolved_break_kb": {"id"}}

INT_TYPES = {"INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "LONG", "SHORT", "BYTE"}
FLOAT_TYPES = {"DOUBLE", "FLOAT", "DECIMAL", "REAL"}
INSERT_CHUNK = 200


# ----------------------------- CLI plumbing -----------------------------

class DB:
    def __init__(self, profile: str, warehouse: str):
        self.profile = profile
        self.warehouse = warehouse

    def _pflag(self):
        # Fall back to ambient DATABRICKS_* auth when no profile is given
        # (e.g. when invoked from a bundle lifecycle hook).
        return ["-p", self.profile] if self.profile else []

    def _api(self, method: str, path: str, body: dict) -> dict:
        p = subprocess.run(
            ["databricks", "api", method, path, *self._pflag(), "--json", json.dumps(body)],
            capture_output=True, text=True,
        )
        if p.returncode != 0 and not p.stdout.strip():
            raise RuntimeError(f"CLI error on {method} {path}: {p.stderr.strip()[:400]}")
        try:
            return json.loads(p.stdout or "{}")
        except json.JSONDecodeError:
            raise RuntimeError(f"Non-JSON response on {method} {path}: {p.stdout[:400]} {p.stderr[:200]}")

    def sql(self, statement: str) -> dict:
        d = self._api("post", "/api/2.0/sql/statements", {
            "warehouse_id": self.warehouse, "statement": statement,
            "wait_timeout": "50s", "disposition": "INLINE", "format": "JSON_ARRAY",
        })
        state = (d.get("status") or {}).get("state")
        sid = d.get("statement_id")
        # Poll while the warehouse works (cold start / long statement).
        while state in ("PENDING", "RUNNING") and sid:
            time.sleep(2)
            d = self._api_get(f"/api/2.0/sql/statements/{sid}")
            state = (d.get("status") or {}).get("state")
        if state != "SUCCEEDED":
            raise RuntimeError(f"SQL failed ({state}): {json.dumps(d.get('status') or {})[:600]}\n{statement[:200]}")
        return d

    def _api_get(self, path: str) -> dict:
        p = subprocess.run(["databricks", "api", "get", path, *self._pflag()],
                           capture_output=True, text=True)
        return json.loads(p.stdout or "{}")

    def scalar(self, statement: str):
        d = self.sql(statement)
        rows = (d.get("result") or {}).get("data_array") or []
        return rows[0][0] if rows else None


# ----------------------------- literal rendering -----------------------------

def render(value, type_name: str) -> str:
    if value is None:
        return "NULL"
    t = (type_name or "STRING").upper()
    if t in INT_TYPES:
        return str(int(float(value)))
    if t in FLOAT_TYPES:
        return str(float(value))
    if t == "BOOLEAN":
        return "true" if str(value).lower() in ("true", "1", "t") else "false"
    esc = str(value).replace("\\", "\\\\").replace("'", "''")
    if t == "TIMESTAMP":
        return f"CAST('{esc}' AS TIMESTAMP)"
    return f"'{esc}'"


# ----------------------------- steps -----------------------------

def create_tables(db: DB, catalog: str, schema: str):
    sql = (HERE / "create_tables.sql").read_text()
    sql = sql.replace("@CATALOG@", catalog).replace("@SCHEMA@", schema)
    # Drop full-line "--" comments first: they may contain ';' (which would split
    # mid-comment) and would otherwise mask the real statement in their chunk.
    body = "\n".join(ln for ln in sql.splitlines() if not ln.strip().startswith("--"))
    stmts = [s.strip() for s in body.split(";") if s.strip()]
    print(f"==> Creating schema + {len([s for s in stmts if 'CREATE TABLE' in s])} tables...")
    for s in stmts:
        db.sql(s)
    print("    tables ready.")


def load_table(db: DB, catalog: str, schema: str, table: str, force: bool):
    fq = f"{catalog}.{schema}.{table}"
    payload = json.loads((HERE / "data" / f"{table}.json").read_text())
    cols, types, rows = payload["columns"], payload["types"], payload["rows"]

    skip = GENERATED_COLS.get(table, set())
    keep = [i for i, c in enumerate(cols) if c not in skip]
    col_names = [cols[i] for i in keep]

    existing = int(db.scalar(f"SELECT count(*) FROM {fq}") or 0)
    if existing and not force:
        print(f"    {table:34s} skip ({existing} rows already present; --force to reload)")
        return
    if existing and force:
        db.sql(f"DELETE FROM {fq}")

    if not rows:
        print(f"    {table:34s} 0 rows (empty in source)")
        return

    col_list = ", ".join(col_names)
    total = 0
    for start in range(0, len(rows), INSERT_CHUNK):
        chunk = rows[start:start + INSERT_CHUNK]
        values = []
        for r in chunk:
            lits = [render(r[i], types[i]) for i in keep]
            values.append("(" + ", ".join(lits) + ")")
        db.sql(f"INSERT INTO {fq} ({col_list}) VALUES " + ", ".join(values))
        total += len(chunk)
    print(f"    {table:34s} loaded {total} rows")


def setup_vector_search(db: DB, catalog: str, schema: str, endpoint: str, embed_model: str):
    index = f"{catalog}.{schema}.resolved_break_kb_idx"
    source = f"{catalog}.{schema}.resolved_break_kb"

    # 1) endpoint
    ep = db._api_get(f"/api/2.0/vector-search/endpoints/{endpoint}")
    if ep.get("name") != endpoint:
        print(f"==> Creating Vector Search endpoint '{endpoint}' (provisioning can take a few minutes)...")
        db._api("post", "/api/2.0/vector-search/endpoints",
                {"name": endpoint, "endpoint_type": "STANDARD"})
    else:
        print(f"==> Vector Search endpoint '{endpoint}' already exists.")
    # wait until ONLINE
    for _ in range(60):
        ep = db._api_get(f"/api/2.0/vector-search/endpoints/{endpoint}")
        state = (ep.get("endpoint_status") or {}).get("state")
        if state == "ONLINE":
            break
        print(f"    endpoint state={state}; waiting...")
        time.sleep(20)

    # 2) index
    idx = db._api_get(f"/api/2.0/vector-search/indexes/{index}")
    if idx.get("name") != index:
        print(f"==> Creating DELTA_SYNC index '{index}' (embeds search_text via {embed_model})...")
        db._api("post", "/api/2.0/vector-search/indexes", {
            "name": index, "endpoint_name": endpoint, "primary_key": "id",
            "index_type": "DELTA_SYNC",
            "delta_sync_index_spec": {
                "source_table": source, "pipeline_type": "TRIGGERED",
                "embedding_source_columns": [
                    {"name": "search_text", "embedding_model_endpoint_name": embed_model}
                ],
            },
        })
    else:
        print(f"==> Index '{index}' already exists — triggering a sync.")
        db._api("post", f"/api/2.0/vector-search/indexes/{index}/sync", {})
    print("    Vector Search ready (index will finish embedding in the background).")


# ----------------------------- lakebase / endpoints / app.yaml -----------------------------

def ensure_lakebase(db: DB, name: str, capacity: str):
    """Verify the Lakebase instance exists; create it if it doesn't (always)."""
    inst = db._api_get(f"/api/2.0/database/instances/{name}")
    if inst.get("name") == name:
        print(f"==> Lakebase instance '{name}' exists (state={inst.get('state')}).")
        return
    print(f"==> Creating Lakebase instance '{name}' (capacity {capacity})...")
    db._api("post", "/api/2.0/database/instances", {"name": name, "capacity": capacity})
    for _ in range(90):
        inst = db._api_get(f"/api/2.0/database/instances/{name}")
        state = inst.get("state")
        if state == "AVAILABLE":
            print("    Lakebase AVAILABLE.")
            return
        print(f"    lakebase state={state}; waiting...")
        time.sleep(20)
    print("!!  Lakebase still provisioning — continue the deploy once it reports AVAILABLE.")


def verify_serving(db: DB, name: str, label: str):
    d = db._api_get(f"/api/2.0/serving-endpoints/{name}")
    if d.get("name") == name:
        print(f"    {label:16s} '{name}': present")
    else:
        print(f"!!  {label:16s} '{name}': NOT found — the app's AI features need it in this workspace.")


def update_app_yaml(mapping: dict):
    """Patch env `value:` lines in app/app.yaml for the keys in `mapping`."""
    path = HERE.parent / "app" / "app.yaml"
    lines = path.read_text().splitlines()
    out, pending, changed = [], None, {}
    for ln in lines:
        s = ln.strip()
        if s.startswith("- name:"):
            pending = s.split(":", 1)[1].strip()
            out.append(ln)
            continue
        if s.startswith("value:") and pending in mapping:
            indent = ln[: len(ln) - len(ln.lstrip())]
            out.append(f'{indent}value: "{mapping[pending]}"')
            changed[pending] = mapping[pending]
            pending = None
            continue
        if s.startswith("value:"):
            pending = None
        out.append(ln)
    path.write_text("\n".join(out) + "\n")
    return changed


# ----------------------------- main -----------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Set up the RWA demo end-to-end on a workspace.")
    ap.add_argument("--profile", required=True, help="Databricks CLI auth profile")
    ap.add_argument("--warehouse", required=True, help="SQL warehouse id")
    ap.add_argument("--catalog", default="serverless_stable_7wiqr3_catalog")
    ap.add_argument("--schema", default="rwa")
    ap.add_argument("--lakebase", default="rwa-recon-lakebase",
                    help="Lakebase (Postgres) instance name (PG_INSTANCE_NAME); created if it doesn't exist")
    ap.add_argument("--lakebase-capacity", default="CU_1")
    ap.add_argument("--pg-schema", default="rwa_recon_agentic")
    ap.add_argument("--ai-model", default="databricks-claude-sonnet-4-5")
    ap.add_argument("--vs-endpoint", default="rwa-recon-vs")
    ap.add_argument("--embedding-model", default="databricks-gte-large-en")
    ap.add_argument("--force", action="store_true", help="Delete + reload tables that already have data")
    ap.add_argument("--skip-vector-search", action="store_true",
                    help="Create tables + data only; skip the Vector Search endpoint/index")
    ap.add_argument("--skip-app-yaml", action="store_true",
                    help="Do not write the resolved values into app/app.yaml")
    args = ap.parse_args()

    db = DB(args.profile, args.warehouse)
    print(f"Target: {args.catalog}.{args.schema}  (warehouse {args.warehouse}, profile {args.profile})\n")

    # 1) Lakebase (verify; create if missing)
    if args.lakebase:
        ensure_lakebase(db, args.lakebase, args.lakebase_capacity)

    # 2) schema + tables + data
    create_tables(db, args.catalog, args.schema)
    print("==> Loading data...")
    for t in LOAD_ORDER:
        load_table(db, args.catalog, args.schema, t, args.force)

    # 3) Vector Search
    if args.skip_vector_search:
        print("\n(Skipped Vector Search per --skip-vector-search.)")
    else:
        setup_vector_search(db, args.catalog, args.schema, args.vs_endpoint, args.embedding_model)

    # 4) verify model endpoints the app depends on
    print("==> Verifying model endpoints...")
    verify_serving(db, args.embedding_model, "Embedding")
    verify_serving(db, args.ai_model, "AI model")

    # 5) write the resolved config into app/app.yaml (so deploy is the only step left)
    if args.skip_app_yaml:
        print("\n(Skipped app.yaml update per --skip-app-yaml.)")
    else:
        mapping = {
            "UC_CATALOG": args.catalog, "UC_SCHEMA": args.schema,
            "DATABRICKS_WAREHOUSE_ID": args.warehouse, "PG_SCHEMA": args.pg_schema,
            "AI_MODEL": args.ai_model,
        }
        if args.lakebase:
            mapping["PG_INSTANCE_NAME"] = args.lakebase
        changed = update_app_yaml(mapping)
        print("==> Wrote app/app.yaml:")
        for k, v in changed.items():
            print(f"    {k} = {v}")
        if "PG_INSTANCE_NAME" not in changed:
            print("    (PG_INSTANCE_NAME left as-is — pass --lakebase to set it)")

    print(
        "\nSetup complete. Only the app deployment remains:\n"
        "  cd app && npm install && npm run build && cd ..\n"
        "  databricks apps create <app-name> -p " + args.profile + "   # if not already created\n"
        "  databricks sync app /Workspace/Users/<you>/<app-name> -p " + args.profile + "\n"
        "  databricks apps deploy <app-name> --source-code-path /Workspace/Users/<you>/<app-name> -p " + args.profile + "\n"
        "Then grant the app's service principal SELECT/MODIFY on the schema and bind the\n"
        "warehouse + Lakebase + serving endpoints to the app (Apps > Edit > Resources).\n"
        "The app's Postgres tables self-create on first startup."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
