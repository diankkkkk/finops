"""Job feed_simulator (FR-4, D10): plays the issuer auth host for the live feed.

Replays test-window authorizations in time order through fraud-demo-scoring at --tps requests a
second. Every --hero-every-th request is the next hero-cohort good authorization the network
declined (a beat 1 false decline; after the routing change it scores approve, which is beat 4), so
beat 4 has a cohort item within 15 seconds at the defaults. Every --decline-every-th other request is
the next non-hero authorization the network declined. The feed oversamples declines for the demo, so
its decline share is not the portfolio rate: the matrix and T4 numbers come from the full test window
in fraud_ops.gate_run, not from the feed. Each request, the endpoint's response and the context
go to fraud_ops.feed_event in micro-batches of at most 2 seconds. The app starts the run (POST
/api/feed/start) and cancels it (POST /api/feed/stop); the run also stops itself after
--max-minutes (NFR-6). It runs as the bundle deployer (Q6). No Kafka.
"""
import json
import queue
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import t7safe  # noqa: E402
from src.sim import live_tables  # noqa: E402

FLUSH_S = 2.0
MAX_CONSECUTIVE_ERRORS = 20


def plan(stream_rows, hero_rows, hero_every, decline_rows=(), decline_every=0):
    """The send order: the time-ordered stream with every hero_every-th slot taken by the next hero-cohort good
    authorization, then every decline_every-th remaining slot taken by the next declined authorization (a hero
    slot wins when both fall on one slot). No authorization is sent twice. Generator; ends when a list it needs
    runs out."""
    hero_ids = {int(r["authorization_id"]) for r in hero_rows}
    decline_rows = [r for r in decline_rows if int(r["authorization_id"]) not in hero_ids]
    taken = hero_ids | {int(r["authorization_id"]) for r in decline_rows}
    stream = (r for r in stream_rows if int(r["authorization_id"]) not in taken)
    heroes, declines = iter(hero_rows), iter(decline_rows)
    i = 0
    while True:
        i += 1
        if hero_every > 0 and i % hero_every == 0:
            src = heroes
        elif decline_every > 0 and i % decline_every == 0:
            src = declines
        else:
            src = stream
        row = next(src, None)
        if row is None:
            return
        yield row


def lead_first(hero_rows, lead_id, lead_row=None):
    """Hero rows with the lead authorization first (the beat 1 hero the reset picked, so the feed shows her decline
    within the first hero slot). `lead_row` is used when the lead is not already among the hero rows."""
    if not lead_id:
        return list(hero_rows)
    rest = [r for r in hero_rows if int(r["authorization_id"]) != int(lead_id)]
    lead = next((r for r in hero_rows if int(r["authorization_id"]) == int(lead_id)), lead_row)
    return ([lead] if lead is not None else []) + rest


def feed_row(run_id, seq, row, response, logic, scored_at):
    req = live_tables.request_of(row)
    # Ids digit-grouped and floats rounded: T7 flags any 13+ digit run (src/common/t7safe.py).
    ref = t7safe.run_ref(run_id)
    return {"event_id": f"{ref}-{seq}", "simulator_run_id": ref, "scored_at": scored_at,
            "authorization_id": req["authorization_id"], "request": json.dumps(t7safe.rounded(req)),
            "response": json.dumps(t7safe.rounded(response)),
            "context": json.dumps(t7safe.rounded(live_tables.context_of(row, response, logic))),
            "routing_version": str(response["routing_version"]), "injected": False}


def run(rows, score, sink, *, run_id, tps, max_s, logic_for, clock=time.monotonic, sleep=time.sleep,
        now=lambda: datetime.now(timezone.utc)):
    """Send each row at t0 + i / tps (a late send catches up, so the average rate holds), score it, hand the
    feed row to `sink`. Stops at max_s or when the rows run out. Returns counts. Pure apart from the callables."""
    t0, sent, errors, consecutive = clock(), 0, {}, 0
    for i, row in enumerate(rows):
        due = t0 + i / tps
        if due - t0 >= max_s:
            break
        wait = due - clock()
        if wait > 0:
            sleep(wait)
        status, response = score(live_tables.request_of(row))
        if status != 200 or not response:
            errors[str(status)] = errors.get(str(status), 0) + 1
            consecutive += 1
            if consecutive >= MAX_CONSECUTIVE_ERRORS:
                raise SystemExit(f"feed_simulator: {consecutive} endpoint errors in a row {errors}")
            continue
        consecutive = 0
        sent += 1
        sink(feed_row(run_id, sent, row, response, logic_for(response), now()))
    return {"sent": sent, "errors": errors, "elapsed_s": round(clock() - t0, 1)}


