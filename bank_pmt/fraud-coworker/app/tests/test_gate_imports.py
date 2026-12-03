"""The gate jobs (src/gates/t5_attempt.py, t5_kit.py, runs_isolation.py) import the live modules on a job cluster that has
no app server stack. If a live module reaches backend.core, the gates die on import before they test anything
(certify 11/06: ModuleNotFoundError dotenv, then every T5 refusal layer missing). Import them with that stack blocked."""

import subprocess
import sys

GATE_IMPORTED = (
    "fraud_false_decline_demo.backend.live.governance",
    "fraud_false_decline_demo.backend.live.approval_state",
    "fraud_false_decline_demo.backend.live.timing",
    "fraud_false_decline_demo.backend.live.warm",
    "fraud_false_decline_demo.backend.live.lakebase",
    "fraud_false_decline_demo.backend.live.warehouse",
)
SERVER_STACK = ("fastapi", "dotenv", "pydantic_settings")


def test_the_gate_imported_live_modules_load_without_the_app_server_stack():
    blocked = "".join(f"sys.modules[{m!r}] = None\n" for m in SERVER_STACK)
    imports = "".join(f"import {m}\n" for m in GATE_IMPORTED)
    probe = subprocess.run([sys.executable, "-c", f"import sys\n{blocked}{imports}"], capture_output=True, text=True)
    assert probe.returncode == 0, probe.stderr[-2000:]


def test_the_timing_logger_is_the_app_logger():
    from fraud_false_decline_demo._metadata import app_name
    from fraud_false_decline_demo.backend.live import timing

    assert timing.logger.name == app_name
