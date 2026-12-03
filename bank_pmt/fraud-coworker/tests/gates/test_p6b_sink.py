"""AC-F4-2 and AC-F4-3: the P6 proof job on DBR 19.9 classic. P6a skips with the PRD note while the
Confluent keys are absent; P6b upserts simulated cards through the native postgresql sink under the
real-time trigger, reads them back with feature_source = 'rtm' and a server ingested_ts from the run,
and deletes them. The job writes no ops row, so the test reads the task's PROOF_P6 line."""
import json
import subprocess

import pytest

from tests.gates.conftest import PROFILE, REPO, bundle_var, run_bundle_job
from tests.gates.test_t6_freshness import lakebase_rows

pytestmark = pytest.mark.timeout(1800)


def proof_result(ws, job_key="rtm_proof"):
    summary = json.loads(subprocess.run(["databricks", "bundle", "summary", "-t", "demo", "-p", PROFILE, "-o", "json"],
                                        cwd=REPO, capture_output=True, text=True, check=True).stdout)
    job_id = int(summary["resources"]["jobs"][job_key]["id"])
    run = next(iter(ws.jobs.list_runs(job_id=job_id, limit=1)))
    task = ws.jobs.get_run(run.run_id).tasks[0]
    logs = ws.jobs.get_run_output(task.run_id).logs or ""
    line = next(ln for ln in logs.splitlines() if ln.startswith("PROOF_P6 "))
    return json.loads(line[len("PROOF_P6 "):])


def test_lakebase_sink_proof(ws):
    run_bundle_job("rtm_proof")
    result = proof_result(ws)
    print(result)
    assert result["p6a"] == {"skipped": True, "note": "Keys not present; skipping Kafka source proof.", "pass": True}
    rt, back = result["p6b"]["real_time"], result["p6b"]["readback"]
    assert rt["pass"] and rt["num_input_rows"] > 0 and rt["add_batch_ms"] >= 48_000, rt
    assert back["pass"] and back["rows"] == back["rtm_rows"] == back["stamped_in_run"] == 100, back
    assert result["pass"]
    assert lakebase_rows(ws, bundle_var("lakebase_project_id")) == 0  # simulated cards deleted in finally
