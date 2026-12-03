#!/usr/bin/env bash
# Idempotent rebuild of the fi-research demo data foundation.
#
# Self-contained: creates the UC schema + volumes, fetches external data and
# uploads it into those volumes, builds the layered SQL generators (D1->D10)
# via run_sql.py, then runs the 105-assertion story-check gate. Every step is
# IF NOT EXISTS / CREATE OR REPLACE / --overwrite, so this is safe to re-run.
#
# Target workspace/catalog/schema come from data/config.py (override with FI_*
# env vars: FI_CATALOG, FI_SCHEMA, FI_WAREHOUSE_ID, FI_PROFILE, FI_DEMO_AS_OF,
# FI_START_DATE). The schema + volumes mirror resources/uc.yml, so this script
# no longer requires a prior `databricks bundle deploy`; only the catalog must
# already exist.
set -euo pipefail
cd "$(dirname "$0")"

# Resolved namespace values for the volume uploads (mirror data/config.py).
PROFILE=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.PROFILE)")
VOL=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.VOL)")

echo "==> [1/5] Bootstrapping UC schema + volumes"
python3 data/run_sql.py data/sql/d0_bootstrap.sql

echo "==> [2/5] Fetching external data (local data/out)"
python3 data/fetch_fred.py
python3 data/fetch_fomc.py
python3 data/fetch_edgar.py            # ~30 min — real SEC EDGAR filings
python3 data/gen_synthetic_ba_docs.py

echo "==> [3/5] Uploading fetched data to UC volumes"
# CSV metadata -> staging volume (SQL reads {{vol}}/staging/*.csv).
for csv in macro fomc_meta edgar_meta synth_meta; do
  databricks fs cp "data/out/$csv.csv" "dbfs:$VOL/staging/$csv.csv" \
    -p "$PROFILE" --overwrite
done
# Document text -> filings volume (uc_path values resolve here; SQL reads
# {{vol}}/filings/fomc/ and {{vol}}/filings/edgar/ recursively).
databricks fs cp data/out/fomc  "dbfs:$VOL/filings/fomc"  -p "$PROFILE" -r --overwrite
databricks fs cp data/out/edgar "dbfs:$VOL/filings/edgar" -p "$PROFILE" -r --overwrite

echo "==> [4/5] Building SQL layers D1->D10"
for f in \
  d1_dim_issuer d1_dim_bond d1_dim_date d1_dim_strategy_benchmark \
  d2_bronze_macro_daily d2_bronze_fomc \
  d3_silver_issuer_spread_daily d3_bronze_fundamentals_quarterly \
  d3_rating_actions_case_studies d3_supporting \
  d4_bronze_documents \
  d5_extracted_sentiment d5_events_agreement_features \
  d6_factor_model d6_watchlist_backtest \
  d7_experiments \
  d8_strategy_book d8_metrics_drift \
  d9_inputs d9_optimizer \
  d10_narrative d10_alerts_citations; do
  echo "    -> $f"
  python3 data/run_sql.py "data/sql/$f.sql"
done

echo "==> [4b/5] Building Master Plan 2.0/3.0 alt-data layers (p3 signals + p4 raw feeds)"
for f in p3_altdata p4_altfeeds; do
  echo "    -> $f"
  python3 data/run_sql.py "data/sql/$f.sql"
done

echo "==> [5/5] Running story-check gate (expect 105/105 PASS)"
bash data/run_all_checks.sh

echo "✅ setup complete"
