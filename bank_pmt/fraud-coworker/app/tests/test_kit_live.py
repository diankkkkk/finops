"""K6: scripts/kit_live.sh runs smoke, manifest, docs and certify-coworker after a deploy. Offline: the deployed app is
a FakeApp, the gate rows are replayed from synthetic rows, the local suites are stand-in JUnit. The manifest, docs
and certify steps run for real against a scratch checkout. Plants: an app that falls back to a service principal,
a sha that is not HEAD, a missing smoke report, a gate that did not refuse its plant."""

import asyncio
import json
import subprocess

import pytest

from certification import certify, deployed_smokes, kit_live, publish_docs
from certification.generate_manifests import REPO_ROOT, head
from tests.test_certification_manifest import ROWS, _wheel, repo, row  # noqa: F401
from tests.test_certification_smoke_adapter import KEY, FakeApp
from tests.test_certify import _git, kit, src, stand_in  # noqa: F401


@pytest.fixture
def checkout(src, tmp_path, monkeypatch):  # noqa: F811
    """The scratch checkout at HEAD, the gate rows of that sha, the shared smoke key."""
    monkeypatch.setenv(kit_live.KEY_ENV, KEY.decode())
    sha = head(src.repo)
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps([{**r, "git_sha": sha} for r in ROWS]))
    return src, sha, rows


def steps(rows, app=None, smoke=True):
    real = kit_live.real_steps(rows_json=rows)

    def fake_smoke(run):
        if not smoke:
            return 2  # the CLI's input-error exit: nothing written
        context = deployed_smokes.context_for(consumer_revision=run.sha, app_wheel=run.wheel,
                                              run_id="fraud-smoke-test", repo=run.repo)
        key = deployed_smokes.signing_key()
        report, probes = asyncio.run(deployed_smokes.run(app or FakeApp(), context, key, "live"))
        ok, _ = deployed_smokes.write_outputs(run.smoke, report, probes, key)
        return 0 if ok else 1

    return kit_live.Steps(fake_smoke, real.manifest, real.docs,
                          lambda s, level, out, wheel: certify.certify(s, level, out, wheel, runner=stand_in()))


def _live(checkout, tmp_path, **kw):
    src, sha, rows = checkout
    return kit_live.live(sha[:7], repo=src.repo, work_dir=tmp_path / "work", kit_root=src.kit_root,
                         steps=steps(rows, **kw))


def test_healthy_deploy_reaches_deployed_and_writes_docs(checkout, tmp_path):
    src, sha, _ = checkout
    code, evidence = _live(checkout, tmp_path)
    record = json.loads((evidence / "certify/certification.json").read_text())
    assert code == 0, record["failed_checks"]
    assert (record["level_reached"], record["decision"]) == ("deployed", "partially_evidenced")
    assert evidence.parent == src.repo / "docs/coworker/evidence" and evidence.name.startswith(f"live-{sha[:7]}-")
    assert {p.name for p in evidence.iterdir()} == {"README.md", "certify", "smoke", f"manifest-{sha[:7]}.json",
                                                    f"gate-rows-{sha[:7]}.json"}
    brief = (src.repo / "docs/coworker/field-enablement-brief.md").read_text()
    assert f"from `manifest-{sha[:7]}.json`" in brief  # a scratch checkout is outside REPO_ROOT: name only
    readme = (evidence / "README.md").read_text()
    runs = (src.repo / "docs/coworker/live-runs.md").read_text()
    for doc in (readme, runs, brief):
        assert "SYNTHETIC DATA" in doc and publish_docs.EM_DASH not in doc
    assert "Level reached: `deployed`" in readme and "| smoke | `certification/deployed_smokes.py run` | `0` |" in readme
    assert f"| `{sha[:7]}` |" in runs and "`deployed` | `partially_evidenced` | `0` |" in runs
    assert "from `FRAUD_SMOKE_SIGNING_KEY`" in readme
    assert (tmp_path / "work" / _wheel(src.repo).name).read_bytes() == _wheel(src.repo).read_bytes()
    assert not _git(src.repo, "status", "--porcelain", "--", *certify.BUILD_PATHS)  # results only in docs/


def test_planted_service_principal_fallback_fails_the_run(checkout, tmp_path):
    src, _, _ = checkout
    app = FakeApp()
    app.bodies["/api/me"]["source"] = "service_principal"
    code, evidence = _live(checkout, tmp_path, app=app)
    record = json.loads((evidence / "certify/certification.json").read_text())
    assert code == 1
    assert (record["decision"], record["level_reached"], record["failed_checks"]) == ("failed", "local",
                                                                                     ["deployed.smoke"])
    readme = (evidence / "README.md").read_text()
    assert "| smoke | `certification/deployed_smokes.py run` | `1` |" in readme
    assert "Failed checks: `deployed.smoke`." in readme and "obo.valid failed" in readme
    assert "`failed` | `1` |" in (src.repo / "docs/coworker/live-runs.md").read_text()


