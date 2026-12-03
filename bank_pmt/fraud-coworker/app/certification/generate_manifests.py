"""K1: write the release evidence manifest for the fraud tile with `fins_coworker.certification`.

One manifest binds one consumer revision to one built app wheel. It carries:

- consumer.revision: the git sha the gates ran on. It must equal HEAD of --repo, the tree the wheel was built from.
- kit.revision: the kit source revision pinned by app/vendor/fins-coworker-kit.lock.json.
- artifact.digest: SHA-256 of the apx-built app wheel (app/.build/fraud_false_decline_demo-*.whl).
- static.kit-wheel: the vendored kit wheel against the lock (its SHA-256 is in the check limitation).
- gate.<gate>.real and gate.<gate>.plant.<plant>: one check per latest fraud_ops.gate_run row at that sha.

A plant check passes when the gate refused its planted failure (passed = false). A real check passes only when the
gate passed and every plant in src/gates/plants.py failed earlier at the same sha (FR-11). Gate rows are observed
runs, so the manifest is `observed`; the data behind them is synthetic and the manifest says so.

`validate_evidence_manifest` checks shape only. `verify` recomputes both wheel digests and the gate checks, so a
substituted wheel, an edited lock or a hand-edited result fails closed.

    uv run python certification/generate_manifests.py generate --app-wheel .build/<wheel> --output <path>   # from app/
    uv run python certification/generate_manifests.py verify <path> --app-wheel .build/<wheel>
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from fins_coworker.certification import (
    EvidenceManifest,
    EvidenceManifestError,
    load_evidence_manifest,
    validate_evidence_manifest,
)

APP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_DIR.parent
LOCK_REFERENCE = "app/vendor/fins-coworker-kit.lock.json"
GATE_ARTIFACT_REFERENCE = "resources/jobs_gates.yml"
ENVIRONMENT_REFERENCE = "fevm-fins-demo/target-governed"
NONE = "none"
# T1 times the deployed scoring endpoint. The other gates evaluate tables the bundle jobs wrote.
GATE_CLASS = {"T1": "deployed"}
SYNTHETIC = "All transactions, cardholders, merchants and labels are synthetic. No customer data."
_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")

Sql = Callable[[str], list[dict]]


def _plants(repo: Path) -> dict[str, tuple[str, ...]]:
    """PLANTS from src/gates/plants.py, loaded by path so the app venv does not import the pipeline package."""
    spec = importlib.util.spec_from_file_location("_gate_plants", repo / "src" / "gates" / "plants.py")
    if spec is None or spec.loader is None:
        raise EvidenceManifestError("cannot load src/gates/plants.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PLANTS


def digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def stable_id(value: str) -> str:
    """Kit ids allow [a-z0-9._-]. gate_run ids are digit-grouped with underscores (job-570_212_291_752_809),
    so underscores become dots. The mapping is one to one for every id gate_record writes."""
    out = value.lower().replace("_", ".")
    if not _ID.fullmatch(out):
        raise EvidenceManifestError(f"cannot map {value!r} to a kit stable id")
    return out


def wheel_reference(wheel: Path) -> str:
    """apx wheels carry a PEP 440 local version (0.0.0+20261021225347). The kit's portable reference charset has
    no "+", so it is written as "."; the digest, not the name, binds the bytes."""
    return f"app/.build/{wheel.name.replace('+', '.')}"


def _utc(ts: str) -> str:
    """Statement API timestamps (2026-10-21T22:47:47.525Z) pass through; naive ones are UTC (run_ts is UTC)."""
    t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    t = t.replace(tzinfo=dt.timezone.utc) if t.tzinfo is None else t.astimezone(dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _passed(value) -> bool:
    return value is True or str(value).lower() == "true"


def gate_rows(sql: Sql, git_sha: str, catalog: str) -> list[dict]:
    if not _SHA.fullmatch(git_sha):
        raise EvidenceManifestError("git sha must be a lowercase 40-character sha")
    return sql(f"SELECT gate_id, run_id, run_ts, git_sha, plant, passed FROM `{catalog}`.`fraud_ops`.`gate_run` "
               f"WHERE git_sha = '{git_sha}' ORDER BY run_ts")


def gate_checks(rows: Iterable[dict], git_sha: str, plants: dict[str, tuple[str, ...]]) -> dict[str, dict]:
    """The latest row per (gate, plant) at git_sha, as kit checks."""
    latest: dict[tuple[str, str], dict] = {}
    for row in rows:
        if row["git_sha"] != git_sha:
            raise EvidenceManifestError(f"gate row {row['run_id']} is at {row['git_sha']}, not {git_sha}")
        key = (row["gate_id"], row["plant"])
        row = {**row, "run_ts": _utc(row["run_ts"]), "passed": _passed(row["passed"])}
        if key not in latest or row["run_ts"] >= latest[key]["run_ts"]:
            latest[key] = row

    checks: dict[str, dict] = {}
    for (gate, plant), row in sorted(latest.items()):
        base = {
            "evidence_class": GATE_CLASS.get(gate, "consumer"),
            "evidence_kind": "observed",
            "run_id": stable_id(row["run_id"]),
            "run_reference": f"fraud_ops.gate_run/{gate}/{stable_id(row['run_id'])}",
            "observed_at": row["run_ts"],
            "artifact_reference": GATE_ARTIFACT_REFERENCE,
        }
        if plant != NONE:
            caught = not row["passed"]
            checks[f"gate.{gate.lower()}.plant.{stable_id(plant).replace('.', '-')}"] = {
                **base, "result": "passed" if caught else "failed",
                "limitations": [f"Planted failure {plant}: gate verdict passed={str(row['passed']).lower()}; "
                                "the plant check passes only when the gate refuses.", SYNTHETIC]}
            continue
        missing = [p for p in plants.get(gate, ()) if not (
            (gate, p) in latest and not latest[(gate, p)]["passed"] and latest[(gate, p)]["run_ts"] < row["run_ts"])]
        notes = [f"Real run: gate verdict passed={str(row['passed']).lower()}."]
        if missing:
            notes.append(f"Does not count: no failing run before it at this sha for plant(s) {', '.join(missing)}.")
        checks[f"gate.{gate.lower()}.real"] = {
            **base, "result": "passed" if row["passed"] and not missing else "failed",
            "limitations": [*notes, SYNTHETIC]}
    return checks


def kit_check(repo: Path, observed_at: str) -> tuple[str, dict]:
    lock = json.loads((repo / LOCK_REFERENCE).read_text())
    wheel_reference = f"app/vendor/{lock['wheel_filename']}"
    wheel = repo / wheel_reference
    actual = digest(wheel) if wheel.is_file() else "missing"
    ok = actual == f"sha256:{lock['sha256']}" == f"sha256:{lock['wheel_sha256']}"
    note = (f"Kit wheel {lock['wheel_filename']} {actual}; lock pins sha256:{lock['sha256']} "
            f"from kit source revision {lock['source_revision']}.")
    return lock["source_revision"], {
        "evidence_class": "static",
        "evidence_kind": "observed",
        "result": "passed" if ok else "failed",
        "run_id": "kit-wheel-lock",
        "run_reference": LOCK_REFERENCE,
        "observed_at": observed_at,
        "artifact_reference": wheel_reference,
        "limitations": [note, "Binds the vendored wheel to the lock only. It is not a review of the kit."],
    }


def build_manifest(*, repo: Path, git_sha: str, app_wheel: Path, rows: Iterable[dict], generated_at: str,
                   environment_reference: str = ENVIRONMENT_REFERENCE) -> EvidenceManifest:
    kit_revision, kit = kit_check(repo, generated_at)
    checks = {"static.kit-wheel": kit, **gate_checks(rows, git_sha, _plants(repo))}
    gates = sorted({c.split(".")[1].upper() for c in checks if c.startswith("gate.")})
    payload = {
        "schema_version": "1.0",
        "certification_id": f"fraud-false-decline-{git_sha[:12]}",
        "evidence_kind": "observed",
        "generated_at": generated_at,
        "kit": {"revision": kit_revision},
        "consumer": {"revision": git_sha},
        "artifact": {"digest": digest(app_wheel), "reference": wheel_reference(app_wheel)},
        "environment": {"reference": environment_reference},
        "result": "passed" if all(c["result"] == "passed" for c in checks.values()) else "failed",
        "limitations": [
            SYNTHETIC,
            f"Gate evidence present for {', '.join(gates) or 'no gate'} at this sha. Gates without a row are absent, "
            "not passed.",
            "No OBO, isolation, approval, surface-parity or reconstruction check is in this manifest.",
        ],
        "checks": checks,
    }
    return validate_evidence_manifest(payload)


def verify(manifest: EvidenceManifest, *, repo: Path, app_wheel: Path, rows: Iterable[dict]) -> None:
    """Fail closed unless the manifest is exactly what these sources generate now (both digests, every check)."""
    manifest = validate_evidence_manifest(manifest.to_dict())
    if digest(app_wheel) != manifest.artifact_digest:
        raise EvidenceManifestError("app wheel digest mismatch")
    expected = build_manifest(repo=repo, git_sha=manifest.consumer_revision, app_wheel=app_wheel, rows=rows,
                              generated_at=manifest.generated_at,
                              environment_reference=manifest.environment_reference)
    if expected.kit_revision != manifest.kit_revision:
        raise EvidenceManifestError("kit revision does not match the vendor lock")
    ours, theirs = expected.to_dict()["checks"], manifest.to_dict()["checks"]
    if ours["static.kit-wheel"] != theirs.get("static.kit-wheel"):
        raise EvidenceManifestError("kit wheel digest mismatch")
    if expected.canonical_json() != manifest.canonical_json():
        raise EvidenceManifestError("manifest does not match the gate rows and wheels it names")


def head(repo: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                          check=True).stdout.strip()


def bundle_warehouse(repo: Path, target: str = "governed") -> str:
    """The target's sql_warehouse_id from .databricks/bundle/<target>/variable-overrides.json, or ''."""
    path = repo / ".databricks" / "bundle" / target / "variable-overrides.json"
    try:
        return str(json.loads(path.read_text()).get("sql_warehouse_id") or "")
    except (OSError, ValueError):
        return ""


