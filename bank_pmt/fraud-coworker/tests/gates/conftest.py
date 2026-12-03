"""Shared fixtures for gate tests. They drive the workspace through profile fraud-demo and
read results with the SQL statement API on the workspace's serverless warehouse.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest

PROFILE = os.environ.get("FRAUD_DEMO_PROFILE", "fraud-demo")
TARGET = os.environ.get("FRAUD_DEMO_TARGET", "demo")  # disputes (fevm-disputes-demo) from 2026-10-21
REPO = Path(__file__).resolve().parents[2]


def bundle_var(name):
    """Default of a bundle variable, read from databricks.yml (the only place the catalog is named)."""
    import yaml
    return yaml.safe_load((REPO / "databricks.yml").read_text())["variables"][name]["default"]


@pytest.fixture(scope="session")
def ws():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient(profile=PROFILE)


@pytest.fixture(scope="session")
def catalog():
    c = bundle_var("catalog")
    assert c == bundle_var("catalog_guard"), "R8: catalog differs from catalog_guard"
    return c


@pytest.fixture(scope="session")
def warehouse_id(ws):
    whs = sorted(ws.warehouses.list(), key=lambda w: (not w.enable_serverless_compute, w.name))
    assert whs, "no SQL warehouse in the workspace"
    return whs[0].id


@pytest.fixture(scope="session")
def sql(ws, warehouse_id):
    """Run one statement and return rows as dicts (strings, as the statement API returns them)."""
    from databricks.sdk.service.sql import Disposition, Format, StatementState

    def run(statement):
        r = ws.statement_execution.execute_statement(
            statement=statement, warehouse_id=warehouse_id, wait_timeout="50s",
            disposition=Disposition.INLINE, format=Format.JSON_ARRAY)
        while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = ws.statement_execution.get_statement(r.statement_id)
        assert r.status.state == StatementState.SUCCEEDED, f"{r.status.error}: {statement[:200]}"
        cols = [c.name for c in r.manifest.schema.columns]
        rows = list(r.result.data_array or [])
        chunk = r.result
        while chunk.next_chunk_index is not None:
            chunk = ws.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk.next_chunk_index)
            rows += chunk.data_array or []
        return [dict(zip(cols, row)) for row in rows]

    return run


def run_bundle_job(key, **job_params):
    """Run a bundle job with job-level parameters (e.g. plant="swap_scores") and return the
    process result (gate tests assert on ops rows, not exit codes)."""
    assert_deployed_at_head(key)
    cmd = ["databricks", "bundle", "run", key, "-t", TARGET, "-p", PROFILE]
    if job_params:
        cmd += ["--params", ",".join(f"{k}={v}" for k, v in job_params.items())]
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)


def git_sha():
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()


def assert_deployed_at_head(key):
    """Fail fast (before any cluster starts) unless the deployed job records HEAD as --git-sha and the
    deployable paths are committed: ${bundle.git.commit} is resolved at deploy time, so a deploy
    before the commit makes every gate_run row carry the previous SHA (AC-23)."""
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "resources", "databricks.yml"], cwd=REPO,
                           capture_output=True, text=True).stdout.strip()
    assert not dirty, f"commit and deploy before running gate jobs; uncommitted:\n{dirty}"
    summary = json.loads(subprocess.run(["databricks", "bundle", "summary", "-t", TARGET, "-p", PROFILE, "-o", "json"],
                                        cwd=REPO, capture_output=True, text=True, check=True).stdout)
    job_id = summary["resources"]["jobs"][key]["id"]
    job = json.loads(subprocess.run(["databricks", "jobs", "get", str(job_id), "-p", PROFILE, "-o", "json"],
                                    capture_output=True, text=True, check=True).stdout)
    params = [p for t in job["settings"]["tasks"] for p in (t.get("spark_python_task") or {}).get("parameters", [])]
    if "--git-sha" in params:
        deployed = params[params.index("--git-sha") + 1]
        assert deployed == git_sha(), f"job {key} deployed at {deployed}, HEAD is {git_sha()}: run bundle deploy"

