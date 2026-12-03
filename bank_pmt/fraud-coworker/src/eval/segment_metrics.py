"""Job segment_metrics_eval (F7, FR-5, D15): writes fraud.segment_metrics and logs one MLflow run per refresh.

False-decline rate, fraud catch and approval rate by segment and score source on the T4 test window,
for the 72 segments x 4 sources (scope segment) and the tier-filtered hero cohort (scope hero,
network_di and issuer_inhouse). The population, labels and decision rules are T4's
(src/gates/t4_offline_eval.py), so the network_di and issuer_inhouse rows equal the latest passing
unplanted fraud_ops.t4_offline_result rows (AC-8):

- network_di: the routing version 1 decision (network DI plus static rules), auth_status = 'declined'.
- issuer_inhouse: score at or above that T4 run's t_star (chosen on validation).
- plaid, ews: score at or above the segment's fraud_ops.t4_source_matrix threshold_used from the same T4 run
  (80% catch chosen on validation, Beat 2); a segment the matrix leaves out uses its version 1
  decline_threshold. decision_rule says which.

A score rule has no review band, so approved = not declined; for network_di a referral is not approved.
Refuses to run without a passing unplanted T4 row (R1). Every row carries the MLflow run id and the T4 run id.
"""
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from src.common import segments, t7safe  # noqa: E402

SOURCES = ("network_di", "plaid", "ews", "issuer_inhouse")
HERO_SOURCES = ("network_di", "issuer_inhouse")
HERO_CODE = "HERO"
EXPERIMENT_DIR = "fraud-demo-mlflow"
COUNTS = ("n_auth", "n_good", "n_fraud", "declined_good", "declined_fraud")
RULE_NETWORK = "routing version 1 decision (network DI plus static rules): auth_status = declined"
RULE_T_STAR = "score >= t_star (T4, chosen on validation)"
RULE_MATRIX = "score >= fraud_ops.t4_source_matrix threshold_used (80% catch, chosen on validation)"
RULE_V1 = "score >= routing version 1 decline_threshold (segment not in the source matrix)"


def window_label(start, end):
    return f"the last {(end.date() - start.date()).days + 1} days"


def counts(declined, approved, is_fraud):
    declined, approved, fraud = (np.asarray(x, bool) for x in (declined, approved, is_fraud))
    n_fraud = int(fraud.sum())
    c = {"n_auth": int(len(fraud)), "n_good": int(len(fraud) - n_fraud), "n_fraud": n_fraud,
         "declined_good": int((declined & ~fraud).sum()), "declined_fraud": int((declined & fraud).sum())}
    div = lambda a, n: a / n if n else None  # noqa: E731
    c.update(false_decline_rate=div(c["declined_good"], c["n_good"]), fraud_catch=div(c["declined_fraud"], n_fraud),
             approval_rate=div(int(approved.sum()), c["n_auth"]))
    return c


def decide(g, source, threshold):
    """(declined, approved) for one source's rule over frame g."""
    if source == "network_di":
        return (g["auth_status"] == "declined").to_numpy(), (g["auth_status"] == "approved").to_numpy()
    declined = (g[source].astype(float) >= threshold).to_numpy()
    return declined, ~declined


def plaid_ews_rule(segment, source, matrix, v1):
    if (segment, source) in matrix:
        return matrix[(segment, source)], RULE_MATRIX
    return v1[segment], RULE_V1


def compute(df, *, t_star, matrix, v1):
    """Metric rows (without run ids and window) from a test-window frame with columns segment_code,
    is_hero_cohort, is_fraud, auth_status and one score column per source. matrix: (segment, source) ->
    threshold_used; v1: segment -> version 1 decline_threshold."""
    out = []

    def row(scope, code, g, source, threshold, rule):
        declined, approved = decide(g, source, threshold)
        out.append({"scope": scope, "segment_code": code, "score_source": source, "decision_rule": rule,
                    "threshold_used": None if threshold is None else float(threshold), "t_star": float(t_star),
                    "is_hero_segment": code == HERO_CODE or code in segments.HERO_SEGMENTS,
                    **counts(declined, approved, g["is_fraud"])})

    for code, g in sorted(df.groupby("segment_code"), key=lambda kv: kv[0]):
        for source in SOURCES:
            if source == "network_di":
                row("segment", code, g, source, v1.get(code), RULE_NETWORK)
            elif source == "issuer_inhouse":
                row("segment", code, g, source, t_star, RULE_T_STAR)
            else:
                row("segment", code, g, source, *plaid_ews_rule(code, source, matrix, v1))
    hero = df[df["is_hero_cohort"].astype(bool)]
    row("hero", HERO_CODE, hero, "network_di", None, RULE_NETWORK)
    row("hero", HERO_CODE, hero, "issuer_inhouse", t_star, RULE_T_STAR)
    return out


def mlflow_metrics(rows):
    """<source>.<segment>.fdr|catch|approval_rate for every row whose rate is defined."""
    names = {"false_decline_rate": "fdr", "fraud_catch": "catch", "approval_rate": "approval_rate"}
    return {f"{r['score_source']}.{r['segment_code']}.{short}": float(r[k])
            for r in rows for k, short in names.items() if r[k] is not None and not math.isnan(r[k])}


