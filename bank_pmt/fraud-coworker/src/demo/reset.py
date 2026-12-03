"""Job demo_reset (DEMO-OPS, 2026-10-22): puts the live demo back where beat 1 starts. Runs as the deployer.

The job (resources/jobs_demo.yml) runs, in order:

0. `--step begin_run` (this file): the demo run (DEMO-OPS 2026-10-24). One row in fraud_ops.demo_run, the first step, so
   everything the reset drafts after it belongs to this run. The app shows only what happened since the latest
   row's started_at; no append-only table is changed or deleted, and an auditor still sees every run.
1. `--step rewind` (this file): routing back to version 1 in both stores.
   - Refuses while any gate job runs (T5 compares routing checksums before and after its attempts).
   - Refuses if a `fraud.rule_version` row past the seed has no `fraud_ops.routing_change_audit` row, or a version 1
     row is not the gate 1 seed: that is an unaudited write, and the reset never erases one.
   - Takes an EXCLUSIVE lock on `routing.segment_routing_active` first, inside the re-seed transaction, so an
     approval in flight (it holds FOR UPDATE on those rows across its UC write) finishes first and a new one
     waits (review H3). The plan is read after the lock.
   - One MERGE on `fraud.rule_version`, bound to the plan: deletes the planned approved versions (2 and up)
     that are still audited at statement time and reactivates the planned version 1 rows. A row the plan did not
     cover is never deleted; it fails the job instead. The audit rows stay (append-only). The
     versions must go, not just be superseded: a rule_version_id is fraud_rule_id * 1000 + version, so the
     next rehearsal approval writes the same ids again and the MERGE would insert nothing.
   - Every injected row (`fraud_ops.feed_event.injected`, written by inject-next in an earlier rehearsal) is deleted:
     they are demo artifacts, and the newest row for an authorization is what its detail page shows, so a left
     over version 2 row made the beat 1 hero read "approved" (live audit 10/24, P0-1). The table is not
     append-only; simulator rows stay.
   - `routing.segment_routing_active` re-seeded from those rows through `seed_online_store`'s own selection,
     in one Lakebase transaction, as the deployer (the setup seed path, no new grant).
2. `create_functions`, then `apply_grants_gate2`: the agent replays on today's `fraud.replay_routing` (c55ea92
   made revenue kept net), and EXECUTE for the agent SP is granted again after CREATE OR REPLACE.
3. `portfolio_agent` (mode run_now, as the agent SP): drafts a fresh proposal. A pending proposal drafted on
   other routing or another replay is superseded by state (src/agent/supersede.py) and does not block it.
4. `injector_pick` (mode pick): the beat 4 authorization, from the segments that proposal routes only.
5. `--step restart_feed`: cancels the feed run and starts a new one.
6. `--step verify`: version 1 in both stores, exactly one pending proposal and it is current, the pick is
   in its segments, the pick's newest feed row (if any) is a version 1 decline, the feed runs. Fails the job
   otherwise.

The app SP and the agent SP still cannot write routing: this job writes as the deployer, a person in the
approvers group, and nothing here grants anything.

How the job starts (10/24): the app SP cannot start it (CAN_VIEW only). An approver's Reset the demo inserts one row
in fraud_ops.demo_reset_request on the approver's own session, and the job's table-update trigger (resources/jobs_demo.yml)
starts this run. A run started by hand (scripts/demo_reset.sh) has no request; it takes `started_by` from the job
parameter, if given.
"""
import json
import sys
import uuid
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent import supersede  # noqa: E402
from src.schema.grants import apply_grants  # noqa: E402

SEED_BY = "seed:gate1"  # src/gates/t5_write_gate.py SEED_BY: who wrote every gate 1 version 1 row
GATE_JOB_PREFIX = "fraud-demo gate"
STEPS = ("begin_run", "rewind", "restart_feed", "verify")
GOVERNANCE_DDL = ROOT / "src" / "schema" / "ddl" / "gate2_governance.sql"  # fraud_ops.demo_run is created there


