"""The vendored kit wheel is named in one place, app/vendor/fins-coworker-kit.lock.json. Both pyproject pins, both
uv.lock files and every job environment that installs the kit name that same wheel. Every job whose code imports
fins_coworker installs it (ADR 0023: start_run, join_run and the RUNS gate import fins_coworker.runs)."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCK = json.loads((ROOT / "app" / "vendor" / "fins-coworker-kit.lock.json").read_text())
WHEEL = LOCK["wheel_filename"]
WHEEL_DEP = "${workspace.file_path}/app/vendor/" + WHEEL
KIT_JOBS = {"log_portfolio_agent", "portfolio_agent", "copy_proposal", "start_run", "join_run", "gate_t5_attempt",
            "gate_t5_attempt_app", "gate_runs"}


def job_environments():
    for path in sorted((ROOT / "resources").glob("*.yml")):
        jobs = ((yaml.safe_load(path.read_text()) or {}).get("resources") or {}).get("jobs") or {}
        for name, job in jobs.items():
            for env in job.get("environments") or []:
                yield name, list(env["spec"].get("dependencies") or [])


def test_the_lock_names_the_dev7_wheel_and_it_is_vendored():
    assert LOCK["version"] == "1.3.0" and WHEEL == "fins_coworker_kit-1.3.0-py3-none-any.whl"
    assert (ROOT / "app" / "vendor" / WHEEL).is_file()
    assert not list((ROOT / "app" / "vendor").glob("fins_coworker_kit-*dev6*"))


def test_every_kit_wheel_a_job_installs_is_the_locked_one():
    named = [(job, dep) for job, deps in job_environments() for dep in deps if "fins_coworker_kit" in dep]
    assert named and all(dep == WHEEL_DEP for _, dep in named), named


def test_jobs_that_import_the_kit_install_it():
    installs = {job for job, deps in job_environments() if WHEEL_DEP in deps}
    assert KIT_JOBS <= installs, KIT_JOBS - installs


def test_pins_and_uv_locks_name_the_locked_wheel():
    for rel in ("pyproject.toml", "app/pyproject.toml"):
        text = (ROOT / rel).read_text()
        assert f'"fins-coworker-kit=={LOCK["version"]}"' in text and WHEEL in text and "dev6" not in text, rel
    for rel in ("uv.lock", "app/uv.lock"):
        text = (ROOT / rel).read_text()
        assert f'filename = "{WHEEL}", hash = "sha256:{LOCK["sha256"]}"' in text and "dev6" not in text, rel