def test_no_smoke_report_falls_back_to_the_local_level(checkout, tmp_path):
    code, evidence = _live(checkout, tmp_path, smoke=False)
    record = json.loads((evidence / "certify/certification.json").read_text())
    assert code == 1  # the smoke step failed even though certify passed what it could
    assert (record["requested_level"], record["level_reached"]) == ("local", "local")
    assert record["levels"]["deployed"] == "not_run"


def test_planted_gate_that_did_not_refuse_fails_the_manifest_and_the_docs_say_so(checkout, tmp_path):
    src, sha, rows = checkout
    data = [r for r in json.loads(rows.read_text()) if r["plant"] != "pan_row"]
    data.append({**row("T7", "pan_row", True, "2026-10-21T22:28:14.139Z", "job-777_284_736_235_719"), "git_sha": sha})
    rows.write_text(json.dumps(data))
    code, evidence = _live(checkout, tmp_path)
    record = json.loads((evidence / "certify/certification.json").read_text())
    readme = (evidence / "README.md").read_text()
    assert code == 1 and "| manifest | `certification/generate_manifests.py generate` | `1` |" in readme
    brief = (src.repo / "docs/coworker/field-enablement-brief.md").read_text()
    assert "## Evidence status: NOT CERTIFIED" in brief and "- Failed: `gate.t7.plant.pan-row`, `gate.t7.real`." in brief
    assert (record["level_reached"], record["decision"]) == ("none", "failed")
    assert record["failed_checks"] == ["static.manifest"] and record["levels"]["local"] == "not_run"


def test_sha_that_is_not_head_is_refused_before_any_write(checkout, tmp_path):
    src, sha, rows = checkout
    (src.repo / "docs/coworker/note.md").write_text("Synthetic note.\n")
    _git(src.repo, "add", ".")
    _git(src.repo, "commit", "-qm", "after the deploy")
    with pytest.raises(kit_live.InputError, match="is not HEAD"):
        kit_live.live(sha, repo=src.repo, work_dir=tmp_path / "work", steps=steps(rows))
    with pytest.raises(kit_live.InputError, match="not a commit"):
        kit_live.live("f" * 40, repo=src.repo, steps=steps(rows))
    assert not list((src.repo / "docs/coworker/evidence").glob("live-*")) and not (tmp_path / "work").exists()


def test_wheel_must_be_unambiguous(checkout, tmp_path):
    src, _, _ = checkout
    (src.repo / "app/.build/fraud_false_decline_demo-0.0.0+20261020000000-py3-none-any.whl").write_bytes(b"old")
    with pytest.raises(kit_live.InputError, match="expected the one deployed wheel"):
        kit_live.deployed_wheel(src.repo, None)
    assert kit_live.deployed_wheel(src.repo, _wheel(src.repo)) == _wheel(src.repo)


def test_ephemeral_key_when_none_is_set(checkout, tmp_path, monkeypatch):
    monkeypatch.delenv(kit_live.KEY_ENV)
    code, evidence = _live(checkout, tmp_path)
    assert code == 0 and "ephemeral" in (evidence / "README.md").read_text()


def test_shell_entry_point_refuses_without_a_sha():
    proc = subprocess.run([str(REPO_ROOT / "scripts/kit_live.sh")], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 2 and "usage: scripts/kit_live.sh <deployed sha>" in proc.stderr


def test_real_smoke_step_drives_the_k2_cli(checkout, tmp_path, monkeypatch):
    """The real step's argument wiring, with the HTTP edge (LiveAppProbe) replaced by the FakeApp."""
    src, sha, _ = checkout
    seen = {}

    def probe(profile, app_name, scoring_endpoint):
        seen.update(profile=profile, app=app_name, scoring=scoring_endpoint)
        return FakeApp()

    monkeypatch.setattr(deployed_smokes, "LiveAppProbe", probe)
    run = kit_live.Run(repo=src.repo, sha=sha, wheel=_wheel(src.repo), evidence=tmp_path / "ev")
    assert kit_live.real_steps(profile="disputes-demo").smoke(run) == 0
    assert seen == {"profile": "disputes-demo", "app": deployed_smokes.APP_NAME,
                    "scoring": deployed_smokes.SCORING_ENDPOINT}
    report = json.loads((run.smoke / "deployed-smoke-report.json").read_text())
    assert report["consumer_revision"] == sha and deployed_smokes.verify_outputs(run.smoke) == (True, [])