def t(catalog, schema, name):
    return f"`{catalog}`.`{schema}`.`{name}`"


def sql(catalog):
    rv, audit = t(catalog, "fraud", "rule_version"), t(catalog, "fraud_ops", "routing_change_audit")
    return {
        "versions": f"""SELECT CAST(rule_version_id AS BIGINT) AS rule_version_id, version_number, rule_version_status,
                               approved_by, is_fallback_rule FROM {rv}""",
        "audited": f"SELECT DISTINCT CAST(rule_version_id AS BIGINT) AS rule_version_id, version_number FROM {audit}",
        "pick": f"""SELECT pick_id, picked_at, authorization_id, get_json_object(response, '$.segment_code') AS segment_code
                    FROM {t(catalog, 'fraud_ops', 'injector_pick')} ORDER BY picked_at DESC LIMIT 1""",
        "clear_injected": f"DELETE FROM {t(catalog, 'fraud_ops', 'feed_event')} WHERE injected",
        "pick_latest": f"""SELECT get_json_object(response, '$.recommendation') AS recommendation,
                                  get_json_object(response, '$.routing_version') AS routing_version
                           FROM {t(catalog, 'fraud_ops', 'feed_event')} WHERE authorization_id = :authorization_id
                           ORDER BY scored_at DESC LIMIT 1""",
    }


# The request this run serves: the latest one after the latest demo run row (the trigger passes no parameters).
UNSERVED_REQUEST = """SELECT requested_by FROM {reset_request}
WHERE requested_at > COALESCE((SELECT max(started_at) FROM {demo_run} WHERE presenter IS NULL), TIMESTAMP '1900-01-01 00:00:00')
ORDER BY requested_at DESC LIMIT 1"""

# The current run is the latest started_at. `started_by` falls back to the job's deployer when the job has no parameter.
DEMO_RUN_INSERT = """INSERT INTO {demo_run} (run_id, started_at, started_by, reset_job_run_id)
VALUES (:run_id, current_timestamp(), COALESCE(NULLIF(:started_by, ''), current_user()), NULLIF(:reset_job_run_id, ''))"""


def begin_run_statements(catalog):
    """The gate 2 governance DDL (CREATE TABLE IF NOT EXISTS, and the appendOnly properties), so the demo_run table exists
    before the first reset on a fresh workspace. The same file apply_grants_gate2 runs; a rerun changes nothing."""
    return apply_grants.statements(apply_grants.render(GOVERNANCE_DDL.read_text(), {"catalog": catalog}))


def begin_run(spark, catalog, *, started_by="", reset_job_run_id=""):
    """Write this reset's demo run (fraud_ops.demo_run) and return its run id. The table is created first if needed.
    `started_by`: the job parameter (a run by hand); empty, the latest unserved request's approver (a triggered run)."""
    for stmt in begin_run_statements(catalog):
        spark.sql(stmt)
    if not started_by:
        rows = spark.sql(UNSERVED_REQUEST.format(reset_request=t(catalog, "fraud_ops", "demo_reset_request"),
                                                 demo_run=t(catalog, "fraud_ops", "demo_run"))).collect()
        started_by = rows[0][0] if rows else ""
    run_id = str(uuid.uuid4())
    spark.sql(DEMO_RUN_INSERT.format(demo_run=t(catalog, "fraud_ops", "demo_run")),
              args={"run_id": run_id, "started_by": started_by, "reset_job_run_id": reset_job_run_id})
    return run_id


def _ids(ids):
    return ", ".join(str(int(i)) for i in ids)


