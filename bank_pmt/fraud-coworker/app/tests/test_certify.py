"""K5: the certify-coworker done gate passes its static and local levels on agreeing evidence and fails closed on
planted breaks: a substituted kit wheel, a drifted profile, a missing kit skill, a wheel digest mismatch, an edited
document, an em dash, a dirty tree, a failing suite. The local level never runs the real suites here: the runner
gets stand-in JUnit (as in test_certification_conformance), and the kit runner and certification_cli run for real."""

import json
import shutil
import subprocess

import pytest

from certification import certify, publish_docs
from certification.conformance import conform, write_evidence
from certification.generate_manifests import LOCK_REFERENCE, REPO_ROOT, head
from tests.test_certification_conformance import NOW, junit
from tests.test_certification_manifest import ROWS, _wheel, manifest, repo  # noqa: F401
from tests.test_publish_docs import AS_OF, _write

GIT = ["git", "-c", "user.email=certify@demo-issuer.example", "-c", "user.name=certify", "-c", "commit.gpgsign=false"]
UV_LOCK_REFERENCE = "app/uv.lock"


def _git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def kit(tmp_path):
    """A kit repo whose one commit carries profile-v1 (our verbatim copy) and both skills."""
    root = tmp_path / "kit"
    for rel in certify.KIT_SKILLS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("---\nname: skill\n---\n")
    (root / certify.KIT_PROFILE).parent.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "app/certification/conformance-profile-v1.yaml", root / certify.KIT_PROFILE)
    _git(root.parent, "init", "-q", str(root))
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "kit")
    return root


@pytest.fixture
def src(repo, kit, tmp_path):  # noqa: F811
    """A checkout at one revision: real lock, wheel, uv.lock and profile; lock pinned to the fake kit commit;
    a K1 manifest over synthetic rows and the K4 documents rendered from it."""
    shutil.copy2(REPO_ROOT / UV_LOCK_REFERENCE, repo / UV_LOCK_REFERENCE)
    (repo / "app/certification").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "app/certification/conformance-profile-v1.yaml", repo / "app/certification")
    lock = json.loads((repo / LOCK_REFERENCE).read_text())
    lock["source_revision"] = lock["source_git_sha"] = _git(kit, "rev-parse", "HEAD")
    (repo / LOCK_REFERENCE).write_text(json.dumps(lock, indent=2))
    docs = repo / "docs/coworker"
    (docs / "evidence").mkdir(parents=True)
    path = _write(docs / "evidence", manifest(repo))
    rows = docs / "evidence/rows.json"
    rows.write_text(json.dumps(ROWS))
    brief, dossier = publish_docs.render(path, AS_OF)
    (docs / "brief.md").write_text(brief)
    (docs / "dossier.md").write_text(dossier)
    _git(repo.parent, "init", "-q", str(repo))
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "consumer")
    return certify.Sources(repo=repo, kit_root=kit, manifest=path, manifest_repo=repo, manifest_wheel=_wheel(repo),
                           rows_json=rows, brief=docs / "brief.md", dossier=docs / "dossier.md")


def _fails(fn, src, match):
    with pytest.raises(Exception, match=match):
        fn(src)


def test_static_level_passes_on_agreeing_sources(src, monkeypatch):
    monkeypatch.setattr(certify, "smoke_config", lambda s: "stub")  # reads the real smoke JSON; tested below
    checks = certify.static_checks(src)
    assert [c["result"] for c in checks] == ["passed"] * 7, [c["detail"] for c in checks]
    for c in checks:
        assert set(c) >= {"name", "evidence_class", "revision", "environment_reference", "timestamp", "command",
                          "result", "artifact_reference", "limitation"}
        assert c["revision"] == head(src.repo) and c["evidence_class"] == "static"


def test_smoke_config_passes_on_the_committed_aliases():
    assert "every kit smoke definition" in certify.smoke_config(certify.Sources())