def t4_sql(catalog):
    # Champion runs only, as the app and injector_pick read (52ed0dc). A candidate T4 run writes plant 'none' rows
    # too; on 10/23 the 12:01Z refresh took a candidate v4 t* and applied it to champion v2 scores, so the agent saw
    # issuer catch 65% on the hero cohort and left every hero segment out (prop-20261023-2).
    return f"""
      SELECT run_id, t_star FROM `{catalog}`.fraud_ops.t4_offline_result
      WHERE plant = 'none' AND scope = 'hero' AND split = 'test' AND passed
        AND run_id IN (SELECT run_id FROM `{catalog}`.fraud_ops.gate_run
                       WHERE gate_id = 'T4' AND get_json_object(config, '$.candidate_version') IS NULL)
      ORDER BY run_ts DESC LIMIT 1"""


def population_rows(spark, catalog, split):
    """The segment_metrics rows for the champion T4 run, computed on one split of fraud_ml.auth_features. The job uses "test";
    the T4L gate's shift_window plant computes "validation" to prove the gate catches a shifted window (AC-7)."""
    from pyspark.sql import functions as F

    from src.common import config, ids
    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
    t4 = spark.sql(t4_sql(catalog)).collect()
    if not t4:
        raise SystemExit("segment_metrics_eval: no passing unplanted T4 hero row in fraud_ops.t4_offline_result (R1)")
    t4_run_id, t_star = t4[0]["run_id"], float(t4[0]["t_star"])
    matrix = {(r["segment_code"], r["source"]): float(r["threshold_used"]) for r in spark.sql(
        f"SELECT segment_code, source, threshold_used FROM {t('fraud_ops', 't4_source_matrix')} "
        f"WHERE run_id = '{t4_run_id}' AND threshold_used IS NOT NULL").collect()}
    v1 = {r["segment_code"]: float(r["decline_threshold"]) for r in spark.sql(
        f"""SELECT get_json_object(condition_logic, '$.segment_code') AS segment_code,
                   CAST(get_json_object(condition_logic, '$.decline_threshold') AS DOUBLE) AS decline_threshold
            FROM {t('fraud', 'rule_version')} WHERE version_number = '1'
              AND get_json_object(condition_logic, '$.segment_code') IS NOT NULL""").collect()}

    # T4's population: fraud_ml.auth_features test split with all four scores (score_event_id = authorization_id * 4 + k).
    idx = {s: ids.SCORE_SOURCES.index(s) for s in SOURCES}
    scores = (spark.table(t("fraud", "score_event")).select("authorization_id", "fraud_score", F.pmod("score_event_id", 4).alias("k"))
              .groupBy("authorization_id").pivot("k", list(idx.values())).agg(F.first(F.col("fraud_score").cast("double"))))
    scores = scores.select("authorization_id", *[F.col(str(i)).alias(s) for s, i in idx.items()])
    test = spark.table(t("fraud_ml", "auth_features")).where(f"split = '{split}'")
    bounds = test.agg(F.min("request_timestamp").alias("s"), F.max("request_timestamp").alias("e")).collect()[0]
    df = (test.select("authorization_id", "segment_code", "is_hero_cohort", "is_fraud", "auth_status")
          .join(scores, "authorization_id").toPandas())
    rows = compute(df, t_star=t_star, matrix=matrix, v1=v1)
    return rows, t4_run_id, t_star, matrix, bounds


def main():
    from src.common import config
    ap = config.parser(__doc__)
    ap.add_argument("--run-id", required=True, help="Jobs run id ({{job.run_id}})")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    import mlflow
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.sim import live_tables
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
    live_tables.ensure_tables(spark, catalog)

    rows, t4_run_id, t_star, matrix, bounds = population_rows(spark, catalog, "test")

    w = WorkspaceClient()
    user = w.current_user.me().user_name
    w.workspace.mkdirs(f"/Users/{user}/{EXPERIMENT_DIR}")
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(f"/Users/{user}/{EXPERIMENT_DIR}/segment_metrics")
    metrics_run_id = f"sm-{t7safe.group(args.run_id)}"  # digit-grouped: T7 (t7safe)
    start, end = bounds["s"].replace(tzinfo=timezone.utc), bounds["e"].replace(tzinfo=timezone.utc)
    common = {"metrics_run_id": metrics_run_id, "t4_run_id": t4_run_id, "computed_at": datetime.now(timezone.utc),
              "window_start": start, "window_end": end, "window_label": window_label(start, end)}
    with mlflow.start_run(run_name=metrics_run_id) as run:
        mlflow.log_params({"metrics_run_id": metrics_run_id, "t4_run_id": t4_run_id, "t_star": t_star, "split": "test",
                           "window_label": common["window_label"], "n_matrix_thresholds": len(matrix)})
        mlflow.log_metrics(mlflow_metrics(rows))
        rows = [{**common, "mlflow_run_id": run.info.run_id, **r} for r in rows]
        mlflow.log_dict([{k: v.isoformat() if isinstance(v, datetime) else v for k, v in r.items()} for r in rows],
                        "segment_metrics.json")

    schema = spark.table(t("fraud", "segment_metrics")).schema
    spark.createDataFrame([tuple(r[f.name] for f in schema) for r in rows], schema) \
        .write.insertInto(t("fraud", "segment_metrics"))
    n_seg = sum(r["scope"] == "segment" for r in rows)
    print(f"SEGMENT_METRICS {json.dumps({'metrics_run_id': metrics_run_id, 'segment_rows': n_seg, 'hero_rows': len(rows) - n_seg, 'mlflow_run_id': rows[0]['mlflow_run_id'], 't4_run_id': t4_run_id})}")


if __name__ == "__main__":
    main()
