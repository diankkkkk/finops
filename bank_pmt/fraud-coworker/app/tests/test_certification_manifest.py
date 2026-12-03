"""K1: the release evidence manifest validates with the kit, and planted digest or gate mismatches fail closed.

Rows are synthetic copies of the fraud_ops.gate_run shape (job ids digit-grouped as gate_record writes them)."""

import json
import shutil

import pytest
from fins_coworker.certification import EvidenceManifestError, validate_evidence_manifest

from certification.generate_manifests import REPO_ROOT, build_manifest, bundle_catalog, main, stable_id, verify

SHA = "381a917f28a84f1e3bb2038dec1866005c3aaebc"
NOW = "2026-10-21T23:30:00Z"


def row(gate, plant, passed, ts, run):
    return {"gate_id": gate, "run_id": run, "run_ts": ts, "git_sha": SHA, "plant": plant,
            "passed": "true" if passed else "false"}


ROWS = [
    row("T4", "swap_scores", False, "2026-10-21T22:42:57.075Z", "job-912_152_237_687_962"),
    row("T4", "inhouse_shuffled", False, "2026-10-21T22:46:02.899Z", "job-398_909_001_321_994"),
    row("T4", "none", True, "2026-10-21T22:47:47.525Z", "job-570_212_291_752_809"),
    row("T7", "pan_row", False, "2026-10-21T22:28:14.139Z", "job-777_284_736_235_719"),
    row("T7", "none", True, "2026-10-21T22:30:40.128Z", "job-928_260_218_116_046"),
]