def test_planted_kit_wheel_byte_fails_the_lock(src):
    wheel = src.repo / "app/vendor/fins_coworker_kit-1.3.0-py3-none-any.whl"
    wheel.write_bytes(wheel.read_bytes() + b"\0")
    _fails(certify.kit_lock, src, "does not match the lock digest")


def test_planted_uv_lock_pin_fails_the_lock(src):
    uv = src.repo / UV_LOCK_REFERENCE
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    uv.write_text(uv.read_text().replace(lock["sha256"], "0" * 64))
    _fails(certify.kit_lock, src, "uv.lock pins another kit wheel")


def test_planted_profile_drift_fails_kit_sources(src):
    profile = src.repo / "app/certification/conformance-profile-v1.yaml"
    profile.write_text(profile.read_text().replace("claim: field-ready-reference", "claim: certified"))
    _fails(certify.kit_sources, src, "conformance profile is not the kit")


def test_planted_missing_skill_fails_kit_sources(src):
    _git(src.kit_root, "rm", "-q", certify.KIT_SKILLS[1])
    _git(src.kit_root, "commit", "-qm", "drop skill")
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    lock["source_revision"] = _git(src.kit_root, "rev-parse", "HEAD")
    (src.repo / LOCK_REFERENCE).write_text(json.dumps(lock))
    _fails(certify.kit_sources, src, "CalledProcessError|exit status")


def test_planted_unknown_kit_revision_fails_kit_sources(src):
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    lock["source_revision"] = "f" * 40
    (src.repo / LOCK_REFERENCE).write_text(json.dumps(lock))
    _fails(certify.kit_sources, src, "exit status")


def test_planted_app_wheel_digest_mismatch_fails_the_manifest(src):
    _wheel(src.repo).write_bytes(b"a different build")
    _fails(certify.manifest_check, src, "app wheel digest mismatch")


def test_manifest_check_needs_the_manifest_sources(src):
    _fails(certify.manifest_check, certify.Sources(manifest=src.manifest), "--manifest-repo and --manifest-wheel")


def test_planted_document_edit_fails_docs(src):
    src.brief.write_text(src.brief.read_text().replace("passed", "PASSED", 1))
    _fails(certify.docs_check, src, "drift")


def test_planted_em_dash_and_missing_label_fail_writing(src):
    note = src.repo / "docs/coworker/note.md"
    note.write_text(f"Synthetic {publish_docs.EM_DASH} note.\n")
    _fails(certify.writing_check, src, "em dash in .*note.md")
    note.write_text("A note without the label.\n")
    _fails(certify.writing_check, src, "no synthetic label in .*note.md")


def test_planted_uncommitted_change_fails_clean_tree(src):
    assert "no uncommitted change" in certify.clean_tree(src)
    (src.repo / "app/certification/conformance-profile-v1.yaml").write_text("edited\n")
    _fails(certify.clean_tree, src, "uncommitted changes")


def stand_in(tests=10, failures=0):
    """A runner that writes K3 evidence from stand-in JUnit at HEAD of this checkout, then runs the kit CLI."""
    def runner(src, wheel, out):
        out.mkdir()
        tmp = out.parent
        units = {"app": junit(tmp / "app.xml", tests, failures), "unit": junit(tmp / "unit.xml", 45)}
        rev = head(REPO_ROOT)
        kit_rev = write_evidence(out, junit=units, consumer_revision=rev, app_wheel=wheel, generated_at=NOW)
        return conform(out, kit_revision=kit_rev, consumer_revision=rev, app_wheel=wheel, generated_at=NOW)
    return runner


@pytest.fixture
def app_wheel(tmp_path):
    wheel = tmp_path / "fraud_false_decline_demo-0.0.0+20261022000000-py3-none-any.whl"
    wheel.write_bytes(b"synthetic HEAD wheel bytes")
    return wheel


