"""teardown_models.py — Delete the demo's UC registered models + Vector Search index.

Removes the ML assets the register/setup scripts create. DRY-RUN by default;
pass --confirm to actually delete (irreversible).

Config (env-overridable defaults):
  CATALOG            (default: serverless_stable_suresh_catalog)
  SCHEMA             (default: global_risk_cockpit — where the register_* scripts publish)
  DATABRICKS_PROFILE (default: fevm-serverless)

Usage:
  python teardown_models.py            # dry run
  python teardown_models.py --confirm  # delete models + VS index
"""
from __future__ import annotations
import os
import subprocess
import sys

CATALOG = os.environ.get("CATALOG", "serverless_stable_suresh_catalog")
SCHEMA  = os.environ.get("SCHEMA", "global_risk_cockpit")
PROFILE = os.environ.get("DATABRICKS_PROFILE", "fevm-serverless")
FQN     = f"{CATALOG}.{SCHEMA}"

MODELS     = ["monte_carlo_risk_model", "ccar_projection_model", "risk_engine"]
VS_INDEXES = ["op_loss_events_idx"]


def _api(method: str, path: str) -> tuple[int, str]:
    r = subprocess.run(
        ["databricks", "api", method, path, "--profile", PROFILE],
        capture_output=True, text=True, timeout=120,
    )
    return r.returncode, (r.stdout or r.stderr).strip()


def main() -> None:
    confirm = "--confirm" in sys.argv
    print(f"Target schema : {FQN}")
    print(f"Profile       : {PROFILE}\n")
    print("UC registered models to delete:")
    for m in MODELS:
        print(f"  - {FQN}.{m}")
    print("Vector Search indexes to delete:")
    for i in VS_INDEXES:
        print(f"  - {FQN}.{i}")

    if not confirm:
        print("\n[dry-run] Re-run with --confirm to delete the above (IRREVERSIBLE).")
        return

    for m in MODELS:
        rc, msg = _api("delete", f"/api/2.1/unity-catalog/models/{FQN}.{m}")
        print(("✓ deleted model " if rc == 0 else "⚠ model ") + f"{m}: {msg[:140]}")
    for i in VS_INDEXES:
        rc, msg = _api("delete", f"/api/2.0/vector-search/indexes/{FQN}.{i}")
        print(("✓ deleted index " if rc == 0 else "⚠ index ") + f"{i}: {msg[:140]}")


if __name__ == "__main__":
    main()
