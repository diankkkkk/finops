"""K2: the fraud adapter runs the kit's closed deployed smoke suite against a fake app, and planted failures fail.

The fake app is synthetic: one mock analyst, the three hero segments, one proposal hash."""

import asyncio
import copy
import datetime as dt
import json
from typing import Any

import pytest
from fins_coworker.deployed_smoke import (
    DeployedSmokeContractError,
    SmokeOutcome,
    load_deployed_smoke_report,
    run_deployed_smokes,
    run_synthetic_smokes,
)

from certification.deployed_smokes import (
    IN_SCOPE,
    OUT_OF_SCOPE,
    FraudDeployedSmokeAdapter,
    FraudObservationVerifier,
    context_for,
    fraud_probes,
    main,
    run,
    scoped_verdict,
    subject,
    verify_outputs,
    write_outputs,
)

KEY = b"synthetic-smoke-key-for-offline-tests-only"
SHA = "381a917f28a84f1e3bb2038dec1866005c3aaebc"
EMAIL = "fraud.analyst@demo-issuer.example"
HEROES = ["T3PXTRV", "T3OXTRV", "T3MXTRV"]
HEALTHY: dict[str, dict[str, Any]] = {
    "/api/me": {"name": EMAIL, "email": EMAIL, "source": "headers", "data_mode": "live"},
    "/api/comparison": {"hero_segments": HEROES, "segments": [{"segment_code": s} for s in HEROES]},
    "/api/proposals": {"proposals": [{"proposal_id": "p-1", "proposal_hash": "ab12"}]},
    "/api/source-matrix": {"source": "fraud_ops.t4_source_matrix",
                           "rows": [{"segment_code": s, "is_lowest_fdr": True} for s in HEROES]},
}


class FakeApp:
    """Signed-in GETs answer 200 with the bodies; anything else is refused by the proxy (401) unless planted."""

    def __init__(self, bodies=None, refused=401, scoring="READY"):
        self.bodies = copy.deepcopy(bodies or HEALTHY)
        self.refused = refused
        self.scoring = scoring
        self.calls = []

    async def get(self, path, credential):
        self.calls.append((path, credential))
        if credential != "user":
            return self.refused, None
        return (200, self.bodies[path]) if path in self.bodies else (404, {"error": "not_found"})

    async def scoring_state(self):
        return self.scoring


@pytest.fixture
def context(tmp_path):
    wheel = tmp_path / "fraud_false_decline_demo-0.0.0+20261021225347-py3-none-any.whl"
    wheel.write_bytes(b"synthetic app wheel bytes")
    return context_for(consumer_revision=SHA, app_wheel=wheel, run_id="fraud-smoke-test")


def smoke(app, context, key=KEY, data_mode="live"):
    return asyncio.run(run(app, context, key, data_mode))


def by_id(report):
    return {c.check_id: (c, r) for c, r in zip(report.checks, report.raw_observations, strict=True)}


def test_healthy_app_passes_in_scope_and_declares_the_rest(context):
    report, probes = smoke(FakeApp(), context)
    checks = by_id(report)
    assert (report.evidence_class, report.evidence_kind) == ("deployed", "observed")
    assert len(checks) == 17 and report.outcome is SmokeOutcome.FAILED  # the 14 declared failures
    assert [c for c, (check, _) in checks.items() if check.outcome is SmokeOutcome.PASSED] == list(IN_SCOPE)
    assert {r["raw"]["failure_code"] for c, (_, r) in checks.items() if c not in IN_SCOPE} == {OUT_OF_SCOPE}
    assert checks["obo.valid"][1]["raw"]["effective_subject"] == subject(EMAIL)
    assert EMAIL not in report.canonical_json()
    assert all(p["passed"] for p in probes.values())
    assert scoped_verdict(report, probes) == (True, [])


def test_adapter_only_sends_reads(context):
    app = FakeApp()
    smoke(app, context)
    assert {c for _, c in app.calls} == {"user", "none", "invalid"}
    assert all(path.startswith("/api/") for path, _ in app.calls)


def test_synthetic_run_never_passes_the_verdict(context):
    report = asyncio.run(run_synthetic_smokes(FraudDeployedSmokeAdapter(FakeApp()), context,
                                              generated_at=dt.datetime.now(dt.UTC)))
    ok, problems = scoped_verdict(report, {})
    assert not ok and "local/synthetic" in problems[0]


@pytest.mark.parametrize("plant, check, code", [
    (lambda a: a.bodies["/api/me"].update(source="mock_default"), "obo.valid", "service_principal_fallback"),
    (lambda a: a.bodies.pop("/api/proposals"), "obo.valid", "governed_read_refused"),
    (lambda a: setattr(a, "refused", 200), "obo.missing", "read_allowed_without_identity"),
])
def test_planted_identity_failure_fails(context, plant, check, code):
    app = FakeApp()
    plant(app)
    report, probes = smoke(app, context)
    assert by_id(report)[check][1]["raw"]["failure_code"] == code
    ok, problems = scoped_verdict(report, probes)
    assert not ok and f"{check} failed: {code}" in problems


