"""scripts/deploy_ui.sh (parent recipe, 10/21): redeploys the mock UI app only from a clean committed
checkout, never the bundle app. The refusals run before any build or workspace call."""
import os
import subprocess
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
SCRIPT = APP_DIR / "scripts" / "deploy_ui.sh"


def run(**env):
    return subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, timeout=30,
                          env={**os.environ, "PROFILE": "no-such-profile", **env})


def test_refuses_the_bundle_app():
    proc = run(APP="fraud-false-decline-demo")
    assert proc.returncode == 2
    assert "databricks bundle deploy -t demo" in proc.stderr


def test_refuses_uncommitted_source_changes():
    probe = APP_DIR / "src" / "_deploy_ui_dirty_probe.py"
    probe.write_text("# untracked\n")
    try:
        proc = run()
    finally:
        probe.unlink()
    assert proc.returncode == 1
    assert "uncommitted changes under app/" in proc.stderr and probe.name in proc.stderr
