# Databricks notebook source
"""Nightly cleanup — bound the growth of the recon pipeline's APP-FACING output tables.

The 24/7 replay producer appends a fresh trading day into the raw stream tables every
day; the Lakeflow pipeline reconciles each day into recon_results (~240k rows/day). The
app's serving view + trade-detail already SCOPE to the latest trading day, so stale days
never show — but the tables still grow unbounded. This job prunes them.

WHAT IT PRUNES (safe on a LIVE pipeline):
  • <rtstream_schema>.recon_results   — 8 check rows per trade per day
  • <rtstream_schema>.remediations    — human remediation events

Both are consumed downstream ONLY via dlt.read() (BATCH), never dlt.readStream(), so a
DELETE does not turn them into a "non-append-only streaming source" (verified 2026-09-28:
a live DELETE succeeded with the pipeline RUNNING, no errors). The MVs simply recompute
off the smaller table on their next interval.

WHAT IT DOES NOT TOUCH:
  • stream_*_raw (book + 8 feeds) and book_seed / remediation_events_raw are readStream
    SOURCES — a DELETE on any of them fatally breaks the pipeline (non-append-only). They
    are never read directly by the app (the pipeline consumes them incrementally via its
    checkpoint), so old rows are a STORAGE concern only, handled by Delta VACUUM / the
    table's own retention, NOT by row deletion here. We deliberately leave them alone.

KEEP_DAYS: how many trailing trading days to retain in the pruned tables (default 1 =
keep only the current day, since that is all the app ever surfaces). Set to 2-3 if you
want a little history for ad-hoc queries. Anything strictly OLDER than the newest
KEEP_DAYS distinct dates is deleted.

Runs as a serverless Databricks Job, scheduled daily just after ET midnight (the producer
rolls to the new day at 00:00 ET, so ~00:15 ET leaves the fresh day intact and clears
yesterday). Idempotent — safe to run any time; if nothing is stale it deletes nothing.
"""
from pyspark.sql import SparkSession

spark = SparkSession.builder.getOrCreate()


def _param(name, default):
    try:
        v = dbutils.widgets.get(name)  # noqa: F821 (Databricks-injected)
        return v if v not in (None, "") else default
    except Exception:
        return default

# Config from job base_parameters (DAB-injected); generic defaults if absent.
CATALOG = _param("catalog", "")
RT = f"{CATALOG}.{_param('rtstream_schema', 'mo_recon_live')}"

# how many trailing trading days to keep (1 = only today, which is all the app shows)
try:
    KEEP_DAYS = int(_param("keep_days", "1"))
except (TypeError, ValueError):
    KEEP_DAYS = 1

# (table, timestamp column used to derive the trading day)
TARGETS = [
    (f"{RT}.recon_results", "trade_ts"),
    (f"{RT}.remediations", "remediated_ts"),
]
# The current trading day is anchored to recon_results (the producer writes it every
# day, so its max date IS "today"). Every table is pruned relative to THIS anchor — not
# its own distinct dates — so a sparse table like `remediations` (rows only on days a
# human remediated) still gets its stale rows cleared even when all it holds is old data.
ANCHOR_TABLE = f"{RT}.recon_results"
ANCHOR_TS = "trade_ts"


def _prune(table, ts_col, cutoff):
    """Delete rows with trading day strictly older than `cutoff` (the oldest day to KEEP).
    No-op if nothing is older. Anchored to the pipeline's real 'today', so it works even
    for tables whose only rows are stale."""
    before = spark.sql(f"SELECT count(*) c FROM {table}").collect()[0][0]
    if before == 0:
        print(f"[cleanup] {table}: empty — nothing to prune")
        return
    spark.sql(f"DELETE FROM {table} WHERE to_date({ts_col}) < DATE'{cutoff}'")
    after = spark.sql(f"SELECT count(*) c FROM {table}").collect()[0][0]
    print(f"[cleanup] {table}: kept days >= {cutoff}; deleted {before - after:,} of {before:,} rows")
    # reclaim storage from the tombstoned files
    try:
        spark.sql(f"VACUUM {table} RETAIN 168 HOURS")   # 7d safety window (default)
    except Exception as e:
        print(f"[cleanup] VACUUM {table} skipped (non-fatal): {e}")


# Anchor: the newest trading day the pipeline has produced. cutoff = oldest day to KEEP
# = anchor - (KEEP_DAYS - 1). Everything strictly older than cutoff is deleted.
_anchor = spark.sql(f"SELECT max(to_date({ANCHOR_TS})) d FROM {ANCHOR_TABLE}").collect()[0][0]
if _anchor is None:
    print(f"[cleanup] {ANCHOR_TABLE} has no dated rows — aborting (nothing to anchor to)")
else:
    cutoff = spark.sql(
        f"SELECT date_sub(DATE'{_anchor}', {KEEP_DAYS - 1}) d").collect()[0][0]
    print(f"[cleanup] anchor day = {_anchor} (from {ANCHOR_TABLE}); keep={KEEP_DAYS}; "
          f"deleting rows older than {cutoff}")
    for tbl, col in TARGETS:
        try:
            _prune(tbl, col, cutoff)
        except Exception as e:
            # never let one table's failure abort the rest
            print(f"[cleanup] ERROR pruning {tbl} (non-fatal): {e}")

print("[cleanup] done")