def rewind_sql(catalog, plan):
    """One MERGE bound to the plan (review H3): only the planned ids, and a delete only where the row is still
    audited at statement time, so a version written after the plan was read is never erased. None when the plan
    is empty. The audit is only read; its rows stay (append-only)."""
    rv, audit = t(catalog, "fraud", "rule_version"), t(catalog, "fraud_ops", "routing_change_audit")
    parts = []
    if plan["delete"]:
        parts.append(f"""SELECT r.rule_version_id, 'delete' AS action FROM {rv} r
                         JOIN (SELECT DISTINCT CAST(rule_version_id AS BIGINT) AS rule_version_id, version_number FROM {audit}) a
                           ON a.rule_version_id = r.rule_version_id AND a.version_number = r.version_number
                         WHERE r.rule_version_id IN ({_ids(plan["delete"])}) AND r.version_number <> '1'""")
    if plan["reactivate"]:
        parts.append(f"""SELECT r.rule_version_id, 'reactivate' AS action FROM {rv} r
                         WHERE r.rule_version_id IN ({_ids(plan["reactivate"])}) AND r.version_number = '1'""")
    if not parts:
        return None
    return f"""MERGE INTO {rv} t
               USING ({" UNION ALL ".join(parts)}) s
               ON t.rule_version_id = s.rule_version_id
               WHEN MATCHED AND s.action = 'delete' AND t.version_number <> '1' THEN DELETE
               WHEN MATCHED AND s.action = 'reactivate' AND t.version_number = '1' AND t.rule_version_status <> 'active'
                 THEN UPDATE SET t.rule_version_status = 'active', t.deactivation_timestamp = CAST(NULL AS TIMESTAMP),
                   t.updated_timestamp = current_timestamp(), t.last_modified_by = current_user()"""


# Taken first, inside the re-seed transaction: an approval holds SELECT ... FOR UPDATE on these rows from
# case_head until its commit (UC write included), so the reset waits for one in flight, and one that starts later
# waits for the reset. EXCLUSIVE conflicts with FOR UPDATE and with writes, not with plain reads (the endpoint).
LOCK_ROUTING = "LOCK TABLE routing.segment_routing_active IN EXCLUSIVE MODE"


def blocking_runs(runs):
    """Active gate runs, as `name (run id)`. `runs`: [{run_name, run_id}]."""
    return [f"{r['run_name']} ({r['run_id']})" for r in runs if str(r.get("run_name") or "").startswith(GATE_JOB_PREFIX)]


def rewind_plan(versions, audited):
    """{delete, reactivate} rule_version_ids for the rewind, or SystemExit naming what an unaudited write left.
    versions: [{rule_version_id, version_number, rule_version_status, approved_by}]; audited: {(id, version)}."""
    orphans = [f"{r['rule_version_id']} v{r['version_number']}" for r in versions
               if str(r["version_number"]) != "1" and (int(r["rule_version_id"]), str(r["version_number"])) not in audited]
    not_seed = [str(r["rule_version_id"]) for r in versions if str(r["version_number"]) == "1" and r["approved_by"] != SEED_BY]
    if orphans or not_seed:
        raise SystemExit(f"demo_reset: refusing to rewind over unaudited routing writes: orphans {orphans}, "
                         f"version 1 rows not from the seed {not_seed}")
    return {"delete": sorted(int(r["rule_version_id"]) for r in versions if str(r["version_number"]) != "1"),
            "reactivate": sorted(int(r["rule_version_id"]) for r in versions
                                 if str(r["version_number"]) == "1" and r["rule_version_status"] != "active")}


def rewound_problems(versions):
    """What is not version 1 after the rewind (empty when it worked)."""
    out = [f"{r['rule_version_id']} still at version {r['version_number']}" for r in versions if str(r["version_number"]) != "1"]
    out += [f"{r['rule_version_id']} v1 is {r['rule_version_status']}" for r in versions
            if str(r["version_number"]) == "1" and r["rule_version_status"] != "active"]
    return out