def test_planted_invalid_credential_accepted_fails(context):
    class InvalidAccepted(FakeApp):
        async def get(self, path, credential):
            return (200, self.bodies[path]) if credential == "invalid" else await super().get(path, credential)

    report, probes = smoke(InvalidAccepted(), context)
    assert "obo.invalid failed: read_allowed_without_identity" in scoped_verdict(report, probes)[1]


@pytest.mark.parametrize("plant, probe", [
    (lambda a: a.bodies["/api/me"].update(data_mode="mock"), "me.data_mode"),
    (lambda a: a.bodies["/api/comparison"].update(hero_segments=HEROES[:2]), "comparison.hero_segments"),
    (lambda a: a.bodies["/api/proposals"]["proposals"].append({"proposal_id": "p-2"}), "proposals.hashed"),
    (lambda a: a.bodies["/api/source-matrix"].update(source="mock fixture"), "source_matrix.t4"),
    (lambda a: a.bodies["/api/source-matrix"]["rows"].pop(), "source_matrix.t4"),
    (lambda a: setattr(a, "scoring", "NOT_READY"), "scoring.ready"),
])
def test_planted_probe_failure_fails(context, plant, probe):
    app = FakeApp()
    plant(app)
    report, probes = smoke(app, context)
    assert not probes[probe]["passed"]
    ok, problems = scoped_verdict(report, probes)
    assert not ok and any(p.startswith(f"probe {probe}") for p in problems)


def test_mock_mode_expects_the_fixture():
    app = FakeApp()
    app.bodies["/api/me"]["data_mode"] = "mock"
    app.bodies["/api/source-matrix"]["source"] = "mock fixture"
    assert all(p["passed"] for p in asyncio.run(fraud_probes(app, "mock")).values())


def test_wrong_verifier_key_loses_trust(context):
    report = asyncio.run(run_deployed_smokes(
        FraudDeployedSmokeAdapter(FakeApp(), KEY), context, generated_at=dt.datetime.now(dt.UTC),
        verifier=FraudObservationVerifier(b"another-key-another-key-another-key")))
    assert (report.evidence_class, report.evidence_kind) == ("local", "synthetic")
    assert not scoped_verdict(report, {})[0]


def test_outputs_round_trip_through_the_kit_loader(context, tmp_path):
    report, probes = smoke(FakeApp(), context)
    out = tmp_path / "smoke"
    assert write_outputs(out, report, probes, KEY) == (True, [])
    assert {p.name for p in out.iterdir()} == {"observations", "deployed-smoke-report.json", "evidence-manifest.json",
                                               "fraud-probes.json", "verdict.json"}
    assert len(list((out / "observations").iterdir())) == 17
    loaded = load_deployed_smoke_report(out / "deployed-smoke-report.json", verifier=FraudObservationVerifier(KEY))
    assert loaded.canonical_json() == report.canonical_json()
    assert verify_outputs(out, KEY) == (True, [])
    with pytest.raises(DeployedSmokeContractError):
        write_outputs(out, report, probes, KEY)


def _tamper(path, edit):
    data = json.loads(path.read_text())
    edit(data)
    path.write_text(json.dumps(data, sort_keys=True))


@pytest.mark.parametrize("edit", [
    lambda d: d["checks"][0].update(summary="edited after the run"),
    lambda d: d["raw_observations"][0]["raw"].update(effective_subject="user-0000000000000000"),
    lambda d: d.update(outcome="passed"),
])
def test_planted_report_tamper_fails(context, tmp_path, edit):
    report, probes = smoke(FakeApp(), context)
    write_outputs(tmp_path / "smoke", report, probes, KEY)
    _tamper(tmp_path / "smoke" / "deployed-smoke-report.json", edit)
    with pytest.raises(DeployedSmokeContractError):
        verify_outputs(tmp_path / "smoke", KEY)


def test_planted_probe_tamper_and_wrong_key_fail(context, tmp_path):
    app = FakeApp(scoring="NOT_READY")
    report, probes = smoke(app, context)
    assert write_outputs(tmp_path / "smoke", report, probes, KEY)[0] is False
    with pytest.raises(DeployedSmokeContractError):
        verify_outputs(tmp_path / "smoke", b"another-key-another-key-another-key")
    _tamper(tmp_path / "smoke" / "fraud-probes.json", lambda d: d["scoring.ready"].update(passed=True))
    with pytest.raises(DeployedSmokeContractError, match="fraud-probes.json signature"):
        verify_outputs(tmp_path / "smoke", KEY)


def test_cli_refuses_a_short_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("FRAUD_SMOKE_SIGNING_KEY", "short")
    assert main(["verify", str(tmp_path)]) == 2
    assert "FRAUD_SMOKE_SIGNING_KEY" in capsys.readouterr().err
