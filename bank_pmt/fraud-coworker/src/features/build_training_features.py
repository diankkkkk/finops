"""Job task: point-in-time training features into fraud_ml.auth_features (FR-5).

Card state uses only authorizations strictly before each request (range windows end at -1
second; same-second events are excluded). Request features come from definitions.derive(),
the function the endpoint calls, applied here through mapInPandas.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from pyspark.sql import SparkSession, Window  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402
from pyspark.sql import types as T  # noqa: E402

from src.common import config, segments  # noqa: E402
from src.features import definitions as D  # noqa: E402
from src.features import labels  # noqa: E402

CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
KEYS = [("authorization_id", T.LongType()), ("pan_record_id", T.LongType()), ("cardholder_account_id", T.LongType()),
        ("request_timestamp", T.TimestampType()), ("day", T.IntegerType()), ("split", T.StringType()),
        ("segment_code", T.StringType()), ("account_tier", T.StringType()), ("is_hero_cohort", T.BooleanType()),
        ("is_fraud", T.BooleanType()), ("auth_status", T.StringType())]
COMMENT = ("Point-in-time model features, one row per authorization (FR-5, src/features/definitions.py). "
           "plaid_signal and ews_signal are SIMULATED vendor inputs. The network DI score is not a feature.")


def utc_day(col):
    return F.floor(F.unix_seconds(col) / 86400).cast("int")


def card_state(a):
    w = Window.partitionBy("pan_record_id").orderBy("ts")
    rng = lambda lo: w.rangeBetween(-lo, -1)  # noqa: E731  strictly before
    xb_trv = (F.col("is_cross_border") & (F.col("mcc_grp") == "TRV")).cast("int")
    first_seen = F.min("ts").over(Window.partitionBy("pan_record_id", "device_id"))
    return (a
            .withColumn("txn_count_10m", F.count("*").over(rng(600)))
            .withColumn("txn_count_1h", F.count("*").over(rng(3600)))
            .withColumn("txn_count_24h", F.count("*").over(rng(86400)))
            .withColumn("amount_sum_24h", F.coalesce(F.sum("amount_requested").over(rng(86400)), F.lit(0.0)))
            .withColumn("distinct_mcc_24h", F.size(F.collect_set("merchant_category_code").over(rng(86400))))
            .withColumn("xb_travel_count_30d", F.coalesce(F.sum(xb_trv).over(rng(30 * 86400)), F.lit(0)))
            .withColumn("avg_amount_30d", F.coalesce(F.avg("amount_requested").over(rng(30 * 86400)), F.lit(0.0)))
            .withColumn("seconds_since_last_txn",
                        F.coalesce((F.col("ts") - F.lag("ts").over(w)).cast("double"), F.lit(D.DEFAULTS["seconds_since_last_txn"])))
            .withColumn("new_device_7d", F.when(F.col("device_id").isNull(), 0)
                        .otherwise(((F.col("ts") - first_seen) < D.NEW_DEVICE_WINDOW_S).cast("int"))))


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: spark.table(config.table(catalog, s, n))  # noqa: E731

    start_day = F.lit(int(spark.sql(f"SELECT unix_date(DATE'{cfg['start_date']}')").first()[0]))
    split = F.lit(None).cast("string")
    for name in ("warmup", "train", "validation", "test"):
        lo, hi = cfg["splits"][name]
        split = F.when(F.col("day").between(lo, hi), name).otherwise(split)

    tz = F.create_map(*[x for k, v in D.TZ_OFFSET_H.items() for x in (F.lit(k), F.lit(v))])
    tier = F.create_map(*[x for k, v in D.ENCODINGS["account_tier_ord"].items() for x in (F.lit(k), F.lit(v))])
    a = (t("transaction", "authorization").alias("a")
         .join(t("transaction", "payment_txn").select("payment_txn_id", "is_cross_border", "device_id"), "payment_txn_id")
         .join(t("cardholder", "cardholder_account").select("cardholder_account_id", "account_tier", "open_date"), "cardholder_account_id")
         .join(t("cardholder", "cardholder_profile").select("cardholder_profile_id", "time_zone"), "cardholder_profile_id")
         .join(t("fraud_ml", "account_vendor_inputs").select("cardholder_account_id", "plaid_signal", "ews_signal"), "cardholder_account_id")
         .join(t("idm_ext", "auth_ground_truth").select("authorization_id", "is_fraud"), "authorization_id")
         .withColumn("ts", F.unix_seconds("request_timestamp"))
         .withColumn("day", utc_day(F.col("request_timestamp")) - start_day + 1)
         .withColumn("split", split)
         .withColumn("tenure_days", F.date_diff(F.date_from_unix_date(utc_day(F.col("request_timestamp"))), F.col("open_date")))
         .withColumn("mcc_grp", F.expr(segments.mcc_group_sql("merchant_category_code")))
         .withColumn("segment_code", F.expr(segments.segment_code_sql("tenure_days", "payment_channel", "is_cross_border",
                                                                     "merchant_category_code")))
         .withColumn("is_hero_cohort", F.expr(segments.is_hero_sql("segment_code", "account_tier")))
         .withColumn("account_tier_ord", tier[F.col("account_tier")])
         .withColumn("tz_offset_h", F.coalesce(tz[F.col("time_zone")], F.lit(0)))
         .withColumn("amount_requested", F.col("amount_requested").cast("double")))
    if labels.mode(cfg) == "chargeback":
        # Training label from fraud chargebacks filed by the training cutoff (src/features/labels.py).
        filed = (t("dispute", "dispute_case").where(F.col("chargeback_filing_date").isNotNull())
                 .groupBy("authorization_id")
                 .agg((F.min(F.unix_date("chargeback_filing_date")) - start_day + 1).alias("cb_filed_day")))
        a = (a.join(filed, "authorization_id", "left")
             .withColumn(labels.COLUMN, F.expr(labels.label_sql(cfg)).cast("boolean")).drop("cb_filed_day"))
    a = card_state(a).repartition(64, "pan_record_id")

    request_cols = ["amount_requested", "merchant_category_code", "payment_channel", "is_card_present", "is_cross_border"]
    inputs = [k for k, _ in KEYS] + request_cols + D.CARD_STATE + D.ACCOUNT_STATE
    out_schema = T.StructType([T.StructField(k, v) for k, v in KEYS] + [T.StructField(n, T.DoubleType()) for n in D.FEATURE_NAMES])
    root = str(ROOT)

    def derive(batches):
        sys.path.insert(0, root)
        from src.features import definitions
        for b in batches:
            feats = definitions.derive(b)
            yield b[[k for k, _ in KEYS]].join(feats)

    df = (a.select(*inputs).mapInPandas(derive, out_schema)
          .withColumn("feature_set_hash", F.lit(D.feature_set_hash())))
    target = config.table(catalog, "fraud_ml", "auth_features")
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(target)
    spark.sql(f"COMMENT ON TABLE {target} IS '{COMMENT}'")
    spark.sql(f"ALTER TABLE {target} SET TAGS ('simulated_inputs' = 'plaid_signal,ews_signal')")
    print(f"FEATURES {target}: {spark.table(target).count()} rows, hash {D.feature_set_hash()}")


if __name__ == "__main__":
    main()
