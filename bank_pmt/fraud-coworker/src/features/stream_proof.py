"""Job task: P6 proof (prd_f4.md FR-F4-1, FR-F4-2), run before any T6 work. Exits non-zero on failure.

- P6a, Kafka source: with no Confluent bootstrap URL it skips with the PRD note (AC-F4-2).
  With one, it reads the topic under the real-time trigger for one batch into a no-op sink and
  requires real-time evidence (stream_features.real_time_evidence) with at least one row.
- P6b, native Lakebase sink: the Rate source under trigger(realTime=...) upserts PROOF_CARDS
  simulated cards (pan_record_id -1 to -PROOF_CARDS) into features.card_features through
  format("postgresql"). After one completed batch the job captures the query progress, reads
  the rows back over Postgres and requires feature_source = 'rtm' and a server ingested_ts
  inside the run. The simulated rows are deleted in finally.

The real-time batch is 1 minute (the shortest the gate 0 preflight proved), so a proof leg runs
about 75 seconds.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import time  # noqa: E402

from src.common import config  # noqa: E402
from src.features import stream_features as S  # noqa: E402

PROOF_BATCH = "1 minute"
PROOF_BATCH_S = 60
PROOF_WAIT_S = 75
PROOF_CARDS = 100
PROOF_ROWS_PER_SECOND = 50
KAFKA_SKIP_NOTE = "Keys not present; skipping Kafka source proof."
READBACK_SQL = ("SELECT count(*), count(*) FILTER (WHERE feature_source = %s), "
                "count(*) FILTER (WHERE ingested_ts >= %s AND ingested_ts <= clock_timestamp()), "
                "min(ingested_ts), max(ingested_ts) FROM features.card_features "
                "WHERE pan_record_id BETWEEN %s AND -1")
CLEANUP_SQL = "DELETE FROM features.card_features WHERE pan_record_id BETWEEN %s AND -1"


class NoopWriter:
    def open(self, partition_id, epoch_id):
        return True

    def process(self, row):
        pass

    def close(self, error):
        pass


def sink_readback_verdict(readback, cards):
    """P6b verdict from READBACK_SQL's row (total, rtm rows, rows stamped inside the run, min, max)."""
    total, rtm, in_run, first, last = readback
    reasons = []
    if total != cards:
        reasons.append(f"{total} proof rows read back, expected {cards}")
    if rtm != total:
        reasons.append(f"{total - rtm} proof rows not labeled feature_source = 'rtm'")
    if in_run != total:
        reasons.append(f"{total - in_run} proof rows have no ingested_ts from this run's server clock")
    return {"rows": total, "rtm_rows": rtm, "stamped_in_run": in_run, "ingested_ts_min": first,
            "ingested_ts_max": last, "reasons": reasons, "pass": not reasons}


def run_one_batch(query):
    """Let one real-time batch complete, then capture its progress and (when exposed) the plan."""
    time.sleep(PROOF_WAIT_S)
    progress, plan = query.lastProgress, S.physical_plan(query)
    query.stop()
    return progress, plan


def kafka_proof(spark, bootstrap, topic, secret_scope, catalog):
    if not bootstrap:
        print(KAFKA_SKIP_NOTE)
        return {"skipped": True, "note": KAFKA_SKIP_NOTE, "pass": True}
    from pyspark.dbutils import DBUtils
    dbutils = DBUtils(spark)
    key, secret = dbutils.secrets.get(secret_scope, "api-key"), dbutils.secrets.get(secret_scope, "api-secret")
    # Both values come from the secret scope at run time; nothing is in source. Built by json.dumps (a quoted string),
    # so the line holds no credential-shaped literal (FINS Demo Gateway secrets check, 10/27).
    jaas = "kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required {}={} {}={};".format(
        "username", json.dumps(key), "password", json.dumps(secret))
    events = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", bootstrap).option("subscribe", topic)
              .option("kafka.security.protocol", "SASL_SSL").option("kafka.sasl.mechanism", "PLAIN")
              .option("kafka.sasl.jaas.config", jaas).option("startingOffsets", "latest").load()
              .selectExpr("CAST(value AS STRING) AS value"))
    query = (events.writeStream.foreach(NoopWriter()).outputMode("update").trigger(realTime=PROOF_BATCH)
             .option("checkpointLocation", S.checkpoint_path(catalog, f"p6a_{int(time.time())}")).start())
    progress, plan = run_one_batch(query)
    return {"skipped": False, "topic": topic, **S.real_time_evidence(progress, PROOF_BATCH_S, plan)}


def sink_proof(spark, catalog, lakebase_project, database):
    from src.features.seed_online_store import connect
    conn, _ = connect(lakebase_project, database)
    try:
        started = conn.execute("SELECT clock_timestamp()").fetchone()[0]
        frame = S.rate_cards_frame(spark, PROOF_ROWS_PER_SECOND, PROOF_CARDS, partitions=1)
        options = S.sink_options(lakebase_project, S.checkpoint_path(catalog, f"p6b_{int(time.time())}"), database)
        progress, plan = run_one_batch(S.start(frame, options, PROOF_BATCH, name="p6b_sink_proof"))
        evidence = S.real_time_evidence(progress, PROOF_BATCH_S, plan)
        readback = sink_readback_verdict(conn.execute(READBACK_SQL, (S.FEATURE_SOURCE, started, -PROOF_CARDS)).fetchone(),
                                         PROOF_CARDS)
    finally:
        conn.execute(CLEANUP_SQL, (-PROOF_CARDS,))
        conn.commit()
        conn.close()
    return {"real_time": evidence, "readback": readback, "pass": evidence["pass"] and readback["pass"]}


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default=S.DATABASE)
    ap.add_argument("--kafka-bootstrap", default="", help="Confluent bootstrap URL; empty skips P6a")
    ap.add_argument("--kafka-topic", default="fraud-demo-events")
    ap.add_argument("--secret-scope", default="")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    result = {"p6a": kafka_proof(spark, args.kafka_bootstrap, args.kafka_topic, args.secret_scope, catalog),
              "p6b": sink_proof(spark, catalog, args.lakebase_project, args.lakebase_database)}
    result["pass"] = result["p6a"]["pass"] and result["p6b"]["pass"]
    print("PROOF_P6 " + json.dumps(result, default=str))
    if not result["pass"]:
        raise SystemExit("P6 proof failed: " + json.dumps(result, default=str))


if __name__ == "__main__":
    main()
