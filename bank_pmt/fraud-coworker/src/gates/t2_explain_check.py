"""Gate job T2 explainability (FR-13). Sends 2,000 test-window authorizations through the
endpoint and checks that every issuer_inhouse score carries 5 TreeSHAP reasons with feature
names from definitions.py, and that inhouse_base_value + sum(all contributions) equals
inhouse_margin within 1e-3 (the full vector comes from request param explain=full).

Plant drop_reasons runs against the scratch endpoint (FRAUD_DEMO_PLANT=drop_reasons empties the
reasons of every 10th record in a batch), which is deleted in `finally`. Batches are a multiple
of 10 records so the plant hits exactly 200 of 2,000.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.features import definitions as D  # noqa: E402
from src.serving import contract  # noqa: E402

GATE = "T2"
N_RECORDS, BATCH, TOL = 2000, 50, 1e-3


def check_records(preds):
    """Counts per failure kind over decoded response records (pure, unit-tested)."""
    names = set(D.MODEL_FEATURE_NAMES)
    c = {"n_records": len(preds), "n_inhouse": 0, "missing_reasons": 0, "wrong_reason_count": 0, "bad_feature": 0,
         "additivity_fail": 0, "reasons_not_top5": 0, "max_additivity_err": 0.0}
    for p in preds:
        if not any(s["source"] == "issuer_inhouse" for s in p["scores"]):
            continue
        c["n_inhouse"] += 1
        reasons = p.get("inhouse_reasons") or []
        if not reasons:
            c["missing_reasons"] += 1
        elif len(reasons) != 5:
            c["wrong_reason_count"] += 1
        if any(r["feature"] not in names for r in reasons):
            c["bad_feature"] += 1
        full = p.get(contract.FULL_CONTRIBUTIONS) or []
        err = abs(p["inhouse_base_value"] + sum(x["contribution"] for x in full) - p["inhouse_margin"]) if full else float("inf")
        c["max_additivity_err"] = max(c["max_additivity_err"], err)
        if err > TOL:
            c["additivity_fail"] += 1
        top = [x["feature"] for x in sorted(full, key=lambda x: -abs(x["contribution"]))[:5]]
        if reasons and [r["feature"] for r in reasons] != top:
            c["reasons_not_top5"] += 1
    return c


def passed(c, n_expected=N_RECORDS):
    return (c["n_records"] == n_expected and c["n_inhouse"] == n_expected and c["max_additivity_err"] <= TOL
            and all(c[k] == 0 for k in ("missing_reasons", "wrong_reason_count", "bad_feature", "additivity_fail",
                                        "reasons_not_top5", "http_errors")))


def run_checks(client, records):
    preds, http_status = [], {}
    for i in range(0, len(records), BATCH):
        status, out = client.query(records[i:i + BATCH], params={contract.EXPLAIN_PARAM: contract.EXPLAIN_FULL})
        if status != 200:
            http_status[str(status)] = http_status.get(str(status), 0) + 1
            continue
        preds.extend(out)
    c = check_records(preds)
    c["http_errors"], c["http_error_status"] = sum(http_status.values()), http_status
    return c


def main():
    from src.gates import gate_record, plants
    ap = gate_record.parser(__doc__, GATE)
    ap.add_argument("--endpoint", required=True)
    args = ap.parse_args()
    from src.common import config
    catalog = config.check_catalog(args)
    plant = plants.check(GATE, args.plant)
    rid = gate_record.run_id(args)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.gates.endpoint_client import EndpointClient
    from src.gates.scratch_endpoint import scratch
    from src.serving import sample_requests
    spark = SparkSession.builder.getOrCreate()
    w = WorkspaceClient()
    rows = [r.asDict() for r in spark.sql(sample_requests.request_sql(catalog, limit=N_RECORDS)).collect()]
    records = sample_requests.to_records(rows)

    report = {}
    try:
        if plant == plants.NONE:
            report["endpoint"] = args.endpoint
            report.update(run_checks(EndpointClient(w, args.endpoint), records))
        else:
            with scratch(w, args.endpoint, plant, report) as name:
                report["endpoint"] = name
                report.update(run_checks(EndpointClient(w, name), records))
    except Exception as e:  # noqa: BLE001 - record the failed run, then exit non-zero
        report["error"] = f"{type(e).__name__}: {e}"
    ok = "error" not in report and passed(report, len(records)) and len(records) == N_RECORDS
    run_cfg = {"catalog": catalog, "n_records": N_RECORDS, "batch": BATCH, "tolerance": TOL, "split": "test",
               "explain_param": contract.EXPLAIN_FULL}
    gate_record.write(spark, catalog, args, rid, ok, report, run_cfg)
    if not ok:
        raise SystemExit(f"T2 failed (plant={plant}): {report}")


if __name__ == "__main__":
    main()
