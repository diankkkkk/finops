"""K3: run the fraud tile's tests through the kit's local conformance runner (`fins_coworker.conformance_cli`).

The kit runner is closed: one profile (the kit's profile-v1, copied verbatim to conformance-profile-v1.yaml) and six checks in a
fixed order. The fraud tile supplies the evidence the runner reads:

- tools: the app's consequential approve as a kit `ToolSpec`. The runner generates the UI and MCP descriptors and
  checks they agree (surface-parity). The kit requires an audit_id in every tool's output; the app's reads return
  none, so they are not declared. That gap is for the approval refactor.
- execution_record: one exact execution of approve_proposal, produced by the app's own mock approve path in process.
  Before approving, the routing write without an approval must be refused. The record binds the registry digest,
  the kit lock revision, the consumer revision and the app wheel digest (approval, reconstruction).
- evaluation_result: the app suite (app/tests) and the pipeline unit suite (tests/unit) as a kit `EvaluationResult`.
  Each suite must collect tests and pass all of them (domain-evaluation).

The identity and state checks run the kit's synthetic adapters; the fraud tile adds nothing there. Everything is
synthetic: fixtures, the mock proposal, and the report the runner writes.

    uv run python certification/conformance.py run --app-wheel .build/<wheel> --output-directory <dir>   # from app/
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fins_coworker import conformance_cli
from fins_coworker.actions import ToolRegistry
from fins_coworker.evaluations import load_evaluation_result
from fins_coworker.execution import ExactExecutionRecord, ExecutionEvidenceKind

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from certification.deployed_smokes import subject  # noqa: E402
from certification.generate_manifests import APP_DIR, LOCK_REFERENCE, REPO_ROOT, digest, head  # noqa: E402

PROFILE = Path(__file__).with_name("conformance-profile-v1.yaml")  # the kit profile-v1 at the lock revision
SYNTHETIC = "Synthetic fraud tile data and mock approval path; local conformance only, not deployed evidence."
LIMITATION = "Kit-local synthetic contract evidence only; not deployed evidence."
# The kit's synthetic execution record requires this exact phrase (kit wording; this record is the fraud tile's).
RECORD_LIMITATION = "Synthetic fixture; not deployed AML evidence."
# And the synthetic evaluation this one. The pytest runs are real and local; the kit runner only takes synthetic.
EVALUATION_LIMITATION = "Local pytest run of the fraud tile suites; not consumer evaluation evidence."
APPROVER = "fraud.approver@demo-issuer.example"
SUITES = {"app": ("app/tests", APP_DIR, ["uv", "run", "pytest", "-q", "-p", "no:cacheprovider"]),
          "unit": ("tests/unit", REPO_ROOT, ["uv", "run", "--python", "3.12", "pytest", "tests/unit", "-q",
                                             "-p", "no:cacheprovider"])}


def _obj(properties: dict[str, str], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False,
            "properties": {k: {"type": t} for k, t in properties.items()},
            "required": list(properties) if required is None else required}


TOOLS: list[dict[str, Any]] = [
    {"name": "approve_proposal",
     "description": "POST /api/proposals/{id}/approve: the approver confirms the exact proposal hash. audit_id is the "
                    "approval record id",
     "effect": "consequential", "input_schema": _obj({"proposal_id": "string", "proposal_hash": "string"}),
     "output_schema": _obj({"audit_id": "string", "routing_version": "string"}), "identity_mode": "obo",
     "idempotent": True, "required_capability": "approve", "audit_fields": ["audit_id", "routing_version"]},
]


def _sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def registry_digest(tools: list[dict[str, Any]]) -> str:
    from fins_coworker.conformance import _tool  # the runner's own ToolSpec parser, so both sides agree

    return ToolRegistry(_tool(t) for t in tools).generate_surfaces().registry_digest


def record_reference(wheel: Path) -> str:
    """The kit wants synthetic records under fixture/ and rejects segments that start with "." (app/.build).
    The digest binds the bytes."""
    return "fixture/app-wheel/" + wheel.name.replace("+", ".")


def mock_datasource():
    from fraud_false_decline_demo.backend.datasource import MockDataSource

    return MockDataSource()


def execution_record(*, tools: list[dict[str, Any]], kit_revision: str, consumer_revision: str, app_wheel: Path,
                     approver: str = APPROVER, datasource: Callable[[], Any] = mock_datasource) -> dict[str, Any]:
    """Approve the first pending mock proposal through the app's own path and record it as the kit sees it."""
    from fraud_false_decline_demo.backend.datasource import ApprovalRequired, proposal_hash

    ds = datasource()
    proposal = next(p for p in ds.proposals().proposals if p.status == "pending_approval")
    try:
        ds.write_routing(proposal.proposal_id, None)
    except ApprovalRequired:
        pass
    else:
        raise RuntimeError("the routing write without an approval was not refused")
    body = {"proposal_id": proposal.proposal_id, "proposed_rows": [r.model_dump() for r in proposal.proposed_rows]}
    if proposal_hash(body) != proposal.proposal_hash:
        raise RuntimeError("proposal hash does not match the proposal body")
    out = ds.approve(proposal.proposal_id, proposal.proposal_hash, approver)
    approval, version = out.approval, out.routing_version
    pid = proposal.proposal_id.lower()
    record = ExactExecutionRecord(
        case_id=f"fraud-proposal.{pid}", case_version=1, run_id=f"conformance.{consumer_revision[:12]}",
        tool_name="approve_proposal", registry_digest=registry_digest(tools),
        proposal_digest=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
        approval_digest=_sha(approval.model_dump()), idempotency_key=f"{pid}:{proposal.proposal_hash}:approve",
        proposer_subject=subject(proposal.proposed_by), approver_subject=subject(approval.approved_by),
        kit_revision=kit_revision, consumer_revision=consumer_revision, artifact_digest=digest(app_wheel),
        artifact_reference=record_reference(app_wheel), proposal_reference=f"records/proposals/{pid}",
        approval_reference=f"records/approvals/{approval.approval_id}", result_reference=f"records/routing/v{version}",
        audit_references={"audit_id": f"records/approvals/{approval.approval_id}",
                          "routing_version": f"records/routing/v{version}"},
        evidence_kind=ExecutionEvidenceKind.SYNTHETIC, evidence_ids=("fixture://app/fixtures/proposals",),
        audit_ids={"audit_id": approval.approval_id, "routing_version": f"v{version}"},
        result_digest=_sha(out.model_dump()),
        executed_at=dt.datetime.fromisoformat(approval.approved_at.replace("Z", "+00:00")),
        limitations=(SYNTHETIC, RECORD_LIMITATION),
    )
    return record.to_dict()


