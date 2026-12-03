"""Per-analyst memory across sessions, on the kit's analyst_memory (coworker parity, 2026-11-13).

The coworker carries an analyst's own decisions from one session to the next: each approve and override appends one
`event` row for the acting analyst, tagged with the proposal's segments. When the analyst opens a proposal, `recall` reads
their earlier decisions on the same segments and returns one line, or None. It is grounded only in recorded rows: with no
prior decision on those segments, nothing renders. Never a score, never shown to anyone but the analyst.

Live: the kit's `fins_coworker.mechanics.memory` SQL runs on the app's own Lakebase pool, in schema `coworker`. The app's
Lakebase binding is CAN_CONNECT_AND_CREATE, so the app owns that schema; routing keeps its grants (the app SP still holds
SELECT only there). Mock and tests: `InProcessMemory`, the same append and load rules in this process.

Fail-soft is the kit's contract: a memory failure never breaks an approval, an override or a read.
"""

from __future__ import annotations

import re
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from collections.abc import Iterable
from typing import Any, Protocol

from fins_coworker.mechanics import memory as kit_memory

from .live.timing import logger

SCHEMA = "coworker"
EVENT = "event"
CONTENT_MAX = 500
RECALL_LABEL = "grounded in your recorded decisions on these segments"
_SEG_RE = re.compile(r"\[seg:([^\]]*)\]")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def scrub(text: str) -> str:
    """One bounded line: control characters dropped, whitespace folded, at most CONTENT_MAX characters."""
    flat = " ".join(_CTRL_RE.sub(" ", text or "").split())
    return flat[:CONTENT_MAX]


class AnalystMemory(Protocol):
    def append(self, analyst_id: str, kind: str, content: str, case_id: str | None = None) -> bool: ...

    def load(self, analyst_id: str, limit: int = 20) -> list[dict[str, Any]]: ...


