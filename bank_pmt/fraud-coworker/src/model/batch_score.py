"""Job task: write the issuer_inhouse score_event row for every authorization (FR-8) with the
champion model, through the same explain() path the endpoint uses.

Rows in the training window are in-sample; T4 and F7 read only the test window. Reruns
replace the issuer_inhouse rows (score_event_id = 4 * authorization_id + 3, ids.py).

--target candidate --model-version N scores version N into fraud_ml.candidate_score_event instead (D2,
docs/RETRAIN-PLAN.md), validation and test only, and never touches fraud.score_event. Serverless:
the booster travels in the UDF closure (no sparkContext.broadcast) and nothing is checkpointed.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import mlflow  # noqa: E402
import yaml  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from src.common import config, ids, vendor_sim  # noqa: E402
from src.data.generator import routing as routing_seed  # noqa: E402
from src.features import definitions as D  # noqa: E402
from src.model import candidate as C  # noqa: E402

CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
MODEL = "issuer_inhouse_xgb"
SOURCE = "issuer_inhouse"
SOURCE_INDEX = ids.SCORE_SOURCES.index(SOURCE)
SCORE_PARTITIONS = 64
SCORED = "score_event_id BIGINT, fraud_score DOUBLE, reason_code STRING, latency_us BIGINT"


def resolve_version(client, name, target, version):
    """The version to score. Champion: the @champion alias (a --model-version must match it). Candidate: required."""
    champion = str(client.get_model_version_by_alias(name, "champion").version)
    if target == C.CHAMPION:
        if version not in (None, "") and str(version) != champion:
            raise SystemExit(f"--target champion scores @champion (v{champion}), not v{version}; use --target candidate")
        return champion
    if version in (None, ""):
        raise SystemExit("--target candidate needs --model-version")
    return str(int(version))


def scorer(booster_raw, root):
    """mapInPandas function with the booster bytes in its closure (serverless has no sparkContext.broadcast)."""
    def score(batches):
        import time
        sys.path.insert(0, root)
        import numpy as np
        import pandas as pd
        import xgboost
        from src.features import definitions
        from src.model import explain
        booster = xgboost.Booster()
        booster.load_model(bytearray(booster_raw))
        booster.set_param({"nthread": 1})  # one core per Spark task; OpenMP across tasks oversubscribes the node
        for b in batches:
            t0 = time.perf_counter_ns()
            r = explain.explain(booster, b[definitions.MODEL_FEATURE_NAMES].astype(np.float64))
            top = np.abs(r["contributions"]).argmax(axis=1)
            us = (time.perf_counter_ns() - t0) // 1000 // max(len(b), 1)
            yield pd.DataFrame({"score_event_id": b["score_event_id"], "fraud_score": r["score"],
                                "reason_code": [definitions.MODEL_FEATURE_NAMES[j] for j in top], "latency_us": us})
    return score


class Writer:
    """Every table change goes through here and is checked against candidate.WRITES[target] first."""

    def __init__(self, spark, catalog, target):
        self.spark, self.catalog, self.target = spark, catalog, target

    def table(self, key):
        if key not in C.WRITES[self.target]:
            raise RuntimeError(f"batch_score --target {self.target} may not write {'.'.join(key)}")
        return config.table(self.catalog, *key)

    def sql(self, key, stmt):
        self.spark.sql(stmt.format(t=self.table(key)))

    def insert(self, df, key):
        df.write.insertInto(self.table(key))


def write_scores(spark, writer, out, version):
    """Replace this run's rows: the version's rows in the candidate table, or the issuer rows of the champion's."""
    t = lambda key: config.table(writer.catalog, *key)  # noqa: E731
    if writer.target == C.CANDIDATE:
        for stmt in C.ddl(writer.catalog):
            writer.sql(C.CANDIDATE_TABLE, stmt)
        writer.sql(C.CANDIDATE_TABLE, "DELETE FROM {t} WHERE " + C.version_where(version))
        writer.insert(out, C.CANDIDATE_TABLE)
        return t(C.CANDIDATE_TABLE), C.version_where(version)
    residue = f"pmod(score_event_id, 4) = {SOURCE_INDEX}"
    writer.sql(C.SCORE_EVENT, "DELETE FROM {t} WHERE " + residue)
    writer.sql(C.SCORE_EVENT_EXT, "DELETE FROM {t} WHERE " + residue)
    writer.insert(out, C.SCORE_EVENT)
    # The ext rows come from the rows just written, so the scoring runs once without a checkpoint.
    ext = spark.table(t(C.SCORE_EVENT)).where(residue).select("score_event_id", F.lit(SOURCE).alias("score_source"))
    writer.insert(ext, C.SCORE_EVENT_EXT)
    return t(C.SCORE_EVENT), residue


