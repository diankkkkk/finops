"""K6: the one command the integrator runs after each deploy of fraud-ffd-ui (`scripts/kit_live.sh <deployed sha>`).

From the deployed checkout (HEAD must be the deployed sha), in order:

1. Copy the deployed app wheel out of app/.build (the local level rebuilds .build mid-run; every step binds the copy).
2. K2 smoke: `deployed_smokes.py run` against fraud-ffd-ui. Read-only GETs as the CLI profile's user.
3. K1 manifest: `generate_manifests.py generate` from that sha's `fraud_ops.gate_run` rows (one read-only SELECT).
4. K4 docs: `publish_docs.py render` rewrites the brief and dossier in docs/coworker from that manifest.
5. K5/K6 certify-coworker at the highest level the evidence supports: `deployed` when the smoke run wrote a report,
   else `local`. Each level runs only on a passed lower one.
6. A README in the run's evidence directory and one row in docs/coworker/live-runs.md.

Everything lands in docs/coworker/evidence/live-<sha7>-<utc stamp>/. Nothing is written to the workspace. The smoke
key is FRAUD_SMOKE_SIGNING_KEY when set; otherwise an ephemeral key signs and verifies in this run only.

Exit 0: every step exited 0 and certify recorded no failed check. 1: a step or check failed (see the README).
2: bad input (sha is not HEAD, no single deployed wheel).

    uv run python certification/kit_live.py <deployed sha> [--app-wheel <wheel>] [--data-mode mock]  # from app/
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from certification import certify, deployed_smokes, generate_manifests, publish_docs  # noqa: E402
from certification.generate_manifests import REPO_ROOT, SYNTHETIC, digest, head  # noqa: E402

KEY_ENV = "FRAUD_SMOKE_SIGNING_KEY"
DRIFT = ("app/package.json", "app/bun.lock")  # apx build rewrites them during the local level; never committed
RUNS_HEADER = ["# Kit live runs", "", f"> **SYNTHETIC DATA.** {SYNTHETIC} Internal use only.", "",
               "One row per `scripts/kit_live.sh` run. The evidence directory holds the README and every artifact.",
               "", "| Deployed sha | Run at | Level reached | Decision | Exit | Evidence |", "|---|---|---|---|---|---|"]


@dataclass(frozen=True)
class Run:
    """Where one run reads and writes. Paths follow the repo so tests can point it at a scratch checkout."""

    repo: Path
    sha: str
    wheel: Path  # the copy every step binds
    evidence: Path
    kit_root: Path = certify.KIT_ROOT

    @property
    def manifest(self) -> Path:
        return self.evidence / f"manifest-{self.sha[:7]}.json"

    @property
    def rows(self) -> Path:
        return self.evidence / f"gate-rows-{self.sha[:7]}.json"

    @property
    def smoke(self) -> Path:
        return self.evidence / "smoke"

    @property
    def brief(self) -> Path:
        return self.repo / "docs/coworker" / publish_docs.BRIEF.name

    @property
    def dossier(self) -> Path:
        return self.repo / "docs/coworker" / publish_docs.DOSSIER.name


@dataclass(frozen=True)
class Steps:
    """Each step returns its exit code; certify returns its record. Tests swap the network edges for fakes."""

    smoke: Callable[[Run], int]
    manifest: Callable[[Run], int]
    docs: Callable[[Run], int]
    certify: Callable[[certify.Sources, str, Path, Path], dict[str, Any]]


def real_steps(profile: str = "fins-demo", data_mode: str = "live", rows_json: Path | None = None) -> Steps:
    def smoke(run: Run) -> int:
        return deployed_smokes.main(["run", "--app-wheel", str(run.wheel), "--output-directory", str(run.smoke),
                                     "--repo", str(run.repo), "--profile", profile, "--data-mode", data_mode])

    def manifest(run: Run) -> int:
        rows = ["--rows-json", str(rows_json)] if rows_json else ["--profile", profile]
        return generate_manifests.main(["generate", "--repo", str(run.repo), "--app-wheel", str(run.wheel),
                                        "--git-sha", run.sha, "--output", str(run.manifest),
                                        "--save-rows", str(run.rows), *rows])

    def docs(run: Run) -> int:
        return publish_docs.main(["render", "--repo", str(run.repo), "--app-wheel", str(run.wheel),
                                  "--manifest", str(run.manifest), "--rows-json", str(run.rows),
                                  "--brief", str(run.brief), "--dossier", str(run.dossier)])

    return Steps(smoke, manifest, docs, lambda src, level, out, wheel: certify.certify(src, level, out, wheel))


class InputError(Exception):
    pass


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def resolve_sha(repo: Path, sha: str) -> str:
    try:
        full = _git(repo, "rev-parse", "--verify", f"{sha}^{{commit}}")
    except subprocess.CalledProcessError as exc:
        raise InputError(f"{sha} is not a commit in {repo}") from exc
    if full != head(repo):
        raise InputError(f"deployed sha {full[:12]} is not HEAD {head(repo)[:12]}; check out the deployed sha first")
    return full


def deployed_wheel(repo: Path, app_wheel: Path | None) -> Path:
    if app_wheel is not None:
        if not app_wheel.is_file():
            raise InputError(f"no app wheel at {app_wheel}")
        return app_wheel
    wheels = sorted((repo / "app/.build").glob("fraud_false_decline_demo-*.whl"))
    if len(wheels) != 1:
        raise InputError(f"expected the one deployed wheel in app/.build, found {[w.name for w in wheels]}; "
                         "pass --app-wheel")
    return wheels[0]


def _step(name: str, fn: Callable[[], int]) -> int:
    try:
        return fn()
    except Exception as exc:  # a step that raises is a failed step, recorded, not a crashed run
        print(f"{name} raised {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _readme(run: Run, at: str, key_mode: str, codes: dict[str, int], level: str, record: dict[str, Any],
            exit_code: int) -> str:
    wheel = digest(run.wheel)
    commands = {"smoke": "certification/deployed_smokes.py run", "manifest": "certification/generate_manifests.py "
                "generate", "docs": "certification/publish_docs.py render", "certify": f"certification/certify.py "
                f"run --level {level}"}
    lines = [f"# Kit live run at `{run.sha[:7]}`", "", f"> **SYNTHETIC DATA.** {SYNTHETIC} Internal use only.", "",
             "Generated by `scripts/kit_live.sh`. Do not edit by hand.", "",
             f"- Deployed sha: `{run.sha}`", f"- App wheel: `{run.wheel.name}` (`{wheel}`)", f"- Run at: `{at}`",
             f"- Smoke signing key: {key_mode}", f"- Exit: `{exit_code}`", "",
             "| Step | Command | Exit |", "|---|---|---|"]
    lines += [f"| {name} | `{commands[name]}` | `{code}` |" for name, code in codes.items()]
    lines += ["", f"- Requested level: `{level}`. Level reached: `{record.get('level_reached', 'none')}`. "
              f"Decision: `{record.get('decision', 'not_run')}`."]
    failed = record.get("failed_checks", [])
    lines.append("- Failed checks: " + (", ".join(f"`{c}`" for c in failed) if failed else "none") + ".")
    lines += ["", "## Checks", "", "| Check | Class | Result | Detail |", "|---|---|---|---|"]
    lines += [f"| `{c['name']}` | {c['evidence_class']} | {c['result']} | {c['detail'].replace('|', '/')} |"
              for c in record.get("checks", [])]
    lines += ["", "## Absent", ""] + [f"- {a}" for a in record.get("absent") or ["none"]]
    return "\n".join(lines).replace(publish_docs.EM_DASH, ":") + "\n"


def _append_run(repo: Path, run: Run, at: str, record: dict[str, Any], exit_code: int) -> None:
    path = repo / "docs/coworker/live-runs.md"
    lines = path.read_text().splitlines() if path.exists() else list(RUNS_HEADER)
    lines.append(f"| `{run.sha[:7]}` | `{at}` | `{record.get('level_reached', 'none')}` | "
                 f"`{record.get('decision', 'not_run')}` | `{exit_code}` | "
                 f"`{run.evidence.relative_to(repo).as_posix()}` |")
    path.write_text("\n".join(lines) + "\n")


def live(sha: str, *, repo: Path = REPO_ROOT, app_wheel: Path | None = None, work_dir: Path | None = None,
         kit_root: Path = certify.KIT_ROOT, steps: Steps | None = None,
         now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)) -> tuple[int, Path]:
    """Run every step, record everything, return (exit code, evidence directory). InputError before any write."""
    full = resolve_sha(repo, sha)
    source = deployed_wheel(repo, app_wheel)
    steps = steps or real_steps()
    at = now().strftime("%Y-%m-%dT%H:%M:%SZ")
    work = (work_dir or Path(tempfile.gettempdir()) / f"kit-live-{full[:12]}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    wheel = work / source.name  # same name: the K1/K4 references derive from it
    if source.resolve() != wheel:
        shutil.copy2(source, wheel)
    evidence = repo / "docs/coworker/evidence" / f"live-{full[:7]}-{at.replace('-', '').replace(':', '').lower()}"
    evidence.mkdir(parents=True)
    run = Run(repo=repo, sha=full, wheel=wheel, evidence=evidence, kit_root=kit_root)

    key_mode = f"from `{KEY_ENV}`"
    if len(os.environ.get(KEY_ENV, "")) < 32:
        os.environ[KEY_ENV] = secrets.token_hex(32)
        key_mode = "ephemeral; this smoke output verified in this run and cannot be re-verified later"
    clean = {p for p in DRIFT if not _git(repo, "status", "--porcelain", "--", p)}

    codes = {"smoke": _step("smoke", lambda: steps.smoke(run)),
             "manifest": _step("manifest", lambda: steps.manifest(run))}
    codes["docs"] = _step("docs", lambda: steps.docs(run)) if run.manifest.exists() else 2
    level = "deployed" if (run.smoke / "deployed-smoke-report.json").exists() else "local"
    src = certify.Sources(repo=repo, kit_root=kit_root, manifest=run.manifest, manifest_repo=repo,
                          manifest_wheel=wheel, rows_json=run.rows, smoke_directory=run.smoke,
                          brief=run.brief, dossier=run.dossier)
    record: dict[str, Any] = {}
    try:
        record = steps.certify(src, level, evidence / "certify", wheel)
        codes["certify"] = 1 if record["failed_checks"] or record["level_reached"] != level else 0
    except Exception as exc:
        print(f"certify raised {type(exc).__name__}: {exc}", file=sys.stderr)
        codes["certify"] = 2
    finally:
        with contextlib.suppress(subprocess.CalledProcessError):
            if clean:
                _git(repo, "checkout", "--", *sorted(clean))

    exit_code = 0 if not any(codes.values()) else 1
    (evidence / "README.md").write_text(_readme(run, at, key_mode, codes, level, record, exit_code))
    _append_run(repo, run, at, record, exit_code)
    return exit_code, evidence


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("sha", help="the sha the integrator deployed; must be HEAD of --repo")
    ap.add_argument("--repo", type=Path, default=REPO_ROOT)
    ap.add_argument("--app-wheel", type=Path, help="default: the one wheel in app/.build")
    ap.add_argument("--work-dir", type=Path, help="where the wheel copy stays (default: a temp dir per sha)")
    ap.add_argument("--profile", default="fins-demo", help="CLI profile for the smoke GETs and gate_run SELECT")
    ap.add_argument("--data-mode", choices=("live", "mock"), default="live", help="what /api/me must report")
    ap.add_argument("--rows-json", type=Path, help="replay saved gate_run rows instead of querying")
    ap.add_argument("--kit-root", type=Path, default=certify.KIT_ROOT)
    args = ap.parse_args(argv)
    try:
        code, evidence = live(args.sha, repo=args.repo, app_wheel=args.app_wheel, work_dir=args.work_dir,
                              kit_root=args.kit_root, steps=real_steps(args.profile, args.data_mode, args.rows_json))
    except InputError as exc:
        print(f"kit_live input error: {exc}", file=sys.stderr)
        return 2
    readme = (evidence / "README.md").read_text()
    print(next(line for line in readme.splitlines() if line.startswith("- Requested level")))
    print(f"KIT-LIVE exit {code}: {evidence}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
