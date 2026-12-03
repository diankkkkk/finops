"""upload_notebooks.py — Upload demo notebooks to the Databricks workspace.

Pushes every `.sql` / `.py` / `.ipynb` file under `notebooks/` to the workspace
as a real Databricks notebook (not a raw file). Required for demo notebooks
to be runnable in the workspace UI.

Idempotent: --overwrite is set; re-running refreshes the workspace copy.

Usage:
  python upload_notebooks.py
"""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path

PROFILE          = "fevm-suresh"
WORKSPACE_USER   = "suresh.sethuramaswamy@databricks.com"
WORKSPACE_BASE   = f"/Workspace/Users/{WORKSPACE_USER}/global-risk-cockpit"
LOCAL_NOTEBOOKS  = Path(__file__).parent.parent / "05_notebooks"

LANGUAGE_MAP = {
    ".sql":   "SQL",
    ".py":    "PYTHON",
    ".scala": "SCALA",
    ".r":     "R",
    ".ipynb": None,    # Jupyter — handled via JUPYTER format
}


def upload(local_path: Path) -> None:
    rel = local_path.relative_to(LOCAL_NOTEBOOKS)
    workspace_path = f"{WORKSPACE_BASE}/notebooks/{rel.with_suffix('')}"
    ext = local_path.suffix.lower()

    if ext == ".ipynb":
        fmt, lang = "JUPYTER", None
    elif ext in LANGUAGE_MAP:
        fmt, lang = "SOURCE", LANGUAGE_MAP[ext]
    else:
        print(f"  ⚠ skipping {rel} (unknown extension)")
        return

    args = [
        "databricks", "workspace", "import", workspace_path,
        "--file", str(local_path),
        "--format", fmt,
        "--overwrite",
        "--profile", PROFILE,
    ]
    if lang:
        args.extend(["--language", lang])

    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ✗ {rel}: {r.stderr.strip()[:200]}")
    else:
        print(f"  ✓ {rel} → {workspace_path}")


def main() -> None:
    if not LOCAL_NOTEBOOKS.exists():
        print(f"No notebooks/ directory at {LOCAL_NOTEBOOKS}")
        sys.exit(0)

    # Ensure parent folder exists in workspace
    subprocess.run(
        ["databricks", "workspace", "mkdirs",
         f"{WORKSPACE_BASE}/notebooks", "--profile", PROFILE],
        capture_output=True, text=True,
    )

    files = sorted([
        p for p in LOCAL_NOTEBOOKS.rglob("*")
        if p.is_file() and p.suffix.lower() in LANGUAGE_MAP
    ])
    if not files:
        print(f"No notebook files found under {LOCAL_NOTEBOOKS}/")
        return

    print(f"Uploading {len(files)} notebook(s) to {WORKSPACE_BASE}/notebooks/")
    for f in files:
        upload(f)
    print("Done.")


if __name__ == "__main__":
    main()
