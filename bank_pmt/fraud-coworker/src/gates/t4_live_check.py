"""T4L, the T4 live check (gate-2 AC-7, AC-8, AC-22): the numbers the screens read trace to the champion T4 run.

For the champion run in fraud_ops.t4_offline_result (plant 'none', passed, test split):
- every segment row and the hero row match fraud.segment_metrics for network_di (today's routing) and issuer_inhouse
  within 1e-4 on n_good, n_fraud, false-decline rate and catch;
- for the current pending proposal, replay.approvals_recovered (net good declines avoided) equals the sum over its
  segments of round(n_good * fdr_baseline) - round(n_good * fdr_inhouse), and fraud_caught_baseline / _proposed equal
  the sums of round(n_fraud * catch_baseline) / round(n_fraud * catch_inhouse), exactly.
The app's own reads of the same tables are checked by the rehearsal bot (beats 2 and 3), not here.

Plant shift_window: the segment metrics are recomputed on the validation split instead of the test split (in memory,
nothing is written), so the trace must fail. Writes one fraud_ops.gate_run row with gate_id 'T4L' either way.
"""
import json
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root (as the other gates).
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

TOL = 1e-4
# segment_metrics score_source -> the fraud_ops.t4_offline_result columns it must equal.
PAIRS = {"network_di": ("fdr_baseline", "catch_baseline"), "issuer_inhouse": ("fdr_inhouse", "catch_inhouse")}


def _close(a, b):
    """Within TOL; a rate undefined on both sides (catch in a segment with no fraud) is equal, on one side only is not."""
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= TOL


def _shown(x):
    """A value as the gate row text carries it: floats at six decimals, so the row never holds a 13+ digit run (T7)."""
    return round(x, 6) if isinstance(x, float) else x


def trace_mismatches(t4_rows, sm_rows):
    """Every (scope, source, field) where segment_metrics does not equal the T4 row. t4_rows: dicts with scope ('hero'
    or a segment code), n_good, n_fraud and the four rates. sm_rows: dicts with scope ('hero'/'segment'),
    segment_code, score_source, n_good, n_fraud, false_decline_rate, fraud_catch."""
    sm = {("hero" if r["scope"] == "hero" else r["segment_code"], r["score_source"]): r for r in sm_rows}
    out = []
    for t in t4_rows:
        for source, (fdr_col, catch_col) in PAIRS.items():
            m = sm.get((t["scope"], source))
            if m is None:
                out.append(f"{t['scope']} {source}: no segment_metrics row")
                continue
            for field, want, got in (("n_good", t["n_good"], m["n_good"]), ("n_fraud", t["n_fraud"], m["n_fraud"]),
                                     ("fdr", t[fdr_col], m["false_decline_rate"]), ("catch", t[catch_col], m["fraud_catch"])):
                if not _close(want, got):
                    out.append(f"{t['scope']} {source} {field}: T4 {_shown(want)} vs segment_metrics {_shown(got)}")
    return out


def replay_mismatches(t4_rows, segment_codes, replay):
    """The pending proposal's replay against counts derived from the T4 rows of its segments, exactly."""
    rows = [t for t in t4_rows if t["scope"] in set(segment_codes)]
    if len(rows) != len(set(segment_codes)):
        return [f"T4 rows missing for {sorted(set(segment_codes) - {t['scope'] for t in rows})}"]
    derived = {
        "approvals_recovered": sum(round(t["n_good"] * t["fdr_baseline"]) - round(t["n_good"] * t["fdr_inhouse"]) for t in rows),
        "fraud_caught_baseline": sum(round(t["n_fraud"] * t["catch_baseline"]) for t in rows),
        "fraud_caught_proposed": sum(round(t["n_fraud"] * t["catch_inhouse"]) for t in rows),
    }
    return [f"replay {k}: {_shown(replay.get(k))} vs derived {_shown(v)}" for k, v in derived.items() if replay.get(k) != v]


def main():
    from src.common import config
    from src.gates import gate_record, plants

    args = gate_record.parser(__doc__, "T4L").parse_args()
    catalog = config.check_catalog(args)
    plant = plants.check("T4L", args.plant)
    rid = gate_record.run_id(args)

    from pyspark.sql import SparkSession

    from src.agent import supersede
    from src.eval import segment_metrics as SM
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731

    champion = spark.sql(SM.t4_sql(catalog)).collect()
    if not champion:
        raise SystemExit("T4L: no champion T4 run in fraud_ops.t4_offline_result")
    t4_run_id = champion[0]["run_id"]
    t4_rows = [r.asDict() for r in spark.sql(
        f"SELECT scope, n_good, n_fraud, fdr_baseline, fdr_inhouse, catch_baseline, catch_inhouse "
        f"FROM {t('fraud_ops', 't4_offline_result')} WHERE run_id = '{t4_run_id}' AND split = 'test'").collect()]

    if plant == "shift_window":
        sm_rows, _, _, _, _ = SM.population_rows(spark, catalog, "validation")  # in memory: nothing is written
        source = "recomputed on the validation split (plant)"
    else:
        sm_rows = [r.asDict() for r in spark.sql(
            f"SELECT scope, segment_code, score_source, n_good, n_fraud, false_decline_rate, fraud_catch "
            f"FROM {t('fraud', 'segment_metrics')} WHERE metrics_run_id = (SELECT max_by(metrics_run_id, computed_at) "
            f"FROM {t('fraud', 'segment_metrics')} WHERE t4_run_id = '{t4_run_id}')").collect()]
        source = "fraud.segment_metrics, latest refresh of the champion run"
    trace = trace_mismatches(t4_rows, sm_rows)

    current, _ = supersede.current_pending(supersede.SparkStore(spark), catalog)
    replay = []
    proposal_id = None
    if len(current) != 1:
        replay = [f"{len(current)} current pending proposals, need exactly 1"]
    else:
        p = current[0]
        proposal_id = p["proposal_id"]
        codes = json.loads(p["segment_codes"]) if isinstance(p["segment_codes"], str) else list(p["segment_codes"])
        rec = spark.sql(f"SELECT replay FROM {t('fraud_ops', 'routing_proposal')} WHERE proposal_id = '{proposal_id}'").collect()
        rp = json.loads(rec[0]["replay"]) if rec and isinstance(rec[0]["replay"], str) else dict(rec[0]["replay"]) if rec else {}
        replay = replay_mismatches(t4_rows, codes, rp)

    passed = not trace and not replay
    metrics = {"t4_run_id": t4_run_id, "proposal_id": proposal_id, "segment_metrics_source": source,
               "trace_rows": len(t4_rows), "trace_mismatches": trace[:20], "replay_mismatches": replay}
    gate_record.write(spark, catalog, args, rid, passed, metrics, {"tolerance": TOL, "plant": plant})
    if not passed:
        raise SystemExit(f"T4L failed: {len(trace)} trace and {len(replay)} replay mismatches")


if __name__ == "__main__":
    main()
