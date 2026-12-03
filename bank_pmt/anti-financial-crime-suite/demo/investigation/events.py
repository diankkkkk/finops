"""Run events and the replayable in-process event store for the investigation scene.

Adapted from onboarding/events.py. Presentation state, not the audit record (MLflow + the governed
tables are the audit record). Backend tasks outlive SSE connections, so navigating away cannot cancel a
running investigation. Keyed by ``case_id`` — one case is one investigation is one traced session.

The investigation adds one thing onboarding does not have: a run can PAUSE at a human gate. A gate event
(kind="gate", status="awaiting") is emitted and the run parks until ``resume_gate`` is called with the
human's decision; the store carries the pending gate so the API can resume the graph.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class RunEvent:
    case_id: str
    session_id: str
    kind: str                 # step | finding | gate | decision | run | evidence
    status: str               # running | completed | failed | awaiting | resumed
    title: str
    summary: str
    sequence: int = 0
    occurred_at: str = field(default_factory=utc_now)
    duration_ms: int | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EventStore:
    def __init__(self) -> None:
        self._events: dict[str, list[RunEvent]] = {}
        self._conditions: dict[str, asyncio.Condition] = {}
        self._active: set[str] = set()
        # A pending human gate per case: {gate_id, tool, confidence, floor, question}. The graph parks
        # on an asyncio.Event; resume_gate sets the human's decision and releases it.
        self._gates: dict[str, dict[str, Any]] = {}
        self._gate_events: dict[str, asyncio.Event] = {}
        self._gate_decisions: dict[str, dict[str, Any]] = {}

    def create(self, case_id: str) -> None:
        # A re-run of the same case replaces its presentation state (the durable record is elsewhere).
        self._events[case_id] = []
        self._conditions[case_id] = asyncio.Condition()
        self._active.add(case_id)
        self._gates.pop(case_id, None)
        self._gate_events.pop(case_id, None)
        self._gate_decisions.pop(case_id, None)

    async def append(self, event: RunEvent) -> RunEvent:
        if event.case_id not in self._events:
            raise KeyError(event.case_id)
        condition = self._conditions[event.case_id]
        async with condition:
            stored = RunEvent(**(event.to_dict() | {"sequence": len(self._events[event.case_id]) + 1}))
            self._events[event.case_id].append(stored)
            condition.notify_all()
            return stored

    def snapshot(self, case_id: str) -> list[dict[str, Any]]:
        if case_id not in self._events:
            raise KeyError(case_id)
        return [event.to_dict() for event in self._events[case_id]]

    def pending_gate(self, case_id: str) -> dict[str, Any] | None:
        return self._gates.get(case_id)

    def active(self, case_id: str) -> bool:
        return case_id in self._active

    def active_run(self) -> str | None:
        return next(iter(self._active), None)

    def reset_completed(self) -> int:
        completed = [cid for cid in self._events if cid not in self._active]
        for cid in completed:
            del self._events[cid]
            del self._conditions[cid]
            self._gates.pop(cid, None)
        return len(completed)

    async def finish(self, case_id: str) -> None:
        self._active.discard(case_id)
        async with self._conditions[case_id]:
            self._conditions[case_id].notify_all()

    # ── human gates ──────────────────────────────────────────────────────────────────────────────
    def open_gate(self, case_id: str, gate: dict[str, Any]) -> asyncio.Event:
        """Register a pending gate and return the asyncio.Event the graph awaits."""
        self._gates[case_id] = gate
        ev = asyncio.Event()
        self._gate_events[case_id] = ev
        return ev

    def resume_gate(self, case_id: str, decision: dict[str, Any]) -> None:
        """Record the human's decision and release the parked graph."""
        if case_id not in self._gate_events:
            raise KeyError(f"no open gate for {case_id}")
        self._gate_decisions[case_id] = decision
        self._gates.pop(case_id, None)
        self._gate_events[case_id].set()

    def gate_decision(self, case_id: str) -> dict[str, Any] | None:
        return self._gate_decisions.get(case_id)

    async def stream(self, case_id: str, after: int = 0):
        if case_id not in self._events:
            raise KeyError(case_id)
        cursor = max(0, after)
        condition = self._conditions[case_id]
        while True:
            events = self._events[case_id]
            while cursor < len(events):
                event = events[cursor]
                cursor += 1
                yield event
            if not self.active(case_id):
                return
            async with condition:
                try:
                    await asyncio.wait_for(condition.wait(), timeout=15)
                except TimeoutError:
                    yield None


STORE = EventStore()
