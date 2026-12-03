#!/usr/bin/env python3
"""
deploy_app.py -- stage a self-contained app tree and deploy it as a Databricks App.

A deployed Databricks App runs from a single flat source tree, so we stage
app.py + app.yml + requirements.txt + server/ next to the shared code the app
imports (config/, lib/, agents/) and the built frontend (frontend/dist/). The
tree is synced to a workspace path and `databricks apps deploy` points at it.

Why staging (not deploying app/ directly): app.py imports config/lib/agents from
the repo root, which live above app/. The runtime tree has to be flat, so we copy
them in. This is a build artifact -- _bundle_stage/ is gitignored.

Usage:
  python scripts/deploy_app.py            # stage + deploy (assumes frontend built)
  python scripts/deploy_app.py --build    # also run npm build first
  python scripts/deploy_app.py --stage-only
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")
STAGE = REPO / "_bundle_stage"
APP = REPO / "app"


def run(args: list[str], **kw) -> str:
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=kw.get("timeout", 300)).decode()


def build_frontend() -> None:
    print("building frontend (internal npm proxy; do NOT pass --registry) ...")
    fe = APP / "frontend"
    run(["npm", "install"], timeout=600)  # cwd handled below
    subprocess.check_call(["npm", "run", "build"], cwd=str(fe))


def stage() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)

    # flat runtime files
    for f in ("app.py", "app.yml", "requirements.txt"):
        shutil.copy2(APP / f, STAGE / f)
    # app server package
    shutil.copytree(APP / "server", STAGE / "server")
    # built frontend (the app serves frontend/dist/)
    dist = APP / "frontend" / "dist"
    if not (dist / "index.html").exists():
        sys.exit("frontend not built -- run with --build or `npm run build` in app/frontend first")
    (STAGE / "frontend").mkdir()
    shutil.copytree(dist, STAGE / "frontend" / "dist")
    # shared code the app imports from the repo root
    for pkg in ("config", "lib", "agents"):
        shutil.copytree(REPO / pkg, STAGE / pkg, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    _inject_runtime_env(STAGE / "app.yml")

    n = sum(1 for _ in STAGE.rglob("*") if _.is_file())
    print(f"staged {n} files into {STAGE.relative_to(REPO)}/")


def _inject_runtime_env(app_yml: Path) -> None:
    """Append this build's LPR_* resource names into the STAGED app.yml only.

    The committed config defaults are the generic Demo Guild targets; a specific
    build workspace supplies its real catalog / VS / Lakebase names via the local
    environment (a gitignored .env). We write those
    into the staged app.yml so the deployed app reads them, without ever committing
    a workspace-specific identifier. LPR_PROFILE is local-CLI only (the app uses the
    SDK), so it is not injected.
    """
    inject = {k: v for k, v in os.environ.items()
              if k.startswith("LPR_") and k != "LPR_PROFILE" and v}
    if not inject:
        print("  no LPR_* env set -- app.yml left as committed (generic defaults)")
        return
    lines = ["", "  # injected at stage time from the local env (not committed):"]
    for k, v in sorted(inject.items()):
        lines.append(f"  - name: {k}")
        lines.append(f'    value: "{v}"')
    with open(app_yml, "a") as f:
        f.write("\n".join(lines) + "\n")
    print(f"  injected {len(inject)} LPR_* var(s) into staged app.yml: {', '.join(sorted(inject))}")


def workspace_src_path() -> str:
    if os.environ.get("LPR_APP_SRC_PATH"):
        return os.environ["LPR_APP_SRC_PATH"]
    me = json.loads(run(["databricks", "current-user", "me", "-p", PROFILE, "-o", "json"]))
    user = me.get("userName")
    return f"/Workspace/Users/{user}/{CONFIG.app_name}-src"


def deploy() -> None:
    src = workspace_src_path()
    print(f"importing {STAGE.relative_to(REPO)}/ -> {src}")
    # import-dir, not sync: `databricks sync` honors .gitignore and _bundle_stage/
    # is gitignored, so sync silently skips the tree. import-dir --overwrite always
    # pushes the current staged files.
    run(["databricks", "workspace", "import-dir", str(STAGE), src,
         "--overwrite", "-p", PROFILE], timeout=600)
    print(f"deploying app {CONFIG.app_name} ...")
    out = run(["databricks", "apps", "deploy", CONFIG.app_name,
               "--source-code-path", src, "-p", PROFILE], timeout=600)
    print(out.strip()[-500:])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="npm build the frontend first")
    ap.add_argument("--stage-only", action="store_true", help="stage but do not deploy")
    args = ap.parse_args()

    if args.build:
        build_frontend()
    stage()
    if args.stage_only:
        print("stage-only -- skipping deploy")
        return 0
    deploy()
    print(f"\ndone. app: https://{CONFIG.app_name}-<id>.aws.databricksapps.com")
    return 0


if __name__ == "__main__":
    sys.exit(main())
