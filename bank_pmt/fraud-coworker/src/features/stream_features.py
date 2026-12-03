"""Job task: F4 real-time card features (prd_f4.md FR-F4-3, FR-F4-6) into the Lakebase online store.

Spark Real-Time Mode on DBR 19.9 classic (Photon off, fixed size, realTimeMode conf on the
cluster), the native `format("postgresql")` sink, upsert on pan_record_id. The trigger is
`trigger(realTime=...)` only; no processingTime, availableNow or once trigger exists in F4 (Q-F4-3).

- Source: the Rate source until the Confluent keys land (R-F4-1), labeled on screen
  "Simulated stream (Rate source)". Rate rows key reserved negative pan_record_ids (-1 to
  -cards), so a simulated stream never overwrites a real card's serving features. The
  mechanism is live, the data is simulated, and every row carries feature_source = 'rtm'.
- Columns: every NOT NULL column of features.card_features (Postgres checks NOT NULL before
  ON CONFLICT). The stream updates the velocity and recency fields (STREAM_FIELDS); the 30-day,
  7-day and time zone fields are batch-only, so Rate rows carry definitions.DEFAULTS for them.
- Timestamps: feature_ts and last_txn_ts are the event time. ingested_ts is never sent: the
  server stamps it in a row trigger (stream_online_store.sql), which T6 reads.

Expressions are kept as SQL strings so the column contract is checked offline (no local Spark).
"""
import sys
import time
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import config  # noqa: E402
from src.features import definitions as D  # noqa: E402
from src.features.online_writer import CARD_TABLE, RtmWriter  # noqa: E402

DATABASE = "fraud_online"
BRANCH = "production"
FEATURE_SOURCE = RtmWriter.feature_source
SOURCE_LABELS = {"rate": "Simulated stream (Rate source)", "kafka": "Real-time stream (Kafka)"}
STREAM_FIELDS = ["txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "distinct_mcc_24h",
                 "seconds_since_last_txn"]
BATCH_ONLY = [c for c in D.CARD_STATE if c not in STREAM_FIELDS]
# features.card_features columns the sink writes, in DDL order (online_store.sql). ingested_ts is not one.
SINK_COLUMNS = ["pan_record_id", *D.CARD_STATE, "last_txn_ts", "feature_ts", "feature_source"]
SQL_TYPES = {"int": "INT", "float": "DOUBLE"}
COLUMN_TYPES = {"pan_record_id": "BIGINT", "tz_offset_h": "INT", "last_txn_ts": "TIMESTAMP", "feature_ts": "TIMESTAMP",
                "feature_source": "STRING", **{n: SQL_TYPES[t] for n, t in D.FEATURES if n in D.CARD_STATE}}

BATCH_DURATION = "5 minutes"  # RTM long-running batch (checkpoint interval), not a fire interval
BATCH_DURATION_S = 300
SINK_BATCH_INTERVAL = "100 milliseconds"  # long-form units only; "100 ms" is rejected by the sink
RATE_ROWS_PER_SECOND = 1000  # NFR-F4-3
RATE_CARDS = 10_000
RATE_PARTITIONS = 4
SINK_DELAY_S = 2.0  # T6 plant sink_delay


def rate_event_exprs(cards):
    """Rate (timestamp, value) to the streaming message schema (prd_f4.md Data model), in two
    projections. Card k (value mod cards) is pan_record_id -(k + 1). Velocity values are
    simulated but consistent: 10m <= 1h <= 24h counts, distinct MCC <= 24h count."""
    h = lambda salt, mod: f"pmod(hash(value, {salt}), {mod})"  # noqa: E731
    first = [
        f"-(1 + value % {int(cards)}) AS pan_record_id",
        "-(1 + value) AS authorization_id",
        "timestamp AS event_ts",
        f"CAST({h(1, 3)} AS INT) AS c10m",
        f"CAST({h(2, 5)} AS INT) AS c1h",
        f"CAST({h(3, 20)} AS INT) AS c24h",
        f"20.0 + {h(4, 8000)} / 100.0 AS avg_ticket",
        f"CAST(1 + {h(5, 6)} AS INT) AS mcc",
        f"CAST({h(6, 86400)} AS DOUBLE) AS since_last",
    ]
    second = [
        "pan_record_id", "authorization_id", "event_ts",
        "c10m AS txn_count_10m",
        "c10m + c1h AS txn_count_1h",
        "c10m + c1h + c24h AS txn_count_24h",
        "round((c10m + c1h + c24h) * avg_ticket, 2) AS amount_sum_24h",
        "least(c10m + c1h + c24h, mcc) AS distinct_mcc_24h",
        "since_last AS seconds_since_last_txn",
    ]
    return first, second


def card_row_exprs(event_ts="event_ts"):
    """Event rows to features.card_features rows (SINK_COLUMNS, DDL types). `event_ts` names the
    column feature_ts is taken from (the T6 plant passes the held event time)."""
    exprs = ["CAST(pan_record_id AS BIGINT) AS pan_record_id"]
    for column in D.CARD_STATE:
        source = column if column in STREAM_FIELDS else repr(D.DEFAULTS[column])
        exprs.append(f"CAST({source} AS {COLUMN_TYPES[column]}) AS {column}")
    exprs += ["CAST(event_ts AS TIMESTAMP) AS last_txn_ts", f"CAST({event_ts} AS TIMESTAMP) AS feature_ts",
              f"'{FEATURE_SOURCE}' AS feature_source"]
    return exprs


