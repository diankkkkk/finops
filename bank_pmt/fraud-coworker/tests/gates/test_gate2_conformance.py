"""AC-24 (FR-15): the vendored kit's conformance check passes against the app, and the report is saved
under docs/conformance/gate2-<date>.json.

app/scripts/conformance_report.py assembles the consumer evidence from the app package (its tool
registry and one exact approval through its broker) and runs `fins_coworker.conformance_cli`. The
report's artifact digest is the app wheel in app/.build; this test also checks that the deployed app
runs that same wheel, so the report is about what is deployed.
"""
import hashlib
import json
import subprocess
from datetime import UTC, datetime

from tests.gates.conftest import REPO
from tests.gates.test_gate2_app_live import deployed_app_name

APP = REPO / "app"


def test_coworker_conformance_passes(ws):
    wheels = sorted((APP / ".build").glob("fraud_false_decline_demo-*.whl"), key=lambda p: p.stat().st_mtime)
    assert wheels, "no app wheel in app/.build: run the bundle deploy (its artifact build runs apx build)"
    wheel = wheels[-1]
    out = REPO / "docs" / "conformance" / f"gate2-{datetime.now(UTC).date().isoformat()}.json"
    proc = subprocess.run(["uv", "run", "--project", "app", "python", "scripts/conformance_report.py", "--output", str(out)],
                          cwd=APP, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]

    report = json.loads(out.read_text())
    assert report["result"] == "passed"
    assert [c["check_id"] for c in report["checks"] if c["result"] == "passed"] == [
        "identity", "state", "surface-parity", "approval", "reconstruction", "domain-evaluation"]
    lock = json.loads((APP / "vendor" / "fins-coworker-kit.lock.json").read_text())
    assert report["kit_revision"] == lock["source_revision"]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    assert report["consumer_revision"] == head
    digest = "sha256:" + hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert report["artifact_digest"] == digest

    # The deployed app runs the wheel the report names.
    app = ws.apps.get(deployed_app_name())
    src = app.active_deployment.source_code_path
    with ws.workspace.download(f"{src}/{wheel.name}") as f:
        deployed = "sha256:" + hashlib.sha256(f.read()).hexdigest()
    assert deployed == digest, f"deployed {wheel.name} differs from app/.build: redeploy, then rerun"
