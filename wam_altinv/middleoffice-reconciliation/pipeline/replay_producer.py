# Databricks notebook source
"""Real-time 24/7 trade-feed producer — the stream matches the CURRENT ET wall clock.

Instead of replaying a fixed 09:00→20:00 day at an accelerated rate, this maps the
book onto a 24-HOUR trading day and streams it at 1× real-time pegged to the actual
America/New_York clock. So opening the app at 11:03 ET shows the book filled to
11:03 today, trickling in live at genuine pace; at ET midnight the day rolls over.

Model:
  • The 30k-trade book (originally 09:00–20:00) is REMAPPED so each trade's
    time-of-day is stretched across 00:00–24:00 → ~21 trades/min, a calm global-desk
    pace that never goes dark (24/7 book, fits a macro/FX multi-strat).
  • Every trade + its 8 feeds carry a `sod` (second-of-day, 0..86399). Each real
    second the daemon computes the current ET second-of-day and appends every row
    whose sod falls in (last_sod, now_sod], stamped trade_date = today's ET date.
  • Feeds keep their affirmation lags (sod + lag), so the book leads and feeds affirm
    over the following minutes exactly as before — the stream-stream joins are intact.
  • MIDNIGHT ROLLOVER: at ET 00:00 the daemon re-stamps to the new date and restarts
    from sod=0. The app's live view filters trade_date = current ET date, so
    yesterday's rows drop from view instantly (no destructive truncate of a streaming
    source — that fatally breaks the pipeline; storage cleanup is a separate job).

Runs forever as a Databricks Job (serverless). Restart = it re-derives "now" from
the ET clock and resumes; it never needs a fixed start.
"""
import time
from datetime import datetime
import zoneinfo
from pyspark.sql import functions as F, SparkSession

spark = SparkSession.builder.getOrCreate()

# Config from job base_parameters (DAB-injected) so this runs in any workspace/catalog;
# falls back to the bundle's generic defaults when a param isn't supplied.
def _param(name, default):
    try:
        v = dbutils.widgets.get(name)  # noqa: F821 (Databricks-injected)
        return v if v not in (None, "") else default
    except Exception:
        return default

CATALOG = _param("catalog", "")
SS = f"{CATALOG}.{_param('stream_schema', 'mo_recon_stream')}"
RT = f"{CATALOG}.{_param('rt_schema', 'mo_recon_history')}"
ET = zoneinfo.ZoneInfo("America/New_York")

DAY_SECONDS = 86400
# original book window (source time-of-day span) → remapped onto the full 24h day
SRC_OPEN_SOD = 9 * 3600            # 09:00:00 in the source data
SRC_CLOSE_SOD = 20 * 3600          # 20:00:00 in the source data
SRC_SPAN = SRC_CLOSE_SOD - SRC_OPEN_SOD   # 11h

TICK_SECONDS = 1.0                 # real seconds between appends (1× real-time)

# per-feed affirmation lag (seconds after trade_ts the feed row "arrives")
FEED_LAG = {
    "nyfix": 45, "accounting": 120, "settlement": 600, "custodian": 900,
    "nostro": 720, "margin": 300, "valuation": 180, "reg": 1200,
}
FEEDS = {
    "nyfix":      (f"{RT}.src_nyfix_matching",      f"{SS}.stream_nyfix_raw"),
    "accounting": (f"{RT}.src_accounting",          f"{SS}.stream_accounting_raw"),
    "settlement": (f"{RT}.src_settlement",          f"{SS}.stream_settlement_raw"),
    "custodian":  (f"{RT}.src_custodian_positions", f"{SS}.stream_custodian_raw"),
    "nostro":     (f"{RT}.src_nostro_cash",         f"{SS}.stream_nostro_raw"),
    "margin":     (f"{RT}.src_margin_collateral",   f"{SS}.stream_margin_raw"),
    "valuation":  (f"{RT}.src_valuation_pnl",       f"{SS}.stream_valuation_raw"),
    "reg":        (f"{RT}.src_reg_reporting",       f"{SS}.stream_reg_raw"),
}

# scratch staging tables: the book + feeds with a `sod` (0..86399) instead of a
# fixed date. Each real day the daemon overlays these onto TODAY's ET date.
STG = f"{SS}._rt_stg"


def _et_now():
    return datetime.now(ET)


def _sod(dt):
    return dt.hour * 3600 + dt.minute * 60 + dt.second


