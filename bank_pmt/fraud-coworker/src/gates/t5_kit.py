"""The app's governance code, importable from a bundle job (T5 broker leg).

gate_t5 drives `apply_routing_change` through the same `governance.py` the app serves (Design, T5 real run),
so a job imports the app package straight from the synced bundle files:

- the vendored fins-coworker-kit wheel goes on sys.path only after its SHA-256 matches the lockfile (the wheel
  is pure Python with no runtime dependencies, so it imports from the zip);
- the app package is mounted without running its `__init__`, which imports a build-generated `_version.py`
  that is gitignored and so never synced.

Only governance.py and uc.py are loaded: the broker, its attestor and authorizer, and the proposal ledger SQL.
The RUNS gate also loads run_record and run_quorum (load_live).
"""
import hashlib
import importlib
import json
import sys
import types
from pathlib import Path

PACKAGE = "fraud_false_decline_demo"


class KitHashMismatch(SystemExit):
    pass


def wheel_path(root):
    vendor = Path(root) / "app" / "vendor"
    lock = json.loads((vendor / "fins-coworker-kit.lock.json").read_text())
    wheel = vendor / lock["wheel_filename"]
    actual = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if actual != lock["sha256"] or actual != lock["wheel_sha256"]:
        raise KitHashMismatch(f"{wheel.name} sha256 {actual} does not match the lockfile {lock['sha256']}")
    return wheel


def load(root):
    """(governance, uc) modules of the app package, with the pinned kit."""
    wheel = str(wheel_path(root))
    if wheel not in sys.path:
        sys.path.insert(0, wheel)
    pkg_dir = Path(root) / "app" / "src" / PACKAGE
    if PACKAGE not in sys.modules:
        pkg = types.ModuleType(PACKAGE)
        pkg.__path__ = [str(pkg_dir)]
        sys.modules[PACKAGE] = pkg
    governance = importlib.import_module(f"{PACKAGE}.backend.live.governance")
    _warehouse_or_stub()
    uc = importlib.import_module(f"{PACKAGE}.backend.live.uc")
    return governance, uc


def load_live(root, *names):
    """Modules of the app's live package beyond governance and uc (the RUNS gate: run_record, run_quorum), with the pinned
    kit. Each imports only the kit, the standard library and its live siblings, never the FastAPI app."""
    load(root)
    return tuple(importlib.import_module(f"{PACKAGE}.backend.live.{n}") for n in names)


def _warehouse_or_stub():
    """uc.py imports `Session` from warehouse.py for its type only, and warehouse.py pulls in the FastAPI app.
    A job has no FastAPI, so it gets a stub module; the ledger is handed a Session-shaped object either way."""
    name = f"{PACKAGE}.backend.live.warehouse"
    try:
        importlib.import_module(name)
    except ImportError:
        stub = types.ModuleType(name)
        stub.Session = object
        sys.modules[name] = stub