def workspace_sql(profile: str, warehouse: str = "") -> Sql:
    """Read-only statement API on the bundle's own warehouse. Without one it falls back to the first serverless
    warehouse by name, which on a shared workspace can be another team's (fevm-fins-demo, 11/02: it queued on the AFC
    team's warehouse and may have started it), so the fallback warns."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import Disposition, Format, StatementState

    ws: Any = WorkspaceClient(profile=profile)  # SDK response fields are Optional; the statement API fills them
    if not warehouse:
        warehouse = sorted(ws.warehouses.list(), key=lambda w: (not w.enable_serverless_compute, w.name))[0].id
        print(f"WARNING: no bundle warehouse; using {warehouse}, the first serverless warehouse by name", file=sys.stderr)

    def run(statement: str) -> list[dict]:
        r = ws.statement_execution.execute_statement(statement=statement, warehouse_id=warehouse, wait_timeout="50s",
                                                     disposition=Disposition.INLINE, format=Format.JSON_ARRAY)
        while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = ws.statement_execution.get_statement(r.statement_id)
        if r.status.state != StatementState.SUCCEEDED:
            raise EvidenceManifestError(f"gate_run query failed: {r.status.error}")
        cols = [c.name for c in r.manifest.schema.columns]
        return [dict(zip(cols, row)) for row in (r.result.data_array or [])]

    return run


def bundle_catalog(repo: Path) -> str:
    """The bundle's `catalog` variable default (databricks.yml), so the app tree names no catalog itself."""
    lines = (repo / "databricks.yml").read_text().splitlines()
    for i, line in enumerate(lines):
        if line.rstrip() == "  catalog:":
            for nxt in lines[i + 1:i + 4]:
                if nxt.strip().startswith("default:"):
                    return nxt.split(":", 1)[1].strip()
    raise EvidenceManifestError("databricks.yml has no catalog variable default; pass --catalog")


