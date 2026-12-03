"""teardown_genie.py — Delete the demo's Genie spaces (IDs from genie_spaces.json).

DRY-RUN by default; pass --confirm to delete. Genie space deletion is best-effort:
if the API rejects it, the script prints a manual-delete hint rather than failing.

Config (env-overridable defaults):
  DATABRICKS_PROFILE (default: fevm-serverless)

Usage:
  python teardown_genie.py            # dry run
  python teardown_genie.py --confirm  # delete Genie spaces
"""
from __future__ import annotations
import json
import os
import subprocess
import sys
from pathlib import Path

PROFILE     = os.environ.get("DATABRICKS_PROFILE", "fevm-serverless")
SPACES_JSON = Path(__file__).parent.parent / "genie_spaces.json"


def main() -> None:
    confirm = "--confirm" in sys.argv
    if not SPACES_JSON.exists():
        print(f"No genie_spaces.json at {SPACES_JSON} — nothing to do.")
        return

    spaces = json.loads(SPACES_JSON.read_text())
    print(f"Genie spaces to delete ({len(spaces)}):   Profile: {PROFILE}")
    for name, sid in spaces.items():
        print(f"  - {name}: {sid}")

    if not confirm:
        print("\n[dry-run] Re-run with --confirm to delete these Genie spaces.")
        return

    for name, sid in spaces.items():
        r = subprocess.run(
            ["databricks", "api", "delete", f"/api/2.0/genie/spaces/{sid}", "--profile", PROFILE],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode == 0:
            print(f"✓ deleted Genie space {name} ({sid})")
        else:
            print(f"⚠ could not delete {name} ({sid}) via API — delete it manually in the Genie UI.")
            print(f"   {(r.stderr or r.stdout).strip()[:160]}")


if __name__ == "__main__":
    main()
