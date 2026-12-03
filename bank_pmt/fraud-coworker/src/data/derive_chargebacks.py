"""Job task: derive dispute_case (chargebacks) from the approved fraud history.

Reads the existing authorization and fraud_case tables (no regeneration), applies the
chargeback filing logic per the generator config, and writes ${catalog}.dispute.dispute_case.
Chargebacks are training labels for approved transactions; declined transactions keep the
fraud_case / ground truth label.

Two clocks: authorizations are not regenerated. Training reads chargebacks as filed by the
training cutoff; T4 evaluates the test window with chargebacks as of history end + 120 days.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import yaml
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T  # noqa: F401
from pyspark.sql import Window
import math

from src.common import config, ids
from src.data.generator import chargebacks as chargebacks_gen  # noqa: E402
from src.schema import create_tables  # noqa: E402


CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")

    # Read fraud_case and authorization tables to derive chargebacks.
    fraud_case_tbl = config.table(catalog, "fraud", "fraud_case")
    auth_tbl = config.table(catalog, "transaction", "authorization")
    payment_txn_tbl = config.table(catalog, "transaction", "payment_txn")
    dispute_tbl = config.table(catalog, "dispute", "dispute_case")
    # The dispute domain is not in create_tables (that job re-runs DDL over the history tables); create it here,
    # with the same IF NOT EXISTS rewrite, from the vendored upstream DDL.
    ddl = (ROOT / "src" / "schema" / "ddl" / "dispute.sql").read_text().replace("${catalog}", catalog)
    for stmt in create_tables.statements(ddl):
        create_tables.run(spark, stmt.replace("CREATE OR REPLACE TABLE", "CREATE TABLE IF NOT EXISTS", 1))

    # Build schema for dispute_case output (sourced + NULLs for rest).
    dispute_schema = spark.table(dispute_tbl).schema

    # Join fraud_case + authorization to get all needed fields.
    chb_cfg = cfg.get("chargebacks", {})
    max_lag_days = chb_cfg.get("max_filing_window_days", 120)
    reason_codes = chb_cfg.get("reason_codes", {})
    network_share = chb_cfg.get("network_share", {"visa": 0.6, "mastercard": 0.4})

    # Approved fraud = fraud.fraud_case (labels.py writes one case per approved fraud). The authorization row carries
    # every key the dispute case needs, so payment_txn is not joined (it repeats profile, merchant and PAN keys).
    fraud = spark.table(fraud_case_tbl).select("authorization_id")
    joined = fraud.join(spark.table(auth_tbl), "authorization_id", "inner")

    # Network per card, deterministic (ASSUMPTION share, Spencer 2026-10-21); same hash as generator/chargebacks.py.
    visa_threshold = network_share.get("visa", 0.6)
    u_net = F.pmod(F.pmod(F.col("pan_record_id"), F.lit(1000003)) * 7919, F.lit(1000003)) / F.lit(1000003)
    network_expr = F.when(u_net < F.lit(visa_threshold), F.lit("visa")).otherwise(F.lit("mastercard"))
    reason_code_expr = (F.when((network_expr == "visa") & ~F.col("is_card_present"), F.lit(reason_codes.get("visa_cnp", "10.4")))
                        .when(network_expr == "visa", F.lit(reason_codes.get("visa_cp", "10.3")))
                        .otherwise(F.lit(reason_codes.get("mastercard", "4837"))))

    # Filing lag: lognormal (median lag_median_days, sigma lag_sigma; ASSUMPTION) truncated to 1..max_filing_window_days
    # (sourced) by inverse CDF, from a uniform hashed off the authorization id and the seed, so reruns give the same
    # rows and nothing piles up on the last day (Spencer 2026-10-21). Same function as generator/chargebacks.py.
    seed = int(cfg["seed"])
    u = (F.pmod(F.xxhash64(F.col("authorization_id"), F.lit(seed), F.lit("lag")), F.lit(2**31)) + 0.5) / F.lit(2**31)
    med, sig, cap = float(chb_cfg.get("lag_median_days", 35)), float(chb_cfg.get("lag_sigma", 0.8)), int(max_lag_days)
    lag_udf = F.udf(lambda x: chargebacks_gen.truncated_lag_days(x, med, sig, cap), T.IntegerType())
    lag_days = lag_udf(u)
    filed_ts = F.timestamp_seconds(F.unix_seconds("request_timestamp") + lag_days.cast("long") * 86400)

    chargebacks = (joined
                   .withColumn("filed_ts", filed_ts)
                   .withColumn("dispute_case_id", F.row_number().over(Window.orderBy("authorization_id"))
                               + F.lit(ids.BASE["dispute_case"] - 1))
                   .select(
                       F.col("dispute_case_id").cast("bigint").alias("dispute_case_id"),
                       "authorization_id", "payment_txn_id", "cardholder_profile_id", "merchant_id",
                       F.to_date("filed_ts").alias("chargeback_filing_date"),
                       reason_code_expr.alias("chargeback_reason_code"),
                       F.col("amount_requested").alias("dispute_amount"),
                       F.col("amount_requested").alias("original_transaction_amount"),
                       F.lit("USD").alias("original_transaction_currency_code"),
                       F.lit("fraud").alias("dispute_type"),
                       F.lit("scheme_portal").alias("dispute_channel"),
                       F.lit("closed").alias("case_status"),
                       F.lit("closed").alias("lifecycle_stage"),
                       F.col("filed_ts").alias("open_timestamp"),
                       F.col("filed_ts").alias("created_timestamp")))

    # Fill remaining columns with NULLs, matching schema order.
    all_cols = [f.name for f in dispute_schema]
    for col in all_cols:
        if col not in chargebacks.columns:
            chargebacks = chargebacks.withColumn(col, F.lit(None).cast(dispute_schema[col].dataType))

    # Select in schema order and write.
    chargebacks = chargebacks.select([F.col(c).cast(dispute_schema[c].dataType).alias(c) for c in all_cols])
    chargebacks.write.mode("overwrite").insertInto(dispute_tbl)
    print(f"DERIVE {dispute_tbl}: {spark.table(dispute_tbl).count()} rows")

    # Fix segment_tier coherence (Spencer 2026-10-21): T3PXTRV was added to HERO_SEGMENTS
    # in a recent commit but the segment table may have been seeded before. Mark T3PXTRV as premium.
    segment_tbl = config.table(catalog, "cardholder", "segment")
    spark.sql(f"""
    UPDATE {segment_tbl}
    SET segment_tier = 'premium'
    WHERE segment_code = 'T3PXTRV' AND segment_tier != 'premium'
  """)
    print(f"COHERENCE: segment_tier fixed for T3PXTRV")
    print("DERIVE done")


if __name__ == "__main__":
    main()
