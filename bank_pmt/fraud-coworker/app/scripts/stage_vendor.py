"""Stage the vendored fins-coworker-kit wheel into the apx build output. Run after every `apx build`.

The app wheel depends on `fins-coworker-kit`, which is not on PyPI. The Apps runtime installs
`.build/requirements.txt` with pip, so the kit wheel is copied next to the app wheel and listed
first. Before anything is copied, the wheel's SHA-256 must equal `vendor/fins-coworker-kit.lock.json`.
A mismatch exits non-zero and leaves the build output unchanged (FR-10).

    apx build && uv run python scripts/stage_vendor.py        # from app/
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
VENDOR = APP_DIR / "vendor"
LOCK = VENDOR / "fins-coworker-kit.lock.json"


class VendorHashMismatch(RuntimeError):
    pass


def verify(vendor: Path = VENDOR, lock_path: Path | None = None) -> Path:
    """The pinned wheel, once its SHA-256 matches the lockfile. Raises on a missing or tampered wheel."""
    lock = json.loads((lock_path or vendor / LOCK.name).read_text())
    wheel = vendor / lock["wheel_filename"]
    if not wheel.is_file():
        raise VendorHashMismatch(f"{wheel.name} is missing from {vendor}")
    actual = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if actual != lock["sha256"] or actual != lock["wheel_sha256"]:
        raise VendorHashMismatch(f"{wheel.name} sha256 {actual} does not match the lockfile {lock['sha256']}")
    return wheel


def stage(build: Path = APP_DIR / ".build", vendor: Path = VENDOR) -> Path:
    wheel = verify(vendor)
    reqs = build / "requirements.txt"
    if not reqs.is_file():
        raise FileNotFoundError(f"{reqs} not found; run `apx build` first")
    shutil.copy2(wheel, build / wheel.name)
    lines = [ln for ln in reqs.read_text().splitlines() if ln.strip() and "fins_coworker_kit" not in ln]
    reqs.write_text("\n".join([f"./{wheel.name}", *lines]) + "\n")
    return build / wheel.name


def main() -> int:
    try:
        staged = stage()
    except (VendorHashMismatch, FileNotFoundError) as e:
        print(f"stage_vendor: {e}", file=sys.stderr)
        return 1
    print(f"stage_vendor: staged {staged.name} (sha256 verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
