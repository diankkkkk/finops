"""FR-10 / AC-14 (build half): the vendored kit wheel is pinned by SHA-256 and a tampered wheel stops the
build before anything is staged."""

import shutil

import pytest

from scripts.stage_vendor import LOCK, VENDOR, VendorHashMismatch, stage, verify


def test_vendored_wheel_matches_lockfile():
    assert verify().name == "fins_coworker_kit-1.3.0-py3-none-any.whl"


def test_tampered_wheel_fails_and_stages_nothing(tmp_path):
    vendor, build = tmp_path / "vendor", tmp_path / ".build"
    vendor.mkdir(), build.mkdir()
    shutil.copy2(LOCK, vendor / LOCK.name)
    wheel = vendor / "fins_coworker_kit-1.3.0-py3-none-any.whl"
    wheel.write_bytes((VENDOR / wheel.name).read_bytes() + b"\0")
    (build / "requirements.txt").write_text("fraud_false_decline_demo-0.0.0-py3-none-any.whl\n")
    with pytest.raises(VendorHashMismatch, match="does not match"):
        stage(build, vendor)
    assert sorted(p.name for p in build.iterdir()) == ["requirements.txt"]
    assert (build / "requirements.txt").read_text() == "fraud_false_decline_demo-0.0.0-py3-none-any.whl\n"


def test_stage_lists_kit_first_once(tmp_path):
    build = tmp_path / ".build"
    build.mkdir()
    (build / "requirements.txt").write_text("fraud_false_decline_demo-0.0.0-py3-none-any.whl\n")
    stage(build)
    stage(build)  # idempotent
    assert (build / "requirements.txt").read_text().splitlines() == [
        "./fins_coworker_kit-1.3.0-py3-none-any.whl", "fraud_false_decline_demo-0.0.0-py3-none-any.whl"]
