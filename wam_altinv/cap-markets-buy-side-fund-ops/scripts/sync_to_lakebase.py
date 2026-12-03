# Databricks notebook source
"""
Sync Fund Operations Demo data from Unity Catalog → Lakebase (PostgreSQL).

Reads all base tables from the SQL Warehouse, creates PostgreSQL tables in
Lakebase, bulk-inserts data, then creates PostgreSQL views (mirrors the
Databricks SQL views defined in generate_all_data.py).

Runs both locally (CLI profile) and as a scheduled Databricks job task
(notebook widgets + ambient SDK auth — no profile/CLI needed).

Usage (local):
    pip install databricks-sdk asyncpg
    python scripts/sync_to_lakebase.py

Config comes from notebook widgets > env vars > defaults:
    catalog_name / CATALOG_NAME
    schema_name / SCHEMA_NAME
    warehouse_id / WAREHOUSE_ID
    lakebase_instance_name / LAKEBASE_INSTANCE_NAME
    lakebase_database / LAKEBASE_DATABASE  (default fund_ops_app)
Optional direct Lakebase creds: LAKEBASE_HOST / LAKEBASE_USER / LAKEBASE_PASSWORD / LAKEBASE_PORT
"""

import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime
from decimal import Decimal


def _param(widget: str, env: str, default: str = "") -> str:
    """Notebook widget > env var > default (lets this run as a job task or locally)."""
    try:
        return dbutils.widgets.get(widget)  # type: ignore[name-defined]
    except Exception:
        return os.environ.get(env, default)


# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
CATALOG = _param("catalog_name", "CATALOG_NAME", "fund_ops_demo_catalog")
SCHEMA = _param("schema_name", "SCHEMA_NAME", "fund_ops_demo")
FQ = f"{CATALOG}.{SCHEMA}"
PROFILE = os.environ.get("DATABRICKS_PROFILE", "")
INSTANCE_NAME = _param("lakebase_instance_name", "LAKEBASE_INSTANCE_NAME", "fund-ops-app")
WAREHOUSE_ID = _param("warehouse_id", "WAREHOUSE_ID", os.environ.get("DATABRICKS_WAREHOUSE_ID", ""))
os.environ.setdefault("LAKEBASE_DATABASE", _param("lakebase_database", "LAKEBASE_DATABASE", "fund_ops_app"))

# ---------------------------------------------------------------------------
# TABLE DEFINITIONS  (name, PK column)
# Order: reference tables first, then facts.
# ---------------------------------------------------------------------------
TABLES = [
    # Reference / dimension tables
    ("custodians", "custodian_id"),
    ("accounting_systems", "system_id"),
    ("pricing_sources", "pricing_source_id"),
    ("benchmarks", "benchmark_id"),
    ("funds", "fund_id"),
    ("securities", "security_id"),
    # Fact tables
    ("nav_daily", "(fund_id, as_of_date)"),
    ("nav_components", "component_id"),
    ("positions", "position_id"),
    ("recon_breaks", "break_id"),
    ("performance_attribution", "attr_id"),
    ("security_attribution", "sec_attr_id"),
    ("fund_returns", "(fund_id, period)"),
    ("nav_pack", "pack_id"),
    ("nav_pack_approvals", "approval_id"),
    ("lp_investors", "investor_id"),
    ("lp_commitments", "account_id"),
]

# Extra indexes for performance
EXTRA_INDEXES = {
    "nav_daily": [
        "CREATE INDEX IF NOT EXISTS idx_nav_fund ON nav_daily (fund_id)",
        "CREATE INDEX IF NOT EXISTS idx_nav_date ON nav_daily (as_of_date)",
    ],
    "nav_components": [
        "CREATE INDEX IF NOT EXISTS idx_navc_fund_date ON nav_components (fund_id, as_of_date)",
    ],
    "positions": [
        "CREATE INDEX IF NOT EXISTS idx_pos_fund ON positions (fund_id)",
    ],
    "recon_breaks": [
        "CREATE INDEX IF NOT EXISTS idx_brk_fund ON recon_breaks (fund_id)",
        "CREATE INDEX IF NOT EXISTS idx_brk_status ON recon_breaks (status)",
        "CREATE INDEX IF NOT EXISTS idx_brk_date ON recon_breaks (as_of_date)",
    ],
    "performance_attribution": [
        "CREATE INDEX IF NOT EXISTS idx_attr_fund ON performance_attribution (fund_id)",
        "CREATE INDEX IF NOT EXISTS idx_attr_period ON performance_attribution (period)",
    ],
    "security_attribution": [
        "CREATE INDEX IF NOT EXISTS idx_secattr_fund ON security_attribution (fund_id)",
        "CREATE INDEX IF NOT EXISTS idx_secattr_period ON security_attribution (period)",
    ],
    "nav_pack": [
        "CREATE INDEX IF NOT EXISTS idx_pack_fund ON nav_pack (fund_id)",
        "CREATE INDEX IF NOT EXISTS idx_pack_period ON nav_pack (period)",
    ],
}

