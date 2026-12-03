"""Run events and the replayable in-process event store.

The event store is presentation state, not the audit record. MLflow and governed tables are the audit
record. Backend tasks outlive SSE connections; an explicit operator cancellation ends a run.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

Lane = Literal["personal", "business", "charity", "run"]
Visibility = Literal["customer", "operations", "both"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class RunEvent:
    run_id: str
    session_id: str
    lane: Lane
    kind: str
    status: str
    title: str
    summary: str
    visibility: Visibility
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

    def create(self, run_id: str) -> None:
        if run_id in self._events:
            raise ValueError(f"run already exists: {run_id}")
        self._events[run_id] = []
        self._conditions[run_id] = asyncio.Condition()
        self._active.add(run_id)

    async def append(self, event: RunEvent) -> RunEvent:
        if event.run_id not in self._events:
            raise KeyError(event.run_id)
        condition = self._conditions[event.run_id]
        async with condition:
            stored = RunEvent(**(event.to_dict() | {"sequence": len(self._events[event.run_id]) + 1}))
            self._events[event.run_id].append(stored)
            if stored.kind == "run" and stored.status in {"completed", "failed", "cancelled"}:
                # The terminal event is the authoritative presentation lifecycle boundary.
                # Post-run work (trace flush and Ledger extraction) must not keep Start over blocked.
                self._active.discard(event.run_id)
            condition.notify_all()
            return stored

    def snapshot(self, run_id: str) -> list[dict[str, Any]]:
        if run_id not in self._events:
            raise KeyError(run_id)
        return [event.to_dict() for event in self._events[run_id]]

    def risk_snapshot(self, run_id: str) -> dict[str, Any]:
        """Return typed risk state for the three lanes from real score-step events."""
        if run_id not in self._events:
            raise KeyError(run_id)
        lanes: dict[str, dict[str, Any]] = {}
        for lane in ("personal", "business", "charity"):
            events = [event for event in self._events[run_id] if event.lane == lane]
            score_events = [
                event for event in events
                if event.kind == "step" and event.title in {
                    "Score risk", "Score business risk", "Score non-profit risk",
                }
            ]
            failed = next((event for event in reversed(score_events) if event.status == "failed"), None)
            completed = next((event for event in reversed(score_events) if event.status == "completed"), None)
            running = next((event for event in reversed(score_events) if event.status == "running"), None)
            if completed:
                result = completed.details.get("result")
                features = completed.details.get("features")
                if not isinstance(result, dict) or not isinstance(features, dict):
                    lanes[lane] = {"status": "unavailable", "error": "Score result is incomplete"}
                else:
                    lanes[lane] = {
                        "status": "complete",
                        "session_id": completed.session_id,
                        "features": features,
                        "result": result,
                        "endpoint_name": completed.details.get("serving_endpoint"),
                    }
            elif failed:
                lanes[lane] = {"status": "failed", "error": failed.summary}
            elif running:
                lanes[lane] = {"status": "running"}
            else:
                lanes[lane] = {"status": "not_started"}
        statuses = {lane["status"] for lane in lanes.values()}
        overall = (
            "failed" if "failed" in statuses
            else "complete" if statuses == {"complete"}
            else "running" if statuses & {"running", "complete"}
            else "not_started"
        )
        return {"status": overall, "lanes": lanes}

    def active(self, run_id: str) -> bool:
        return run_id in self._active

    def active_run(self) -> str | None:
        return next(iter(self._active), None)

    def reset_completed(self) -> int:
        """Clear presentation-only state while preserving any active execution."""
        completed = [run_id for run_id in self._events if run_id not in self._active]
        for run_id in completed:
            del self._events[run_id]
            del self._conditions[run_id]
        return len(completed)

    async def finish(self, run_id: str) -> None:
        self._active.discard(run_id)
        async with self._conditions[run_id]:
            self._conditions[run_id].notify_all()

    async def stream(self, run_id: str, after: int = 0):
        if run_id not in self._events:
            raise KeyError(run_id)
        cursor = max(0, after)
        condition = self._conditions[run_id]
        while True:
            events = self._events[run_id]
            while cursor < len(events):
                event = events[cursor]
                cursor += 1
                yield event
            if not self.active(run_id):
                return
            async with condition:
                try:
                    await asyncio.wait_for(condition.wait(), timeout=15)
                except TimeoutError:
                    yield None


STORE = EventStore()
