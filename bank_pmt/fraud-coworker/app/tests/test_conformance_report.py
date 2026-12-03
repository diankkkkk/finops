"""AC-24 offline half: scripts/conformance_report.py feeds the kit's conformance CLI evidence from this
app's own broker, so a weakened broker fails the report (the deployed-gate half is
tests/gates/test_gate2_conformance.py at the repo root)."""
import json

import pytest
from fins_coworker import Capability

from fraud_false_decline_demo.backend.live import governance
from scripts import conformance_report


@pytest.fixture
def wheel(tmp_path, monkeypatch):
    """A stand-in app wheel, so the test does not need `apx build`."""
    w = tmp_path / "fraud_false_decline_demo-0.0.0-py3-none-any.whl"
    w.write_bytes(b"app wheel stand-in")
    monkeypatch.setattr(conformance_report, "app_wheel", lambda: w)
    return w


def report(tmp_path):
    out = tmp_path.resolve() / "report.json"
    code = conformance_report.main(["--output", str(out), "--fixture-root", str(tmp_path.resolve() / "fixtures")])
    return code, json.loads(out.read_text())


def checks(rep):
    return {c["check_id"]: c["result"] for c in rep["checks"]}


def test_report_passes_on_the_app_broker(tmp_path, wheel):
    code, rep = report(tmp_path)
    assert code == 0 and rep["result"] == "passed", checks(rep)
    assert set(checks(rep).values()) == {"passed"} and len(rep["checks"]) == 6
    assert rep["consumer_revision"] == conformance_report.git_head()
    evaluation = json.loads((tmp_path.resolve() / "fixtures" / "evaluations" / "approval-broker.json").read_text())
    assert {m["name"]: m["value"] for m in evaluation["metrics"]}["refusals_enforced"] == 6


def test_report_fails_when_a_service_principal_may_approve(tmp_path, wheel, monkeypatch):
    real = governance.FraudCapabilityAuthorizer.authorize

    async def permissive(self, principal, capability):
        if capability is Capability.APPROVE and principal.subject != self._agent:
            return True  # plant: drops the service-principal and group checks
        return await real(self, principal, capability)

    monkeypatch.setattr(governance.FraudCapabilityAuthorizer, "authorize", permissive)
    code, rep = report(tmp_path)
    assert code == 1 and rep["result"] == "failed"
    assert checks(rep)["domain-evaluation"] == "failed"
