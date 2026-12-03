"""
Load the generated Meridian parquet tables into Unity Catalog on the target workspace.

Runs entirely over the Databricks SQL warehouse via the SQL connector, so it needs no
cluster. Creates the catalog + schema, then for each parquet table:
  * infers a typed schema,
  * CREATE OR REPLACE TABLE,
  * bulk-inserts rows in batches.

Prereqs: a metastore grant with CREATE CATALOG (FEVM external_data_source use case) OR an
existing catalog/schema you own. Configurable via env / CLI flags.

Usage:
  .venv/bin/python src/load_to_uc.py \
      --profile <your-profile> --warehouse <your-warehouse-id> \
      --catalog <catalog> --schema <schema>
"""
from __future__ import annotations
import os
import sys
import glob
import argparse
import configparser
import pandas as pd
from databricks import sql as dbsql

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, "..", "data", "output")

# Column type overrides where inference isn't enough (dates, ids, money).
MONEY_COLS = {"amount_usd", "comp_usd", "aum_usd", "allocated_amount_usd", "driver_value",
              "budget_amount_usd", "plan_aum_usd", "annual_comp_usd", "usage_qty",
              "committed_usd", "forecast_usd", "potential_savings_usd", "revenue_enabled_usd",
              "annual_savings_usd", "mgmt_fee_usd", "perf_fee_usd", "net_interest_usd",
              "revenue_usd", "plan_usd", "reforecast_usd", "actual_usd", "opex_usd",
              "avg_aum_usd", "impact_usd", "delta_usd",
              "gross_inflow_usd", "gross_outflow_usd", "net_flow_usd"}
INT_COLS = {"headcount", "fee_bps", "net_interest_bps", "line_order", "fiscal_year", "payout_pct"}
DATE_COLS = {"start_date", "end_date"}
BOOL_COLS = {"ai_flag", "revenue_generating"}
DOUBLE_COLS = {"cost_intensity", "benchmark_value", "bps_impact", "value", "prior_value",
               "impact_bps", "perf_fee_rate", "aum_delta_pct", "perf_fee_mult_pct",
               "cost_delta_pct", "expense_ratio_bps", "var_vs_plan_pct",
               "current_value", "base_target", "downside_target", "upside_target",
               "amount_musd",
               # investor-day trajectory (yearly series)
               "aum_b", "alts_aum_b", "liquid_aum_b", "private_aum_b", "alts_share_pct",
               "mgmt_fee_b", "perf_fee_b", "net_interest_b", "total_revenue_b", "net_flow_b",
               "organic_growth_pct", "effective_fee_bps", "operating_margin_pct", "dividends_b",
               "buybacks_b", "capital_return_b", "dividend_per_share"}


def sql_type(col: str, dtype) -> str:
    if col in MONEY_COLS:
        return "DECIMAL(20,2)" if col != "usage_qty" else "DECIMAL(20,4)"
    if col in INT_COLS:
        return "INT"
    if col in DATE_COLS:
        return "DATE"
    if col in BOOL_COLS:
        return "BOOLEAN"
    if col in DOUBLE_COLS:
        return "DOUBLE"
    return "STRING"


def resolve_host_token(profile: str):
    cfg = configparser.ConfigParser()
    cfg.read(os.path.expanduser("~/.databrickscfg"))
    host = cfg[profile]["host"].replace("https://", "").rstrip("/")
    # OAuth: let the connector use the CLI credential via the databricks-sdk auth
    return host


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="meridian")
    ap.add_argument("--warehouse", required=True, help="SQL warehouse id")
    ap.add_argument("--catalog", default="wam_altinv")
    ap.add_argument("--schema", default="meridian_fpa_buy_side")
    ap.add_argument("--managed-location", default=None,
                    help="S3 managed location if catalog needs one")
    ap.add_argument("--skip-catalog", action="store_true",
                    help="Skip catalog creation (use when it already exists)")
    args = ap.parse_args()

    host = resolve_host_token(args.profile)
    http_path = f"/sql/1.0/warehouses/{args.warehouse}"

    # OAuth via CLI: the connector picks up the profile through the SDK's unified auth.
    from databricks.sdk.core import Config
    cfg = Config(profile=args.profile)

    conn = dbsql.connect(server_hostname=host, http_path=http_path,
                         credentials_provider=lambda: cfg.authenticate)
    cur = conn.cursor()

    def run(q):
        print("  SQL:", q[:120].replace("\n", " "))
        cur.execute(q)

    # 1) catalog + schema (catalog may already exist / be un-creatable without metastore perms)
    if not args.skip_catalog:
        try:
            if args.managed_location:
                run(f"CREATE CATALOG IF NOT EXISTS {args.catalog} "
                    f"MANAGED LOCATION '{args.managed_location}' "
                    f"COMMENT 'Meridian Capital FP&A demo — synthetic, no PII'")
            else:
                run(f"CREATE CATALOG IF NOT EXISTS {args.catalog} "
                    f"COMMENT 'Meridian Capital FP&A demo — synthetic, no PII'")
        except Exception as e:
            print(f"  (catalog create skipped: {e})")
    run(f"CREATE SCHEMA IF NOT EXISTS {args.catalog}.{args.schema} "
        f"COMMENT 'Core FP&A facts and dimensions'")

    # 2) tables
    files = sorted(glob.glob(os.path.join(OUT, "*.parquet")))
    for path in files:
        name = os.path.splitext(os.path.basename(path))[0]
        df = pd.read_parquet(path)
        fq = f"{args.catalog}.{args.schema}.{name}"
        cols = ", ".join(f"`{c}` {sql_type(c, df[c].dtype)}" for c in df.columns)
        run(f"CREATE OR REPLACE TABLE {fq} ({cols})")

        # batch insert
        coltypes = {c: sql_type(c, df[c].dtype) for c in df.columns}

        def lit(v, t):
            if pd.isna(v) if not isinstance(v, (list, dict)) else v is None:
                return "NULL"
            if t == "BOOLEAN":
                return "true" if bool(v) else "false"
            if t.startswith("DECIMAL") or t in ("INT", "DOUBLE"):
                return str(v)
            s = str(v).replace("'", "''")
            if t == "DATE":
                return f"DATE'{s}'"
            return f"'{s}'"

        rows = df.values.tolist()
        collist = list(df.columns)
        BATCH = 500
        for i in range(0, len(rows), BATCH):
            chunk = rows[i:i + BATCH]
            values = ", ".join(
                "(" + ", ".join(lit(r[j], coltypes[collist[j]]) for j in range(len(collist))) + ")"
                for r in chunk
            )
            cur.execute(f"INSERT INTO {fq} ({', '.join('`'+c+'`' for c in collist)}) VALUES {values}")
        print(f"  loaded {fq}: {len(df):,} rows")

    cur.close()
    conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