class InProcessMemory:
    """The kit's rules in this process: a row identical to the analyst's last row (kind, content, case) is not appended
    again, and `load` is newest first. Rows live as long as the process."""

    def __init__(self) -> None:
        self._rows: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def append(self, analyst_id: str, kind: str, content: str, case_id: str | None = None) -> bool:
        if not analyst_id:
            return False
        content = scrub(content)
        with self._lock:
            rows = self._rows.setdefault(analyst_id, [])
            last = rows[-1] if rows else None
            if last and (last["kind"], last["content"], last["case_id"]) == (kind, content, case_id):
                return True
            rows.append({"seq": len(rows) + 1, "kind": kind, "content": content, "case_id": case_id, "ts": ""})
        return True

    def load(self, analyst_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            return list(reversed(self._rows.get(analyst_id, [])))[:limit]


class KitLakebaseMemory:
    """The kit's analyst_memory SQL on the app's Lakebase pool, in schema `coworker`. The DDL runs once, on first use."""

    def __init__(self, pool: Any):
        self._pool = pool
        self._ensured = False
        self._lock = threading.Lock()

    def _execute(self, sql: str, params: Iterable[Any] | None = None, fetch: bool = True) -> list[tuple[Any, ...]] | None:
        with self._pool.connection() as conn:
            with conn.transaction():
                conn.execute(f"SET LOCAL search_path TO {SCHEMA}")
                cur = conn.execute(sql, tuple(params) if params is not None else None)
                return cur.fetchall() if fetch else None

    def _ensure(self) -> None:
        if self._ensured:
            return
        with self._lock:
            if self._ensured:
                return
            try:
                with self._pool.connection() as conn:
                    with conn.transaction():
                        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
                        conn.execute(f"SET LOCAL search_path TO {SCHEMA}")
                        for stmt in kit_memory.ANALYST_MEMORY_DDL:
                            conn.execute(stmt)
            except Exception as e:  # noqa: BLE001  fail-soft: the kit calls below degrade to False / []
                logger.warning("analyst_memory DDL failed: %s", type(e).__name__)
            self._ensured = True

    def append(self, analyst_id: str, kind: str, content: str, case_id: str | None = None) -> bool:
        self._ensure()
        return kit_memory.append_analyst_memory(self._execute, analyst_id, kind, content, case_id=case_id, scrub=scrub)

    def load(self, analyst_id: str, limit: int = 20) -> list[dict[str, Any]]:
        self._ensure()
        return kit_memory.load_analyst_memory(self._execute, analyst_id, limit=limit)


_memory: AnalystMemory = InProcessMemory()


def shared_memory() -> AnalystMemory:
    return _memory


def set_memory(memory: AnalystMemory) -> None:
    global _memory
    _memory = memory


def _tag(segments: Iterable[str]) -> str:
    return "[seg:" + ",".join(sorted({s for s in segments if s})) + "]"


def record_decision(analyst_id: str, proposal_id: str, title: str, segments: Iterable[str], *,
                    override_reason: str | None = None, memory: AnalystMemory | None = None) -> bool:
    """One event row for the acting analyst: what they decided on which proposal, tagged with its segments. Fail-soft."""
    if override_reason is None:
        content = f"Approved {title} {_tag(segments)}"
    else:
        content = f"Overrode the agent on {title}: {override_reason} {_tag(segments)}"
    try:
        return (memory or _memory).append(analyst_id, EVENT, content, proposal_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("analyst_memory append failed: %s", type(e).__name__)
        return False


_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analyst-memory")
_pending: list[Future[bool]] = []


def later(fn: Any, *args: Any, **kwargs: Any) -> None:
    """Run fn on one background worker, in submit order, so a decision path never waits on memory (T1)."""
    _pending.append(_writer.submit(fn, *args, **kwargs))
    del _pending[:-50]


def record_decision_later(analyst_id: str, proposal_id: str, title: str, segments: Iterable[str], *,
                          override_reason: str | None = None) -> None:
    """`record_decision` via `later`."""
    later(record_decision, analyst_id, proposal_id, title, list(segments), override_reason=override_reason)


def drain(timeout: float = 5.0) -> None:
    """Wait for queued memory writes (tests, and before a recall that must see them)."""
    for f in list(_pending):
        f.result(timeout=timeout)
    _pending.clear()


def recall(analyst_id: str, proposal_id: str, segments: Iterable[str], *,
           memory: AnalystMemory | None = None) -> dict[str, Any] | None:
    """One line from this analyst's own earlier decisions on any of these segments, this proposal excluded; None when
    there are none. Prefers the override framing, the strongest "apply your judgment" signal."""
    wanted = {s for s in segments if s}
    if not analyst_id or not wanted:
        return None
    try:
        rows = (memory or _memory).load(analyst_id, limit=200)
    except Exception as e:  # noqa: BLE001
        logger.warning("analyst_memory load failed: %s", type(e).__name__)
        return None
    prior: dict[str, dict[str, Any]] = {}
    for row in rows:  # newest first: the first row per proposal is that proposal's latest decision
        if row.get("kind") != EVENT or not row.get("case_id") or row["case_id"] == proposal_id:
            continue
        m = _SEG_RE.search(row.get("content") or "")
        if not m or not wanted & set(m.group(1).split(",")):
            continue
        prior.setdefault(row["case_id"], row)
    if not prior:
        return None
    n = len(prior)
    overrides = sum(1 for r in prior.values() if (r.get("content") or "").startswith("Overrode"))
    plural = lambda k: "" if k == 1 else "s"  # noqa: E731
    if overrides:
        text = (f"You overrode the agent on {overrides} earlier proposal{plural(overrides)} for these segments. "
                "Weigh your past reasoning before you decide this one.")
    else:
        text = f"You decided {n} earlier proposal{plural(n)} for these segments."
    return {"recall": text, "decided": n, "overrides": overrides, "label": RECALL_LABEL}