def online_problems(uc_rows, online_rows):
    """Lakebase routing against the UC version 1 rows, on the signed fields."""
    uc = {r["segment_code"]: supersede.signed(r) for r in uc_rows}
    lb = {r["segment_code"]: supersede.signed(r) for r in online_rows}
    out = [f"{c}: missing in Lakebase" for c in sorted(set(uc) - set(lb))]
    out += [f"{c}: in Lakebase only" for c in sorted(set(lb) - set(uc))]
    out += [f"{c}: Lakebase {lb[c]['version_number']} differs from UC" for c in sorted(set(uc) & set(lb)) if uc[c] != lb[c]]
    return out


def _ts(v):
    """A comparable UTC timestamp string from a datetime or an ISO string."""
    return str(v).replace("T", " ").rstrip("Z")[:19]


def pick_detail_problem(pick, latest):
    """The beat 1 hero's detail page shows its newest feed row. None or a version 1 decline is ready (with no row the
    page rescores under the live routing, version 1 after the rewind); anything else would show the hero approved."""
    if not pick or not latest:
        return None
    rec, ver = latest.get("recommendation"), str(latest.get("routing_version"))
    if rec == "decline" and ver == "1":
        return None
    return (f"injector pick {pick['authorization_id']}: its newest feed row reads {rec} at routing version {ver}, "
            "so its detail page would not show the beat 1 decline")


def verify_problems(*, versions, uc_rows, online_rows, current, superseded, pick, proposal_created_at, feed_active,
                    pick_latest=None):
    """Every reason the demo is not at beat 1. Empty means ready."""
    out = rewound_problems(versions) + online_problems(uc_rows, online_rows)
    if len(current) != 1:
        out.append(f"{len(current)} current pending proposals, need exactly 1")
    # `superseded` is reported in the summary only: the app marks those drafts superseded and refuses them (M7).
    if current:
        routed = supersede._json(current[0]["segment_codes"])
        if not pick:
            out.append("no injector pick")
        elif pick["segment_code"] not in routed:
            out.append(f"injector pick {pick['authorization_id']} is in {pick['segment_code']}, not routed by "
                       f"{current[0]['proposal_id']} ({', '.join(sorted(routed))})")
        elif _ts(pick["picked_at"]) < _ts(proposal_created_at):
            out.append(f"injector pick {pick['pick_id']} predates {current[0]['proposal_id']}")
    detail = pick_detail_problem(pick, pick_latest)
    if detail:
        out.append(detail)
    if not feed_active:
        out.append("feed_simulator has no active run")
    return out


def rewind_uc(store, catalog, q, uc_v1):
    """The UC half of the rewind, under the routing lock: plan from a fresh read, the bound MERGE, then the check
    that nothing past version 1 is left (a write the plan did not cover stays and fails the job, never deleted)."""
    audited = {(int(r["rule_version_id"]), str(r["version_number"])) for r in store.query(q["audited"])}
    plan = rewind_plan(store.query(q["versions"]), audited)
    stmt = rewind_sql(catalog, plan)
    if stmt:
        store.execute(stmt)
    problems = rewound_problems(store.query(q["versions"]))
    if problems:
        raise SystemExit(f"demo_reset: rewind left {problems}")
    return plan, uc_v1()


