"""Job task: batch-seed the Lakebase online store (FR-10, F4 stub).

- features.card_features: one row per PAN record, its card state as of the snapshot, counting its
  latest authorization (Genie P1, src/features/asof.py), with the first-seen time of that
  authorization's device so the endpoint ages new_device_7d (Genie P2). Cards with no history get
  definitions.DEFAULTS. feature_source = 'batch_seed'.
- features.vendor_signals: one row per account as of the snapshot (the day after history ends).
- routing.segment_routing_active: rule_version version 1 (72 segments plus the fallback).

The OAuth database credential is minted at job start through the SDK and never written out.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import datetime as dt  # noqa: E402
import json  # noqa: E402

import yaml  # noqa: E402

from src.common import config, segments  # noqa: E402
from src.features import asof  # noqa: E402
from src.features import definitions as D  # noqa: E402
from src.features.online_writer import BatchSeedWriter  # noqa: E402

CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
DDL = ROOT / "src" / "schema" / "lakebase" / "online_store.sql"
CARD_INT = ["txn_count_10m", "txn_count_1h", "txn_count_24h", "distinct_mcc_24h", "xb_travel_count_30d", "new_device_7d", "tz_offset_h"]


def routing_frame(t, F):
    """routing.segment_routing_active source: the active version 1 fraud.rule_version rows with their segment.
    The demo reset (src/demo/reset.py) re-seeds routing through this same selection."""
    return (t("fraud", "rule_version").where("version_number = '1' AND rule_version_status = 'active'")
            .join(t("fraud", "fraud_rule").select("fraud_rule_id", F.col("rule_code").alias("segment_code")), "fraud_rule_id")
            .select("segment_code", "condition_logic", "fraud_rule_id", "rule_version_id", "version_number",
                    F.col("activation_timestamp").alias("updated_at")))


def routing_rows(rt):
    """The online routing columns from routing_frame's pandas rows (condition_logic unpacked)."""
    rt = rt.copy()
    for k in ("deciding_source", "decline_threshold", "review_threshold"):
        rt[k] = rt["condition_logic"].map(lambda s, k=k: json.loads(s)[k])
    rt["static_rules"] = rt["condition_logic"].map(lambda s: json.dumps(json.loads(s)["static_rules"]))
    return rt[["segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules", "fraud_rule_id",
               "rule_version_id", "version_number", "updated_at"]]


def connect(project, database):
    import psycopg
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=endpoint).status.hosts.host
    user = w.current_user.me().user_name
    token = w.postgres.generate_database_credential(endpoint=endpoint).token
    return psycopg.connect(host=host, dbname=database, user=user, password=token, sslmode="require"), endpoint


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    from pyspark.sql import SparkSession, Window
    from pyspark.sql import functions as F
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: spark.table(config.table(catalog, s, n))  # noqa: E731

    snapshot_date = dt.date.fromisoformat(cfg["start_date"]) + dt.timedelta(days=cfg["days"])
    snapshot_ts = dt.datetime.combine(snapshot_date, dt.time(), tzinfo=dt.timezone.utc)
    tz = F.create_map(*[x for k, v in D.TZ_OFFSET_H.items() for x in (F.lit(k), F.lit(v))])

    at = int(snapshot_ts.timestamp())
    auths = (t("transaction", "authorization")
             .select("authorization_id", "pan_record_id", "payment_txn_id", "request_timestamp", "merchant_category_code",
                     F.col("amount_requested").cast("double").alias("amount_requested"))
             .join(t("transaction", "payment_txn").select("payment_txn_id", "is_cross_border", "device_id"), "payment_txn_id")
             .withColumn("ts", F.unix_seconds("request_timestamp"))
             .where(F.col("ts") <= at - 1))
    xb_trv = (F.col("is_cross_border") & (F.expr(segments.mcc_group_sql("merchant_category_code")) == "TRV")).cast("int")
    recent = (auths.where(F.col("ts") >= at - asof.WINDOWS_S["30d"])
              .select("pan_record_id", "ts", "amount_requested", "merchant_category_code", xb_trv.alias("xb_travel")))
    first_seen = (auths.where(F.col("device_id").isNotNull()).groupBy("pan_record_id", "device_id")
                  .agg(F.min("ts").alias("device_first_seen")))
    latest = (auths.withColumn("rn", F.row_number().over(Window.partitionBy("pan_record_id").orderBy(F.desc("ts"),
                                                                                                    F.desc("authorization_id"))))
              .where("rn = 1").select("pan_record_id", "device_id", F.col("ts").alias("last_ts"))
              .join(first_seen, ["pan_record_id", "device_id"], "left").select(*asof.LATEST_COLS))
    cards = (t("cardholder", "pan_record").select("pan_record_id", "cardholder_profile_id")
             .join(t("cardholder", "cardholder_profile").select("cardholder_profile_id", "time_zone"), "cardholder_profile_id", "left")
             .select("pan_record_id", F.coalesce(tz[F.col("time_zone")], F.lit(0)).alias("tz_offset_h")))
    tier = F.create_map(*[x for k, v in D.ENCODINGS["account_tier_ord"].items() for x in (F.lit(k), F.lit(v))])
    snap = F.lit(snapshot_date)
    accounts = (t("cardholder", "cardholder_account").select("cardholder_account_id", "account_tier", "open_date")
                .join(t("fraud_ml", "account_vendor_inputs"), "cardholder_account_id", "left")
                .select("cardholder_account_id", F.date_diff(snap, "open_date").alias("tenure_days"),
                        tier[F.col("account_tier")].alias("account_tier_ord"),
                        F.coalesce("plaid_signal", F.lit(0.0)).alias("plaid_signal"),
                        F.coalesce(F.date_diff(snap, "plaid_link_date"), F.lit(0)).alias("plaid_link_age_days"),
                        F.coalesce("ews_signal", F.lit(0.0)).alias("ews_signal"),
                        F.date_diff(snap, "open_date").alias("ews_account_age_days"),
                        F.lit(snapshot_ts).alias("signal_ts")))
    routing = routing_frame(t, F)

    card_pdf = asof.online_card_rows(cards.toPandas(), asof.card_state_asof(recent.toPandas(), latest.toPandas(), at), at,
                                     BatchSeedWriter.feature_source)
    acct_pdf, rt = accounts.toPandas(), routing_rows(routing.toPandas())
    for c in CARD_INT:
        card_pdf[c] = card_pdf[c].astype("int64")

    writer = BatchSeedWriter()
    conn, endpoint = connect(args.lakebase_project, args.lakebase_database)
    try:
        with conn.transaction():
            conn.execute("SET TIME ZONE 'UTC'")  # naive Spark timestamps are UTC (session time zone)
            conn.execute(DDL.read_text())
            writer.write_card_features(conn, card_pdf)
            writer.write_vendor_signals(conn, acct_pdf)
            writer.write_routing(conn, rt)
        counts = {tbl: conn.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
                  for tbl in ("features.card_features", "features.vendor_signals", "routing.segment_routing_active")}
    finally:
        conn.close()
    print(f"SEED {endpoint}/{args.lakebase_database} snapshot {snapshot_ts.isoformat()}: {json.dumps(counts)}")
    assert counts["features.card_features"] == len(card_pdf) and counts["features.vendor_signals"] == len(acct_pdf)
    assert counts["routing.segment_routing_active"] == len(rt)


if __name__ == "__main__":
    main()
