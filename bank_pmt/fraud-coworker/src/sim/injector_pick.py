"""Job injector_pick (FR-4, Genie S7 and S17): chooses the one scripted authorization that
POST /api/feed/inject-next sends on cue.

The record is a test-window hero-cohort good authorization that routing version 1 declined
(auth_status = 'declined'), picked by its LIVE response: kept only if fraud-demo-scoring at the
routing version live now returns recommendation = decline and a live issuer score below t*, so the
proposed routing (issuer model at t*) approves it at N+1. t* is the latest passing unplanted T4 hero
row's. The pick comes only from the segments the current pending proposal routes (src/agent/supersede.py):
a hero segment the proposal leaves on network rules still declines after the approval, so an injection
from it would break beat 4. The request, the context, the live response and the pick query go to
fraud_ops.injector_pick.

--mode check (the day-of health check) re-sends the stored pick and fails unless the endpoint still
answers as recorded and the pick is in a segment the current pending proposal routes, so rehearsal and the
call use the same record. Runs as the deployer (Q6).
"""
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent import supersede  # noqa: E402
from src.common import presentation, segments, t7safe  # noqa: E402
from src.sim import live_tables  # noqa: E402

N_CANDIDATES = 40
PICK_COLUMNS = ("pick_id", "picked_at", "picked_by_run_id", "authorization_id", "request", "context", "response",
                "routing_version", "issuer_score", "t_star", "t4_run_id", "pick_query")


def t_star_sql(catalog):
    return f"""
      SELECT run_id, t_star FROM `{catalog}`.fraud_ops.t4_offline_result
      WHERE plant = 'none' AND scope = 'hero' AND split = 'test' AND passed
        AND run_id IN (SELECT run_id FROM `{catalog}`.fraud_ops.gate_run
                       WHERE gate_id = 'T4' AND get_json_object(config, '$.candidate_version') IS NULL)
      ORDER BY run_ts DESC LIMIT 1"""


SEGMENT_CODE = re.compile(r"^[A-Z0-9]{3,16}$")


def routed_segments(proposals):
    """The hero segments the one current pending proposal routes. Refuses none or several: the pick has to
    match the proposal Spencer approves on the call."""
    if len(proposals) != 1:
        raise SystemExit(f"injector_pick: need exactly one current pending proposal, found {len(proposals)} "
                         f"({[p['proposal_id'] for p in proposals]}); run portfolio_agent first")
    codes = sorted(supersede._json(proposals[0]["segment_codes"]))
    bad = [c for c in codes if not SEGMENT_CODE.match(c) or c not in segments.HERO_SEGMENTS]
    if bad or not codes:
        raise SystemExit(f"injector_pick: {proposals[0]['proposal_id']} routes {codes}; not hero segments: {bad}")
    return tuple(codes)


def candidates_sql(catalog, t_star, segment_codes=segments.HERO_SEGMENTS):
    """Hero-cohort good authorizations version 1 declined whose batch issuer score is below t*, in the routed
    segments: the beat 1 story first (presentation.beat1_story_rank_sql), then lowest issuer score (the clearest
    flip). The live response decides; this only narrows the list."""
    codes = ", ".join(f"'{c}'" for c in segment_codes if SEGMENT_CODE.match(c))
    return live_tables.authorizations_sql(
        catalog, hero_good_only=True,
        where=f"AND e.auth_status = 'declined' AND w.issuer_inhouse_score < {float(t_star)!r} AND e.segment_code IN ({codes})",
        order_by=f"{presentation.beat1_story_rank_sql()}, w.issuer_inhouse_score, e.authorization_id", limit=N_CANDIDATES)


def issuer_score(response):
    return float(next(s["score"] for s in response["scores"] if s["source"] == "issuer_inhouse"))


def keeps(response, t_star, segment_codes=segments.HERO_SEGMENTS):
    """The S17 rule on a live response: declined now, in a segment the proposal routes, and approved under the
    issuer model at t*."""
    return (response["recommendation"] == "decline" and response["segment_code"] in segment_codes
            and issuer_score(response) < t_star)


def choose(candidates, score, t_star, segment_codes=segments.HERO_SEGMENTS):
    """The first candidate whose live response keeps (row, response), else (None, None). Every send is real."""
    for row in candidates:
        status, response = score(live_tables.request_of(row))
        if status == 200 and response and keeps(response, t_star, segment_codes):
            return row, response
    return None, None