def test_local_level_passes_and_projects_a_kit_local_manifest(tmp_path, app_wheel):
    root = (tmp_path / "root").resolve()
    root.mkdir()
    checks = certify.local_checks(certify.Sources(), app_wheel, root, stand_in())
    assert {c["name"]: c["result"] for c in checks} == {
        "local.suite.app": "passed", "local.suite.unit": "passed", "local.conformance": "passed",
        "local.manifest": "passed"}, [c["detail"] for c in checks]
    local = json.loads((root / "local-manifest.json").read_text())
    assert local["evidence_kind"] == "synthetic" and local["result"] == "passed"
    assert all(c["evidence_class"] == "local" for c in local["checks"].values())
    assert local["artifact"]["reference"] == "fraud_false_decline_demo-0.0.0.20261022000000-py3-none-any.whl"


def test_planted_failing_test_fails_the_local_level(tmp_path, app_wheel):
    root = (tmp_path / "root").resolve()
    root.mkdir()
    results = {c["name"]: c["result"] for c in
               certify.local_checks(certify.Sources(), app_wheel, root, stand_in(failures=1))}
    assert results["local.suite.app"] == "failed" and results["local.suite.unit"] == "passed"
    assert results["local.conformance"] == "failed"
    assert results["local.manifest"] == "failed"  # the projection holds, but its result is failed


def test_runner_that_writes_nothing_fails_every_local_check(tmp_path, app_wheel):
    root = (tmp_path / "root").resolve()
    root.mkdir()
    checks = certify.local_checks(certify.Sources(), app_wheel, root, lambda s, w, o: 2)
    assert [c["result"] for c in checks] == ["failed"] * 4


def _passed(name, cls):
    return {"name": name, "evidence_class": cls, "result": "passed"}


def test_static_failure_stops_before_local_and_decides_failed(src, tmp_path, monkeypatch, app_wheel):
    monkeypatch.setattr(certify, "static_checks", lambda s: [_passed("static.kit-lock", "static"),
                                                             {**_passed("static.docs", "static"), "result": "failed"}])
    ran = []
    record = certify.certify(src, "local", tmp_path / "out", app_wheel, runner=lambda *a: ran.append(a) or 0)
    assert ran == [] and record["levels"]["local"] == "not_run"
    assert (record["decision"], record["level_reached"], record["failed_checks"]) == ("failed", "none",
                                                                                     ["static.docs"])
    assert certify.main is not None and json.loads((tmp_path / "out/certification.json").read_text()) == record


def test_clean_static_and_local_is_partially_evidenced_never_certified(src, tmp_path, monkeypatch, app_wheel):
    monkeypatch.setattr(certify, "static_checks", lambda s: [_passed("static.kit-lock", "static")])
    record = certify.certify(src, "local", tmp_path / "out", app_wheel, runner=stand_in())
    assert (record["decision"], record["level_reached"]) == ("partially_evidenced", "local")
    assert record["levels"] == {"static": "passed", "local": "passed", "consumer": "not_run", "deployed": "not_run"}
    absent = "\n".join(record["absent"])
    assert absent.startswith("consumer: ") and "\ndeployed: " in absent
    assert "gate.t1.real is missing" in absent and "gate.t2.real is missing" in absent
    for name in ("certification.json", "local-manifest.json", *certify.COPIED):
        assert (tmp_path / "out" / name).is_file()
    assert not list((tmp_path / "out").glob("*.xml")) and not list((tmp_path / "out").glob("*.whl"))


