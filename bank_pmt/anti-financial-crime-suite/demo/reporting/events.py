"""In-process event store for the reporting scene's approval advances.

Far simpler than the investigation store: reporting has no long agent run, just discrete step
advances the presenter triggers (the committee click at step 5 → advances 6 + 7). We stream those
advances over SSE so the swimlane animates the same way the investigation trace does, and so a reload
reconnects to the real current state.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class StepEvent:
    case_id: str
    seq: int                  # the step advanced
    step_state: str           # complete | awaiting | pending
    actor: str
    decision: str
    summary: str
    sequence: int = 0
    occurred_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EventStore:
    def __init__(self) -> None:
        self._events: list[StepEvent] = []
        self._condition = asyncio.Condition()

    async def append(self, event: StepEvent) -> StepEvent:
        async with self._condition:
            stored = StepEvent(**(event.to_dict() | {"sequence": len(self._events) + 1}))
            self._events.append(stored)
            self._condition.notify_all()
            return stored

    def snapshot(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self._events]

    async def stream(self, after: int = 0):
        cursor = max(0, after)
        while True:
            while cursor < len(self._events):
                yield self._events[cursor]
                cursor += 1
            async with self._condition:
                try:
                    await asyncio.wait_for(self._condition.wait(), timeout=15)
                except TimeoutError:
                    yield None


STORE = EventStore()
