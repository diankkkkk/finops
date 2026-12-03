"""AC-1: the app builds with apx and both test suites pass.

Runs the real commands in subprocesses from app/: `apx dev check` (tsc + ty), `apx build` (Vite
bundle + wheel), `scripts/stage_vendor.py` (hash-checked kit wheel into the build), `bun run test` (vitest) and `uv run pytest -m "not build"` (everything but this
gate, so it does not recurse).
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.build


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTEST_CURRENT_TEST")}
    env["FRAUD_DEMO_DATA"] = "mock"
    return subprocess.run(cmd, cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=timeout)


@pytest.mark.timeout(1200)
def test_app_builds_and_tests_pass():
    for tool in ("apx", "bun", "uv"):
        assert shutil.which(tool), f"{tool} is not on PATH"

    steps = [
        ("apx dev check", ["apx", "dev", "check"], 180),
        ("apx build", ["apx", "build"], 300),
        ("stage vendor", ["uv", "run", "python", "scripts/stage_vendor.py"], 120),
        ("bun run test", ["bun", "run", "test"], 180),
        ("uv run pytest", ["uv", "run", "pytest", "-m", "not build", "-q", "-p", "no:cacheprovider"], 420),
    ]
    for name, cmd, timeout in steps:
        r = _run(cmd, timeout)
        tail = (r.stdout + r.stderr)[-3000:]
        assert r.returncode == 0, f"{name} exited {r.returncode}:\n{tail}"

    dist = APP_DIR / "src/fraud_false_decline_demo/__dist__/index.html"
    assert dist.is_file(), "apx build did not write the frontend bundle"
    wheels = list((APP_DIR / ".build").glob("fraud_false_decline_demo-*.whl"))
    assert wheels, "apx build did not write the wheel"
    # pip on the Apps runtime must find the kit locally: it is not on PyPI.
    reqs = (APP_DIR / ".build/requirements.txt").read_text().splitlines()
    assert reqs[0] == "./fins_coworker_kit-1.3.0-py3-none-any.whl", reqs
    assert (APP_DIR / ".build/fins_coworker_kit-1.3.0-py3-none-any.whl").is_file()
