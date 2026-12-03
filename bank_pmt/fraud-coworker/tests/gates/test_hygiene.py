"""AC-24 (NFR-6): no scratch serving endpoint from this bundle survives, no running cluster lacks
auto-termination, every bundle job cluster is fixed-size on-demand, and the repo holds no
secret-shaped string (tokens, dapi, passwords, connection strings)."""
import json
import re
import subprocess

import pytest

from tests.gates.conftest import PROFILE, REPO, TARGET, bundle_var

pytestmark = pytest.mark.timeout(600)
PROJECT_TAG = "fraud-false-decline-demo"
MAX_AUTOTERMINATION_MIN = 30
SECRET_PATTERNS = {
    "databricks_pat": r"dapi[0-9a-f]{32}",
    "jwt": r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.",
    "conn_string_with_password": r"[a-z]+://[^\s:/@]+:[^\s@/]+@[^\s]+",
    "password_literal": r"(?i)password\s*[:=]\s*['\"][^'\"{}\s]{4,}['\"]",
    "secret_literal": r"(?i)(client_secret|api_key|secret_key|access_token)\s*[:=]\s*['\"][A-Za-z0-9/+_-]{12,}['\"]",
    "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "aws_key": r"AKIA[0-9A-Z]{16}",
}


def bundle_jobs():
    out = subprocess.run(["databricks", "bundle", "validate", "-t", TARGET, "-p", PROFILE, "-o", "json"],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout
    return json.loads(out)["resources"]["jobs"]


def test_no_scratch_endpoints_clusters_or_secrets(ws):
    keep = bundle_var("scoring_endpoint_name")
    ours = [e.name for e in ws.serving_endpoints.list()
            if e.name.startswith("fraud-demo") or any(t.key == "project" and t.value == PROJECT_TAG for t in (e.tags or []))]
    assert set(ours) <= {keep}, f"scratch endpoints left: {sorted(set(ours) - {keep})}"

    idle = [(c.cluster_name, c.autotermination_minutes) for c in ws.clusters.list()
            if c.state and c.state.value in ("RUNNING", "PENDING", "RESIZING", "RESTARTING")
            and (c.cluster_source is None or c.cluster_source.value not in ("JOB", "PIPELINE", "PIPELINE_MAINTENANCE"))
            and not (0 < (c.autotermination_minutes or 0) <= MAX_AUTOTERMINATION_MIN)]
    assert not idle, f"running interactive clusters without auto-termination <= {MAX_AUTOTERMINATION_MIN} min: {idle}"

    bad = []
    for key, job in bundle_jobs().items():
        for jc in job.get("job_clusters", []):
            nc = jc["new_cluster"]
            if "autoscale" in nc or "num_workers" not in nc:
                bad.append((key, jc["job_cluster_key"], "not fixed-size"))
            if (nc.get("aws_attributes") or {}).get("availability") != "ON_DEMAND":
                bad.append((key, jc["job_cluster_key"], "not on-demand"))
        for t in job.get("tasks", []):
            if "new_cluster" in t or "existing_cluster_id" in t:
                bad.append((key, t["task_key"], "task-level cluster outside job_clusters"))
    assert not bad, bad

    files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    hits = []
    for f in files:
        p = REPO / f
        if p.suffix in (".lock",) or f == "tests/gates/test_hygiene.py" or not p.is_file():
            continue
        try:
            text = p.read_text()
        except UnicodeDecodeError:
            continue
        hits += [(f, name) for name, pat in SECRET_PATTERNS.items() if re.search(pat, text)]
    assert not hits, f"secret-shaped strings in repo: {hits}"