def junit_counts(path: Path) -> dict[str, int]:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    total["passed"] = total["tests"] - total["failures"] - total["errors"] - total["skipped"]
    return total


def evaluation_result(junit: dict[str, Path], *, consumer_revision: str, evaluated_at: str) -> dict[str, Any]:
    import pytest

    metrics, inputs = [], hashlib.sha256()
    for name in SUITES:
        inputs.update(junit[name].read_bytes())
        c = junit_counts(junit[name])
        ran = c["tests"] - c["skipped"]
        ratio = c["passed"] / ran if ran else 0.0
        metrics += [{"name": f"{name}_tests_run", "value": ran, "threshold": 1, "comparator": "at_least",
                     "passed": ran >= 1},
                    {"name": f"{name}_tests_failed", "value": c["failures"] + c["errors"], "threshold": 0,
                     "comparator": "at_most", "passed": c["failures"] + c["errors"] <= 0},
                    {"name": f"{name}_pass_ratio", "value": ratio, "threshold": 1.0, "comparator": "at_least",
                     "passed": ratio >= 1.0}]
    return {
        "contract_version": "1.0", "suite_id": "fraud-tile-tests", "suite_version": "g2-kit.1",
        "case_id": "fraud-tile", "run_id": f"conformance.{consumer_revision[:12]}", "principal_id": "local-runner",
        "model_id": "fraud-false-decline-app", "model_version": consumer_revision[:12], "evaluator_id": "pytest",
        "evaluator_version": pytest.__version__, "source_revision": consumer_revision,
        "input_digest": "sha256:" + inputs.hexdigest(), "evidence_kind": "synthetic", "evaluated_at": evaluated_at,
        "outcome": "passed" if all(m["passed"] for m in metrics) else "failed", "metrics": metrics,
        "provenance": [f"fixture:pytest/{SUITES[n][0]}" for n in SUITES], "limitations": [SYNTHETIC, EVALUATION_LIMITATION],
        "error_code": None, "omission_reason": None,
    }


