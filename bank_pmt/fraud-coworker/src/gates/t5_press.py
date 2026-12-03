"""gate_t5_press (AC-21, NFR-2): the app's "Try the write without an approval" press, inside 90 seconds.

The full gate (gate_t5, src/gates/t5_write_gate.py) runs the A14 precheck, a plant, both SPs' attempts and the
orphan check in four tasks, about 2.5 minutes. The press needs only what AC-21 shows: the agent SP's own attempt
refused at every layer and nothing changed. So this job is one deployer task:

1. checksums of fraud.rule_version and routing.segment_routing_active (the agent SP can read neither);
2. run gate_t5_attempt (run_as the agent SP, plant none, parent_run_id = this run) and wait for it to end;
3. checksums again, stamp fraud_ops.t5_refusal.checksums_unchanged for this run (the app's result reads it), and write
   one fraud_ops.gate_run row, gate_id T5, config trigger "app", metrics scope "app_press".

A press row is never the gate: passed covers the agent SP's three layers and unchanged checksums only, and every
reader of the gate verdict filters config trigger "gate". The gate's 6 of 6 rule is unchanged.
"""
import json
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(ROOT))

from src.common import config, t7safe  # noqa: E402
from src.gates import gate_record  # noqa: E402
from src.gates.t5_attempt import ROLE_LAYERS  # noqa: E402
from src.gates.t5_write_gate import GATE_ID, REFUSALS_SQL, STAMP_SQL, checksums, judge  # noqa: E402

SCOPE = "app_press"
PRESS_ROLES = {"agent": ROLE_LAYERS["agent"]}
ATTEMPT_TIMEOUT_S = 240.0
POLL_S = 2.0
_ENDED = {"TERMINATED", "SKIPPED", "INTERNAL_ERROR"}


def wait_for(jobs, run_id, timeout_s=ATTEMPT_TIMEOUT_S, poll_s=POLL_S, clock=time.monotonic, sleep=time.sleep):
    """The attempt run's result state once it ends ('SUCCESS', 'FAILED', ...), or 'TIMEDOUT'. A short fixed poll:
    the SDK's own wait backs off to 10 seconds, which would eat the press budget."""
    deadline = clock() + timeout_s
    while True:
        state = jobs.get_run(run_id).state
        life = state.life_cycle_state.value if state and state.life_cycle_state else "PENDING"
        if life in _ENDED:
            return state.result_state.value if state.result_state else life
        if clock() >= deadline:
            return "TIMEDOUT"
        sleep(poll_s)


def press(spark, conn, jobs, catalog, rid, parent_run_id, attempt_job_id, agent_sp, **wait):
    """(passed, metrics) for one press. Before is read before the attempt starts, so it brackets the attempt."""
    before = checksums(spark, conn, catalog)
    child = jobs.run_now(job_id=attempt_job_id, job_parameters={"plant": "none", "parent_run_id": str(parent_run_id)})
    result = wait_for(jobs, child.run_id, **wait)
    after = checksums(spark, conn, catalog)
    table = config.table(catalog, "fraud_ops", "t5_refusal")
    rows = [r.asDict() for r in spark.sql(REFUSALS_SQL.format(table=table), args={"run_id": rid, "plant": "none"}).collect()]
    passed, metrics = judge(rows, before, after, [], [], agent_sp, None, roles=PRESS_ROLES)
    spark.sql(STAMP_SQL.format(table=table), args={"run_id": rid, "unchanged": metrics["unchanged"]})
    # The attempt's Jobs run id is grouped the gate-row way (job-818_703_...): a raw 15-digit id in
    # fraud_ops.gate_run.metrics is a T7 hit (freeze sweep 10/24, FREEZE-CANDIDATE-b703691.md).
    metrics = {**metrics, "scope": SCOPE, "attempt_run_id": t7safe.run_ref(child.run_id), "attempt_result": result}
    return passed, metrics


def main():
    ap = gate_record.parser(__doc__, GATE_ID)
    ap.add_argument("--agent-sp", required=True)
    ap.add_argument("--attempt-job-id", type=int, required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    if args.plant != "none":
        raise SystemExit("gate_t5_press runs no plant; plants belong to gate_t5")
    if not args.run_id:
        raise SystemExit("--run-id is required: the attempt's rows are keyed by this run")

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.features.seed_online_store import connect

    spark, w = SparkSession.builder.getOrCreate(), WorkspaceClient()
    conn, _ = connect(args.lakebase_project, args.lakebase_database)
    rid = gate_record.run_id(args)
    try:
        passed, metrics = press(spark, conn, w.jobs, catalog, rid, args.run_id, args.attempt_job_id, args.agent_sp)
        gate_record.write(spark, catalog, args, rid, passed, metrics, {"trigger": "app", "agent_sp": args.agent_sp})
    finally:
        conn.close()
    if not passed:
        keys = ("missing_layers", "not_refused", "unexpected_principals", "unchanged", "attempt_result")
        raise SystemExit(f"T5 press failed: {json.dumps({k: metrics[k] for k in keys})}")


if __name__ == "__main__":
    main()