def _online_rows(conn):
    cols = ("segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules", "fraud_rule_id",
            "rule_version_id", "version_number")
    cur = conn.execute(f"SELECT {', '.join(cols)} FROM routing.segment_routing_active")
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def main():
    from src.common import config, t7safe
    ap = config.parser(__doc__)
    ap.add_argument("--step", choices=STEPS, required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--feed-job-id", type=int, required=True)
    ap.add_argument("--started-by", default="", help="begin_run: who pressed Reset the demo (empty: the job's deployer)")
    ap.add_argument("--reset-job-run-id", default="", help="begin_run: the demo_reset Jobs run id")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()

    if args.step == "restart_feed":
        # The beat 1 hero (the injector pick) leads the feed's hero slots, so she shows as a decline on the Feed and
        # in Waiting on you within seconds; beat 4 then sends the same customer again under the approved version.
        from pyspark.sql import SparkSession
        picked = SparkSession.builder.getOrCreate().sql(
            f"SELECT authorization_id FROM `{catalog}`.fraud_ops.injector_pick ORDER BY picked_at DESC LIMIT 1").collect()
        lead = str(picked[0]["authorization_id"]) if picked else ""
        w.jobs.cancel_all_runs(job_id=args.feed_job_id)
        run = w.jobs.run_now(job_id=args.feed_job_id, job_parameters={"lead_authorization": lead})
        print(f"DEMO_RESET feed {json.dumps({'feed_job_id': args.feed_job_id, 'run_id': run.run_id, 'lead_authorization': lead})}")
        return

    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    from src.features import seed_online_store as seed
    from src.features.online_writer import BatchSeedWriter
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    store, q = supersede.SparkStore(spark), sql(catalog)
    tbl = lambda s, n: spark.table(config.table(catalog, s, n))  # noqa: E731

    if args.step == "begin_run":
        run_id = begin_run(spark, catalog, started_by=args.started_by, reset_job_run_id=t7safe.run_ref(args.reset_job_run_id))
        print(f"DEMO_RESET begin_run {json.dumps({'run_id': run_id, 'reset_job_run_id': args.reset_job_run_id})}")
        return

    def uc_v1():
        return seed.routing_rows(seed.routing_frame(tbl, F).toPandas())

    if args.step == "rewind":
        active = [{"run_name": r.run_name, "run_id": r.run_id} for r in w.jobs.list_runs(active_only=True)]
        blocked = blocking_runs(active)
        if blocked:
            raise SystemExit(f"demo_reset: gate runs active, try after they finish: {blocked}")
        conn, endpoint = seed.connect(args.lakebase_project, args.lakebase_database)
        try:
            with conn.transaction():
                conn.execute("SET TIME ZONE 'UTC'")  # naive Spark timestamps are UTC (session time zone)
                conn.execute(LOCK_ROUTING)  # before the UC read: no approval is mid-write from here on (H3)
                plan, rt = rewind_uc(store, catalog, q, uc_v1)
                BatchSeedWriter().write_routing(conn, rt)
            cleared = spark.sql(q["clear_injected"]).collect()
            plan = {**plan, "injected_rows_deleted": int(cleared[0][0]) if cleared and len(cleared[0]) else 0}
            rows = rt.to_dict("records")
            problems = online_problems(rows, _online_rows(conn))
        finally:
            conn.close()
        print(f"DEMO_RESET rewind {json.dumps({**plan, 'routing_rows': len(rows), 'lakebase': endpoint})}")
        if problems:
            raise SystemExit(f"demo_reset: Lakebase routing differs from UC version 1 after the re-seed: {problems}")
        return

    # verify
    rows = uc_v1().to_dict("records")
    conn, _ = seed.connect(args.lakebase_project, args.lakebase_database)
    try:
        online = _online_rows(conn)
    finally:
        conn.close()
    current, superseded = supersede.current_pending(store, catalog)
    picks = store.query(q["pick"])
    latest = store.query(q["pick_latest"], authorization_id=int(picks[0]["authorization_id"])) if picks else []
    feed_active = any(True for _ in w.jobs.list_runs(job_id=args.feed_job_id, active_only=True))
    problems = verify_problems(versions=store.query(q["versions"]), uc_rows=rows, online_rows=online, current=current,
                               superseded=superseded, pick=picks[0] if picks else None,
                               proposal_created_at=current[0]["created_at"] if current else "", feed_active=feed_active,
                               pick_latest=latest[0] if latest else None)
    summary = {"proposal_id": current[0]["proposal_id"] if current else None,
               "segment_codes": supersede._json(current[0]["segment_codes"]) if current else None,
               "pick": {k: str(v) for k, v in picks[0].items()} if picks else None, "superseded": superseded,
               "problems": problems}
    print(f"DEMO_RESET verify {json.dumps(summary, default=str)}")
    if problems:
        raise SystemExit(f"demo_reset: not at beat 1: {problems}")


if __name__ == "__main__":
    main()
