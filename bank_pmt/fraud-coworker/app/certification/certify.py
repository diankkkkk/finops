"""K5 and K6: the certify-coworker done gate for the fraud tile at its static, local and deployed levels.

The kit skill (`.assistant/skills/certify-coworker/SKILL.md` at the lock revision) orders evidence static, local,
consumer, deployed. This script runs static, local and a read-only deployed level, and records every check with
name, evidence class, revision, environment reference, timestamp, command, result, artifact location and limitation.

Static (no tests run, nothing built):

- static.clean-tree: the paths that make the app wheel have no uncommitted change, so HEAD names the tree.
- static.kit-lock: vendor lock, vendored kit wheel, app/uv.lock and the installed kit agree on version and digest.
- static.kit-sources: the lock revision exists in the kit repo; our conformance profile is its profile-v1 byte for
  byte; the certify-coworker and publish-coworker-docs skills exist at that revision.
- static.smoke-config: smoke_actors.json and smoke_prerequisites.json pass the kit's deployed-smoke context check.
- static.manifest: the K1 manifest passes the kit schema and K1 `verify` (both wheel digests, every gate row), uses
  the current lock's kit revision, and its result is passed.
- static.docs: the K4 brief and dossier match a fresh rendering of that manifest (`publish_docs.py check`).
- static.writing: no em dash in docs/coworker or app/certification; every document says the data is synthetic.

Local (only after static passes):

- local.suite.app and local.suite.unit: the app suite (includes tests/test_build.py: apx dev check, apx build,
  stage_vendor, vitest) and tests/unit, run by K3 `conformance.py run` at HEAD. Every collected test must pass.
- local.conformance: the kit `conformance_cli` result over that evidence (six checks).
- local.manifest: the kit `certification_cli generate-local` projects the report into a local synthetic manifest
  and `verify-local` re-derives it from the report and the wheel.

Deployed (only after local passes; K6 runs it after each deploy):

- deployed.smoke: the K2 smoke output verifies (kit loader, signatures, scoped verdict) and its report names HEAD and
  the app wheel's digest.
- deployed.gate-evidence: the K1 manifest is at HEAD and binds the same wheel, so gates and smoke saw one artifact.

The decision is never certified here. Static and local cannot prove deployed identity, isolation, routing, state,
actions or reconstruction (skill rule), so a clean run is `partially_evidenced` and lists what is absent or stale.

    uv run python certification/certify.py run --level local --app-wheel .build/<wheel> \\
        --manifest-repo <checkout at the manifest sha> --manifest-wheel <its wheel> --output-directory <dir>
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import importlib.metadata
import io
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fins_coworker import certification_cli
from fins_coworker.certification import load_evidence_manifest, validate_evidence_manifest
from fins_coworker.deployed_smoke import load_deployed_smoke_suite, validate_context
from fins_coworker.publication import PublicationStatus, classify_evidence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from certification import conformance, deployed_smokes, publish_docs  # noqa: E402
from certification.deployed_smokes import context_for  # noqa: E402
from certification.generate_manifests import LOCK_REFERENCE, REPO_ROOT, SYNTHETIC, digest, head, verify  # noqa: E402

KIT_ROOT = Path.home() / "pnl" / "fins-coworker-kit"
KIT_PROFILE = "conformance/profile-v1.yaml"
KIT_SKILLS = (".assistant/skills/certify-coworker/SKILL.md", ".assistant/skills/publish-coworker-docs/SKILL.md")
BUILD_PATHS = ("app", "src", "tests", "resources", "databricks.yml")
WRITING_ROOTS = ("docs/coworker", "app/certification")
LOCAL_ENVIRONMENT = f"local/{sys.platform}-py{sys.version_info.major}.{sys.version_info.minor}"
DEPLOYED_LIMITATION = ("Read-only deployed run: obo.valid, obo.missing, obo.invalid and the fraud probes. The other "
                       "kit smoke checks are declared out_of_read_only_scope. One shared HMAC key, not independent "
                       "custody.")
LOCAL_LIMITATION = "Local run on synthetic data and the mock approval path; not consumer or deployed evidence."
STATIC_LIMITATION = "Static agreement of committed files; proves no runtime behavior."
COPIED = ("conformance-report.json", "evaluation-result.json", "execution-record.json")
NOT_RUN = {
    "consumer": "Package-boundary tests and the unchanged domain evaluations through the kit adapter "
                "(fins_coworker.consumer_acceptance) are not run by this stream.",
    "deployed": "Deployed checks run only after the parent deploys: scripts/kit_live.sh <deployed sha>. Its "
                "read-only scope is obo.valid, obo.missing and obo.invalid; the other kit smoke checks are "
                "declared out_of_read_only_scope.",
}
LEVELS = ("static", "local", "deployed")


@dataclass(frozen=True)
class Sources:
    """Everything the gate reads. Defaults are this checkout and its committed K1 manifest."""

    repo: Path = REPO_ROOT
    kit_root: Path = KIT_ROOT
    manifest: Path = publish_docs.MANIFEST
    manifest_repo: Path | None = None
    manifest_wheel: Path | None = None
    rows_json: Path | None = None
    smoke_directory: Path | None = None
    brief: Path = publish_docs.BRIEF
    dossier: Path = publish_docs.DOSSIER

    @property
    def rows(self) -> Path:
        return self.rows_json or self.manifest.with_name(self.manifest.name.replace("manifest-", "gate-rows-"))


def _now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check(name: str, evidence_class: str, revision: str, command: str, artifact: str, limitation: str,
           fn: Callable[[], str]) -> dict[str, Any]:
    """Run one check. Any exception is a failed check: the gate fails closed and records why."""
    try:
        result, detail = "passed", fn()
    except Exception as exc:  # noqa: BLE001 (every failure is evidence, never a crash)
        result, detail = "failed", f"{type(exc).__name__}: {exc}"
    return {"name": name, "evidence_class": evidence_class, "revision": revision,
            "environment_reference": LOCAL_ENVIRONMENT, "timestamp": _now(), "command": command,
            "result": result, "detail": detail, "artifact_reference": artifact, "limitation": limitation}


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def _rel(src: Sources, path: Path) -> str:
    try:
        return path.resolve().relative_to(src.repo.resolve()).as_posix()
    except ValueError:
        return path.name


def clean_tree(src: Sources) -> str:
    dirty = _git(src.repo, "status", "--porcelain", "--", *BUILD_PATHS).strip()
    _require(not dirty, f"uncommitted changes under {', '.join(BUILD_PATHS)}: {dirty.splitlines()[:5]}")
    return "no uncommitted change in the build paths"


def kit_lock(src: Sources) -> str:
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    wheel = src.repo / "app" / lock["wheel_reference"]
    sha = digest(wheel).removeprefix("sha256:")
    _require(lock["sha256"] == lock["wheel_sha256"] == sha, "vendored kit wheel does not match the lock digest")
    _require(lock["source_revision"] == lock["source_git_sha"], "lock source_revision and source_git_sha differ")
    _require(wheel.name == lock["wheel_filename"] == lock["wheel"], "lock wheel_filename does not name the vendored wheel")
    _require(f"-{lock['version']}-" in wheel.name, "kit wheel file version differs from the lock version")
    uv_lock = (src.repo / "app" / "uv.lock").read_text()
    _require(f'filename = "{wheel.name}", hash = "sha256:{sha}"' in uv_lock, "app/uv.lock pins another kit wheel")
    installed = importlib.metadata.version(lock["distribution"])
    _require(installed == lock["version"], f"installed kit {installed} is not the locked {lock['version']}")
    return f"kit {lock['version']} at {lock['source_revision'][:12]}, wheel sha256:{sha[:12]} in lock, uv.lock, venv"


def kit_sources(src: Sources) -> str:
    rev = json.loads((src.repo / LOCK_REFERENCE).read_text())["source_revision"]
    _git(src.kit_root, "cat-file", "-e", f"{rev}^{{commit}}")
    kit_profile = _git(src.kit_root, "show", f"{rev}:{KIT_PROFILE}")
    ours = src.repo / "app" / "certification" / conformance.PROFILE.name
    _require(ours.read_text() == kit_profile, f"conformance profile is not the kit {KIT_PROFILE} at {rev[:12]}")
    for skill in KIT_SKILLS:
        _git(src.kit_root, "cat-file", "-e", f"{rev}:{skill}")
    return f"profile-v1 and {len(KIT_SKILLS)} skills present at kit {rev[:12]}"


def smoke_config(src: Sources) -> str:
    _, definitions = load_deployed_smoke_suite()
    lock = src.repo / LOCK_REFERENCE  # any committed file stands in for the app wheel: only its digest is read
    validate_context(context_for(consumer_revision=head(src.repo), app_wheel=lock, run_id="certify.static",
                                 repo=src.repo), definitions)
    return "actor and prerequisite aliases cover every kit smoke definition"


def manifest_check(src: Sources) -> str:
    _require(src.manifest_repo is not None and src.manifest_wheel is not None,
             "--manifest-repo and --manifest-wheel are required to recompute the manifest digests")
    manifest = validate_evidence_manifest(load_evidence_manifest(src.manifest).to_dict())
    assert src.manifest_repo is not None and src.manifest_wheel is not None
    verify(manifest, repo=src.manifest_repo, app_wheel=src.manifest_wheel, rows=json.loads(src.rows.read_text()))
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    _require(manifest.kit_revision == lock["source_revision"], "manifest kit revision is not the current lock")
    _require(manifest.result == "passed", f"manifest result is {manifest.result}")
    return f"verified {len(manifest.checks)} checks at {manifest.consumer_revision[:12]}, result {manifest.result}"


def docs_check(src: Sources) -> str:
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = publish_docs.main(["check", "--manifest", str(src.manifest), "--brief", str(src.brief),
                                  "--dossier", str(src.dossier)])
    _require(code == 0, err.getvalue().strip() or f"publish_docs check exit {code}")
    return "brief and dossier match the manifest rendering"


def writing_check(src: Sources) -> str:
    files = [p for root in WRITING_ROOTS for p in sorted((src.repo / root).rglob("*"))
             if p.is_file() and p.suffix in {".md", ".py", ".json", ".yaml"} and "__pycache__" not in p.parts]
    dashed = [_rel(src, p) for p in files if publish_docs.EM_DASH in p.read_text(errors="replace")]
    _require(not dashed, f"em dash in {dashed}")
    unlabeled = [_rel(src, p) for p in files if p.suffix == ".md" and "synthetic" not in p.read_text().lower()]
    _require(not unlabeled, f"no synthetic label in {unlabeled}")
    return f"{len(files)} files: no em dash, every document labeled synthetic"


def static_checks(src: Sources) -> list[dict[str, Any]]:
    rev = head(src.repo)
    me = "certification/certify.py run --level static"
    rows = [
        ("static.clean-tree", "git status --porcelain -- " + " ".join(BUILD_PATHS), ".", clean_tree),
        ("static.kit-lock", me, LOCK_REFERENCE, kit_lock),
        ("static.kit-sources", f"git -C <kit root> show <lock revision>:{KIT_PROFILE}",
         "app/certification/conformance-profile-v1.yaml", kit_sources),
        ("static.smoke-config", me, "app/certification/smoke_actors.json", smoke_config),
        ("static.manifest", "certification/generate_manifests.py verify", _rel(src, src.manifest), manifest_check),
        ("static.docs", "certification/publish_docs.py check", _rel(src, src.brief), docs_check),
        ("static.writing", me, "docs/coworker", writing_check),
    ]
    return [_check(name, "static", rev, cmd, artifact, STATIC_LIMITATION, lambda fn=fn: fn(src))
            for name, cmd, artifact, fn in rows]


def run_conformance(src: Sources, wheel: Path, out: Path) -> int:
    """K3 for real: both suites at HEAD, then the kit conformance_cli. Tests inject a runner with stand-in JUnit."""
    return conformance.main(["run", "--app-wheel", str(wheel), "--output-directory", str(out),
                             "--repo", str(src.repo)])


def local_checks(src: Sources, app_wheel: Path, root: Path,
                 runner: Callable[[Sources, Path, Path], int] = run_conformance) -> list[dict[str, Any]]:
    """`root` is the kit evidence root: the wheel copy and conformance/ live under it."""
    rev = head(src.repo)
    wheel = root / app_wheel.name.replace("+", ".")  # the kit reference charset has no '+'
    shutil.copy2(app_wheel, wheel)  # test_build rebuilds .build mid-run; bind the copy
    out = root / "conformance"
    with contextlib.redirect_stdout(io.StringIO()):
        code = runner(src, wheel, out)
    evaluation: dict[str, Any] = {"metrics": []}
    report: dict[str, Any] = {"result": "not_run", "checks": []}
    if (out / "evaluation-result.json").exists():
        evaluation = json.loads((out / "evaluation-result.json").read_text())
    if (out / "conformance-report.json").exists():
        report = json.loads((out / "conformance-report.json").read_text())
    run = "certification/conformance.py run"

    def suite(name: str) -> Callable[[], str]:
        def fn() -> str:
            metrics = {m["name"]: m for m in evaluation["metrics"] if m["name"].startswith(f"{name}_")}
            _require(bool(metrics) and all(m["passed"] for m in metrics.values()),
                     f"{name} suite failed or did not run: {sorted(k for k, m in metrics.items() if not m['passed'])}")
            return ", ".join(f"{k} {m['value']}" for k, m in sorted(metrics.items()))
        return fn

    def conform() -> str:
        _require(code == 0 and report["result"] == "passed",
                 f"conformance exit {code}, result {report['result']}, failed "
                 f"{[c['check_id'] for c in report['checks'] if c['result'] != 'passed']}")
        return f"{len(report['checks'])} of {len(report['checks'])} kit checks passed"

    def manifest() -> str:
        common = ["--evidence-root", str(root)]
        args = ["generate-local", *common, "--report-reference", "conformance/conformance-report.json",
                "--artifact-reference", wheel.name, "--environment-reference", LOCAL_ENVIRONMENT,
                "--certification-id", "fraud-tile-local", "--run-id", f"certify.{rev[:12]}",
                "--output", str(root / "local-manifest.json")]
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            _require(certification_cli.main(args) == 0, err.getvalue().strip())
            _require(certification_cli.main(["verify-local", str(root / "local-manifest.json"), *common]) == 0,
                     err.getvalue().strip())
        local = load_evidence_manifest(root / "local-manifest.json")
        _require(local.result == "passed", f"local manifest result is {local.result}")
        return f"{len(local.checks)} local synthetic checks, artifact {local.artifact_digest[:19]}"

    rows = [("local.suite.app", run, "conformance/evaluation-result.json", suite("app")),
            ("local.suite.unit", run, "conformance/evaluation-result.json", suite("unit")),
            ("local.conformance", "python -m fins_coworker.conformance_cli (via conformance.py run)",
             "conformance/conformance-report.json", conform),
            ("local.manifest", "python -m fins_coworker.certification_cli generate-local, verify-local",
             "local-manifest.json", manifest)]
    return [_check(name, "local", rev, cmd, artifact, LOCAL_LIMITATION, fn) for name, cmd, artifact, fn in rows]


def deployed_checks(src: Sources, app_wheel: Path,
                    verifier: Callable[[Path], tuple[bool, list[str]]] = deployed_smokes.verify_outputs
                    ) -> list[dict[str, Any]]:
    rev = head(src.repo)
    wheel = digest(app_wheel)
    smoke_dir = src.smoke_directory

    def smoke() -> str:
        _require(smoke_dir is not None, "--smoke-directory is required for the deployed level")
        assert smoke_dir is not None
        ok, problems = verifier(smoke_dir)
        _require(ok, f"smoke verdict failed: {problems}")
        report = json.loads((smoke_dir / "deployed-smoke-report.json").read_text())
        _require(report["consumer_revision"] == rev, f"smoke ran at {report['consumer_revision'][:12]}, HEAD {rev[:12]}")
        _require(report["artifact_digest"] == wheel, "smoke report binds another app wheel")
        return f"{', '.join(deployed_smokes.IN_SCOPE)} and every fraud probe passed at {rev[:12]}"

    def gates() -> str:
        manifest = load_evidence_manifest(src.manifest)
        _require(manifest.consumer_revision == rev, f"gate evidence at {manifest.consumer_revision[:12]}, HEAD {rev[:12]}")
        _require(manifest.artifact_digest == wheel, "the K1 manifest binds another app wheel than the smoke run")
        return f"{len(manifest.checks)} manifest checks bind the deployed wheel {wheel[:19]}"

    smoke_ref = _rel(src, smoke_dir) if smoke_dir else "none"
    rows = [("deployed.smoke", "certification/deployed_smokes.py verify", smoke_ref, smoke),
            ("deployed.gate-evidence", "certification/generate_manifests.py generate", _rel(src, src.manifest), gates)]
    return [_check(name, "deployed", rev, cmd, artifact, DEPLOYED_LIMITATION, fn) for name, cmd, artifact, fn in rows]


def absent(src: Sources, levels: dict[str, str]) -> list[str]:
    """Everything a certified decision would still need, read from the evidence rather than written by hand."""
    out = [f"{level}: {NOT_RUN[level]}" for level in ("consumer", "deployed") if levels[level] == "not_run"]
    if levels["deployed"] == "passed":
        out.append("deployed: kit smoke checks outside the read-only scope (isolation, gateway, state, action, "
                   "surface, reconstruction) are declared failures, not evidence")
    with contextlib.suppress(Exception):
        manifest = load_evidence_manifest(src.manifest)
        as_of = publish_docs.assessed_at(src.brief.read_text())
        for c in classify_evidence(manifest, publish_docs.PROFILE, as_of=as_of):
            if c.status is not PublicationStatus.PASSED:
                out.append(f"gate evidence: {c.requirement.check_id} is {c.status.value} in the K1 manifest")
        rev = head(src.repo)
        if manifest.consumer_revision != rev:
            out.append(f"gate evidence is stale: manifest at {manifest.consumer_revision[:12]}, HEAD {rev[:12]}")
    return out


def decide(src: Sources, checks: list[dict[str, Any]], requested: str) -> dict[str, Any]:
    by_level = {lvl: [c for c in checks if c["evidence_class"] == lvl] for lvl in LEVELS}
    levels = {lvl: ("not_run" if not cs else "passed" if all(c["result"] == "passed" for c in cs) else "failed")
              for lvl, cs in by_level.items()}
    levels["consumer"] = "not_run"
    failed = [c["name"] for c in checks if c["result"] != "passed"]
    reached = "none"
    for lvl in LEVELS:  # evidence order: a level counts only on top of every lower one
        if levels[lvl] != "passed":
            break
        reached = lvl
    decision = "failed" if failed else "partially_evidenced" if reached != "none" else "not_run"
    lock = json.loads((src.repo / LOCK_REFERENCE).read_text())
    return {"schema": "fraud-tile-certify/1", "skill": "certify-coworker", "requested_level": requested,
            "consumer_revision": head(src.repo), "kit_revision": lock["source_revision"], "generated_at": _now(),
            "levels": levels, "level_reached": reached, "decision": decision, "failed_checks": failed,
            "absent": absent(src, levels),
            "limitations": [SYNTHETIC, LOCAL_LIMITATION] + ([DEPLOYED_LIMITATION] if by_level["deployed"] else []),
            "checks": checks}


def certify(src: Sources, level: str, output: Path, app_wheel: Path | None = None,
            runner: Callable[[Sources, Path, Path], int] = run_conformance,
            verifier: Callable[[Path], tuple[bool, list[str]]] = deployed_smokes.verify_outputs) -> dict[str, Any]:
    """Each level runs only on a passed lower level (evidence order). Writes certification.json to output."""
    checks = static_checks(src)
    if level in ("local", "deployed") and all(c["result"] == "passed" for c in checks):
        if app_wheel is None:
            raise ValueError("--app-wheel is required for the local level")
        with tempfile.TemporaryDirectory(prefix="certify-") as tmp:
            root = Path(tmp).resolve()  # the kit refuses symlinked evidence roots (/tmp on macOS)
            checks += local_checks(src, app_wheel, root, runner)
            output.mkdir(parents=True, exist_ok=True)
            for name in COPIED:  # the JUnit XML and the wheel copy stay behind: host names, size
                if (root / "conformance" / name).exists():
                    shutil.copy2(root / "conformance" / name, output / name)
            if (root / "local-manifest.json").exists():
                shutil.copy2(root / "local-manifest.json", output / "local-manifest.json")
        if level == "deployed" and all(c["result"] == "passed" for c in checks):
            assert app_wheel is not None
            checks += deployed_checks(src, app_wheel, verifier)
    record = decide(src, checks, level)
    output.mkdir(parents=True, exist_ok=True)
    (output / "certification.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    return record


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--level", choices=LEVELS, required=True)
    r.add_argument("--output-directory", type=Path, required=True)
    r.add_argument("--app-wheel", type=Path, help="the HEAD build, for the local level")
    r.add_argument("--manifest", type=Path, default=publish_docs.MANIFEST)
    r.add_argument("--manifest-repo", type=Path, help="checkout at the manifest's consumer revision")
    r.add_argument("--manifest-wheel", type=Path, help="the wheel the manifest binds")
    r.add_argument("--rows-json", type=Path, help="gate rows of the manifest (default: beside it)")
    r.add_argument("--smoke-directory", type=Path, help="deployed_smokes.py run output, for the deployed level")
    r.add_argument("--kit-root", type=Path, default=KIT_ROOT)
    args = ap.parse_args(argv)
    src = Sources(kit_root=args.kit_root, manifest=args.manifest, manifest_repo=args.manifest_repo,
                  manifest_wheel=args.manifest_wheel, rows_json=args.rows_json, smoke_directory=args.smoke_directory)
    record = certify(src, args.level, args.output_directory, args.app_wheel)
    for c in record["checks"]:
        print(f"{c['result']:7} {c['name']}: {c['detail']}")
    print(f"level reached: {record['level_reached']}; decision: {record['decision']}")
    for line in record["absent"]:
        print(f"absent  {line}")
    return 1 if record["failed_checks"] or record["level_reached"] != args.level else 0


if __name__ == "__main__":
    raise SystemExit(main())