class BatchWriter:
    """Appends feed rows to fraud_ops.feed_event from a background thread, at most FLUSH_S after each row arrives."""

    def __init__(self, write_batch, flush_s=FLUSH_S):
        self._write, self._flush_s, self._q = write_batch, flush_s, queue.Queue()
        self._stop = threading.Event()
        self.error = None
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def __call__(self, row):
        if self.error:
            raise RuntimeError(f"feed_event append failed: {self.error}")
        self._q.put(row)

    def _drain(self):
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

    def _loop(self):
        while not self._stop.is_set():
            self._stop.wait(self._flush_s)
            self._flush()

    def _flush(self):
        batch = self._drain()
        if batch and not self.error:
            try:
                self._write(batch)
            except Exception as e:  # noqa: BLE001 - surfaced on the next send and at close
                self.error = f"{type(e).__name__}: {e}"

    def close(self):
        self._stop.set()
        self._t.join()
        self._flush()
        if self.error:
            raise RuntimeError(f"feed_event append failed: {self.error}")


def spark_writer(spark, catalog):
    from pyspark.sql.types import BooleanType, LongType, StringType, StructField, StructType, TimestampType
    types = {"scored_at": TimestampType(), "authorization_id": LongType(), "injected": BooleanType()}
    schema = StructType([StructField(c, types.get(c, StringType()), c == "simulator_run_id")
                         for c in live_tables.FEED_COLUMNS])
    table = f"`{catalog}`.fraud_ops.feed_event"

    def write(batch):
        spark.createDataFrame([tuple(r[c] for c in live_tables.FEED_COLUMNS) for r in batch], schema) \
            .write.mode("append").saveAsTable(table)
    return write


def main():
    from src.common import config
    ap = config.parser(__doc__)
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--tps", type=float, required=True)
    ap.add_argument("--hero-every", type=int, required=True)
    ap.add_argument("--decline-every", type=int, default=0)
    ap.add_argument("--max-minutes", type=float, default=30.0)
    ap.add_argument("--simulator-run-id", required=True)
    ap.add_argument("--lead-authorization", default="", help="authorization id sent in the first hero slot (demo_reset passes "
                    "the injector pick); empty when the app starts the feed")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    if not 0 < args.tps <= 20:
        raise SystemExit(f"--tps {args.tps} out of range (0, 20]")

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.gates.endpoint_client import EndpointClient
    spark = SparkSession.builder.getOrCreate()
    live_tables.ensure_tables(spark, catalog)
    n = int(args.tps * args.max_minutes * 60) + 1
    stream = [r.asDict() for r in spark.sql(live_tables.authorizations_sql(catalog, limit=n)).collect()]
    declined = "AND e.auth_status = 'declined'"
    heroes = [r.asDict() for r in spark.sql(live_tables.authorizations_sql(
        catalog, hero_good_only=True, where=declined, limit=n // max(args.hero_every, 1) + 1)).collect()]
    declines = [r.asDict() for r in spark.sql(live_tables.authorizations_sql(
        catalog, where=f"{declined} AND NOT e.is_hero_cohort",
        limit=n // max(args.decline_every, 1) + 1)).collect()] if args.decline_every > 0 else []
    lead_id = args.lead_authorization.strip()
    if lead_id:
        lead_rows = [r.asDict() for r in spark.sql(live_tables.authorizations_sql(
            catalog, hero_good_only=True, where=f"{declined} AND e.authorization_id = {int(lead_id)}", limit=1)).collect()]
        heroes = lead_first(heroes, lead_id, lead_rows[0] if lead_rows else None)
        ok = bool(lead_rows) and int(heroes[0]["authorization_id"]) == int(lead_id)
        print(f"FEED lead {lead_id}: {'first hero slot' if ok else 'not a declined hero-cohort good authorization; ignored'}")
    if not stream or not heroes:
        raise SystemExit(f"feed_simulator: test window has {len(stream)} authorizations, {len(heroes)} hero-cohort good")
    rules = live_tables.rule_rows(spark, catalog)

    def logic_for(response):
        rid = int(response["rule_version_id"])
        if rid not in rules:  # a version approved after start: read it once
            rules.update(live_tables.rule_rows(spark, catalog))
        return rules.get(rid)

    client = EndpointClient(WorkspaceClient(), args.endpoint)

    def score(request):
        status, preds = client.query([request])
        return status, (preds[0] if preds else None)

    writer = BatchWriter(spark_writer(spark, catalog))
    try:
        summary = run(plan(stream, heroes, args.hero_every, declines, args.decline_every), score, writer, run_id=args.simulator_run_id, tps=args.tps,
                      max_s=args.max_minutes * 60, logic_for=logic_for)
    finally:
        writer.close()
    print(f"FEED_SIMULATOR {json.dumps(summary)}")


if __name__ == "__main__":
    main()
