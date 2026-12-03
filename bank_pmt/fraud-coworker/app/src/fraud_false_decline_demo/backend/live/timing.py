"""Step timings for the approve path. Dependency-free on purpose: the gate jobs import live/* on a job cluster without
the app's server stack (fastapi, dotenv, pydantic_settings), so this module must never import backend.core
(certify 11/06; tests/test_gate_imports.py)."""

from __future__ import annotations

import logging
import time
from collections.abc import Generator
from contextlib import contextmanager

# The app logger by name (core/_config.py: logging.getLogger(app_name); test_gate_imports pins the two together). In the
# app, configure_app_logging gives it the stderr handler, so these lines reach `databricks apps logs`.
logger = logging.getLogger("fraud-false-decline-demo")


@contextmanager
def elapsed(step: str, subject: str = "") -> Generator[None]:
    """One INFO line with a step's elapsed milliseconds, however the step ends (the approve path's timing)."""
    started = time.perf_counter()
    try:
        yield
    finally:
        logger.info("%s%s: %.0f ms", step, f" {subject}" if subject else "", (time.perf_counter() - started) * 1000)