# ---------------------------------------------------------------------------
# TYPE MAPPING: Databricks SQL → PostgreSQL
# ---------------------------------------------------------------------------

def dbx_type_to_pg(col_type: str) -> str:
    """Map a Databricks SQL column type string to PostgreSQL."""
    t = col_type.upper().strip()
    if t == "STRING":
        return "TEXT"
    if t == "DOUBLE":
        return "DOUBLE PRECISION"
    if t == "BIGINT":
        return "BIGINT"
    if t in ("INT", "INTEGER"):
        return "INTEGER"
    if t == "BOOLEAN":
        return "BOOLEAN"
    if t == "DATE":
        return "DATE"
    if t == "TIMESTAMP" or t.startswith("TIMESTAMP"):
        return "TIMESTAMP"
    if t.startswith("DECIMAL") or t.startswith("NUMERIC"):
        return t.replace("DECIMAL", "NUMERIC")
    if t in ("FLOAT", "REAL"):
        return "REAL"
    if t == "SMALLINT" or t == "SHORT":
        return "SMALLINT"
    if t == "TINYINT" or t == "BYTE":
        return "SMALLINT"
    if t == "BINARY":
        return "BYTEA"
    return "TEXT"


def python_val_to_pg(val, pg_type: str):
    """Convert a Python value to a type asyncpg can handle."""
    if val is None:
        return None
    if pg_type == "BOOLEAN":
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")
    if pg_type == "DATE":
        if isinstance(val, date):
            return val
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, str):
            return date.fromisoformat(val[:10])
    if pg_type == "TIMESTAMP":
        # PG columns are naive TIMESTAMP; Databricks returns tz-aware values.
        # Strip tzinfo so asyncpg can encode into a naive TIMESTAMP column.
        if isinstance(val, datetime):
            return val.replace(tzinfo=None) if val.tzinfo is not None else val
        if isinstance(val, str):
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt
    if pg_type in ("DOUBLE PRECISION", "REAL"):
        if isinstance(val, Decimal):
            return float(val)
        return float(val) if val is not None else None
    if pg_type == "INTEGER":
        return int(val)
    if pg_type == "BIGINT":
        return int(val)
    if pg_type == "SMALLINT":
        return int(val)
    if pg_type.startswith("NUMERIC"):
        if isinstance(val, (int, float)):
            return Decimal(str(val))
        return val
    return str(val)


# ---------------------------------------------------------------------------
# DATABRICKS SQL WAREHOUSE READER
# ---------------------------------------------------------------------------

def read_table_from_warehouse(table_name: str) -> tuple[list[tuple], list[tuple]]:
    """Read a full table from Databricks SQL Warehouse."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementState

    w = WorkspaceClient(profile=PROFILE) if PROFILE else WorkspaceClient()

    query = f"SELECT * FROM {FQ}.{table_name}"
    print(f"    Querying: {query}")

    response = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=query,
        wait_timeout="50s",
    )

    while response.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        response = w.statement_execution.get_statement(response.statement_id)

    if response.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(
            f"Query failed for {table_name}: {response.status.state} — {response.status.error}"
        )

    columns = [(col.name, col.type_text) for col in response.manifest.schema.columns]

    all_data = []
    if response.result and response.result.data_array:
        all_data.extend(response.result.data_array)

    if response.result and response.result.next_chunk_index is not None:
        chunk_idx = response.result.next_chunk_index
        while True:
            chunk = w.statement_execution.get_statement_result_chunk_n(
                response.statement_id, chunk_idx
            )
            if chunk.data_array:
                all_data.extend(chunk.data_array)
            if chunk.next_chunk_index is None:
                break
            chunk_idx = chunk.next_chunk_index

    return columns, all_data


# ---------------------------------------------------------------------------
# POSTGRESQL VIEW DEFINITIONS
# Mirror the Databricks SQL views in generate_all_data.py.
# ---------------------------------------------------------------------------

VIEWS = {
    "vw_fund_ops_summary": """
