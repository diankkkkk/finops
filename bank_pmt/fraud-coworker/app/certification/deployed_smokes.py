"""K2: the fraud tile's adapter for the kit's closed deployed smoke suite (`fins_coworker.deployed_smoke`).

The kit suite is closed: 17 checks, each with a closed raw schema. This stream is read only, so the adapter proves
the three identity checks against the deployed app and declares the other 14 out of scope:

- obo.valid: `/api/me` as the signed-in user says `source: headers` (no mock or service principal fallback), and the
  governed reads `/api/comparison`, `/api/proposals`, `/api/source-matrix` return 200 as that user.
- obo.missing: `/api/comparison` with no credential is refused by the Apps proxy (401, 403 or a login redirect).
- obo.invalid: `/api/comparison` with a junk bearer token is refused the same way.
- every other check: a signed governed failure, `failure_code: out_of_read_only_scope`. Isolation, gateway, state,
  action, surface and reconstruction proofs need writes or fixtures, and they come with the approval refactor.

Next to the suite, `fraud_probes` checks what the tile shows: the hero segments in `/api/comparison`, the proposal
hashes in `/api/proposals`, the T4 table behind `/api/source-matrix`, the data mode in `/api/me`, and the scoring
endpoint's `state.ready` (a GET; no scoring query, so no inference-table row).

The kit report alone always fails (14 declared failures). `scoped_verdict` passes only when every in-scope check
passed, every other check failed with exactly the declared code, and every fraud probe passed. All data is synthetic.

Observations are signed with HMAC-SHA256 under FRAUD_SMOKE_SIGNING_KEY. Signer and verifier share that key, so this is
not the independent custody the kit's live level asks for.

    uv run python certification/deployed_smokes.py run --app-wheel .build/<wheel> --output-directory <dir>  # from app/
    uv run python certification/deployed_smokes.py verify <dir>
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Protocol

from fins_coworker.deployed_smoke import (
    DeployedSmokeContext,
    DeployedSmokeContractError,
    DeployedSmokeReport,
    ObservationAttestation,
    SmokeDefinition,
    SmokeObservation,
    SmokeOutcome,
    load_deployed_smoke_report,
    load_deployed_smoke_suite,
    observation_attestation_payload,
    run_deployed_smokes,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from certification.generate_manifests import (  # noqa: E402
    ENVIRONMENT_REFERENCE,
    LOCK_REFERENCE,
    REPO_ROOT,
    digest,
    head,
    stable_id,
    wheel_reference,
)

Credential = Literal["user", "none", "invalid"]
Response = tuple[int, Any]

CAPABILITY_ID = "fraud-smoke-hmac-v1"
KEY_ENV = "FRAUD_SMOKE_SIGNING_KEY"
APP_NAME = "fraud-desk-governed"  # the governed target (fins_governed_bank)
SCORING_ENDPOINT = "fraud-demo-scoring"
HERO_SEGMENTS = frozenset({"T3PXTRV", "T3OXTRV", "T3MXTRV"})
GOVERNED_READS = ("/api/comparison", "/api/proposals", "/api/source-matrix")
IN_SCOPE = ("obo.valid", "obo.missing", "obo.invalid")
OUT_OF_SCOPE = "out_of_read_only_scope"
# A refused request never reaches the app: the Apps proxy answers 401/403 or redirects to the login page.
REFUSED = frozenset({301, 302, 303, 307, 308, 401, 403})
ACTORS_PATH = Path(__file__).with_name("smoke_actors.json")
PREREQUISITES_PATH = Path(__file__).with_name("smoke_prerequisites.json")


class AppProbe(Protocol):
    async def get(self, path: str, credential: Credential) -> Response: ...

    async def scoring_state(self) -> str: ...


def subject(email: str) -> str:
    """The kit forbids emails in raw evidence. A digest of the lowercased email names the subject stably."""
    return "user-" + hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]


def signing_key() -> bytes:
    key = os.environ.get(KEY_ENV, "")
    if len(key) < 32:
        raise DeployedSmokeContractError(f"{KEY_ENV} must hold at least 32 characters")
    return key.encode()


def _sign(key: bytes, payload: bytes) -> str:
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


class FraudObservationVerifier:
    """The kit loads the verifier separately from the adapter. Here both read the same HMAC key."""

    capability_id = CAPABILITY_ID

    def __init__(self, key: bytes | None = None):
        self._key = key if key is not None else signing_key()

    def verify(self, *, payload: bytes, signature: str, environment_reference: str) -> bool:
        return hmac.compare_digest(_sign(self._key, payload), signature)


def _failure(code: str, error: str, platform: str = "fraud_tile") -> dict[str, str]:
    return {"platform": platform, "failure_code": code, "error": error}


async def _obo_valid(probe: AppProbe, actor: str) -> tuple[SmokeOutcome, str, dict]:
    status, me = await probe.get("/api/me", "user")
    if status != 200 or not isinstance(me, Mapping):
        return SmokeOutcome.FAILED, "/api/me did not answer", _failure("me_unavailable", f"/api/me returned {status}")
    if me.get("source") != "headers":
        return (SmokeOutcome.FAILED, "/api/me fell back to the mock user",
                _failure("service_principal_fallback", f"/api/me source was {me.get('source')}"))
    for path in GOVERNED_READS:
        status, _ = await probe.get(path, "user")
        if status != 200:
            return (SmokeOutcome.FAILED, f"governed read {path} refused",
                    _failure("governed_read_refused", f"{path} returned {status}", "unity_catalog"))
    return SmokeOutcome.PASSED, "signed-in user read comparison, proposals and source matrix as themselves", {
        "actor": actor, "platform": "unity_catalog", "obo_present": True, "credential_valid": True,
        "read_allowed": True, "effective_subject": subject(str(me.get("email", ""))),
        "service_principal_fallback": False,
    }


async def _obo_refused(probe: AppProbe, actor: str, credential: Credential) -> tuple[SmokeOutcome, str, dict]:
    status, _ = await probe.get(GOVERNED_READS[0], credential)
    if status not in REFUSED:
        return (SmokeOutcome.FAILED, f"{credential} credential was not refused",
                _failure("read_allowed_without_identity", f"{GOVERNED_READS[0]} returned {status}", "unity_catalog"))
    raw: dict[str, Any] = {"actor": actor, "platform": "unity_catalog", "obo_present": credential == "invalid",
                           "read_allowed": False, "service_principal_fallback": False,
                           "denial_code": "invalid_identity" if credential == "invalid" else "missing_identity"}
    if credential == "invalid":
        raw["credential_valid"] = False
    return SmokeOutcome.PASSED, f"{credential} credential refused with {status}, no fallback", raw


class FraudDeployedSmokeAdapter:
    """`DeployedSmokeAdapter` for the fraud app. Without a key it returns synthetic observations (offline tests)."""

    def __init__(self, probe: AppProbe | None = None, key: bytes | None = None):
        self._probe = probe if probe is not None else live_probe_from_env()
        self._key = key if key is not None or probe is not None else signing_key()

    async def observe(self, definition: SmokeDefinition, context: DeployedSmokeContext) -> SmokeObservation:
        check = definition.check_id
        actor = context.actors[definition.actor_refs[0]]
        if check == "obo.valid":
            outcome, summary, raw = await _obo_valid(self._probe, actor)
        elif check in ("obo.missing", "obo.invalid"):
            outcome, summary, raw = await _obo_refused(self._probe, actor, "none" if check == "obo.missing" else "invalid")
        else:
            outcome, summary = SmokeOutcome.FAILED, "declared out of scope for the read-only fraud smoke"
            raw = _failure(OUT_OF_SCOPE, f"{check} needs writes or fixtures; it comes with the approval refactor")
        observed_at = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        run = context.certification_run_id
        observation = SmokeObservation(
            check, outcome, observed_at, context.environment_reference, context.kit_revision,
            context.consumer_revision, context.artifact_digest, f"fraud-smoke.{check}", run, f"{run}.{check}",
            summary, raw,
        )
        if self._key is None:
            return observation
        payload = observation_attestation_payload(definition, observation, context)
        return SmokeObservation(
            check, outcome, observed_at, context.environment_reference, context.kit_revision,
            context.consumer_revision, context.artifact_digest, observation.case_id, observation.run_id,
            observation.audit_id, summary, raw, evidence_kind="observed",
            attestation=ObservationAttestation(CAPABILITY_ID, context.environment_reference,
                                               "sha256:" + hashlib.sha256(payload).hexdigest(),
                                               _sign(self._key, payload)),
        )


async def fraud_probes(probe: AppProbe, data_mode: str = "live") -> dict[str, dict]:
    """What the tile shows, beyond the kit suite. Each probe is {passed, detail}; detail never carries data rows."""

    def result(ok: bool, detail: str) -> dict:
        return {"passed": bool(ok), "detail": detail}

    out: dict[str, dict] = {}
    status, me = await probe.get("/api/me", "user")
    mode = me.get("data_mode") if isinstance(me, Mapping) else None
    out["me.data_mode"] = result(status == 200 and mode == data_mode, f"status {status}, data_mode {mode}")
    status, body = await probe.get("/api/comparison", "user")
    heroes = set(body.get("hero_segments", [])) if isinstance(body, Mapping) else set()
    segments = len(body.get("segments", [])) if isinstance(body, Mapping) else 0
    out["comparison.hero_segments"] = result(status == 200 and heroes == HERO_SEGMENTS and segments > 0,
                                             f"status {status}, hero {sorted(heroes)}, {segments} segment rows")
    status, body = await probe.get("/api/proposals", "user")
    proposals = body.get("proposals") if isinstance(body, Mapping) else None
    hashed = isinstance(proposals, list) and all(isinstance(p, Mapping) and p.get("proposal_hash") for p in proposals)
    out["proposals.hashed"] = result(status == 200 and hashed,
                                     f"status {status}, {len(proposals) if isinstance(proposals, list) else 0} proposals")
    status, body = await probe.get("/api/source-matrix", "user")
    source = body.get("source") if isinstance(body, Mapping) else None
    rows = body.get("rows", []) if isinstance(body, Mapping) else []
    winners = {r.get("segment_code") for r in rows if isinstance(r, Mapping) and r.get("is_lowest_fdr")}
    want = "fraud_ops.t4_source_matrix" if data_mode == "live" else "mock fixture"
    out["source_matrix.t4"] = result(status == 200 and source == want and HERO_SEGMENTS <= winners,
                                     f"status {status}, source {source}, {len(rows)} rows, "
                                     f"winners in {len(winners & HERO_SEGMENTS)} of 3 hero segments")
    state = await probe.scoring_state()
    out["scoring.ready"] = result(state == "READY", f"state {state}")
    return out


def scoped_verdict(report: DeployedSmokeReport, probes: Mapping[str, Mapping]) -> tuple[bool, list[str]]:
    """Pass only if in-scope checks passed, every other check failed with the declared code, and probes passed."""
    problems: list[str] = []
    if (report.evidence_class, report.evidence_kind) != ("deployed", "observed"):
        problems.append(f"report is {report.evidence_class}/{report.evidence_kind}, not deployed/observed")
    for check, record in zip(report.checks, report.raw_observations, strict=True):
        code = record["raw"].get("failure_code")
        if check.check_id in IN_SCOPE and check.outcome is not SmokeOutcome.PASSED:
            problems.append(f"{check.check_id} failed: {code}")
        if check.check_id not in IN_SCOPE and (check.outcome is SmokeOutcome.PASSED or code != OUT_OF_SCOPE):
            problems.append(f"{check.check_id} is not the declared out-of-scope failure")
    problems += [f"probe {name}: {p['detail']}" for name, p in probes.items() if not p["passed"]]
    return not problems, problems


def context_for(*, consumer_revision: str, app_wheel: Path, run_id: str, repo: Path = REPO_ROOT,
                environment_reference: str = ENVIRONMENT_REFERENCE) -> DeployedSmokeContext:
    suite_id, _ = load_deployed_smoke_suite()
    lock = json.loads((repo / LOCK_REFERENCE).read_text())
    return DeployedSmokeContext(
        suite_id, environment_reference, lock["source_revision"], consumer_revision, digest(app_wheel),
        wheel_reference(app_wheel), stable_id(run_id),
        json.loads(ACTORS_PATH.read_text()), json.loads(PREREQUISITES_PATH.read_text()),
    )


def probes_signature(key: bytes, report: DeployedSmokeReport, probes: Mapping[str, Mapping]) -> str:
    """The kit signs each suite observation. The probes ride on one signature bound to the report bytes."""
    return _sign(key, report.canonical_json().encode() + json.dumps(probes, sort_keys=True).encode())


def write_outputs(destination: Path, report: DeployedSmokeReport, probes: Mapping[str, Mapping],
                  key: bytes) -> tuple[bool, list[str]]:
    """The kit CLI's layout (report, observations/, evidence-manifest.json) plus fraud-probes.json and verdict.json."""
    if destination.exists():
        raise DeployedSmokeContractError("output directory must not already exist")
    ok, problems = scoped_verdict(report, probes)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent))
    try:
        (staging / "observations").mkdir()
        for check, raw in zip(report.checks, report.to_dict()["raw_observations"], strict=True):
            (staging / check.raw_reference).write_text(json.dumps(raw, sort_keys=True) + "\n")
        (staging / "deployed-smoke-report.json").write_text(report.canonical_json())
        if report.evidence_kind == "observed":
            (staging / "evidence-manifest.json").write_text(report.evidence_manifest().canonical_json())
        (staging / "fraud-probes.json").write_text(json.dumps(probes, indent=2, sort_keys=True) + "\n")
        verdict = {"passed": ok, "problems": problems, "in_scope": list(IN_SCOPE), "out_of_scope_code": OUT_OF_SCOPE,
                   "probes_signature": probes_signature(key, report, probes),
                   "limitations": ["All data in the fraud tile is synthetic.",
                                   "Signer and verifier share one HMAC key; not independent custody."]}
        (staging / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
        os.replace(staging, destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return ok, problems


def verify_outputs(directory: Path, key: bytes | None = None) -> tuple[bool, list[str]]:
    """Reload the report through the kit loader (signatures, digests, closed schemas) and recompute the verdict."""
    key = key if key is not None else signing_key()
    report = load_deployed_smoke_report(directory / "deployed-smoke-report.json",
                                        verifier=FraudObservationVerifier(key))
    probes = json.loads((directory / "fraud-probes.json").read_text())
    stored = json.loads((directory / "verdict.json").read_text())
    if not hmac.compare_digest(probes_signature(key, report, probes), stored.get("probes_signature", "")):
        raise DeployedSmokeContractError("fraud-probes.json signature verification failed")
    ok, problems = scoped_verdict(report, probes)
    if (stored["passed"], stored["problems"]) != (ok, problems):
        problems = problems + ["verdict.json does not match the report and probes"]
        ok = False
    return ok, problems


class LiveAppProbe:
    """Read-only HTTP GETs to the deployed app as the CLI profile's user, plus one serving endpoint GET."""

    def __init__(self, profile: str, app_name: str = APP_NAME, scoring_endpoint: str = SCORING_ENDPOINT):
        from databricks.sdk import WorkspaceClient

        self._ws: Any = WorkspaceClient(profile=profile)  # SDK fields are Optional; a deployed app has a url
        self._url = self._ws.apps.get(app_name).url.rstrip("/")
        self._scoring = scoring_endpoint

    async def get(self, path: str, credential: Credential) -> Response:
        import httpx

        headers = {"user": self._ws.config.authenticate(), "none": {},
                   "invalid": {"Authorization": "Bearer not-a-databricks-token"}}[credential]
        async with httpx.AsyncClient(follow_redirects=False, timeout=25) as client:
            r = await client.get(self._url + path, headers=headers)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, None

    async def scoring_state(self) -> str:
        ep = await asyncio.to_thread(self._ws.serving_endpoints.get, self._scoring)
        ready = ep.state.ready if ep.state is not None else None
        return ready.value if ready is not None else "UNKNOWN"


def live_probe_from_env() -> LiveAppProbe:
    """For the kit CLI, which builds the adapter with no arguments."""
    return LiveAppProbe(os.environ.get("DATABRICKS_CONFIG_PROFILE", "fins-demo"),
                        os.environ.get("FRAUD_SMOKE_APP_NAME", APP_NAME),
                        os.environ.get("FRAUD_SMOKE_SCORING_ENDPOINT", SCORING_ENDPOINT))


async def run(probe: AppProbe, context: DeployedSmokeContext, key: bytes, data_mode: str
              ) -> tuple[DeployedSmokeReport, dict[str, dict]]:
    report = await run_deployed_smokes(FraudDeployedSmokeAdapter(probe, key), context,
                                       generated_at=dt.datetime.now(dt.UTC),
                                       verifier=FraudObservationVerifier(key))
    return report, await fraud_probes(probe, data_mode)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--app-wheel", type=Path, required=True, help="the .build wheel deployed to the app")
    r.add_argument("--output-directory", type=Path, required=True)
    r.add_argument("--repo", type=Path, default=REPO_ROOT, help="checkout the wheel was built from (HEAD is bound)")
    r.add_argument("--profile", default="fins-demo")
    r.add_argument("--app-name", default=APP_NAME)
    r.add_argument("--scoring-endpoint", default=SCORING_ENDPOINT)
    r.add_argument("--data-mode", choices=("live", "mock"), default="live", help="what /api/me must report")
    r.add_argument("--run-id", default=None, help="defaults to fraud-smoke-<utc timestamp>")
    v = sub.add_parser("verify")
    v.add_argument("directory", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "verify":
            ok, problems = verify_outputs(args.directory)
        else:
            run_id = args.run_id or "fraud-smoke-" + dt.datetime.now(dt.UTC).strftime("%Y%m%dt%H%M%S")
            context = context_for(consumer_revision=head(args.repo), app_wheel=args.app_wheel, run_id=run_id,
                                  repo=args.repo)
            probe = LiveAppProbe(args.profile, args.app_name, args.scoring_endpoint)
            key = signing_key()
            report, probes = asyncio.run(run(probe, context, key, args.data_mode))
            ok, problems = write_outputs(args.output_directory, report, probes, key)
    except (DeployedSmokeContractError, OSError, KeyError) as exc:
        print(f"deployed smoke input error: {exc}", file=sys.stderr)
        return 2
    print("PASS" if ok else "FAIL")
    for p in problems:
        print(f"  {p}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