def pick_record(run_id, row, response, logic, *, t_star, t4_run_id, query, now):
    # Ids digit-grouped and floats rounded: T7 flags any 13+ digit run (src/common/t7safe.py).
    return {"pick_id": f"pick-{uuid.uuid4().hex[:12]}", "picked_at": now, "picked_by_run_id": t7safe.run_ref(run_id),
            "authorization_id": int(row["authorization_id"]), "request": json.dumps(t7safe.rounded(live_tables.request_of(row))),
            "context": json.dumps(t7safe.rounded(live_tables.context_of(row, response, logic))),
            "response": json.dumps(t7safe.rounded(response)),
            "routing_version": str(response["routing_version"]), "issuer_score": issuer_score(response),
            "t_star": float(t_star), "t4_run_id": str(t4_run_id), "pick_query": query}


def check(stored, response, segment_codes=segments.HERO_SEGMENTS):
    """Day-of recheck: the stored pick, re-sent, must get the recorded answer, in a segment the current pending
    proposal routes. Returns the mismatches."""
    recorded = json.loads(stored["response"])
    out = []
    for k in ("recommendation", "routing_version", "segment_code", "deciding_source"):
        if str(response.get(k)) != str(recorded.get(k)):
            out.append(f"{k}: live {response.get(k)!r}, recorded {recorded.get(k)!r}")
    if response.get("segment_code") not in segment_codes:
        out.append(f"segment {response.get('segment_code')} is not routed by the pending proposal ({', '.join(segment_codes)})")
    elif not keeps(response, float(stored["t_star"]), segment_codes):
        out.append("live response no longer meets the pick rule (decline now, issuer below t*)")
    return out


def main():
    from src.common import config
    ap = config.parser(__doc__)
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--mode", choices=("pick", "check"), default="pick")
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.gates.endpoint_client import EndpointClient
    spark = SparkSession.builder.getOrCreate()
    live_tables.ensure_tables(spark, catalog)
    client = EndpointClient(WorkspaceClient(), args.endpoint)

    def score(request):
        status, preds = client.query([request])
        return status, (preds[0] if preds else None)

    current, superseded = supersede.current_pending(supersede.SparkStore(spark), catalog)
    if superseded:
        print(f"INJECTOR_SUPERSEDED {json.dumps(superseded)}")
    routed = routed_segments(current)

    if args.mode == "check":
        rows = spark.sql(f"SELECT * FROM `{catalog}`.fraud_ops.injector_pick ORDER BY picked_at DESC LIMIT 1").collect()
        if not rows:
            raise SystemExit("injector_pick check: fraud_ops.injector_pick has no record")
        stored = rows[0].asDict()
        status, response = score(json.loads(stored["request"]))
        problems = [f"endpoint status {status}"] if status != 200 or not response else check(stored, response, routed)
        print(f"INJECTOR_CHECK {json.dumps({'pick_id': stored['pick_id'], 'problems': problems})}")
        if problems:
            raise SystemExit(f"injector_pick check failed: {problems}")
        return

    t4 = spark.sql(t_star_sql(catalog)).collect()
    if not t4:
        raise SystemExit("injector_pick: no passing unplanted T4 hero row in fraud_ops.t4_offline_result")
    t_star, t4_run_id = float(t4[0]["t_star"]), t4[0]["run_id"]
    query = candidates_sql(catalog, t_star, routed)
    candidates = [r.asDict() for r in spark.sql(query).collect()]
    row, response = choose(candidates, score, t_star, routed)
    if row is None:
        raise SystemExit(f"injector_pick: none of {len(candidates)} candidates in {list(routed)} is declined live "
                         f"with issuer below t*={t_star}")
    logic = live_tables.rule_rows(spark, catalog).get(int(response["rule_version_id"]))
    rec = pick_record(args.run_id, row, response, logic, t_star=t_star, t4_run_id=t4_run_id, query=query,
                      now=datetime.now(timezone.utc))

    from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType, TimestampType
    types = {"picked_at": TimestampType(), "authorization_id": LongType(), "issuer_score": DoubleType(),
             "t_star": DoubleType()}
    schema = StructType([StructField(c, types.get(c, StringType()), False) for c in PICK_COLUMNS])
    spark.createDataFrame([tuple(rec[c] for c in PICK_COLUMNS)], schema).write.mode("append") \
        .saveAsTable(f"`{catalog}`.fraud_ops.injector_pick")
    print(f"INJECTOR_PICK {json.dumps({k: rec[k] for k in ('pick_id', 'authorization_id', 'routing_version', 'issuer_score', 't_star')})}")


if __name__ == "__main__":
    main()
