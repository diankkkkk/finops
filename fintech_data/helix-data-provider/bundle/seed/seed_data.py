"""
Seed the Helix demo's 17 base tables into the flat schema
`<catalog>.<schema>` from the parquet committed in `bundle/seed/data/`.

This makes the repo self-sufficient: a fresh deploy to ANY workspace is
`git clone` → `scripts/setup.sh`, with no dependency on any other workspace.

Pipeline (pure SQL warehouse + `databricks fs cp` — no Spark cluster):
  1. CREATE VOLUME IF NOT EXISTS <catalog>.<schema>.seed
  2. fs cp bundle/seed/data/<table>.parquet -> /Volumes/<catalog>/<schema>/seed/
  3. CREATE OR REPLACE TABLE <catalog>.<schema>.<table>
       AS SELECT * EXCEPT(_rescued_col) FROM read_files(<parquet>, ...)

Excluded (recreated elsewhere in scripts/setup.sh): the 6 `metrics` VIEWS
(docs/bundle/metric-views.sql) and `analyst_reports_idx` (the Vector Search
index, built by vector_search.py).

Config via env / flags (all required; scripts/setup.sh passes them from helix.config.env):
  --profile      Databricks CLI profile
  --warehouse    SQL warehouse id
  HELIX_SEED_CATALOG / HELIX_SEED_SCHEMA

Usage:
    python bundle/seed/seed_data.py [--profile P] [--warehouse W]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

DATA_DIR = Path(__file__).parent / "data"

# 17 base tables seeded from bundle/seed/data/<table>.parquet. Excludes the
# metrics views and analyst_reports_idx (the VS index).
TABLES: list[str] = [
    "bond_etf_prices_daily",
    "bond_etf_universe",
    "fred_series",
    "corporate_actions",
    "earnings_calendar",
    "equity_prices_daily",
    "equity_universe",
    "equity_universe_enriched",
    "news_events",
    "bank_financials_quarterly",
    "bank_universe",
    "macro_scenarios",
    "analyst_reports",
    "report_ticker_mentions",
    "audit_events",
    "persona_portfolios",
    "persona_watchlists",
]


def sql(w: WorkspaceClient, warehouse: str, stmt: str, timeout: str = "50s"):
    r = w.statement_execution.execute_statement(
        warehouse_id=warehouse, statement=stmt, wait_timeout=timeout
    )
    state = r.status.state if r.status else None
    while state in (StatementState.RUNNING, StatementState.PENDING):
        r = w.statement_execution.get_statement(r.statement_id)
        state = r.status.state if r.status else None
    if state != StatementState.SUCCEEDED:
        msg = r.status.error.message if r.status and r.status.error else "unknown"
        raise RuntimeError(f"SQL failed ({state}): {msg}\n  stmt: {stmt[:160]}")
    return r


def fs_cp(src: str, dst: str, profile: str) -> None:
    subprocess.run(
        ["databricks", "fs", "cp", "--overwrite", src, dst, "--profile", profile],
        check=True,
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    seed_vol = f"/Volumes/{catalog}/{schema}/seed"

    missing = [t for t in TABLES if not (DATA_DIR / f"{t}.parquet").exists()]
    if missing:
        print(f"[seed] ✗ missing parquet in {DATA_DIR}: {missing}")
        return 1

    w = WorkspaceClient(profile=args.profile)

    print(f"[seed] ensuring volume {catalog}.{schema}.seed")
    sql(w, args.warehouse, f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.seed")

    print(f"[seed] uploading {len(TABLES)} parquet files -> {seed_vol}")
    for t in TABLES:
        fs_cp(str(DATA_DIR / f"{t}.parquet"), f"dbfs:{seed_vol}/{t}.parquet", args.profile)

    failed = 0
    for t in TABLES:
        src = f"{seed_vol}/{t}.parquet"
        fq = f"{catalog}.{schema}.{t}"
        print(f"[seed] {fq} <- {src}")
        try:
            # `rescuedDataColumn => '_rescued_col'` renames read_files' reserved
            # rescue column so it doesn't collide with tables that already carry
            # a `_rescued_data` column (Auto Loader artifact); we then drop the
            # (always all-null) rescue column.
            sql(
                w, args.warehouse,
                f"CREATE OR REPLACE TABLE {fq} AS "
                f"SELECT * EXCEPT(_rescued_col) FROM read_files('{src}', "
                f"format => 'parquet', rescuedDataColumn => '_rescued_col')",
            )
        except Exception as e:
            print(f"  ✗ {e}")
            failed += 1

    print("[seed] row counts:")
    for t in TABLES:
        fq = f"{catalog}.{schema}.{t}"
        r = w.statement_execution.execute_statement(
            warehouse_id=args.warehouse, statement=f"SELECT COUNT(*) FROM {fq}", wait_timeout="30s"
        )
        n = r.result.data_array[0][0] if r.result and r.result.data_array else "?"
        print(f"  {fq:60s} {n}")

    if failed:
        print(f"[seed] {failed} table(s) FAILED")
        return 1
    print("[seed] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
