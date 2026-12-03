"""K3: the kit's local conformance runner passes on the fraud tile's evidence, and planted contract breaks fail it.

JUnit files are synthetic stand-ins, so this suite never runs itself. The proposal is the app's mock fixture."""

import json

import pytest

from certification.conformance import PROFILE, conform, junit_counts, main, mock_datasource, write_evidence

SHA = "381a917f28a84f1e3bb2038dec1866005c3aaebc"
OTHER = "0" * 40
NOW = "2026-10-21T23:30:00Z"
JUNIT = ('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="{tests}" '
         'failures="{failures}" errors="0" skipped="{skipped}"/></testsuites>')


def junit(path, tests=10, failures=0, skipped=0):
    path.write_text(JUNIT.format(tests=tests, failures=failures, skipped=skipped))
    return path


@pytest.fixture
def env(tmp_path):
    out = tmp_path / "evidence"
    out.mkdir()
    wheel = tmp_path / "fraud_false_decline_demo-0.0.0+20261021225347-py3-none-any.whl"
    wheel.write_bytes(b"synthetic app wheel bytes")
    return {"dir": out, "wheel": wheel,
            "junit": {"app": junit(tmp_path / "app.xml", 135), "unit": junit(tmp_path / "unit.xml", 45)}}


def run(env, consumer_revision=SHA, profile=PROFILE, **kwargs):
    kit = write_evidence(env["dir"], junit=env["junit"], consumer_revision=SHA, app_wheel=env["wheel"],
                         generated_at=NOW, **kwargs)
    code = conform(env["dir"], kit_revision=kit, consumer_revision=consumer_revision, app_wheel=env["wheel"],
                   generated_at=NOW, profile=profile)
    path = env["dir"] / "conformance-report.json"
    report = json.loads(path.read_text()) if path.exists() else {}
    return code, {c["check_id"]: c["result"] for c in report.get("checks", [])}


def failed(results):
    return sorted(k for k, v in results.items() if v != "passed")


def test_fraud_evidence_passes_all_six_checks(env):
    code, results = run(env)
    assert code == 0
    assert list(results) == ["identity", "state", "surface-parity", "approval", "reconstruction", "domain-evaluation"]
    assert failed(results) == []
    report = json.loads((env["dir"] / "conformance-report.json").read_text())
    assert report["consumer_revision"] == SHA and report["evidence_kind"] == "synthetic"


def test_record_comes_from_the_mock_approve_path(env):
    run(env)
    record = json.loads((env["dir"] / "execution-record.json").read_text())
    assert record["tool_name"] == "approve_proposal" and record["case_id"] == "fraud-proposal.prop-0001"
    assert record["proposer_subject"] != record["approver_subject"]
    assert record["audit_ids"]["routing_version"] == "v2"
    evaluation = json.loads((env["dir"] / "evaluation-result.json").read_text())
    assert {m["name"]: m["value"] for m in evaluation["metrics"]}["app_tests_run"] == 135


@pytest.mark.parametrize("app, unit", [((135, 1, 0), (45, 0, 0)), ((135, 0, 0), (45, 2, 0)),
                                       ((0, 0, 0), (45, 0, 0)), ((3, 0, 3), (45, 0, 0))])
def test_planted_test_failure_fails_domain_evaluation(env, app, unit):
    for name, (tests, failures, skipped) in (("app", app), ("unit", unit)):
        junit(env["junit"][name], tests, failures, skipped)
    code, results = run(env)
    assert code == 1 and failed(results) == ["domain-evaluation"]


def test_planted_self_approval_fails_four_eyes(env):
    proposer = mock_datasource().proposals().proposals[0].proposed_by
    code, results = run(env, approver=proposer)
    assert code == 1 and failed(results) == ["approval"]


def test_planted_record_edit_fails_its_digest(env):
    code, results = run(env, record_edit=lambda r: r.update(approver_subject="user-0000000000000000"))
    assert code == 1 and failed(results) == ["approval", "reconstruction"]


def test_planted_provenance_drift_fails_reconstruction(env):
    code, results = run(env, consumer_revision=OTHER)
    assert code == 1 and failed(results) == ["reconstruction"]


def test_planted_tool_drift_fails_reconstruction(env):
    """A digest-valid record bound to the declared tools, then the declaration edited: only the registry differs."""
    from certification.conformance import TOOLS, execution_record

    drifted = [{**TOOLS[0], "description": TOOLS[0]["description"] + " (edited)"}]
    kit = write_evidence(env["dir"], junit=env["junit"], consumer_revision=SHA, app_wheel=env["wheel"],
                         generated_at=NOW, tools=drifted)
    record = execution_record(tools=TOOLS, kit_revision=kit, consumer_revision=SHA, app_wheel=env["wheel"])
    (env["dir"] / "execution-record.json").write_text(json.dumps(record))
    code = conform(env["dir"], kit_revision=kit, consumer_revision=SHA, app_wheel=env["wheel"], generated_at=NOW)
    results = {c["check_id"]: c["result"]
               for c in json.loads((env["dir"] / "conformance-report.json").read_text())["checks"]}
    assert code == 1 and failed(results) == ["reconstruction"]


def test_planted_unrefused_write_stops_the_record(env):
    class NoBroker:
        def __init__(self):
            self._ds = mock_datasource()

        def __getattr__(self, name):
            return getattr(self._ds, name)

        def write_routing(self, proposal_id, approval_id):
            return None

    with pytest.raises(RuntimeError, match="without an approval was not refused"):
        run(env, datasource=NoBroker)


def test_planted_profile_drift_is_an_input_error(env, tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text(PROFILE.read_text().replace("claim: field-ready-reference", "claim: certified"))
    code, _ = run(env, profile=profile)
    assert code == 2


def test_junit_counts_reads_pytest_xml(tmp_path):
    assert junit_counts(junit(tmp_path / "j.xml", 7, 1, 2)) == {"tests": 7, "failures": 1, "errors": 0,
                                                                "skipped": 2, "passed": 4}


def test_cli_reuses_junit_and_passes(env, tmp_path, capsys):
    out = tmp_path / "cli"
    args = ["run", "--app-wheel", str(env["wheel"]), "--output-directory", str(out),
            "--junit-app", str(env["junit"]["app"]), "--junit-unit", str(env["junit"]["unit"])]
    assert main(args) == 0
    assert capsys.readouterr().out.strip().endswith("PASS")
    assert main(args) == 2  # never overwrites an earlier run
