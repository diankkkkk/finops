"""Job task: generate the 90-day history (FR-4) into the tables create_tables made.

Each of the n_chunks Spark partitions runs the pure per-chunk generator
(src/data/generator/chunk.py), so the cluster writes exactly what the local determinism
test (AC-8) checks. A chunk is recomputed once per table (about a second each) rather than
staged, which keeps the job free of scratch files and driver collects. Every table is
overwritten in place (insertInto), so table definitions, comments and tags stay upstream's.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402
from pyspark.sql import types as T  # noqa: E402

from src.common import config, holdout  # noqa: E402
from src.data.generator import chunk, routing  # noqa: E402

CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
CHUNK_TARGETS = {
    "cardholder_profile": ("cardholder", "cardholder_profile"),
    "cardholder_account": ("cardholder", "cardholder_account"),
    "pan_record": ("cardholder", "pan_record"),
    "payment_txn": ("transaction", "payment_txn"),
    "authorization": ("transaction", "authorization"),
    "authorization_ext": ("idm_ext", "authorization_ext"),
    "auth_ground_truth": ("idm_ext", "auth_ground_truth"),
    "score_event": ("fraud", "score_event"),
    "score_event_ext": ("idm_ext", "score_event_ext"),
    "fraud_case": ("fraud", "fraud_case"),
}
SEED_TARGETS = {"segment": ("cardholder", "segment"), "fraud_rule": ("fraud", "fraud_rule"),
                "rule_version": ("fraud", "rule_version")}
VENDOR_INPUTS = ("fraud_ml", "account_vendor_inputs")
VENDOR_INPUTS_COMMENT = ("Per-account inputs to the simulated Plaid and EWS scores (src/common/vendor_sim.py). "
                         "SIMULATED, not vendor output. Read by training features and the online store seed.")
VENDOR_INPUTS_SCHEMA = T.StructType([
    T.StructField("cardholder_account_id", T.LongType()), T.StructField("plaid_signal", T.DoubleType()),
    T.StructField("plaid_link_date", T.DateType()), T.StructField("ews_signal", T.DoubleType()),
    T.StructField("signal_date", T.TimestampType())])


def staging_type(dt):
    """Arrow-friendly type for mapInPandas output; the select casts to the table type after."""
    return T.DoubleType() if isinstance(dt, T.DecimalType) else dt


def chunk_frame(spark, cfg, name, target_schema, present, root):
    staged = T.StructType([T.StructField(f.name, staging_type(f.dataType)) for f in target_schema if f.name in present])
    cols = [f.name for f in staged]

    def gen(batches):
        sys.path.insert(0, root)
        from src.data.generator import chunk as chunk_mod
        for b in batches:
            for c in b["id"].tolist():
                yield chunk_mod.generate_chunk(cfg, int(c))[name][cols]

    df = spark.range(cfg["n_chunks"], numPartitions=cfg["n_chunks"]).mapInPandas(gen, staged)
    return df.select([(F.col(f.name).cast(f.dataType) if f.name in present else F.lit(None).cast(f.dataType)).alias(f.name)
                      for f in target_schema])


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    # The seed stamp goes on last; until then the history is mixed and T4 must not call it fresh (src/common/holdout.py).
    stamped = config.table(catalog, *CHUNK_TARGETS["authorization"])
    spark.sql(f"ALTER TABLE {stamped} UNSET TBLPROPERTIES IF EXISTS ('{holdout.SEED_PROPERTY}')")

    for name, df in routing.tables(cfg).items():
        t = config.table(catalog, *SEED_TARGETS[name])
        schema = spark.table(t).schema
        sdf = spark.createDataFrame(df).select([(F.col(f.name).cast(f.dataType) if f.name in df.columns else F.lit(None).cast(f.dataType)).alias(f.name)
                          for f in schema])
        sdf.write.insertInto(t, overwrite=True)
        print(f"GENERATE {t}: {len(df)} rows")

    # Column lists per table from one chunk on the driver (about a second, no data collected).
    present = {name: list(df.columns) for name, df in chunk.generate_chunk(cfg, 0).items()}
    for name, target in CHUNK_TARGETS.items():
        t = config.table(catalog, *target)
        chunk_frame(spark, cfg, name, spark.table(t).schema, present[name], str(ROOT)).write.insertInto(t, overwrite=True)
        print(f"GENERATE {t}: {spark.table(t).count()} rows")

    t = config.table(catalog, *VENDOR_INPUTS)
    spark.sql(f"CREATE TABLE IF NOT EXISTS {t} ({', '.join(f'`{f.name}` {f.dataType.simpleString()}' for f in VENDOR_INPUTS_SCHEMA)}) "
              f"COMMENT '{VENDOR_INPUTS_COMMENT}'")
    spark.sql(f"ALTER TABLE {t} SET TAGS ('simulated' = 'true')")
    chunk_frame(spark, cfg, "account_vendor_inputs", VENDOR_INPUTS_SCHEMA, present["account_vendor_inputs"],
                str(ROOT)).write.insertInto(t, overwrite=True)
    print(f"GENERATE {t}: {spark.table(t).count()} rows")
    spark.sql(f"ALTER TABLE {stamped} SET TBLPROPERTIES ('{holdout.SEED_PROPERTY}' = '{int(cfg['seed'])}')")
    print(f"GENERATE {stamped}: {holdout.SEED_PROPERTY} = {cfg['seed']}")
    print("GENERATE done")


if __name__ == "__main__":
    main()
