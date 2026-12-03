"""Job task: promote a candidate issuer model to @champion, only on gate rows (D4, docs/RETRAIN-PLAN.md).

Refuses unless fraud_ops.gate_run rows at the deployed git SHA (plant none, latest per gate) show:
  - T4 on the candidate (config.candidate_version = N) passed, and T2 and T7 passed;
  - T1 measured cleanly (metrics.measured_cleanly: no harness error, zero failures) and its delay_60ms plant
    failed as planted while measuring cleanly. T1's own passed stays the 50 ms design target, which the build
    does not meet (a stated limit); promotion keys on the clean measurement, not on passed (decision 1,
    integrator 2026-10-23, reversible, logged for Spencer);
  - the candidate's hero cut (relative_reduction) is at least the champion's, from a T4 row on the
    champion at the same SHA and the same labels (label mode, cutoff, seed, splits);
  - the candidate's source matrix has at least one segment a non-issuer source wins.
Then it sets @champion on N (the old champion keeps @previous_champion for a rollback). The job's later
tasks rescore fraud.score_event (batch_score --target champion --model-version N) and re-log
fraud_scoring_service (log_scoring_model); --report prints the new serving version for the integrator
to set as bundle variable scoring_service_version.
"""
import json
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import config  # noqa: E402

MODEL = "issuer_inhouse_xgb"
SERVICE = "fraud_scoring_service"
REQUIRED = ("T2", "T1", "T7")
MUST_PASS = ("T2", "T7")  # T1 counts on measured_cleanly (module docstring)
T1_PLANT = "delay_60ms"
# What makes two T4 rows comparable: same labels on the same history.
LABEL_KEYS = ("label_mode", "label_train_cutoff_day", "label_t4_as_of_days_after_history_end", "seed", "data_seed",
              "splits", "start_date")


def latest(rows, gate_id, sha, where=lambda r: True, plant="none"):
    """Latest row for gate_id at sha with that plant (none by default) that matches `where`, or None."""
    hits = [r for r in rows if r["gate_id"] == gate_id and r["git_sha"] == sha and r["plant"] == plant and where(r)]
    return max(hits, key=lambda r: r["run_ts"]) if hits else None


def is_true(v):
    return v is True or str(v).lower() == "true"


def parsed(r):
    return {**r, "metrics": json.loads(r["metrics"] or "{}"), "config": json.loads(r["config"] or "{}")}


def refusals(rows, sha, candidate_version, champion_version):
    """Why candidate_version may not be promoted, from fraud_ops.gate_run rows; empty means promote."""
    rows = [parsed(r) for r in rows]
    n, champ = str(int(candidate_version)), str(champion_version)
    out = []
    if n == champ:
        out.append(f"v{n} is already @champion")
    cand = latest(rows, "T4", sha, lambda r: r["config"].get("candidate_version") == n)
    if cand is None:
        out.append(f"no T4 row on candidate v{n} at {sha}")
    elif not is_true(cand["passed"]):
        out.append(f"T4 on candidate v{n} failed at {sha} (run {cand['run_id']})")
    for gate in MUST_PASS:
        r = latest(rows, gate, sha)
        if r is None:
            out.append(f"no {gate} row at {sha}")
        elif not is_true(r["passed"]):
            out.append(f"{gate} failed at {sha} (run {r['run_id']})")
    t1, t1_plant = latest(rows, "T1", sha), latest(rows, "T1", sha, plant=T1_PLANT)
    if t1 is None:
        out.append(f"no T1 row at {sha}")
    elif not is_true(t1["metrics"].get("measured_cleanly")):
        out.append(f"T1 did not measure cleanly at {sha} (run {t1['run_id']})")
    if t1_plant is None:
        out.append(f"no T1 {T1_PLANT} plant row at {sha}")
    elif is_true(t1_plant["passed"]):
        out.append(f"T1 {T1_PLANT} plant passed at {sha} (run {t1_plant['run_id']}): the gate did not fail as planted")
    elif not is_true(t1_plant["metrics"].get("measured_cleanly")):
        out.append(f"T1 {T1_PLANT} plant did not measure cleanly at {sha} (run {t1_plant['run_id']})")
    if cand is not None:
        labels = {k: cand["config"].get(k) for k in LABEL_KEYS}
        base = latest(rows, "T4", sha, lambda r: r["config"].get("candidate_version") is None
                      and str(r["config"].get("model_version")) == champ
                      and {k: r["config"].get(k) for k in LABEL_KEYS} == labels)
        if base is None:
            out.append(f"no T4 row on champion v{champ} at {sha} with the candidate's labels {labels}")
        else:
            cut, base_cut = cand["metrics"].get("relative_reduction"), base["metrics"].get("relative_reduction")
            if cut is None or base_cut is None or float(cut) < float(base_cut):
                out.append(f"candidate v{n} hero cut {cut} is below champion v{champ}'s {base_cut} on the same labels")
        if not cand["metrics"].get("matrix_non_issuer_segments"):
            out.append(f"candidate v{n} source matrix has no segment a non-issuer source wins")
    return out


def gate_rows(spark, catalog, sha):
    t = config.table(catalog, "fraud_ops", "gate_run")
    return [r.asDict() if hasattr(r, "asDict") else dict(r) for r in spark.sql(
        f"SELECT gate_id, run_id, run_ts, git_sha, plant, passed, metrics, config FROM {t} "
        f"WHERE git_sha = '{sha}' AND (plant = 'none' OR (gate_id = 'T1' AND plant = '{T1_PLANT}')) "
        f"AND gate_id IN ('T4', {', '.join(repr(g) for g in REQUIRED)})").collect()]


def promote(spark, client, catalog, sha, candidate_version):
    name = f"{catalog}.fraud_ml.{MODEL}"
    champion = str(client.get_model_version_by_alias(name, "champion").version)
    why = refusals(gate_rows(spark, catalog, sha), sha, candidate_version, champion)
    if why:
        raise SystemExit("PROMOTE refused:\n  - " + "\n  - ".join(why))
    n = str(int(candidate_version))
    client.set_registered_model_alias(name, "previous_champion", champion)
    client.set_registered_model_alias(name, "champion", n)
    print(f"PROMOTE {name}: v{n} @champion (was v{champion}, now @previous_champion) on gate rows at {sha}")
    return n, champion


def report(client, catalog):
    svc = client.get_model_version_by_alias(f"{catalog}.fraud_ml.{SERVICE}", "champion")
    src = client.get_model_version_by_alias(f"{catalog}.fraud_ml.{MODEL}", "champion")
    print(f"PROMOTE serving: set bundle variable scoring_service_version={svc.version} "
          f"({SERVICE} v{svc.version} serves {MODEL} v{src.version})")
    return str(svc.version)


def main(argv=None, client=None, spark=None):
    ap = config.parser(__doc__)
    ap.add_argument("--git-sha", required=True)
    ap.add_argument("--model-version", default=None)
    ap.add_argument("--report", action="store_true", help="print the serving version after log_scoring_model")
    args = ap.parse_args(argv)
    catalog = config.check_catalog(args)
    import mlflow
    mlflow.set_registry_uri("databricks-uc")
    client = client or mlflow.MlflowClient()
    if args.report:
        return report(client, catalog)
    if args.model_version in (None, ""):
        raise SystemExit("--model-version is required")
    if spark is None:
        from pyspark.sql import SparkSession
        spark = SparkSession.builder.getOrCreate()
    return promote(spark, client, catalog, args.git_sha, args.model_version)


if __name__ == "__main__":
    main()
