"""Install the shared production agent framework wheel from UC, then start the investigation app.

Mirrors demo/boot.py (onboarding). The investigation app needs afc_agent_framework (for
mlflow_tracing) and databricks_langchain; it does NOT need the KYC or risk wheels.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

catalog = os.environ.get("DEMO_CATALOG", os.environ.get("CATALOG", "")).strip()
if not catalog:
    raise SystemExit("boot: DEMO_CATALOG env var is required")
volume = f"/Volumes/{catalog}/gold/artifacts"

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
available = [e.path for e in w.files.list_directory_contents(volume) if e.path.endswith(".whl")]
framework = sorted(p for p in available if p.rsplit("/", 1)[-1].startswith("afc_agent_framework"))
if not framework:
    raise SystemExit(f"boot: no afc_agent_framework wheel in {volume}; run the demo setup first")
with tempfile.TemporaryDirectory() as d:
    wheel = framework[-1]
    local = os.path.join(d, wheel.rsplit("/", 1)[-1])
    with open(local, "wb") as fh:
        fh.write(w.files.download(wheel).contents.read())
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall", local],
                   check=True)

os.execvp("uvicorn", ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"])