CREATE OR REPLACE VIEW vw_fund_ops_summary AS
WITH latest AS (
  SELECT * FROM nav_daily WHERE as_of_date = (SELECT MAX(as_of_date) FROM nav_daily)
),
-- Current open inventory across all dates (canonical open-break definition).
brk AS (
  SELECT fund_id,
         SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
         SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved_breaks,
         SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated_breaks
  FROM recon_breaks
  GROUP BY fund_id
)
SELECT l.fund_id, f.fund_name, f.strategy, f.aum_millions, f.base_currency,
       c.custodian_name, s.system_name AS accounting_system,
       l.as_of_date, l.nav_usd, l.prior_nav_usd, l.daily_change_usd, l.daily_change_pct,
       l.custodian_nav_usd, l.nav_diff_usd, l.nav_diff_bps, l.nav_per_share, l.shares_outstanding,
       COALESCE(b.open_breaks, 0) AS open_breaks,
       COALESCE(b.resolved_breaks, 0) AS resolved_breaks,
       COALESCE(b.escalated_breaks, 0) AS escalated_breaks,
       CASE WHEN COALESCE(b.escalated_breaks,0) > 0 THEN 'escalated'
            WHEN COALESCE(b.open_breaks,0) > 0 OR ABS(l.nav_diff_bps) >= 35 THEN 'breaks_open'
            ELSE 'clean' END AS recon_status
FROM latest l
JOIN funds f ON l.fund_id = f.fund_id
JOIN custodians c ON f.custodian_id = c.custodian_id
JOIN accounting_systems s ON f.system_id = s.system_id
LEFT JOIN brk b ON l.fund_id = b.fund_id
""",

    "vw_break_queue": """
CREATE OR REPLACE VIEW vw_break_queue AS
SELECT b.break_id, b.fund_id, f.fund_name, f.strategy, b.custodian_id, c.custodian_name,
       b.as_of_date, b.break_type, b.predicted_type, b.confidence, b.security_id,
       b.amount_usd, b.materiality_threshold, b.is_material, b.severity, b.status,
       b.root_cause, b.proposed_resolution, b.resolution_source, b.resolved_by,
       b.detected_at, b.resolved_at, b.aging_hours, b.audit_trail
FROM recon_breaks b
JOIN funds f ON b.fund_id = f.fund_id
JOIN custodians c ON b.custodian_id = c.custodian_id
""",

    "vw_nav_lineage": """
CREATE OR REPLACE VIEW vw_nav_lineage AS
SELECT n.component_id, n.fund_id, f.fund_name, n.as_of_date, n.component_name,
       n.component_type, n.value_usd, n.source_id, n.source_kind, n.source_timestamp,
       COALESCE(ps.source_name, cu.custodian_name, ac.system_name, n.source_id) AS source_name
FROM nav_components n
JOIN funds f ON n.fund_id = f.fund_id
LEFT JOIN pricing_sources ps ON n.source_id = ps.pricing_source_id
LEFT JOIN custodians cu ON n.source_id = cu.custodian_id
LEFT JOIN accounting_systems ac ON n.source_id = ac.system_id
""",

    "vw_attribution_summary": """
CREATE OR REPLACE VIEW vw_attribution_summary AS
SELECT a.fund_id, f.fund_name, a.strategy, f.portfolio_manager, a.period, a.benchmark_id, bm.benchmark_name,
       SUM(a.allocation_effect_bps) AS allocation_bps,
       SUM(a.selection_effect_bps) AS selection_bps,
       SUM(a.interaction_effect_bps) AS interaction_bps,
       SUM(a.total_active_bps) AS active_bps,
       MAX(r.portfolio_return_pct) AS portfolio_return_pct,
       MAX(r.benchmark_return_pct) AS benchmark_return_pct
FROM performance_attribution a
JOIN funds f ON a.fund_id = f.fund_id
JOIN benchmarks bm ON a.benchmark_id = bm.benchmark_id
LEFT JOIN fund_returns r ON a.fund_id = r.fund_id AND a.period = r.period
GROUP BY a.fund_id, f.fund_name, a.strategy, f.portfolio_manager, a.period, a.benchmark_id, bm.benchmark_name
""",

    "vw_nav_trend": """
CREATE OR REPLACE VIEW vw_nav_trend AS
SELECT n.fund_id, f.fund_name, f.strategy, n.as_of_date, n.nav_usd, n.custodian_nav_usd,
       n.daily_change_pct, n.nav_diff_bps, n.recon_status
FROM nav_daily n
JOIN funds f ON n.fund_id = f.fund_id
""",

    "vw_lp_positions": """