def hold_until(event_ts, delay_s, now=time.time, sleep=time.sleep):
    """T6 plant sink_delay: hold a row until delay_s after its event time, then pass it to the
    sink unchanged. A deadline, not a fixed sleep, so the delay does not accumulate over rows."""
    wait = event_ts.timestamp() + delay_s - now()
    if wait > 0:
        sleep(wait)
    return event_ts


def sink_options(lakebase_project, checkpoint, database=DATABASE):
    """Native postgresql sink options (explicit endpoint form, query runner identity, no secret)."""
    return {
        "endpoint": f"{lakebase_project}.{BRANCH}",
        "database": database,
        "dbtable": CARD_TABLE,
        "upsertkey": "pan_record_id",
        "batchinterval": SINK_BATCH_INTERVAL,
        "checkpointLocation": checkpoint,
    }


def checkpoint_path(catalog, name):
    return f"/Volumes/{catalog}/fraud_ops/scratch/rtm/{name}"


def rate_cards_frame(spark, rows_per_second=RATE_ROWS_PER_SECOND, cards=RATE_CARDS, partitions=RATE_PARTITIONS,
                     plant_delay_s=None):
    """Streaming DataFrame of card_features rows from the Rate source."""
    first, second = rate_event_exprs(cards)
    events = (spark.readStream.format("rate").option("rowsPerSecond", int(rows_per_second))
              .option("numPartitions", int(partitions)).load().selectExpr(*first).selectExpr(*second))
    if plant_delay_s is None:
        return events.selectExpr(*card_row_exprs())
    from pyspark.sql import functions as F
    held = F.udf(lambda ts: hold_until(ts, plant_delay_s), "timestamp").asNondeterministic()
    return events.withColumn("held_ts", held("event_ts")).selectExpr(*card_row_exprs("held_ts"))


def start(frame, options, batch_duration=BATCH_DURATION, name="stream_features"):
    """Start the RTM upsert. Real-Time Mode needs outputMode update."""
    writer = frame.writeStream.format("postgresql").outputMode("update").queryName(name)
    for key, value in options.items():
        writer = writer.option(key, value)
    return writer.trigger(realTime=batch_duration).start()


def real_time_evidence(progress, batch_duration_s, plan=None):
    """Whether a completed batch's progress shows Real-Time Mode ran. RTM runs one long batch for
    the whole batch duration (gate 0, DBR 19.9: addBatch 62.5 s in a 1 minute batch); a
    micro-batch trigger shows many short batches. The physical plan is checked when the session
    exposes it (classic, not Spark Connect): its scan must not be MicroBatchScan."""
    progress = progress or {}
    rows = int(progress.get("numInputRows") or 0)
    add_batch_ms = float((progress.get("durationMs") or {}).get("addBatch") or 0)
    plan_checked = bool(plan) and plan != "unavailable"
    reasons = []
    if rows <= 0:
        reasons.append("no input rows in the batch")
    if add_batch_ms < 0.8 * batch_duration_s * 1000:
        reasons.append(f"addBatch {add_batch_ms:.0f} ms is under 80% of the {batch_duration_s:.0f} s real-time batch")
    if plan_checked and "MicroBatchScan" in plan:
        reasons.append("physical plan is MicroBatchScan")
    return {"num_input_rows": rows, "add_batch_ms": add_batch_ms, "plan_checked": plan_checked,
            "real_time_scan": plan_checked and ("RealTimeStreamScan" in plan or "RealTimeScanExec" in plan),
            "latencies": progress.get("latencies"), "reasons": reasons, "pass": not reasons}


def physical_plan(query):
    try:
        return query._jq.lastExecution().executedPlan().toString()
    except Exception:  # Spark Connect has no JVM handle
        return "unavailable"


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default=DATABASE)
    ap.add_argument("--source", choices=sorted(SOURCE_LABELS), default="rate")
    ap.add_argument("--rows-per-second", type=int, default=RATE_ROWS_PER_SECOND)
    ap.add_argument("--cards", type=int, default=RATE_CARDS)
    ap.add_argument("--max-minutes", type=float, default=30.0, help="stops the stream after this long (cost)")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    if args.source == "kafka":
        raise SystemExit("Kafka source needs the Confluent keys (Q-F4-1) and the batch-field join for real "
                         "cards; F4 runs on the Rate source until then (R-F4-1).")
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    frame = rate_cards_frame(spark, args.rows_per_second, args.cards)
    options = sink_options(args.lakebase_project, checkpoint_path(catalog, f"stream_features_{int(time.time())}"),
                           args.lakebase_database)
    print(f"STREAM_FEATURES source={args.source} label={SOURCE_LABELS[args.source]!r} -> {CARD_TABLE}")
    query = start(frame, options)
    query.awaitTermination(args.max_minutes * 60)
    if query.isActive:
        query.stop()
    if query.exception():
        raise SystemExit(f"stream failed: {query.exception()}")


if __name__ == "__main__":
    main()
