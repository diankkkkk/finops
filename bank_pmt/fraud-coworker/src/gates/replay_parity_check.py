"""Gate job T4P, live replay parity (gate 2 A19, the live half of AC-8, the screen-to-T4 trace).

Sends 500 test-window hero-cohort authorizations through the endpoint with replay_ref =
authorization_id and checks that every live issuer_inhouse score equals the batch score in
fraud.score_event within 1e-6, with feature_source = 'replay', the batch model version, and the
endpoint serving the champion version of fraud_ml.fraud_scoring_service. Those batch scores are the ones
fraud_ops.t4_offline_result was computed from, so a pass means the numbers on screen trace to T4.

Plant non_champion serves the newest fraud_scoring_service version that is not the champion on the
scratch endpoint (deleted in `finally`); the check must fail on it.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import ids  # noqa: E402
from src.serving import contract, sample_requests  # noqa: E402

GATE = "T4P"
N_RECORDS, BATCH, TOL = 500, 50, 1e-6
SERVICE = "fraud_scoring_service"


def request_sql(catalog, limit=N_RECORDS, salt=19):
    """Test-window hero-cohort authorizations as scoring requests, with the batch issuer score and model version."""
    c = f"`{catalog}`"
    ndi, inh = ids.SCORE_SOURCES.index("network_di"), ids.SCORE_SOURCES.index("issuer_inhouse")
    return f"""
      SELECT a.authorization_id, a.pan_record_id, a.cardholder_account_id,
             date_format(a.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS request_timestamp,
             CAST(a.amount_requested AS DOUBLE) AS amount_requested, a.currency_code, a.merchant_category_code,
             a.payment_channel, a.is_card_present, p.is_cross_border, a.card_type,
             CAST(n.fraud_score AS DOUBLE) AS network_di_score, n.reason_code AS network_di_reason_code,
             CAST(i.fraud_score AS DOUBLE) AS inhouse_score, i.model_version AS inhouse_model_version
      FROM {c}.fraud_ml.auth_features f
      JOIN {c}.transaction.authorization a ON a.authorization_id = f.authorization_id
      JOIN {c}.transaction.payment_txn p ON p.payment_txn_id = a.payment_txn_id
      JOIN {c}.fraud.score_event n ON n.score_event_id = a.authorization_id * 4 + {ndi}
      JOIN {c}.fraud.score_event i ON i.score_event_id = a.authorization_id * 4 + {inh}
      WHERE f.split = 'test' AND f.is_hero_cohort
      ORDER BY xxhash64(a.authorization_id, {salt}) LIMIT {int(limit)}"""


def replay_requests(rows):
    """Request records (REQUEST_FIELDS plus replay_ref) and the batch side keyed by authorization_id."""
    records = sample_requests.to_records(rows)
    for r in records:
        r[contract.REPLAY_REF] = str(r["authorization_id"])
    batch = {int(r["authorization_id"]): {"inhouse_score": float(r["inhouse_score"]),
                                          "model_version": str(r["inhouse_model_version"])} for r in rows}
    return records, batch


def compare(batch, preds):
    """Counts over decoded response records against the batch side (pure, unit-tested)."""
    c = {"n_responses": len(preds), "n_compared": 0, "n_mismatch": 0, "max_abs_diff": 0.0, "not_replay": 0,
         "model_version_mismatch": 0, "unexpected": 0, "examples": []}
    seen = set()
    for p in preds:
        aid = int(p["authorization_id"])
        b = batch.get(aid)
        if b is None:
            c["unexpected"] += 1
            continue
        seen.add(aid)
        live = next((s["score"] for s in p["scores"] if s["source"] == "issuer_inhouse"), None)
        diff = abs(live - b["inhouse_score"]) if live is not None else float("inf")
        c["n_compared"] += 1
        c["max_abs_diff"] = max(c["max_abs_diff"], diff)
        if diff > TOL:
            c["n_mismatch"] += 1
            if len(c["examples"]) < 5:
                c["examples"].append({"authorization_id": aid, "live": live, "batch": b["inhouse_score"]})
        c["not_replay"] += p.get("feature_source") != "replay"
        c["model_version_mismatch"] += str(p.get("model_version")) != b["model_version"]
    c["missing"] = len(set(batch) - seen)
    return c


def passed(c, n_expected=N_RECORDS):
    return (c["n_compared"] == n_expected == c["n_responses"] and c["max_abs_diff"] <= TOL
            and c.get("served_version") is not None and c.get("served_version") == c.get("champion_version")
            and all(c[k] == 0 for k in ("n_mismatch", "not_replay", "model_version_mismatch", "unexpected", "missing",
                                        "http_errors")))


def pick_non_champion(versions, champion):
    """The newest registered version that is not the champion (None if there is none)."""
    others = sorted((int(v) for v in versions if str(v) != str(champion)), reverse=True)
    return str(others[0]) if others else None


def run_checks(client, records, batch):
    preds, http_status = [], {}
    for i in range(0, len(records), BATCH):
        status, out = client.query(records[i:i + BATCH])
        if status != 200:
            http_status[str(status)] = http_status.get(str(status), 0) + 1
            continue
        preds.extend(contract.decode(p) for p in out)
    c = compare(batch, preds)
    c["http_errors"], c["http_error_status"] = sum(http_status.values()), http_status
    return c


def served_version(w, endpoint):
    return str(w.serving_endpoints.get(endpoint).config.served_entities[0].entity_version)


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
    spark = SparkSession.builder.getOrCreate()
    w = WorkspaceClient()
    records, batch = replay_requests([r.asDict() for r in spark.sql(request_sql(catalog)).collect()])
    service = f"{catalog}.fraud_ml.{SERVICE}"
    champion = str(w.model_versions.get_by_alias(service, "champion").version)

    report = {"champion_version": champion}
    try:
        if plant == plants.NONE:
            report["endpoint"] = args.endpoint
            report["served_version"] = served_version(w, args.endpoint)
            report.update(run_checks(EndpointClient(w, args.endpoint), records, batch))
        else:
            version = pick_non_champion([v.version for v in w.model_versions.list(full_name=service)], champion)
            if version is None:
                raise RuntimeError(f"{service} has no non-champion version to plant")
            with scratch(w, args.endpoint, plant, report, entity_version=version) as name:
                report["endpoint"], report["served_version"] = name, served_version(w, name)
                report.update(run_checks(EndpointClient(w, name), records, batch))
    except Exception as e:  # noqa: BLE001 - record the failed run, then exit non-zero
        report["error"] = f"{type(e).__name__}: {e}"
    ok = "error" not in report and len(records) == N_RECORDS and passed(report)
    run_cfg = {"catalog": catalog, "n_records": N_RECORDS, "batch": BATCH, "tolerance": TOL, "split": "test",
               "population": "hero cohort", "replay_ref": "authorization_id"}
    gate_record.write(spark, catalog, args, rid, ok, report, run_cfg)
    if not ok:
        raise SystemExit(f"T4P failed (plant={plant}): {report}")


if __name__ == "__main__":
    main()
