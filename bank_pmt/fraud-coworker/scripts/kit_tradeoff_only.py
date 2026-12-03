"""certify.sh's reading of a failed kit_live run: accepted only when the failure is exactly the recorded T1 trade-off.

On this workspace the kit's static.manifest check fails whenever gate.t1.real does (the manifest's result is then
failed), so a certified deploy has kit level none with that one cause. Any other failed static check (clean-tree,
docs, kit-lock and the rest) or any other failed manifest requirement is a real failure.
Usage: scripts/kit_tradeoff_only.py <evidence dir>; exit 0 accepted, 1 not.
"""
import json
import re
import sys
from pathlib import Path

TRADEOFF_STATIC = {"static.manifest"}
TRADEOFF_REQUIREMENTS = {"gate.t1.real"}


def failed_static(readme: str) -> set[str]:
    m = re.search(r"^- Failed checks: (.+)$", readme, re.M)
    return set(re.findall(r"`([^`]+)`", m.group(1))) if m else set()


def failed_requirements(manifest: dict) -> set[str]:
    return {k for k, c in manifest["checks"].items() if c.get("result") != "passed"}


def verdict(readme: str, manifest: dict) -> tuple[bool, str]:
    static, reqs = failed_static(readme), failed_requirements(manifest)
    ok = static == TRADEOFF_STATIC and reqs == TRADEOFF_REQUIREMENTS
    return ok, f"failed static {sorted(static)}, failed requirements {sorted(reqs)}"


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    d = Path(argv[1])
    manifests = sorted(d.glob("manifest-*.json"))
    if not (d / "README.md").is_file() or len(manifests) != 1:
        print(f"KIT not accepted: no README.md and one manifest in {d}")
        return 1
    ok, detail = verdict((d / "README.md").read_text(), json.loads(manifests[0].read_text()))
    print(f"KIT {'accepted (T1 trade-off only)' if ok else 'not accepted'}: {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
