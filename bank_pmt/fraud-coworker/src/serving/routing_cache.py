"""Active routing table cached per process (FR-9). The loader returns the whole table
(segment_code -> row) in one query; the clock is injectable so the TTL is testable.

A read at age < ttl serves the cached table; the first read at age >= ttl reloads. Segments
with no row use the fallback row (is_fallback_rule). A failed reload raises (no silent
default decision).

`start(refresh_s)` adds a background thread that reloads every refresh_s (below the ttl), so the
request path never waits on Lakebase while the thread keeps up: at low traffic each serving worker
otherwise found its table expired on most requests, and under load the reload held the lock while
every other request in the worker waited. If the thread fails or falls behind, the table ages past
the ttl and the request path reloads (and raises) exactly as before, so the 2 second bound holds.
"""
import threading
import time

from src.common import segments

TTL_S = 2.0
REFRESH_S = 1.0


class RoutingCache:
    def __init__(self, loader, ttl_s=TTL_S, clock=time.monotonic):
        self._loader, self._ttl, self._clock = loader, ttl_s, clock
        self._table, self._loaded_at = None, None
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def table(self):
        now = self._clock()
        if self._table is None or now - self._loaded_at >= self._ttl:
            with self._lock:
                now = self._clock()
                if self._table is None or now - self._loaded_at >= self._ttl:
                    self._table, self._loaded_at = self._loader(), now
        return self._table

    def get(self, segment_code):
        t = self.table()
        return t.get(segment_code) or t[segments.FALLBACK_CODE]

    def refresh(self):
        """One background reload. The query runs outside the lock; a failure keeps the current table,
        which the request path reloads itself once it reaches the ttl."""
        started = self._clock()
        try:
            table = self._loader()
        except Exception as e:  # noqa: BLE001  the request path owns the failure once the ttl passes
            print(f"routing refresh failed, request path reloads at the ttl: {e}")
            return False
        with self._lock:
            # The table is as fresh as the moment the query started.
            if self._loaded_at is None or started >= self._loaded_at:
                self._table, self._loaded_at = table, started
        return True

    def start(self, refresh_s=REFRESH_S):
        if refresh_s >= self._ttl:
            raise ValueError(f"refresh_s {refresh_s} must be below the ttl {self._ttl}")

        def loop():
            while not self._stop.wait(refresh_s):
                self.refresh()
        threading.Thread(target=loop, daemon=True, name="routing-refresh").start()

    def stop(self):
        self._stop.set()
