"""`databricks bundle validate` for the bundle tests. The live target (`disputes`) must validate. The retiring `demo`
target (fevm-fraud-false-decline-demo, expires 2026-11-18) is skipped, with the reason, only when its CLI login has
expired; any other failure on it still fails (Demo PRD Rev 3: the demo runs on fevm-disputes-demo)."""

import re
import subprocess

AUTH_EXPIRED = re.compile(r"invalid_grant|Refresh token is invalid|cannot get access token|databricks auth login", re.I)
RETIRING = {"demo"}


def validate(root, target, profile):
    """(ok, output, skipped_reason). skipped_reason is set only for a retiring target whose login has expired."""
    proc = subprocess.run(["databricks", "bundle", "validate", "-t", target, "-p", profile],
                          cwd=root, capture_output=True, text=True, timeout=120)
    out = proc.stdout + proc.stderr
    if proc.returncode != 0 and target in RETIRING and AUTH_EXPIRED.search(out):
        return True, out, f"{target}: CLI login for profile {profile} expired (run `databricks auth login -p {profile}`)"
    return proc.returncode == 0, out, None