def _rows(args) -> list[dict]:
    if args.rows_json:
        return json.loads(Path(args.rows_json).read_text())
    warehouse = args.warehouse_id or os.environ.get("FRAUD_SQL_WAREHOUSE_ID", "") or bundle_warehouse(args.repo)
    return gate_rows(workspace_sql(args.profile, warehouse), args.git_sha, args.catalog or bundle_catalog(args.repo))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("generate", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--repo", type=Path, default=REPO_ROOT, help="checkout the app wheel was built from")
        p.add_argument("--app-wheel", type=Path, required=True)
        p.add_argument("--profile", default="fins-demo", help="CLI profile for the read-only gate_run query")
        p.add_argument("--rows-json", help="gate_run rows saved by --save-rows, instead of querying")
        p.add_argument("--warehouse-id", default="", help="SQL warehouse for the gate_run query (default: "
                       "FRAUD_SQL_WAREHOUSE_ID, else the governed target's sql_warehouse_id)")
        p.add_argument("--catalog", default="fins_governed_bank", help="catalog holding fraud_ops.gate_run (governed: fins_governed_bank)")
    sub.choices["generate"].add_argument("--git-sha", help="defaults to HEAD of --repo")
    sub.choices["generate"].add_argument("--output", type=Path, required=True)
    sub.choices["generate"].add_argument("--save-rows", type=Path, help="also write the gate_run rows used")
    sub.choices["verify"].add_argument("manifest", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.command == "generate":
            repo_head = head(args.repo)
            args.git_sha = args.git_sha or repo_head
            if args.git_sha != repo_head:
                raise EvidenceManifestError(f"--git-sha {args.git_sha} is not HEAD {repo_head} of {args.repo}; "
                                            "the wheel and the gate evidence must share one revision")
            rows = _rows(args)
            now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            manifest = build_manifest(repo=args.repo, git_sha=args.git_sha, app_wheel=args.app_wheel, rows=rows,
                                      generated_at=now)
            verify(manifest, repo=args.repo, app_wheel=args.app_wheel, rows=rows)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(manifest.canonical_json())
            if args.save_rows:
                args.save_rows.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
            print(f"{manifest.result} {args.output}")
        else:
            manifest = load_evidence_manifest(args.manifest)
            args.git_sha = manifest.consumer_revision
            verify(manifest, repo=args.repo, app_wheel=args.app_wheel, rows=_rows(args))
            print(f"verified {manifest.result} {args.manifest}")
    except (EvidenceManifestError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"evidence manifest error: {exc}", file=sys.stderr)
        return 2
    return 0 if manifest.result == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
