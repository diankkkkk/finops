"""Install the shared production agent framework from UC, then start onboarding."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

catalog = os.environ.get("CATALOG", "").strip()
if not catalog:
    raise SystemExit("boot: CATALOG env var is required")
# The shared wheels live in the gold `artifacts` volume. In single-schema mode the demo owns one
# physical schema, so that volume is folded in as `<DEMO_SCHEMA>.gold_artifacts`. Resolved inline
# here because this runs BEFORE the agent_framework wheel (which holds the resolver) is installed.
_schema_mode = (os.environ.get("SCHEMA_MODE") or "multi").strip() or "multi"
if _schema_mode == "single":
    _demo_schema = (os.environ.get("DEMO_SCHEMA") or "").strip()
    if not _demo_schema:
        raise SystemExit("boot: SCHEMA_MODE=single requires DEMO_SCHEMA")
    volume = f"/Volumes/{catalog}/{_demo_schema}/gold_artifacts"
else:
    volume = f"/Volumes/{catalog}/gold/artifacts"

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
available = [entry.path for entry in w.files.list_directory_contents(volume) if entry.path.endswith(".whl")]
wheel_groups = {
    prefix: sorted(path for path in available if path.rsplit("/", 1)[-1].startswith(prefix))
    for prefix in ("afc_agent_framework", "afc_kyc", "afc_risk_engine")
}
missing = [prefix for prefix, paths in wheel_groups.items() if not paths]
if missing:
    raise SystemExit(f"boot: missing production wheels {missing} in {volume}; run afc_demo_setup")
with tempfile.TemporaryDirectory() as directory:
    locals_to_install = []
    for paths in wheel_groups.values():
        wheel = paths[-1]
        local = os.path.join(directory, wheel.rsplit("/", 1)[-1])
        with open(local, "wb") as handle:
            handle.write(w.files.download(wheel).contents.read())
        locals_to_install.append(local)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall", *locals_to_install],
        check=True,
    )

os.execvp("uvicorn", ["uvicorn", "onboarding.api:app", "--host", "0.0.0.0", "--port", "8000"])
