"""The durable per-person record of model tokens: `fraud_ops.ai_spend`, one append-only row per metered call (G9).

Writes. SpendWriter takes a row onto a queue and returns, so the request does not wait on the warehouse. A daemon
thread appends queued rows in batches, as the app service principal, after the response has gone. A batch that fails
is retried, then dropped with a log line. The enforcer has already counted those tokens, so the running budget is
unchanged; only the record after a restart is short by those rows.

Reads. restore_today reads one day's totals per person once, at startup, and seeds the enforcer from them. If the
table cannot be read the budget starts at zero and says so in SpendOut.persistence.

The table is in ops.sql and the app SP's grants are in gate2_grants.sql. Both are needed before the first call is metered.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from ..core._config import logger
from .budget import OperatorBudget, SpendRow

TABLE = "fraud_ops.ai_spend"
BATCH = 50
QUEUE_MAX = 10_000
ATTEMPTS = 3
_ROW = ("ARRAY<STRUCT<spend_id: STRING, event_at: STRING, usage_day: STRING, analyst: STRING, feature: STRING, "
        "endpoint: STRING, tokens: BIGINT, request_ref: STRING>>")
# The rows arrive as one JSON parameter and are read with from_json, as the audit writes are (uc.py). A serverless
# INSERT needs SELECT on the target as well as MODIFY (gate2_grants.sql).
INSERT_SQL = f"""
INSERT INTO {TABLE} (spend_id, `at`, `day`, analyst, feature, endpoint, tokens, request_ref)
SELECT r.spend_id, CAST(r.event_at AS TIMESTAMP), CAST(r.usage_day AS DATE), r.analyst, r.feature, r.endpoint, r.tokens, r.request_ref
FROM (SELECT inline(from_json(:rows_json, '{_ROW}'))) r
"""
TODAY_SQL = f"""
SELECT analyst, CAST(sum(tokens) AS BIGINT) AS tokens
FROM {TABLE}
WHERE `day` = CAST(:day AS DATE)
GROUP BY analyst
"""


class SpendWriter:
    """Appends SpendRows from a background thread. record() only enqueues; it never waits on the warehouse."""

    def __init__(self, session: Callable[[], Any], *, start: bool = True, backoff_s: float = 2.0):
        self._session = session
        self._queue: queue.Queue[SpendRow] = queue.Queue(maxsize=QUEUE_MAX)
        self._backoff = backoff_s
        self._lock = threading.Lock()
        self.written = 0
        self.dropped = 0
        if start:
            threading.Thread(target=self._run, name="ai-spend-writer", daemon=True).start()

    def record(self, row: SpendRow) -> None:
        try:
            self._queue.put_nowait(row)
        except queue.Full:
            with self._lock:
                self.dropped += 1
            logger.warning("ai spend queue is full: a row was not queued")

    def _run(self) -> None:
        while True:
            self.drain_batch(block=True)

    def drain_batch(self, block: bool = False) -> int:
        """Write up to BATCH queued rows in one statement. Returns how many rows were taken off the queue."""
        try:
            first = self._queue.get(block=block)
        except queue.Empty:
            return 0
        batch = [first]
        while len(batch) < BATCH:
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        try:
            self._write(batch)
        finally:
            for _ in batch:
                self._queue.task_done()
        return len(batch)

    def pending(self) -> int:
        """Rows queued and not yet written or dropped."""
        return self._queue.qsize()

    def flush(self) -> None:
        """Wait until every queued row has been written or dropped. For tests and a clean shutdown."""
        self._queue.join()

    def _write(self, batch: list[SpendRow]) -> None:
        payload = json.dumps([{"spend_id": uuid.uuid4().hex, "event_at": r.at, "usage_day": r.day, "analyst": r.analyst,
                               "feature": r.feature, "endpoint": r.endpoint, "tokens": r.tokens, "request_ref": r.ref}
                              for r in batch])
        for attempt in range(1, ATTEMPTS + 1):
            try:
                self._session().query("ai_spend_insert", INSERT_SQL, rows_json=payload)
            except Exception as e:  # the warehouse, a timeout, a table that is not there yet
                logger.warning("ai spend write %d of %d failed: %s", attempt, ATTEMPTS, type(e).__name__)
                if attempt < ATTEMPTS:
                    time.sleep(self._backoff * attempt)
                continue
            with self._lock:
                self.written += len(batch)
            return
        with self._lock:
            self.dropped += len(batch)
        logger.error("ai spend: %d rows not written after %d attempts; the budget still counts them", len(batch), ATTEMPTS)


def restore_today(budget: OperatorBudget, session: Any, day: str) -> int:
    """Seed the enforcer from today's stored rows. A read failure leaves it at zero and says so."""
    try:
        rows = session.query("ai_spend_today", TODAY_SQL, day=day)
    except Exception as e:  # the table is missing, the warehouse is down
        logger.warning("ai spend: today's rows not read at start (%s); the budget starts at zero", type(e).__name__)
        budget.persistence = "not restored at start (fraud_ops.ai_spend unreadable): in process only"
        return 0
    n = budget.restore(day, [(r["analyst"], int(r["tokens"] or 0)) for r in rows])
    # Read at app start: an empty day says so plainly rather than "0 people restored", which reads as a failure.
    budget.persistence = (f"fraud_ops.ai_spend: {len(rows)} people's use for {day} restored when the app started"
                          if rows else f"fraud_ops.ai_spend: no AI use yet on {day} when the app started")
    return n


def attach(budget: OperatorBudget, warehouse: Any) -> None:
    """Live mode: start the writer and seed today's budget. The warehouse reads and writes run as the app SP."""
    budget.writer = SpendWriter(warehouse.as_app)
    restore_today(budget, warehouse.as_app(), budget.today())