def run_suites(directory: Path) -> dict[str, Path]:
    """Both suites with JUnit XML. A failing suite is evidence, not an error: the evaluation records it."""
    out = {}
    for name, (_, cwd, cmd) in SUITES.items():
        out[name] = directory / f"junit-{name}.xml"
        subprocess.run([*cmd, f"--junitxml={out[name]}"], cwd=cwd, check=False, capture_output=True)
        if not out[name].exists():
            raise RuntimeError(f"{name} suite wrote no JUnit XML")
    return out


def write_evidence(directory: Path, *, junit: dict[str, Path], consumer_revision: str, app_wheel: Path,
                   generated_at: str, repo: Path = REPO_ROOT, tools: list[dict[str, Any]] | None = None,
                   record_edit: Callable[[dict[str, Any]], None] | None = None, **record_kwargs) -> str:
    """Write the evidence the runner reads into `directory` (the fixture root). Returns the kit revision."""
    kit_revision = json.loads((repo / LOCK_REFERENCE).read_text())["source_revision"]
    tools = TOOLS if tools is None else tools
    record = execution_record(tools=tools, kit_revision=kit_revision, consumer_revision=consumer_revision,
                              app_wheel=app_wheel, **record_kwargs)
    if record_edit:
        record_edit(record)
    evaluation = evaluation_result(junit, consumer_revision=consumer_revision, evaluated_at=generated_at)
    files = {"execution-record.json": record, "evaluation-result.json": evaluation,
             "evidence.json": {"schema_version": "1.0", "evidence_kind": "synthetic", "limitations": [LIMITATION],
                               "tools": tools, "execution_record": "execution-record.json",
                               "evaluation_result": "evaluation-result.json"}}
    for name, value in files.items():
        (directory / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    load_evaluation_result(directory / "evaluation-result.json")
    return kit_revision


def conform(directory: Path, *, kit_revision: str, consumer_revision: str, app_wheel: Path, generated_at: str,
            profile: Path = PROFILE) -> int:
    """The kit CLI, unchanged: 0 passed, 1 a check failed, 2 invalid input. Writes conformance-report.json."""
    directory = directory.resolve()  # the kit refuses symlinked fixture roots, and macOS /tmp is one
    return conformance_cli.main([
        "--fixture-root", str(directory), "--evidence", "evidence.json", "--profile", str(profile),
        "--kit-revision", kit_revision, "--consumer-revision", consumer_revision,
        "--artifact-digest", digest(app_wheel), "--generated-at", generated_at,
        "--output", str(directory / "conformance-report.json"),
    ])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--app-wheel", type=Path, required=True)
    r.add_argument("--output-directory", type=Path, required=True)
    r.add_argument("--repo", type=Path, default=REPO_ROOT)
    r.add_argument("--junit-app", type=Path, help="reuse an app suite JUnit XML instead of running it")
    r.add_argument("--junit-unit", type=Path, help="reuse a tests/unit JUnit XML instead of running it")
    args = ap.parse_args(argv)
    out: Path = args.output_directory
    if out.exists():
        print(f"{out} already exists", file=sys.stderr)
        return 2
    out.mkdir(parents=True)
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    sha = head(args.repo)
    junit = ({"app": args.junit_app, "unit": args.junit_unit} if args.junit_app and args.junit_unit
             else run_suites(out))
    kit = write_evidence(out, junit=junit, consumer_revision=sha, app_wheel=args.app_wheel, generated_at=now,
                         repo=args.repo)
    code = conform(out, kit_revision=kit, consumer_revision=sha, app_wheel=args.app_wheel, generated_at=now)
    report = json.loads((out / "conformance-report.json").read_text()) if code != 2 else {}
    for c in report.get("checks", []):
        print(f"{c['result']:7} {c['check_id']}: {c['summary']}")
    print({0: "PASS", 1: "FAIL"}.get(code, "INPUT ERROR"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