def build_staging():
    """Remap the book's time-of-day from the 09:00–20:00 window onto the full 24h day
    and materialize book + feed staging tables keyed by `sod`. Idempotent — safe to
    rebuild on each daemon start (overwrites)."""
    book = spark.table(f"{SS}.book_seed")
    # source second-of-day → stretched onto 0..86399
    src_sod = (F.hour("trade_ts") * 3600 + F.minute("trade_ts") * 60 + F.second("trade_ts"))
    remapped_sod = (((src_sod - F.lit(SRC_OPEN_SOD)) / F.lit(SRC_SPAN)) * F.lit(DAY_SECONDS)) \
        .cast("int")
    # clamp to [0, DAY_SECONDS-1]
    sod_col = F.greatest(F.least(remapped_sod, F.lit(DAY_SECONDS - 1)), F.lit(0)).alias("sod")

    book_stg = f"{STG}_book"
    (book.withColumn("sod", sod_col)
         .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(book_stg))

    # feeds: join the book's sod, add the affirmation lag (wraps within the day)
    book_sod = spark.table(book_stg).select("trade_id", "sod")
    for name, (src, _) in FEEDS.items():
        stg = f"{STG}_{name}"
        (spark.table(src).join(book_sod, "trade_id")
             .withColumn("sod", ((F.col("sod") + F.lit(FEED_LAG[name])) % F.lit(DAY_SECONDS)).cast("int"))
             .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(stg))
    for t in [book_stg] + [f"{STG}_{n}" for n in FEEDS]:
        try: spark.sql(f"OPTIMIZE {t} ZORDER BY (sod)")
        except Exception: pass


def _table_exists(fq):
    try:
        spark.sql(f"DESCRIBE TABLE {fq}")
        return True
    except Exception:
        return False


def _wait_for_inputs(poll_s=30):
    """On a fresh deployment the continuous job starts before bootstrap has loaded the
    seed tables. Wait for them instead of failing (a failed continuous run backs off)."""
    needed = [f"{SS}.book_seed"] + [src for src, _ in FEEDS.values()]
    while True:
        missing = [t for t in needed if not _table_exists(t)]
        if not missing:
            return
        print(f"[rt-producer] waiting for seed tables: {missing[:3]}{'...' if len(missing) > 3 else ''}")
        time.sleep(poll_s)


def _last_written_sod(raw, trade_date):
    """Highest second-of-day already appended to `raw` for `trade_date`, or -1.
    Restarts resume from here, PER TABLE, so a run that died mid-tick (some tables
    written, others not) never duplicates or skips a slice."""
    if not _table_exists(raw):
        return -1
    try:
        r = spark.sql(f"""
            SELECT max(unix_timestamp(event_ts) - unix_timestamp(to_timestamp('{trade_date}'))) AS s
            FROM {raw} WHERE trade_date = '{trade_date}'""").collect()
        v = r[0]["s"] if r else None
        return int(v) if v is not None else -1
    except Exception:
        return -1


def main():
    from concurrent.futures import ThreadPoolExecutor
    try: spark.conf.set("spark.scheduler.mode", "FAIR")
    except Exception: pass

    _wait_for_inputs()
    build_staging()
    targets = {"book": (f"{STG}_book", f"{SS}.stream_book_raw")}
    for n, (_, raw) in FEEDS.items():
        targets[n] = (f"{STG}_{n}", raw)

    def _append(stg, raw, lo, hi, trade_date):
        # rows whose sod is in (lo, hi] → stamp today's ET date onto event_ts + trade_date
        part = (spark.table(stg).filter((F.col("sod") > lo) & (F.col("sod") <= hi))
                .withColumn("trade_date", F.lit(trade_date))
                .withColumn("event_ts", F.expr(
                    f"to_timestamp('{trade_date}') + make_interval(0,0,0,0,0,0, sod)"))
                .drop("sod"))
        if part.take(1):
            part.write.mode("append").option("mergeSchema", "true").saveAsTable(raw)

    pool = ThreadPoolExecutor(max_workers=len(targets))
    cur_date = _et_now().strftime("%Y-%m-%d")
    # RESUME: each table continues from the last second it already holds for today
    # (-1 on a new day), so a restart backfills only the gap, never duplicates.
    last = {n: _last_written_sod(raw, cur_date) for n, (_, raw) in targets.items()}
    print(f"[rt-producer] start ET={_et_now():%Y-%m-%d %H:%M:%S} resume_from={min(last.values())}")

    while True:
        now = _et_now()
        d = now.strftime("%Y-%m-%d")
        if d != cur_date:
            # ET midnight rollover → new date, every table restarts from sod 0. The live
            # view scopes to the newest trading day, so yesterday drops from the app.
            print(f"[rt-producer] ET midnight rollover → {d}")
            cur_date = d
            last = {n: -1 for n in targets}
        now_sod = _sod(now)
        jobs = {n: pool.submit(_append, stg, raw, last[n], now_sod, cur_date)
                for n, (stg, raw) in targets.items() if now_sod > last[n]}
        for n, j in jobs.items():
            j.result()
            last[n] = now_sod
        time.sleep(TICK_SECONDS)


# Run unconditionally — as a Databricks notebook task there is no __main__ guard.
main()
