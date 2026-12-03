"""Intake-app boot shim: install the shared agent_framework wheel, then exec uvicorn.

The app's source is the KYC module, so `kyc` is importable but the shared `agent_framework` package
(in `libs/`) is not shipped in this tree. The KYC setup task builds that wheel and publishes it to a UC
Volume in the deploying bank's OWN catalog — `${CATALOG}.${KYC_SCHEMA}.artifacts`. We fetch it here at
boot via the Files API (Databricks Apps do NOT FUSE-mount /Volumes at runtime, so a plain
`pip install /Volumes/...` can't work; the SDK download is the supported path) using the app service
principal's injected credentials, pip-install it, then hand off to uvicorn.

Why boot-time, not requirements.txt: a requirements.txt wheel path must be a literal string (no env/var
interpolation), but the catalog name differs per deployment (afc_suite_dev_<user> vs the bank's catalog),
so the path is only knowable at runtime from $CATALOG. Publishing into the bank's own catalog (not a
separate hardcoded one) keeps the suite portable — no CREATE CATALOG (fails on default-storage
metastores) and no deploy-time Volume binding (which would deadlock: the app can't bind a volume the
setup task hasn't created yet).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

_PKG = "afc_agent_framework"


def _fail(msg: str) -> "NoReturn":  # noqa: F821 — fail LOUD, never boot half-configured
    raise SystemExit(f"boot: {msg}")


catalog = os.environ.get("CATALOG", "").strip()
kyc_schema = os.environ.get("KYC_SCHEMA", "gold").strip()
if not catalog:
    _fail("CATALOG env var not set — cannot locate the agent_framework wheel volume")

vol_dir = f"/Volumes/{catalog}/{kyc_schema}/artifacts"

from databricks.sdk import WorkspaceClient  # installed via requirements.txt before this runs

w = WorkspaceClient()  # picks up the app SP's injected DATABRICKS_CLIENT_ID/SECRET

# The wheel filename is stable (version pinned in libs/pyproject.toml); find it in the volume rather
# than hardcode, so a version bump needs no edit here. Fail loud if the setup task hasn't published it.
wheels = [e.path for e in w.files.list_directory_contents(vol_dir)
          if e.path.rsplit("/", 1)[-1].startswith(_PKG) and e.path.endswith(".whl")]
if not wheels:
    _fail(f"no {_PKG} wheel in {vol_dir} — run the KYC setup task (afc_kyc_batch) before starting the app")
wheel_path = sorted(wheels)[-1]

with tempfile.TemporaryDirectory() as tmp:
    local = os.path.join(tmp, wheel_path.rsplit("/", 1)[-1])
    with open(local, "wb") as fh:
        fh.write(w.files.download(wheel_path).contents.read())
    # --no-deps: agent_framework's runtime deps are already pinned + installed via requirements.txt;
    # we only need to drop the pure-Python package onto the path.
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", local], check=True)

# hand off to the server (replace this process so signals/lifecycle go straight to uvicorn)
os.execvp("uvicorn", ["uvicorn", "kyc.app.main:app", "--host", "0.0.0.0", "--port", "8000"])
