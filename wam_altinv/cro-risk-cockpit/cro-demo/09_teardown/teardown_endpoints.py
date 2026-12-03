"""teardown_endpoints.py — Delete the demo's serving + Vector Search endpoints.

Removes the endpoints the setup/register scripts create, so teardown leaves no
orphans. DRY-RUN by default; pass --confirm to actually delete (irreversible).

Deletes:
  - Model serving endpoints: global-risk-cockpit-mc, global-risk-cockpit-risk-engine
  - Vector Search endpoint:  grc-vs-endpoint
Leaves shared foundation-model endpoints (e.g. databricks-meta-llama-*) alone.

Config (env-overridable defaults):
  SERVING_ENDPOINTS   (comma-sep; default: global-risk-cockpit-mc,global-risk-cockpit-risk-engine)
  VS_ENDPOINTS        (comma-sep; default: grc-vs-endpoint)
  DATABRICKS_PROFILE  (default: fevm-serverless)

Usage:
  python teardown_endpoints.py            # dry run
  python teardown_endpoints.py --confirm  # delete endpoints
"""
from __future__ import annotations
import os
import subprocess
import sys

PROFILE = os.environ.get("DATABRICKS_PROFILE", "fevm-serverless")
SERVING = [e.strip() for e in os.environ.get(
    "SERVING_ENDPOINTS",
    "global-risk-cockpit-mc,global-risk-cockpit-risk-engine",
).split(",") if e.strip()]
VS = [e.strip() for e in os.environ.get("VS_ENDPOINTS", "grc-vs-endpoint").split(",") if e.strip()]


def _api(method: str, path: str) -> tuple[int, str]:
    r = subprocess.run(
        ["databricks", "api", method, path, "--profile", PROFILE],
        capture_output=True, text=True, timeout=120,
    )
    return r.returncode, (r.stdout or r.stderr).strip()


def main() -> None:
    confirm = "--confirm" in sys.argv
    print(f"Profile: {PROFILE}\n")
    print("Model serving endpoints to delete:")
    for e in SERVING:
        print(f"  - {e}")
    print("Vector Search endpoints to delete:")
    for e in VS:
        print(f"  - {e}")

    if not confirm:
        print("\n[dry-run] Re-run with --confirm to delete the above (IRREVERSIBLE).")
        return

    for e in SERVING:
        rc, msg = _api("delete", f"/api/2.0/serving-endpoints/{e}")
        print(("✓ deleted serving endpoint " if rc == 0 else "⚠ serving endpoint ") + f"{e}: {msg[:140]}")
    for e in VS:
        rc, msg = _api("delete", f"/api/2.0/vector-search/endpoints/{e}")
        print(("✓ deleted VS endpoint " if rc == 0 else "⚠ VS endpoint ") + f"{e}: {msg[:140]}")


if __name__ == "__main__":
    main()