def main(argv=None, load_booster=None, client=None):
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--target", choices=C.TARGETS, default=C.CHAMPION)
    ap.add_argument("--model-version", default=None)
    args = ap.parse_args(argv)
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")

    mlflow.set_registry_uri("databricks-uc")
    name = f"{catalog}.fraud_ml.{MODEL}"
    version = resolve_version(client or mlflow.MlflowClient(), name, args.target, args.model_version)
    load = load_booster or (lambda uri: bytes(mlflow.xgboost.load_model(uri).save_raw("json")))
    booster_raw = load(f"models:/{name}/{version}")

    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
    feats = spark.table(t("fraud_ml", "auth_features")).withColumn("score_event_id", F.col("authorization_id") * 4 + SOURCE_INDEX)
    if args.target == C.CANDIDATE:
        feats = feats.where(F.col("split").isin(*C.CANDIDATE_SPLITS))
    # auth_features is a handful of files; spread the TreeSHAP work over every core.
    scored = (feats.select("score_event_id", *D.MODEL_FEATURE_NAMES).repartition(SCORE_PARTITIONS)
              .mapInPandas(scorer(booster_raw, str(ROOT)), SCORED))

    th = cfg["vendor_sim"]["thresholds"]
    rule_ids = routing_seed.rule_ids(cfg)
    rule_map = F.create_map(*[x for code, (rid, _) in rule_ids.items() for x in (F.lit(code), F.lit(rid))])
    score_col = F.round(F.col("fraud_score"), 2).cast("decimal(18,2)")
    band = F.lit("critical")
    for hi, label in reversed(vendor_sim.BANDS):  # same bands as the simulated sources
        band = F.when(F.col("fraud_score") < hi, label).otherwise(band)
    action = (F.when(F.col("fraud_score") >= th["decline"], "decline").when(F.col("fraud_score") >= th["review"], "review")
              .otherwise("approve"))
    a = spark.table(t("transaction", "authorization")).select(
        "authorization_id", "payment_txn_id", "cardholder_profile_id", "merchant_id", "payment_channel", "amount_requested",
        "request_timestamp")
    rows = (feats.select("score_event_id", "authorization_id", "segment_code").join(scored, "score_event_id").join(a, "authorization_id")
            .withColumn("latency_ms", F.greatest(F.lit(1), F.round(F.col("latency_us") / 1000)).cast("bigint")))
    # The candidate table is created LIKE fraud.score_event, so both targets take the same columns.
    target = spark.table(t(*C.SCORE_EVENT)).schema
    values = {
        "fraud_rule_id": F.coalesce(rule_map[F.col("segment_code")], F.lit(rule_ids["FALLBACK"][0])),
        "fraud_score": score_col, "score_band": band, "recommended_action": action, "decision": F.lit(None),
        "reason_code": F.col("reason_code"), "model_version": F.lit(str(version)),
        "latency_ms": F.col("latency_ms").cast("string"), "feature_set_hash": F.lit(D.feature_set_hash()),
        "event_source": F.lit("ml_model"),
        "event_timestamp": F.timestamp_millis(F.unix_millis("request_timestamp") + F.col("latency_ms")),
        "channel": F.when(F.col("payment_channel") == "online", "web").otherwise(F.col("payment_channel")),
        "transaction_amount": F.col("amount_requested"), "is_high_risk": F.col("fraud_score") >= th["review"],
    }
    def col_for(name):
        return values[name] if name in values else F.col(name) if name in rows.columns else F.lit(None)

    out = rows.select([col_for(f.name).cast(f.dataType).alias(f.name) for f in target])
    table, where = write_scores(spark, Writer(spark, catalog, args.target), out, version)
    n = spark.table(table).where(where).count()
    print(f"BATCH_SCORE {name} v{version} -> {table} ({args.target}): {n} issuer_inhouse score events")
    return table, version, n


if __name__ == "__main__":
    main()
