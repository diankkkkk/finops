"""Gate job T4 offline (FR-14, Design T4 method). Hero cohort, held-out labeled history.

Baseline decline = auth_status 'declined' (routing version 1, network DI plus static rules).
In-house decline = issuer_inhouse score >= t*, where t* is the highest threshold whose
hero-cohort fraud catch on the VALIDATION window is at least the baseline's validation catch
plus a margin of CATCH_MARGIN_Z binomial standard errors (amended by Spencer 2026-10-20: matching
catch exactly on validation makes the test comparison a coin flip).
t* is never tuned on the test window. Pass when, on test, FDR_inhouse <= 0.70 * FDR_baseline
and catch_inhouse >= catch_baseline. Plant swap_scores puts the network DI score (after static
rules, the score the baseline decides on) in place of the in-house score. Plant inhouse_shuffled
(Genie A13) permutes the in-house scores within the hero cohort of each split, so the model keeps
its score distribution but loses its signal.

--candidate-version N (D3, docs/RETRAIN-PLAN.md) reads the issuer scores, for the hero cut and the
matrix, from fraud_ml.candidate_score_event version N; without it T4 reads fraud.score_event as before.
The gate_run config records the table, the version and holdout_status (src/common/holdout.py).
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import math  # noqa: E402

import numpy as np  # noqa: E402

GATE = "T4"
# At least 30% fewer hero false declines, the Demo PRD bar (Rev 3, Spencer 2026-10-26). History: lowered to 20% on
# 2026-10-22 after the three-segment cohort measured 21.6% on ground truth (06da14f); the v4 champion measures 42.7%,
# so the PRD bar is back. The cohort was never changed to clear a bar. Recorded in BUILD-SPEC.
MAX_RATIO = 0.70
CATCH_MARGIN_Z = 2.0  # fixed before any rerun (Spencer 2026-10-20)
N_BOOT, BOOT_SEED = 1000, 20261020


def rates(declined, is_fraud):
    declined, is_fraud = np.asarray(declined, bool), np.asarray(is_fraud, bool)
    n_fraud, n_good = int(is_fraud.sum()), int((~is_fraud).sum())
    return {"n_good": n_good, "n_fraud": n_fraud,
            "fdr": float((declined & ~is_fraud).sum() / n_good) if n_good else float("nan"),
            "catch": float((declined & is_fraud).sum() / n_fraud) if n_fraud else float("nan")}


def choose_t_star(scores, is_fraud, target_catch):
    """Highest threshold t with share(fraud score >= t) >= target_catch: the k-th highest
    fraud score, k = ceil(target_catch * n_fraud)."""
    fraud_scores = np.sort(np.asarray(scores, float)[np.asarray(is_fraud, bool)])[::-1]
    if not len(fraud_scores):
        return float("inf")  # no validation fraud: decline nothing, so the catch clause fails cleanly
    k = max(1, math.ceil(round(target_catch * len(fraud_scores), 9)))
    return float(fraud_scores[min(k, len(fraud_scores)) - 1])


def relative_reduction(fdr_inhouse, fdr_baseline):
    return 1.0 - fdr_inhouse / fdr_baseline if fdr_baseline > 0 else float("nan")


def bootstrap_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    """95% percentile interval of the relative reduction over n resamples of the test rows."""
    rng = np.random.default_rng(seed)
    good = ~np.asarray(is_fraud, bool)
    b = (np.asarray(base_declined, bool) & good).astype(np.int64)
    i = (np.asarray(in_declined, bool) & good).astype(np.int64)
    m = len(b)
    out = np.empty(n)
    for r in range(n):
        idx = rng.integers(0, m, m)
        nb = b[idx].sum()
        out[r] = 1.0 - i[idx].sum() / nb if nb else np.nan
    lo, hi = np.nanpercentile(out, [2.5, 97.5])
    return float(lo), float(hi)


def paired_catch_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    """95% interval of catch_inhouse - catch_baseline, resampling the same fraud cases for both."""
    rng = np.random.default_rng(seed)
    fraud = np.asarray(is_fraud, bool)
    b = np.asarray(base_declined, bool)[fraud].astype(float)
    i = np.asarray(in_declined, bool)[fraud].astype(float)
    if not len(b):
        return float("nan"), float("nan")
    d = np.empty(n)
    for r in range(n):
        idx = rng.integers(0, len(b), len(b))
        d[r] = i[idx].mean() - b[idx].mean()
    lo, hi = np.percentile(d, [2.5, 97.5])
    return float(lo), float(hi)


MATRIX_CATCH, MATRIX_MIN_FRAUD = 0.80, 30
MATRIX_SOURCES = ("network_di", "plaid", "ews", "issuer_inhouse")


def issuer_scores(spark, catalog, candidate_version=None):
    """Issuer in-house rows as (score_event_id, authorization_id, fraud_score, model_version) and where they came from:
    the candidate table for one version, or the issuer residue of fraud.score_event (the champion's)."""
    from src.common import config, ids
    from src.model import candidate
    if candidate_version not in (None, ""):
        table = candidate.CANDIDATE_TABLE
        where = candidate.version_where(candidate_version)
    else:
        table = candidate.SCORE_EVENT
        where = f"pmod(score_event_id, 4) = {ids.SCORE_SOURCES.index('issuer_inhouse')}"
    df = (spark.table(config.table(catalog, *table)).where(where)
          .select("score_event_id", "authorization_id", "fraud_score", "model_version"))
    return df, ".".join(table)


def matrix_scores(spark, catalog, issuer):
    """All four sources' score rows for the matrix: the simulated three from fraud.score_event, the issuer from `issuer`."""
    from src.common import config, ids
    from src.model import candidate
    others = (spark.table(config.table(catalog, *candidate.SCORE_EVENT))
              .where(f"pmod(score_event_id, 4) != {ids.SCORE_SOURCES.index('issuer_inhouse')}")
              .select("score_event_id", "authorization_id", "fraud_score"))
    return others.unionByName(issuer.select("score_event_id", "authorization_id", "fraud_score"))


def run_config(cfg, catalog, score_source, score_table, versions, candidate_version, data_seed):
    """fraud_ops.gate_run config: the method, the labels, which scores were read, and whether the test window is fresh."""
    from src.common import holdout
    from src.features import labels
    return {"catalog": catalog, "splits": cfg["splits"], "start_date": cfg["start_date"], "t_star_from": "validation",
            "seed": cfg["seed"], "holdout": cfg.get("holdout", {"status": "reused"}),
            "catch_margin_z": CATCH_MARGIN_Z,
            "max_ratio": MAX_RATIO, "score_source": score_source, "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED},
            "score_table": score_table, "model_version": versions[0] if len(versions) == 1 else list(versions),
            "candidate_version": None if candidate_version in (None, "") else str(int(candidate_version)),
            "data_seed": None if data_seed is None else int(data_seed), "holdout_status": holdout.status(cfg, data_seed),
            **labels.gate_config(cfg)}


def source_matrix(df, catch=MATRIX_CATCH, min_fraud=MATRIX_MIN_FRAUD):
    """AC-25. df: columns split, segment_code, is_fraud and one score column per source. For each segment with
    at least min_fraud test fraud, each source's threshold is chosen on validation in that segment (the k-th
    highest validation fraud score at `catch`, as choose_t_star), then FDR and catch are measured on test."""
    out = []
    for seg, g in df.groupby("segment_code"):
        val, test = g[g.split == "validation"], g[g.split == "test"]
        if int(test.is_fraud.sum()) < min_fraud or not int(val.is_fraud.sum()):
            continue
        rows = []
        for src in MATRIX_SOURCES:
            thr = choose_t_star(val[src], val.is_fraud, catch)
            r = rates(test[src] >= thr, test.is_fraud)
            rows.append({"segment_code": seg, "source": src, "n_good": r["n_good"], "n_fraud": r["n_fraud"],
                         "threshold_used": thr, "fdr": r["fdr"], "catch": r["catch"]})
        best = min(r["fdr"] for r in rows)
        for r in rows:
            r["is_lowest_fdr"] = bool(r["fdr"] == best)
        out.extend(rows)
    return out


def matrix_summary(rows, hero_segments):
    """Segments a non-issuer source wins, and whether the issuer model is lowest in every hero segment."""
    win = {}
    for r in rows:
        if r["is_lowest_fdr"]:
            win.setdefault(r["segment_code"], set()).add(r["source"])
    others = sorted(s for s, w in win.items() if "issuer_inhouse" not in w)
    hero = [s for s in hero_segments if s in win]
    return {"non_issuer_segments": others, "hero_segments_measured": hero,
            "issuer_lowest_in_hero": bool(hero) and all("issuer_inhouse" in win[s] for s in hero)}


def target_catch(base_catch, n_fraud, z=CATCH_MARGIN_Z):
    """Baseline validation catch plus z binomial standard errors, capped at 1."""
    if not n_fraud:
        return base_catch
    return min(1.0, base_catch + z * math.sqrt(max(base_catch * (1.0 - base_catch), 0.0) / n_fraud))


def evaluate(val, test, threshold=None, z=CATCH_MARGIN_Z):
    """val/test: frames with is_fraud, baseline_declined, score (hero cohort rows only)."""
    base_val = rates(val["baseline_declined"], val["is_fraud"])
    target = target_catch(base_val["catch"], base_val["n_fraud"], z)
    t_star = choose_t_star(val["score"], val["is_fraud"], target) if threshold is None else threshold
    in_val = rates(val["score"] >= t_star, val["is_fraud"])
    base_test = rates(test["baseline_declined"], test["is_fraud"])
    in_test = rates(test["score"] >= t_star, test["is_fraud"])
    rr = relative_reduction(in_test["fdr"], base_test["fdr"])
    fdr_ok = bool(in_test["fdr"] <= MAX_RATIO * base_test["fdr"])
    catch_ok = bool(in_test["catch"] >= base_test["catch"])
    passed = fdr_ok and catch_ok
    failed = None if passed else ("both" if not (fdr_ok or catch_ok) else ("fdr" if not fdr_ok else "catch"))
    return {"t_star": t_star, "target_catch": target, "catch_margin_z": z, "failed_clause": failed,
            "validation": {"baseline": base_val, "inhouse": in_val},
            "test": {"baseline": base_test, "inhouse": in_test}, "relative_reduction": rr, "passed": passed}


def main():
    import yaml
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    from pyspark.sql import types as T

    from src.common import config, holdout, ids, segments
    from src.gates import gate_record, plants

    ap = gate_record.parser(__doc__, GATE)
    ap.add_argument("--config", default=str(ROOT / "src" / "data" / "config" / "generator.yml"))
    ap.add_argument("--candidate-version", default=None, help="score fraud_ml.candidate_score_event version N, not the champion")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    plant = plants.check(GATE, args.plant)
    cfg = yaml.safe_load(Path(args.config).read_text())
    rid = gate_record.run_id(args)
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731

    issuer, score_table = issuer_scores(spark, catalog, args.candidate_version)
    versions = sorted(r["model_version"] for r in issuer.select("model_version").distinct().collect())
    if args.candidate_version not in (None, "") and versions != [str(int(args.candidate_version))]:
        raise RuntimeError(f"{score_table} has no rows for version {args.candidate_version}: run batch_score_candidate first")
    data_seed = holdout.read_seed(spark, t("transaction", "authorization"))
    if plant == "swap_scores":
        score = spark.table(t("transaction", "authorization")).select("authorization_id", F.col("fraud_score").cast("double").alias("score"))
        score_source = "network_di_after_rules (plant swap_scores)"
    else:
        score = issuer.select("authorization_id", F.col("fraud_score").cast("double").alias("score"))
        score_source = "issuer_inhouse"
    rows = (spark.table(t("fraud_ml", "auth_features"))
            .where("split IN ('validation', 'test')")
            .select("authorization_id", "split", "segment_code", "is_hero_cohort", "is_fraud",
                    (F.col("auth_status") == "declined").alias("baseline_declined"))
            .join(score, "authorization_id", "left"))
    missing = rows.where("score IS NULL").count()
    # The hero flag is stored at feature-build time; a cohort change (8e5bc23, 3 segments) only reaches T4 after
    # build_training_features re-runs. Refuse to measure a stale cohort (10/21: T4 "at 3 segments" measured 2).
    stored = sorted(r[0] for r in rows.where("is_hero_cohort").select("segment_code").distinct().collect())
    if stored != sorted(segments.HERO_SEGMENTS):
        raise RuntimeError(f"fraud_ml.auth_features hero segments {stored} != HERO_SEGMENTS {sorted(segments.HERO_SEGMENTS)}: "
                           "re-run build_training_features")
    hero = rows.where("is_hero_cohort").select("split", "is_fraud", "baseline_declined", "score").toPandas()
    if plant == "inhouse_shuffled":
        rng = np.random.default_rng(BOOT_SEED)
        for split in ("validation", "test"):
            m = (hero.split == split).to_numpy()
            hero.loc[m, "score"] = rng.permutation(hero.loc[m, "score"].to_numpy())
        score_source = "issuer_inhouse (plant inhouse_shuffled)"
    val, test = hero[hero.split == "validation"], hero[hero.split == "test"]
    res = evaluate(val, test)
    ci = bootstrap_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
    catch_ci = paired_catch_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
    portfolio = rows.where("split = 'test'").agg(F.avg(F.col("is_fraud").cast("double")).alias("p")).collect()[0]["p"]
    passed = res["passed"] and missing == 0
    t_star = res["t_star"]

    # AC-25 source matrix: all four sources per segment, same 80% catch chosen on validation, compared on test.
    src_idx = {s: ids.SCORE_SOURCES.index(s) for s in MATRIX_SOURCES}
    allsc = (matrix_scores(spark, catalog, issuer).select("authorization_id", "fraud_score",
             F.pmod("score_event_id", 4).alias("k")).groupBy("authorization_id")
             .pivot("k", list(src_idx.values())).agg(F.first(F.col("fraud_score").cast("double"))))
    allsc = allsc.select("authorization_id", *[F.col(str(i)).alias(s) for s, i in src_idx.items()])
    mx = (spark.table(t("fraud_ml", "auth_features")).where("split IN ('validation', 'test')")
          .select("authorization_id", "split", "segment_code", "is_fraud").join(allsc, "authorization_id").toPandas())
    if plant == "inhouse_shuffled":
        mrng = np.random.default_rng(BOOT_SEED)
        for split in ("validation", "test"):
            m = (mx.split == split).to_numpy()
            mx.loc[m, "issuer_inhouse"] = mrng.permutation(mx.loc[m, "issuer_inhouse"].to_numpy())
    matrix = source_matrix(mx)
    msum = matrix_summary(matrix, segments.HERO_SEGMENTS)
    if matrix:
        mschema = spark.table(t("fraud_ops", "t4_source_matrix")).schema
        mcols = [f.name for f in mschema if f.name not in ("run_id", "run_ts", "plant")]
        mdf = spark.createDataFrame([tuple(None if isinstance(r[c], float) and math.isnan(r[c]) else r[c] for c in mcols)
                                     for r in matrix], T.StructType([mschema[c] for c in mcols]))
        (mdf.select(F.lit(rid).alias("run_id"), F.current_timestamp().alias("run_ts"), F.lit(plant).alias("plant"), *mcols)
         .select(*[f.name for f in mschema]).write.insertInto(t("fraud_ops", "t4_source_matrix")))

    # Every segment on test at the hero t* (input for F7 at gate 2); aggregated on Spark.
    seg = (rows.where("split = 'test'").groupBy("segment_code").agg(
        F.sum((~F.col("is_fraud")).cast("long")).alias("n_good"), F.sum(F.col("is_fraud").cast("long")).alias("n_fraud"),
        F.sum((F.col("baseline_declined") & ~F.col("is_fraud")).cast("long")).alias("fp_base"),
        F.sum(((F.col("score") >= t_star) & ~F.col("is_fraud")).cast("long")).alias("fp_in"),
        F.sum((F.col("baseline_declined") & F.col("is_fraud")).cast("long")).alias("tp_base"),
        F.sum(((F.col("score") >= t_star) & F.col("is_fraud")).cast("long")).alias("tp_in")).collect())

    schema = spark.table(t("fraud_ops", "t4_offline_result")).schema
    run_ts = F.current_timestamp()
    out = []
    for split in ("validation", "test"):
        b, i = res[split]["baseline"], res[split]["inhouse"]
        rr = relative_reduction(i["fdr"], b["fdr"])
        out.append(("hero", split, b["n_good"], b["n_fraud"], b["fdr"], i["fdr"], b["catch"], i["catch"], t_star, rr,
                    ci[0] if split == "test" else None, ci[1] if split == "test" else None,
                    passed if split == "test" else None))
    div = lambda a, n: float(a) / n if n else None  # noqa: E731
    # The shuffle plant permutes hero scores only, so segment rows would show the real model; skip them.
    for r in ([] if plant == "inhouse_shuffled" else seg):
        fb, fi = div(r.fp_base, r.n_good), div(r.fp_in, r.n_good)
        out.append((r.segment_code, "test", r.n_good, r.n_fraud, fb, fi, div(r.tp_base, r.n_fraud), div(r.tp_in, r.n_fraud),
                    t_star, relative_reduction(fi, fb) if fb else None, None, None, None))
    cols = [f.name for f in schema if f.name not in ("run_id", "run_ts", "plant")]
    body = T.StructType([schema[c] for c in cols])
    df = spark.createDataFrame([tuple(None if isinstance(v, float) and math.isnan(v) else v for v in o) for o in out], body)
    (df.select(F.lit(rid).alias("run_id"), run_ts.alias("run_ts"), F.lit(plant).alias("plant"), *cols)
     .select(*[f.name for f in schema]).write.insertInto(t("fraud_ops", "t4_offline_result")))

    bt, it = res["test"]["baseline"], res["test"]["inhouse"]
    metrics = {"t_star": t_star, "relative_reduction": res["relative_reduction"], "ci_low": ci[0], "ci_high": ci[1],
               "fdr_baseline": bt["fdr"], "fdr_inhouse": it["fdr"], "catch_baseline": bt["catch"], "catch_inhouse": it["catch"],
               "n_good": bt["n_good"], "n_fraud": bt["n_fraud"], "missing_scores": missing,
               "validation_catch_baseline": res["validation"]["baseline"]["catch"],
               "validation_catch_inhouse": res["validation"]["inhouse"]["catch"],
               "target_catch": res["target_catch"], "catch_margin_z": res["catch_margin_z"],
               "failed_clause": res["failed_clause"],
               "n_val_hero_fraud": res["validation"]["baseline"]["n_fraud"], "n_test_hero_fraud": bt["n_fraud"],
               "catch_diff_ci_low": catch_ci[0], "catch_diff_ci_high": catch_ci[1],
               "hero_fraud_rate": bt["n_fraud"] / (bt["n_fraud"] + bt["n_good"]) if (bt["n_fraud"] + bt["n_good"]) else None,
               "portfolio_fraud_rate": portfolio, "matrix_catch": MATRIX_CATCH,
               "matrix_non_issuer_segments": msum["non_issuer_segments"],
               "matrix_issuer_lowest_in_hero": msum["issuer_lowest_in_hero"]}
    run_cfg = run_config(cfg, catalog, score_source, score_table, versions, args.candidate_version, data_seed)
    gate_record.write(spark, catalog, args, rid, passed, metrics, run_cfg)
    if not passed:
        raise SystemExit(f"T4 failed (plant={plant}): relative reduction {res['relative_reduction']:.4f}")


if __name__ == "__main__":
    main()