@pytest.fixture
def deployed(src, monkeypatch):  # noqa: F811
    """K6: a smoke run against a healthy fake app at the manifest's sha and wheel, signed under the test key."""
    import asyncio

    from certification.deployed_smokes import context_for, run, verify_outputs, write_outputs
    from tests.test_certification_manifest import SHA
    from tests.test_certification_smoke_adapter import KEY, FakeApp

    monkeypatch.setattr(certify, "head", lambda repo: SHA)  # the deployed sha is HEAD of the checkout
    smoke_dir = src.repo / "docs/coworker/evidence/smoke"

    def write(app=None, sha=SHA, wheel=_wheel(src.repo)):
        context = context_for(consumer_revision=sha, app_wheel=wheel, run_id="fraud-smoke-test")
        report, probes = asyncio.run(run(app or FakeApp(), context, KEY, "live"))
        write_outputs(smoke_dir, report, probes, KEY)

    s = certify.Sources(**{**src.__dict__, "smoke_directory": smoke_dir})
    return s, write, lambda d: verify_outputs(d, KEY)


def _deployed_results(s, verifier):
    return {c["name"]: c for c in certify.deployed_checks(s, _wheel(s.repo), verifier)}


def test_deployed_level_passes_on_a_verified_smoke_at_the_manifest_sha(deployed):
    s, write, verifier = deployed
    write()
    checks = _deployed_results(s, verifier)
    assert {k: c["result"] for k, c in checks.items()} == {"deployed.smoke": "passed",
                                                          "deployed.gate-evidence": "passed"}, checks
    assert all(c["evidence_class"] == "deployed" and c["limitation"] == certify.DEPLOYED_LIMITATION
               for c in checks.values())


def test_planted_failing_smoke_fails_the_deployed_level(deployed):
    from tests.test_certification_smoke_adapter import FakeApp

    s, write, verifier = deployed
    app = FakeApp()
    app.bodies["/api/me"]["source"] = "service_principal"
    write(app)
    smoke = _deployed_results(s, verifier)["deployed.smoke"]
    assert smoke["result"] == "failed" and "obo.valid failed" in smoke["detail"]


def test_planted_smoke_from_another_deploy_fails(deployed, tmp_path):
    s, write, verifier = deployed
    other = tmp_path / "fraud_false_decline_demo-0.0.0+20261020000000-py3-none-any.whl"
    other.write_bytes(b"an older deploy")
    write(wheel=other)
    assert "another app wheel" in _deployed_results(s, verifier)["deployed.smoke"]["detail"]


def test_planted_stale_gate_evidence_fails(deployed, monkeypatch):
    s, write, verifier = deployed
    write(sha="0" * 40)
    monkeypatch.setattr(certify, "head", lambda repo: "0" * 40)
    checks = _deployed_results(s, verifier)
    assert checks["deployed.smoke"]["result"] == "passed"
    assert "gate evidence at 381a917f28a8" in checks["deployed.gate-evidence"]["detail"]


def test_deployed_needs_local_and_reaches_deployed_but_never_certified(deployed, tmp_path, monkeypatch, app_wheel):
    s, write, verifier = deployed
    write()
    monkeypatch.setattr(certify, "static_checks", lambda s: [_passed("static.kit-lock", "static")])
    record = certify.certify(s, "deployed", tmp_path / "out", _wheel(s.repo), runner=stand_in(), verifier=verifier)
    assert (record["decision"], record["level_reached"]) == ("partially_evidenced", "deployed")
    assert record["levels"] == {"static": "passed", "local": "passed", "consumer": "not_run", "deployed": "passed"}
    assert any("outside the read-only scope" in line for line in record["absent"])
    assert certify.DEPLOYED_LIMITATION in record["limitations"]

    ran = []
    failing = certify.certify(s, "deployed", tmp_path / "out2", _wheel(s.repo), runner=stand_in(failures=1),
                              verifier=lambda d: ran.append(d) or (True, []))
    assert ran == [] and failing["levels"]["deployed"] == "not_run" and failing["decision"] == "failed"


def test_a_level_counts_only_on_top_of_every_lower_one(src):
    checks = [_passed("static.kit-lock", "static"), {**_passed("local.suite.app", "local"), "result": "failed"},
              _passed("deployed.smoke", "deployed")]
    record = certify.decide(src, checks, "deployed")
    assert (record["level_reached"], record["decision"]) == ("static", "failed")