@pytest.fixture
def repo(tmp_path):
    """A checkout with the real vendor lock, kit wheel and plants list."""
    for rel in ("app/vendor/fins-coworker-kit.lock.json", "app/vendor/fins_coworker_kit-1.3.0-py3-none-any.whl",
                "src/gates/plants.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, tmp_path / rel)
    wheel = tmp_path / "app/.build/fraud_false_decline_demo-0.0.0+20261021225347-py3-none-any.whl"
    wheel.parent.mkdir(parents=True)
    wheel.write_bytes(b"synthetic app wheel bytes")
    return tmp_path


def manifest(repo, rows=ROWS):
    return build_manifest(repo=repo, git_sha=SHA, app_wheel=_wheel(repo), rows=rows, generated_at=NOW)


def _wheel(repo):
    return repo / "app/.build/fraud_false_decline_demo-0.0.0+20261021225347-py3-none-any.whl"


def test_manifest_binds_revision_wheels_and_gate_rows(repo):
    m = manifest(repo)
    assert validate_evidence_manifest(m.to_dict()) == m
    lock = json.loads((repo / "app/vendor/fins-coworker-kit.lock.json").read_text())
    assert (m.consumer_revision, m.kit_revision, m.result) == (SHA, lock["source_revision"], "passed")
    assert m.artifact_digest.startswith("sha256:")
    assert m.artifact_reference == "app/.build/fraud_false_decline_demo-0.0.0.20261021225347-py3-none-any.whl"
    checks = {c.check_id: c for c in m.checks}
    assert sorted(checks) == ["gate.t4.plant.inhouse-shuffled", "gate.t4.plant.swap-scores", "gate.t4.real",
                              "gate.t7.plant.pan-row", "gate.t7.real", "static.kit-wheel"]
    assert f"sha256:{lock['sha256']}" in checks["static.kit-wheel"].limitations[0]
    t4 = checks["gate.t4.real"]
    assert (t4.result, t4.run_id, t4.observed_at) == ("passed", "job-570.212.291.752.809", "2026-10-21T22:47:47.525Z")
    assert all(c.evidence_kind == "observed" for c in m.checks)
    assert any("synthetic" in note for note in m.limitations)
    verify(m, repo=repo, app_wheel=_wheel(repo), rows=ROWS)


def test_planted_app_wheel_digest_mismatch_fails(repo):
    m = manifest(repo)
    _wheel(repo).write_bytes(b"a different build")
    with pytest.raises(EvidenceManifestError, match="app wheel digest mismatch"):
        verify(m, repo=repo, app_wheel=_wheel(repo), rows=ROWS)


def test_planted_manifest_digest_edit_fails(repo):
    payload = manifest(repo).to_dict()
    payload["artifact"]["digest"] = "sha256:" + "0" * 64
    with pytest.raises(EvidenceManifestError, match="app wheel digest mismatch"):
        verify(validate_evidence_manifest(payload), repo=repo, app_wheel=_wheel(repo), rows=ROWS)


def test_planted_kit_wheel_tamper_fails(repo):
    m = manifest(repo)
    kit = repo / "app/vendor/fins_coworker_kit-1.3.0-py3-none-any.whl"
    kit.write_bytes(kit.read_bytes() + b"\0")
    with pytest.raises(EvidenceManifestError, match="kit wheel digest mismatch"):
        verify(m, repo=repo, app_wheel=_wheel(repo), rows=ROWS)
    regenerated = manifest(repo)
    assert regenerated.result == "failed"
    assert {c.check_id: c.result for c in regenerated.checks}["static.kit-wheel"] == "failed"


def test_hand_edited_gate_result_fails(repo):
    rows = [r if r["plant"] != "pan_row" else {**r, "passed": "true"} for r in ROWS]
    m = manifest(repo, rows)
    assert {c.check_id: c.result for c in m.checks}["gate.t7.plant.pan-row"] == "failed"
    assert m.result == "failed"
    payload = m.to_dict()
    assert {c.check_id: c.result for c in m.checks}["gate.t7.real"] == "failed"  # its plant was not caught
    for check in ("gate.t7.plant.pan-row", "gate.t7.real"):
        payload["checks"][check]["result"] = "passed"
    payload["result"] = "passed"
    with pytest.raises(EvidenceManifestError, match="does not match"):
        verify(validate_evidence_manifest(payload), repo=repo, app_wheel=_wheel(repo), rows=rows)


def test_real_run_without_an_earlier_failing_plant_does_not_count(repo):
    rows = [r for r in ROWS if r["plant"] != "inhouse_shuffled"]
    rows.append(row("T4", "inhouse_shuffled", False, "2026-10-21T23:00:00.000Z", "job-1"))  # after the real run
    checks = {c.check_id: c for c in manifest(repo, rows).checks}
    assert checks["gate.t4.real"].result == "failed"
    assert "inhouse_shuffled" in checks["gate.t4.real"].limitations[1]


def test_rows_from_another_sha_are_refused(repo):
    with pytest.raises(EvidenceManifestError, match="not " + SHA):
        manifest(repo, [*ROWS, {**ROWS[0], "git_sha": "0" * 40}])


def test_stable_id_maps_gate_run_ids():
    assert stable_id("job-1_052_753_902_744_594") == "job-1.052.753.902.744.594"
    assert stable_id("local-20261021T224747") == "local-20261021t224747"


def test_cli_refuses_a_sha_that_is_not_head(tmp_path, capsys):
    wheel = tmp_path / "w.whl"
    wheel.write_bytes(b"x")
    code = main(["generate", "--git-sha", "a" * 40, "--app-wheel", str(wheel), "--rows-json", "unused",
                 "--output", str(tmp_path / "m.json")])
    assert code == 2 and "is not HEAD" in capsys.readouterr().err


def test_catalog_comes_from_the_bundle_variable(tmp_path):
    (tmp_path / "databricks.yml").write_text("variables:\n  catalog:\n    description: x\n    default: synthetic_cat\n")
    assert bundle_catalog(tmp_path) == "synthetic_cat"
    assert bundle_catalog(REPO_ROOT)  # the real bundle declares one
    (tmp_path / "databricks.yml").write_text("variables:\n  warehouse:\n    default: w\n")
    with pytest.raises(EvidenceManifestError, match="no catalog variable"):
        bundle_catalog(tmp_path)