CREATE OR REPLACE VIEW vw_lp_positions AS
SELECT c.account_id, c.fund_id, f.fund_name, f.strategy, f.portfolio_manager,
       c.investor_id, i.investor_name, i.investor_type, i.domicile,
       c.ownership_pct, c.commitment_usd, c.contributed_usd, c.distributed_usd,
       c.current_nav_usd,
       (c.distributed_usd + c.current_nav_usd) AS total_value_usd,
       c.as_of_date
FROM lp_commitments c
JOIN funds f ON c.fund_id = f.fund_id
JOIN lp_investors i ON c.investor_id = i.investor_id
""",
}

VIEW_ORDER = [
    "vw_fund_ops_summary",
    "vw_break_queue",
    "vw_nav_lineage",
    "vw_attribution_summary",
    "vw_nav_trend",
    "vw_lp_positions",
]


# ---------------------------------------------------------------------------
# MAIN SYNC LOGIC
# ---------------------------------------------------------------------------

async def sync_table(pool, table_name: str, pk_col: str) -> int:
    """Sync a single table from SQL Warehouse to Lakebase."""
    print(f"\n  [{table_name}]")

    print(f"    Reading from {FQ}.{table_name} ...")
    columns, raw_rows = read_table_from_warehouse(table_name)
    col_names = [c[0] for c in columns]
    col_types = [c[1] for c in columns]
    pg_types = [dbx_type_to_pg(t) for t in col_types]
    print(f"    Got {len(raw_rows):,} rows, {len(columns)} columns")

    if not raw_rows:
        print(f"    WARN: No rows for {table_name}, creating empty table")

    is_composite_pk = pk_col.startswith("(")
    col_defs = []
    for name, pg_type in zip(col_names, pg_types):
        suffix = " PRIMARY KEY" if not is_composite_pk and name == pk_col else ""
        col_defs.append(f'    "{name}" {pg_type}{suffix}')
    if is_composite_pk:
        pk_cols = [c.strip().strip('"') for c in pk_col.strip("()").split(",")]
        pk_quoted = ", ".join(f'"{c}"' for c in pk_cols)
        col_defs.append(f'    PRIMARY KEY ({pk_quoted})')

    ddl = f'DROP TABLE IF EXISTS "{table_name}" CASCADE;\n'
    ddl += f'CREATE TABLE "{table_name}" (\n'
    ddl += ",\n".join(col_defs)
    ddl += "\n);"

    async with pool.acquire() as conn:
        await conn.execute(ddl)
        print(f"    Created table {table_name}")

    typed_rows = []
    for raw_row in raw_rows:
        typed = []
        for i, val in enumerate(raw_row):
            if val is None:
                typed.append(None)
            else:
                typed.append(python_val_to_pg(val, pg_types[i]))
        typed_rows.append(tuple(typed))

    if typed_rows:
        async with pool.acquire() as conn:
            await conn.copy_records_to_table(
                table_name,
                records=typed_rows,
                columns=col_names,
            )
        print(f"    Inserted {len(typed_rows):,} rows")

    if table_name in EXTRA_INDEXES:
        async with pool.acquire() as conn:
            for idx_sql in EXTRA_INDEXES[table_name]:
                await conn.execute(idx_sql)
        print(f"    Created {len(EXTRA_INDEXES[table_name])} indexes")

    return len(typed_rows)


async def create_views(pool):
    """Create all PostgreSQL views in dependency order."""
    print("\n" + "=" * 60)
    print("CREATING VIEWS")
    print("=" * 60)

    for view_name in VIEW_ORDER:
        sql = VIEWS[view_name]
        try:
            async with pool.acquire() as conn:
                await conn.execute(sql)
            print(f"  [OK] {view_name}")
        except Exception as e:
            print(f"  [ERROR] {view_name}: {e}")
            raise


async def verify(pool):
    """Verify row counts in Lakebase tables."""
    print("\n" + "=" * 60)
    print("VERIFICATION")
    print("=" * 60)

    for table_name, _ in TABLES:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(f'SELECT COUNT(*) AS cnt FROM "{table_name}"')
            print(f"  {table_name:<30} {row['cnt']:>10,} rows")

    print("\n  Views:")
    for view_name in VIEW_ORDER:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(f'SELECT COUNT(*) AS cnt FROM "{view_name}"')
                print(f"  {view_name:<30} {row['cnt']:>10,} rows")
        except Exception as e:
            print(f"  {view_name:<30} ERROR: {e}")


async def main():
    import asyncpg

    print("=" * 60)
    print("Fund Operations Demo — Sync to Lakebase")
    print("=" * 60)

    host = os.environ.get("LAKEBASE_HOST")
    port = int(os.environ.get("LAKEBASE_PORT", "5432"))
    database = os.environ.get("LAKEBASE_DATABASE", "fund_ops_app")
    user = os.environ.get("LAKEBASE_USER")
    password = os.environ.get("LAKEBASE_PASSWORD")

    if not host or not user or not password:
        # Prefer the SDK (works headless inside a Databricks job via ambient auth);
        # fall back to the databricks CLI for local runs with a configured profile.
        try:
            print("\nLakebase credentials not in env, fetching via Databricks SDK (REST)...")
            from databricks.sdk import WorkspaceClient
            w = WorkspaceClient(profile=PROFILE) if PROFILE else WorkspaceClient()
            # Use the generic REST client so this works across SDK versions
            # (older serverless SDKs lack the typed `w.database` service).
            inst = w.api_client.do("GET", f"/api/2.0/database/instances/{INSTANCE_NAME}")
            host = host or inst["read_write_dns"]
            cred = w.api_client.do(
                "POST", "/api/2.0/database/credentials",
                body={"request_id": "sync", "instance_names": [INSTANCE_NAME]})
            password = password or cred["token"]
            if not user:
                user = w.current_user.me().user_name
            print(f"  Host: {host}\n  User: {user}\n  Token: {'*' * 20} (generated via SDK REST)")
        except Exception as sdk_err:
            print(f"  SDK path unavailable ({sdk_err}); falling back to databricks CLI...")
            result = subprocess.run(
                ["databricks", "database", "get-database-instance", INSTANCE_NAME,
                 "--profile", PROFILE, "--output", "json"],
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                print(f"ERROR: Could not get instance info: {result.stderr}")
                sys.exit(1)
            instance = json.loads(result.stdout)
            host = host or instance["read_write_dns"]
            print(f"  Host: {host}")

            result = subprocess.run(
                ["databricks", "database", "generate-database-credential",
                 "--json", json.dumps({"request_id": "sync", "instance_names": [INSTANCE_NAME]}),
                 "--profile", PROFILE, "--output", "json"],
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                print(f"ERROR: Could not generate credentials: {result.stderr}")
                sys.exit(1)
            creds = json.loads(result.stdout)
            password = password or creds["token"]

            if not user:
                result2 = subprocess.run(
                    ["databricks", "current-user", "me",
                     "--profile", PROFILE, "--output", "json"],
                    capture_output=True, text=True,
                )
                if result2.returncode == 0:
                    me = json.loads(result2.stdout)
                    user = me.get("userName", me.get("user_name", ""))
                if not user:
                    print("ERROR: Could not determine Databricks username")
                    sys.exit(1)
            print(f"  User: {user}\n  Token: {'*' * 20} (generated via CLI)")

    print(f"\n  Connecting to {host}:{port}/{database} ...")

    try:
        conn = await asyncpg.connect(
            host=host, port=port, database="postgres",
            user=user, password=password, ssl="require",
        )
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", database
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{database}"')
            print(f"  Created database: {database}")
        else:
            print(f"  Database {database} already exists")
        await conn.close()
    except Exception as e:
        print(f"  Note: Could not create database (may already exist): {e}")

    pool = await asyncpg.create_pool(
        host=host, port=port, database=database,
        user=user, password=password, ssl="require",
        min_size=2, max_size=5, command_timeout=120,
    )
    print("  Connection pool established")

    print("\n" + "=" * 60)
    print("SYNCING TABLES")
    print("=" * 60)

    total_rows = 0
    start = time.time()

    for table_name, pk_col in TABLES:
        rows = await sync_table(pool, table_name, pk_col)
        total_rows += rows

    elapsed = time.time() - start
    print(f"\n  Total: {total_rows:,} rows synced in {elapsed:.1f}s")

    await create_views(pool)
    await verify(pool)

    await pool.close()

    print("\n" + "=" * 60)
    print("SYNC COMPLETE")
    print(f"  Tables: {len(TABLES)}")
    print(f"  Views:  {len(VIEW_ORDER)}")
    print(f"  Rows:   {total_rows:,}")
    print(f"  Time:   {elapsed:.1f}s")
    print("=" * 60)


def _run_main():
    """Run main() whether or not an event loop is already running.

    As a Databricks notebook task the interpreter already has a running loop, so
    asyncio.run() would raise. Detect that and run on a separate thread.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(main())  # no loop running (local CLI / plain python)
        return
    # A loop is already running (notebook/job) — execute in a worker thread.
    import threading
    err: list = []
    def _worker():
        try:
            asyncio.run(main())
        except BaseException as e:  # noqa: BLE001 — surface in the parent
            err.append(e)
    t = threading.Thread(target=_worker)
    t.start()
    t.join()
    if err:
        raise err[0]


if __name__ == "__main__":
    _run_main()
