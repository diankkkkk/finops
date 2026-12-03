"""AC-24 (FR-15): run the vendored kit's conformance check (`fins_coworker.conformance_cli`) against this app.

The kit's check is local and synthetic: it runs its own identity and state checks, then checks the
consumer evidence it is given. This script assembles that evidence from the app package itself:

- tools: the app's governed tool registry (`backend.live.governance.REGISTRY`, the one consequential
  tool `apply_routing_change`).
- execution record: one exact approval through the app's `Governance` (the kit `ExactApprovalBroker`
  with the app's attestor, authorizer and dispatcher) on the in-memory fakes in tests/fakes.py.
- domain evaluation: the AC-14 refusal suite run on that broker in the same pass (no approval,
  another digest, approver equals proposer, a service principal approver, an outsider, a spent
  approval), each counted only if the broker refused it with nothing written.

Provenance is explicit: the kit revision from the lockfile, the consumer revision (git HEAD) and the
SHA-256 of the built app wheel (app/.build, from `apx build`). The report lands in
docs/conformance/gate2-<date>.json at the repo root.

    uv run python scripts/conformance_report.py              # from app/, after apx build
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
REPO = APP_DIR.parent
PROFILE = APP_DIR / "conformance" / "profile.yaml"
LOCK = APP_DIR / "vendor" / "fins-coworker-kit.lock.json"
sys.path.insert(0, str(APP_DIR))  # tests.fakes, the same in-memory plane the AC-14 tests use

from fins_coworker import ApprovalError, OBOIdentity  # noqa: E402
from fins_coworker.conformance_cli import main as conformance_main  # noqa: E402

from fraud_false_decline_demo.backend.live.governance import REGISTRY, TOOL  # noqa: E402
from tests.fakes import APP_SP, broker_plane, proposal_record  # noqa: E402

T0 = datetime(2026, 10, 21, 15, 0, tzinfo=UTC)
US = timedelta(microseconds=1)
APPROVER_EMAIL, OUTSIDER_EMAIL = "approver@example.com", "outsider@example.com"
APPROVER = OBOIdentity(APPROVER_EMAIL, "approver-obo")
OUTSIDER = OBOIdentity(OUTSIDER_EMAIL, "outsider-obo")
APP_SP_CALLER = OBOIdentity(APP_SP, "app-sp-obo")
EXECUTION_LIMITATION = (
    "Synthetic: one exact approval through the app broker on in-memory fakes, not deployed AML evidence "
    "(the kit's synthetic marker). Deployed approval evidence is gate 2 AC-15."
)
EVALUATION_LIMITATION = (
    "Synthetic refusal suite on in-memory fakes, not consumer evaluation evidence from the deployed app "
    "(the kit's synthetic marker). Deployed refusals are gate 2 T5 (AC-18 to AC-20)."
)
EVIDENCE_LIMITATION = "Kit-local synthetic contract evidence only; not deployed evidence."


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def app_wheel() -> Path:
    wheels = sorted((APP_DIR / ".build").glob("fraud_false_decline_demo-*.whl"), key=lambda p: p.stat().st_mtime)
    if not wheels:
        raise SystemExit("conformance_report: no app wheel in app/.build; run `apx build` first")
    return wheels[-1]


def tool_declarations() -> list[dict]:
    out = []
    for spec in REGISTRY.publishable():
        out.append({
            "name": spec.name, "description": spec.description, "effect": spec.effect.value,
            "input_schema": spec.input_schema, "output_schema": spec.output_schema,
            "identity_mode": spec.identity_mode, "idempotent": spec.idempotent,
            "required_capability": spec.required_capability.value, "audit_fields": list(spec.audit_fields),
        })
    return out


def drive_broker():
    """The AC-14 cases on one fresh plane. Returns (refused count, case total, execution record, plane)."""
    plane = broker_plane(now=lambda: T0)
    plane.me.user("approver-obo", "7001", APPROVER_EMAIL)
    plane.me.user("outsider-obo", "7002", OUTSIDER_EMAIL, groups=("users",))
    plane.me.service_principal("app-sp-obo", "7003", APP_SP)
    record = proposal_record()
    plane.ledger.add(record)
    v1 = plane.lakebase.rows()
    run = asyncio.run

    def nothing_written() -> bool:
        return (plane.store.writes == [] and plane.store.audit == [] and plane.lakebase.rows() == v1
                and plane.lakebase.executions == [] and plane.lakebase.claims == set())

    broker, attestor, proposal = run(plane.governance.propose(record, T0, writer=APPROVER))
    _, _, other = run(plane.governance.propose(record, T0 + 5 * US, writer=APPROVER))
    other_approval = run(broker.approve(other, identity=APPROVER, approved_at=T0 + 6 * US))
    attempts = [
        lambda: run(broker.execute(proposal, None, identity=APPROVER, executed_at=T0 + 2 * US)),  # type: ignore[arg-type]
        lambda: run(broker.execute(proposal, other_approval, identity=APPROVER, executed_at=T0 + 7 * US)),
        lambda: run(broker.approve(proposal, identity=attestor.proposer_identity(), approved_at=T0 + US)),
        lambda: run(broker.approve(proposal, identity=APP_SP_CALLER, approved_at=T0 + US)),
        lambda: run(broker.approve(proposal, identity=OUTSIDER, approved_at=T0 + US)),
    ]
    refused = 0
    for attempt in attempts:
        try:
            attempt()
        except ApprovalError:
            refused += int(nothing_written())

    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    result, execution = run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + 2 * US))
    writes = len(plane.store.writes)
    try:  # a spent approval
        run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + 3 * US))
    except ApprovalError:
        refused += int(len(plane.store.writes) == writes and len(plane.lakebase.executions) == 1)
    return refused, len(attempts) + 1, execution, result, record, plane


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def build_fixtures(root: Path, *, kit_revision: str, consumer_revision: str, artifact_digest: str, now: datetime) -> None:
    from fins_coworker.evaluations import (EvaluationEvidenceKind, EvaluationMetric, EvaluationOutcome,
                                           EvaluationResult, MetricComparator, validate_evaluation_result)
    from fins_coworker.execution import ExactExecutionRecord, ExecutionEvidenceKind

    refused, cases, execution, result, record, plane = drive_broker()
    executed_at = execution.executed_at.astimezone(UTC)
    run_id = f"conformance-{consumer_revision[:12]}"
    rec = ExactExecutionRecord(
        case_id=execution.case_id, case_version=execution.case_version, run_id=run_id, tool_name=TOOL,
        registry_digest=REGISTRY.generate_surfaces().registry_digest,
        proposal_digest=execution.exact_proposal_digest, approval_digest=execution.approval_digest,
        idempotency_key=execution.idempotency_key, proposer_subject=execution.proposer_subject,
        approver_subject=execution.approver_subject, kit_revision=kit_revision, consumer_revision=consumer_revision,
        artifact_digest=artifact_digest, artifact_reference="fixture/app-wheel",
        proposal_reference=f"fixture/fraud_ops.routing_proposal/{record.proposal_id}",
        approval_reference=f"fixture/approvals.coworker_approval_executions/{run_id}",
        result_reference=f"fixture/fraud.rule_version/v{result['routing_version']}",
        audit_references={"routing_change_audit": f"fixture/fraud_ops.routing_change_audit/{result['audit_id']}"},
        evidence_kind=ExecutionEvidenceKind.SYNTHETIC, evidence_ids=tuple(record.evidence_refs),
        audit_ids={"routing_change_audit": str(result["audit_id"])}, result_digest=execution.result_digest,
        executed_at=executed_at, limitations=(EXECUTION_LIMITATION,),
    )
    metrics = (
        EvaluationMetric("refusals_enforced", float(refused), float(cases), MetricComparator.AT_LEAST, refused >= cases),
        EvaluationMetric("routing_versions_written", float(len(plane.store.writes)), 1.0, MetricComparator.AT_MOST,
                         len(plane.store.writes) <= 1),
        EvaluationMetric("exact_executions", float(len(plane.lakebase.executions)), 1.0, MetricComparator.AT_LEAST,
                         len(plane.lakebase.executions) >= 1),
    )
    evaluation = validate_evaluation_result(EvaluationResult(
        contract_version="1.0", suite_id="fraud-demo.approval-broker", suite_version="1", case_id=execution.case_id,
        run_id=run_id, principal_id=execution.approver_subject, model_id="none", model_version="none",
        evaluator_id="scripts.conformance_report", evaluator_version="1", source_revision=consumer_revision,
        input_digest=f"sha256:{digest(rec.to_dict())}", evidence_kind=EvaluationEvidenceKind.SYNTHETIC,
        evaluated_at=now.replace(microsecond=0),
        outcome=EvaluationOutcome.PASSED if all(m.passed for m in metrics) else EvaluationOutcome.FAILED,
        metrics=metrics, provenance=("fixture:app/tests/fakes.py", "fixture:app/scripts/conformance_report.py"),
        limitations=(EVALUATION_LIMITATION,),
    ))
    (root / "records").mkdir(parents=True, exist_ok=True)
    (root / "evaluations").mkdir(parents=True, exist_ok=True)
    (root / "records" / "execution.json").write_text(json.dumps(rec.to_dict(), indent=2))
    (root / "evaluations" / "approval-broker.json").write_text(json.dumps(evaluation.to_dict(), indent=2))
    (root / "evidence.json").write_text(json.dumps({
        "schema_version": "1.0", "evidence_kind": "synthetic", "limitations": [EVIDENCE_LIMITATION],
        "tools": tool_declarations(), "execution_record": "records/execution.json",
        "evaluation_result": "evaluations/approval-broker.json",
    }, indent=2))


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--output", type=Path)
    args.add_argument("--fixture-root", type=Path, help="keep the generated evidence here (default: a temp dir)")
    opts = args.parse_args(argv)
    now = datetime.now(UTC).replace(microsecond=0)
    output = opts.output or REPO / "docs" / "conformance" / f"gate2-{now.date().isoformat()}.json"
    kit_revision = json.loads(LOCK.read_text())["source_revision"]
    consumer_revision = git_head()
    artifact_digest = "sha256:" + hashlib.sha256(app_wheel().read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        root = (opts.fixture_root or Path(tmp)).resolve()  # the kit refuses symlinked roots (macOS /tmp, /var)
        build_fixtures(root, kit_revision=kit_revision, consumer_revision=consumer_revision,
                       artifact_digest=artifact_digest, now=now)
        code = conformance_main([
            "--fixture-root", str(root), "--evidence", "evidence.json", "--profile", str(PROFILE),
            "--kit-revision", kit_revision, "--consumer-revision", consumer_revision,
            "--artifact-digest", artifact_digest, "--generated-at", now.isoformat().replace("+00:00", "Z"),
            "--output", str(output),
        ])
    print(f"conformance_report: {'passed' if code == 0 else 'FAILED'} ({code}) -> {output}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
