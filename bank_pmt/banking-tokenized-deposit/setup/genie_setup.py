#!/usr/bin/env python3
"""Create the Atlas Genie space if absent (idempotent); print its space_id.

Finds a space by title; if none exists, creates it from `genie/serialized_space.json`
over ${WAREHOUSE_ID}. Safe to re-run (returns the existing id). Capture the printed id
into the app env as GENIE_SPACE_ID — the app also works without it (Foundation Model
fallback), so this step never blocks the demo.

    python setup/genie_setup.py

Env: DATABRICKS_CONFIG_PROFILE, WAREHOUSE_ID, GENIE_SPACE_TITLE, GENIE_SPACE_DESC.
"""
import json
import os
import subprocess
import sys
import tempfile

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
TITLE = os.environ.get("GENIE_SPACE_TITLE", "Atlas Tokenized Banking Intelligence")
DESC = os.environ.get("GENIE_SPACE_DESC",
                      "Cross-rail banking intelligence for Atlas Global Bank — tokenized "
                      "deposits + traditional rails. Synthetic demo data.")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SER = os.path.join(ROOT, "genie", "serialized_space.json")


def cli(*args, check=True):
    return subprocess.run(["databricks", *args, "-p", PROFILE],
                          capture_output=True, text=True, check=check)


def find_by_title():
    """Return the space_id of a live (non-trashed) space matching our title, or None.
    The API appends a timestamp to duplicate titles, so match exact OR that prefix."""
    out = cli("genie", "list-spaces", "-o", "json").stdout or "{}"
    for s in (json.loads(out).get("spaces") or []):
        t = s.get("title") or ""
        if t == TITLE or t.startswith(TITLE + " "):
            return s.get("space_id")
    return None


def main():
    existing = find_by_title()
    if existing:
        print(existing)
        return
    body = {"warehouse_id": WID, "serialized_space": open(SER).read(),
            "title": TITLE, "description": DESC}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(body, f)
        path = f.name
    r = cli("api", "post", "/api/2.0/genie/spaces", "--json", f"@{path}")
    print(json.loads(r.stdout).get("space_id", ""))


if __name__ == "__main__":
    main()
