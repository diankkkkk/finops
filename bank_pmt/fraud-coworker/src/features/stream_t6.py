"""Job task: gate T6, feature freshness (prd_f4.md FR-F4-5, FR-F4-8, NFR-F4-2, NFR-F4-3).

Runs the F4 stream (Rate source until the Confluent keys land) for the replay window, then
measures, for each simulated card's final row, ingested_ts (Lakebase server clock, stamped by
the stream_online_store.sql trigger) minus its event time.

Clock offset (Genie A3). The event time comes from the stream job's clock and ingested_ts from
the Lakebase server, so the offset is measured, not assumed. Every PROBE_INTERVAL_S the driver
sends `SELECT clock_timestamp()` and records offset = server time minus the midpoint of the
send and receive times (half the round trip), plus the round trip. Each row is corrected with
the latest probe at or before its event time (the first probe for earlier rows):
    latency = ingested_ts - (event_ts + offset)
If the offset moves more than MAX_OFFSET_DRIFT_MS over the run, T6 fails as unmeasurable, not
as slow. The Rate source stamps rows from the driver-scheduled stream start, so the driver
clock is the event clock; executor clocks only matter through NTP, which the drift check bounds.

Pass: at least MIN_SAMPLES rows, the offset measurable, p95 under P95_LIMIT_MS. The bootstrap
95% interval of p95 is recorded, not a pass criterion. Plant sink_delay holds every row 2 s
before the sink (stream_features.hold_until), so p95 must reach 2 s and the gate must fail.

Writes one fraud_ops.gate_run row (gate_id T6) and one fraud_ops.t6_result row per percentile. The
simulated cards are deleted in finally.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import bisect  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

GATE_ID = "T6"
PLANTS = ("sink_delay",)
PERCENTILES = (50, 95, 99)
P95_LIMIT_MS = 1000.0
MIN_SAMPLES = 1000
MAX_OFFSET_DRIFT_MS = 50.0
PROBE_INTERVAL_S = 30
REPLAY_S = 600
SETTLE_S = 30
BOOTSTRAP_RESAMPLES = 1000
BOOTSTRAP_SEED = 20261021
PROBE_SQL = "SELECT clock_timestamp()"
SAMPLE_SQL = ("SELECT pan_record_id, feature_ts, ingested_ts FROM features.card_features "
              "WHERE pan_record_id BETWEEN %s AND -1 AND feature_source = %s AND ingested_ts >= %s")
CLEANUP_SQL = "DELETE FROM features.card_features WHERE pan_record_id BETWEEN %s AND -1"


def probe_offset(t_send, server_ts, t_recv):
    """One clock probe from epoch seconds: (local midpoint s, offset ms, round trip ms)."""
    mid = (t_send + t_recv) / 2.0
    return mid, (server_ts - mid) * 1000.0, (t_recv - t_send) * 1000.0


def probe(conn, clock=time.time):
    t_send = clock()
    server = conn.execute(PROBE_SQL).fetchone()[0]
    t_recv = clock()
    return probe_offset(t_send, server.timestamp(), t_recv)


def offset_for(event_s, probes):
    """Offset (ms) of the latest probe at or before event_s; the first probe for earlier events."""
    mids = [p[0] for p in probes]
    i = bisect.bisect_right(mids, event_s) - 1
    return probes[max(i, 0)][1]


def latencies_ms(samples, probes):
    """samples: (event epoch s, ingested epoch s) pairs. Offset-corrected freshness in ms."""
    probes = sorted(probes)
    return np.array([(ingested - event) * 1000.0 - offset_for(event, probes) for event, ingested in samples], dtype=float)


def bootstrap_ci(values, q=95, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    rng = np.random.default_rng(seed)
    stats = [np.percentile(rng.choice(values, size=len(values), replace=True), q) for _ in range(resamples)]
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def summarize(latencies, probes, plant="none"):
    """The T6 verdict and metrics from the corrected latencies and the clock probes."""
    offsets = [p[1] for p in probes]
    rtts = [p[2] for p in probes]
    drift = (max(offsets) - min(offsets)) if offsets else float("inf")
    n = int(len(latencies))
    pct = {q: float(np.percentile(latencies, q)) for q in PERCENTILES} if n else {q: float("nan") for q in PERCENTILES}
    reasons = []
    if len(probes) < 2:
        reasons.append(f"{len(probes)} clock probes; at least 2 are needed to bound the offset")
    elif drift > MAX_OFFSET_DRIFT_MS:
        reasons.append(f"unmeasurable: clock offset moved {drift:.1f} ms (limit {MAX_OFFSET_DRIFT_MS:.0f} ms)")
    if n < MIN_SAMPLES:
        reasons.append(f"{n} samples, under {MIN_SAMPLES}")
    if n and not pct[95] < P95_LIMIT_MS:
        reasons.append(f"p95 {pct[95]:.1f} ms is not under {P95_LIMIT_MS:.0f} ms")
    ci = bootstrap_ci(latencies) if n >= 2 else (float("nan"), float("nan"))
    metrics = {
        "samples": n, "p50_ms": pct[50], "p95_ms": pct[95], "p99_ms": pct[99],
        "p95_ci95_ms": list(ci), "offset_ms_min": min(offsets, default=None), "offset_ms_max": max(offsets, default=None),
        "offset_drift_ms": drift if offsets else None, "rtt_ms_max": max(rtts, default=None), "probes": len(probes),
        "measurable": len(probes) >= 2 and drift <= MAX_OFFSET_DRIFT_MS, "plant": plant, "reasons": reasons,
    }
    return not reasons, metrics


def result_rows(run_id, metrics):
    """fraud_ops.t6_result rows (run_id, percentile, latency_ms, metric_type, samples)."""
    return [(run_id, q, metrics[f"p{q}_ms"], "freshness", metrics["samples"]) for q in PERCENTILES]


def check_plant(plant):
    if plant != "none" and plant not in PLANTS:
        raise SystemExit(f"unknown plant {plant!r} for {GATE_ID}; expected none or one of {PLANTS}")
    return plant


def replay(conn, query, replay_s, probe_interval_s, clock=time.time, sleep=time.sleep):
    """Probe the clock offset every probe_interval_s while the stream runs for replay_s."""
    probes = [probe(conn, clock)]
    end = clock() + replay_s
    while clock() < end:
        if query.exception():
            raise SystemExit(f"stream failed during T6: {query.exception()}")
        sleep(min(probe_interval_s, max(end - clock(), 0)))
        probes.append(probe(conn, clock))
    return probes


def main():
    from src.features import stream_features as S
    from src.gates import gate_record
    ap = gate_record.parser(__doc__, GATE_ID)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default=S.DATABASE)
    ap.add_argument("--replay-s", type=int, default=REPLAY_S)
    ap.add_argument("--rows-per-second", type=int, default=S.RATE_ROWS_PER_SECOND)
    ap.add_argument("--cards", type=int, default=S.RATE_CARDS)
    args = ap.parse_args()
    from src.common import config
    catalog = config.check_catalog(args)
    plant = check_plant(args.plant)
    rid = gate_record.run_id(args)
    from pyspark.sql import SparkSession
    from src.features.seed_online_store import connect
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    conn, endpoint = connect(args.lakebase_project, args.lakebase_database)
    conn.autocommit = True
    query = None
    try:
        started = conn.execute(PROBE_SQL).fetchone()[0]
        frame = S.rate_cards_frame(spark, args.rows_per_second, args.cards,
                                   plant_delay_s=S.SINK_DELAY_S if plant == "sink_delay" else None)
        options = S.sink_options(args.lakebase_project, S.checkpoint_path(catalog, f"t6_{rid}"), args.lakebase_database)
        query = S.start(frame, options, name="t6_freshness")
        probes = replay(conn, query, args.replay_s, PROBE_INTERVAL_S)
        progress, plan = query.lastProgress, S.physical_plan(query)
        query.stop()
        time.sleep(SETTLE_S)
        rows = conn.execute(SAMPLE_SQL, (-args.cards, S.FEATURE_SOURCE, started)).fetchall()
        lat = latencies_ms([(f.timestamp(), i.timestamp()) for _, f, i in rows], probes)
        passed, metrics = summarize(lat, probes, plant)
        metrics["real_time"] = S.real_time_evidence(progress, S.BATCH_DURATION_S, plan) if progress else None
    finally:
        if query is not None and query.isActive:
            query.stop()
        conn.execute(CLEANUP_SQL, (-args.cards,))
        conn.close()
    cfg = {"source": "rate", "label": S.SOURCE_LABELS["rate"], "rows_per_second": args.rows_per_second,
           "cards": args.cards, "replay_s": args.replay_s, "probe_interval_s": PROBE_INTERVAL_S, "endpoint": endpoint,
           "sink_batch_interval": S.SINK_BATCH_INTERVAL, "batch_duration": S.BATCH_DURATION}
    from pyspark.sql import types as T
    schema = T.StructType([T.StructField("run_id", T.StringType()), T.StructField("percentile", T.IntegerType()),
                           T.StructField("latency_ms", T.DoubleType()), T.StructField("metric_type", T.StringType()),
                           T.StructField("samples", T.IntegerType())])
    spark.createDataFrame(result_rows(rid, metrics), schema).write.insertInto(config.table(catalog, "fraud_ops", "t6_result"))
    gate_record.write(spark, catalog, args, rid, passed, metrics, cfg)
    if not passed:
        raise SystemExit(f"T6 failed: {metrics['reasons']}")


if __name__ == "__main__":
    main()
