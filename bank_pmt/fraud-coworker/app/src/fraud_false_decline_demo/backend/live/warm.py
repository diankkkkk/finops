"""Wake on arrival (2026-11-06): the first request of a page wakes the two cold dependencies in parallel, before the page's
data queries queue behind them. The request returns at once; the wakes run on a background thread and never fail anything.
One process runs at most one wake at a time, and a wake that started in the last WAKE_WINDOW_S seconds is not repeated.

The wake also keeps its stage state for the UI (GET /api/warm, a read that never starts a wake): "compute" is the SQL
warehouse, "data" is the Lakebase project, and "desk" is the page's own data, which the server never completes (the UI does,
when its first data lands). `cold` is set when the warehouse statement is still running after SLOW_S seconds. `epoch` names the wake: it rises by one each
time a wake starts (0 before any), so a request that joins the wake in flight or in its window answers that wake's epoch, and
the page follows the epoch its own POST returned (lib/wake.ts).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from .timing import logger

WAKE_WINDOW_S = 60.0
STAGES = ("compute", "data", "desk")
PENDING, ACTIVE, DONE, FAILED = "pending", "active", "done", "failed"


class Waker:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 spawn: Callable[[Callable[[], None]], None] | None = None):
        self._clock = clock
        self._spawn = spawn or (lambda run: threading.Thread(target=run, name="wake-on-arrival", daemon=True).start())
        self._lock = threading.Lock()
        self._inflight = False
        self._last: float | None = None
        self._started_at: str | None = None
        self._epoch = 0
        self._cold = False
        self._stages: dict[str, dict[str, Any]] = {k: {"state": PENDING, "ms": None} for k in STAGES}

    def request(self, wakes: Mapping[str, Callable[[], object]], force: bool = False) -> bool:
        """Start the wakes (keyed by stage: "compute", "data") unless one is in flight or ran in the window (force, an
        explicit retry, skips the window only). True when this call started one. The stages go active here, so a status read
        right after the POST already shows them."""
        with self._lock:
            now = self._clock()
            if self._inflight or (not force and self._last is not None and now - self._last < WAKE_WINDOW_S):
                return False
            self._inflight, self._last = True, now
            self._epoch += 1
            self._started_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            self._cold = False
            # A stage with nothing to wake (no callable, e.g. no routing store) is already done: nothing is owed to the UI.
            for key in STAGES:
                state = ACTIVE if key == "desk" or key in wakes else DONE
                self._stages[key] = {"state": state, "ms": None}
        try:
            self._spawn(lambda: self._run(dict(wakes)))
        except Exception as e:  # noqa: BLE001  a thread that cannot start must not hold the wake in flight forever
            with self._lock:
                self._inflight, self._last = False, None
                for key, stage in self._stages.items():
                    if stage["state"] == ACTIVE:
                        self._stages[key] = {"state": FAILED, "ms": None}
            logger.warning("wake could not start: %s", type(e).__name__)
            return False
        return True

    def mark_cold(self) -> None:
        """The warehouse statement is still running after SLOW_S seconds: this wake found the warehouse stopped."""
        with self._lock:
            self._cold = True

    def status(self) -> dict[str, Any]:
        """A snapshot of the current wake. A read: it never starts a wake."""
        with self._lock:
            return {"epoch": self._epoch, "started_at": self._started_at, "cold": self._cold,
                    "stages": [{"key": k, "state": self._stages[k]["state"], "ms": self._stages[k]["ms"]} for k in STAGES]}

    def _run(self, wakes: dict[str, Callable[[], object]]) -> None:
        durations: dict[str, str] = {}

        def finish(key: str, state: str, ms: int | None) -> None:
            with self._lock:
                self._stages[key] = {"state": state, "ms": ms}

        def one(name: str, wake: Callable[[], object]) -> None:
            started = time.perf_counter()
            try:
                wake()
            except Exception as e:  # noqa: BLE001  a cold dependency failing must never surface: log the class, go on
                finish(name, FAILED, None)
                durations[name] = "failed"
                logger.warning("wake %s failed: %s", name, type(e).__name__)
            else:
                ms = round((time.perf_counter() - started) * 1000)
                finish(name, DONE, ms)
                durations[name] = f"{ms} ms"

        try:
            threads = [threading.Thread(target=one, args=(n, w), daemon=True) for n, w in wakes.items()]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            logger.info("wake on arrival: %s", ", ".join(f"{n} {d}" for n, d in durations.items()) or "nothing to wake")
        finally:
            with self._lock:
                self._inflight = False
                if "desk" in self._stages and self._stages["desk"]["state"] == PENDING:
                    self._stages["desk"]["state"] = ACTIVE


WAKER = Waker()
