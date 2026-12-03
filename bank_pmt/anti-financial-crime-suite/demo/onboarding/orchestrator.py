"""Parent-run orchestration for three sequentially-triggered onboarding graphs."""
from __future__ import annotations

import asyncio
import uuid
from typing import Any, Awaitable, Callable

from .events import EventStore, RunEvent
from .fixtures import FixtureRegistry
from .graphs import build_graphs
from .tools import DatabricksTools


class Orchestrator:
    def __init__(
        self,
        registry: FixtureRegistry,
        tools: DatabricksTools,
        store: EventStore,
        on_all_lanes_complete: Callable[[str], Awaitable[None]] | None = None,
    ):
        self.registry = registry
        self.tools = tools
        self.store = store
        self.graphs = build_graphs()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._ledger_tasks: dict[str, asyncio.Task[None]] = {}
        self._lane_starts: dict[str, dict[str, asyncio.Event]] = {}
        self._started_lanes: dict[str, set[str]] = {}
        self._on_all_lanes_complete = on_all_lanes_complete

    def start(self) -> str:
        active = self.store.active_run()
        if active:
            raise RuntimeError(f"Run {active} is already active")
        run_id = f"RUN-{uuid.uuid4()}"
        self.store.create(run_id)
        starts = {lane: asyncio.Event() for lane in ("personal", "business", "charity")}
        starts["personal"].set()
        self._lane_starts[run_id] = starts
        self._started_lanes[run_id] = {"personal"}
        task = asyncio.create_task(self._run(run_id), name=f"afc-demo-{run_id}")
        self._tasks[run_id] = task
        # Retrieve background exceptions even when the caller is an HTTP request that cannot await
        # the full run. Awaiting wait() still re-raises the same exception to acceptance callers.
        task.add_done_callback(lambda completed: completed.exception() if not completed.cancelled() else None)
        return run_id

    async def start_lane(self, run_id: str, lane: str) -> bool:
        """Start the next narrative lane, idempotently, while prior lanes continue."""
        if run_id not in self._lane_starts or not self.store.active(run_id):
            raise KeyError(run_id)
        if lane not in {"business", "charity"}:
            raise ValueError(f"Lane cannot be manually started: {lane}")
        required = "personal" if lane == "business" else "business"
        started = self._started_lanes[run_id]
        if required not in started:
            raise RuntimeError(f"Start {required} before {lane}")
        if lane in started:
            return False
        started.add(lane)
        self._lane_starts[run_id][lane].set()
        await self.store.append(
            RunEvent(
                run_id=run_id, session_id=run_id, lane="run", kind="lane_trigger",
                status="completed", title=f"{lane.title()} journey triggered",
                summary=f"Narrative advanced to {lane}; previous journeys continue in the background",
                visibility="both", details={"lane": lane},
            )
        )
        return True

    async def wait(self, run_id: str) -> None:
        """Wait for a started run and propagate any orchestration failure."""
        try:
            task = self._tasks[run_id]
        except KeyError as exc:
            raise KeyError(f"unknown orchestrator run: {run_id}") from exc
        await task

    async def cancel(self, run_id: str) -> None:
        """Cancel the one active presentation run and record an explicit terminal event."""
        task = self._tasks.get(run_id)
        if task is None or not self.store.active(run_id):
            raise KeyError(run_id)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await self.store.append(
            RunEvent(
                run_id=run_id, session_id=run_id, lane="run", kind="run",
                status="cancelled", title="Onboarding run cancelled",
                summary="Cancelled by operator", visibility="both",
            )
        )

    async def wait_for_ledger(self, run_id: str) -> None:
        """Wait for the downstream Ledger extraction started by a completed run."""
        try:
            task = self._ledger_tasks[run_id]
        except KeyError as exc:
            raise RuntimeError(f"Run {run_id} did not start Agent Ledger extraction") from exc
        await task

    async def _run(self, run_id: str) -> None:
        try:
            await self._run_inner(run_id)
        except Exception as exc:
            await self.store.append(
                RunEvent(
                    run_id=run_id,
                    session_id=run_id,
                    lane="run",
                    kind="run",
                    status="failed",
                    title="Onboarding run failed",
                    summary=f"{type(exc).__name__}: {exc}",
                    visibility="both",
                )
            )
            raise
        finally:
            await self.store.finish(run_id)
            self._lane_starts.pop(run_id, None)
            self._started_lanes.pop(run_id, None)

    async def _run_inner(self, run_id: str) -> None:
        await self.store.append(
            RunEvent(
                run_id=run_id,
                session_id=run_id,
                lane="run",
                kind="run",
                status="running",
                title="Personal onboarding journey started",
                summary="Day 0 · personal account opening is active",
                visibility="both",
                details={"fixture_count": self.registry.verify_all(), "active_lane": "personal"},
            )
        )
        results = await asyncio.gather(
            *[self._run_lane_when_started(run_id, lane) for lane in ("personal", "business", "charity")],
            return_exceptions=True,
        )
        failures = [result for result in results if isinstance(result, Exception)]
        if not failures and self._on_all_lanes_complete:
            await self._on_all_lanes_complete(run_id)
        status = "failed" if failures else "completed"
        await self.store.append(
            RunEvent(
                run_id=run_id,
                session_id=run_id,
                lane="run",
                kind="run",
                status=status,
                title="Onboarding run completed" if not failures else "Onboarding run completed with failures",
                summary="All three lanes completed" if not failures else f"{len(failures)} lane(s) failed",
                visibility="both",
                details={"failures": [f"{type(exc).__name__}: {exc}" for exc in failures]},
            )
        )
        if not failures:
            # Trace flushing and Ledger extraction are detached post-run work. Register the task
            # before returning so wait_for_ledger() can observe it without a race, while the
            # completed onboarding run becomes rerunnable immediately.
            task = asyncio.create_task(self._run_ledger(run_id), name=f"afc-demo-ledger-{run_id}")
            self._ledger_tasks[run_id] = task
            task.add_done_callback(
                lambda completed, rid=run_id: (
                    self._ledger_tasks.pop(rid, None),
                    completed.exception() if not completed.cancelled() else None,
                )
            )

    async def _run_lane_when_started(self, run_id: str, lane: str) -> dict[str, Any]:
        await self._lane_starts[run_id][lane].wait()
        return await self._run_lane(run_id, lane)

    async def _run_ledger(self, run_id: str) -> None:
        try:
            import mlflow

            # The extractor must not start until asynchronous trace export has drained.
            await asyncio.to_thread(mlflow.flush_trace_async_logging)
            ledger_run = await self.tools.trigger_ledger()
            await self.store.append(
                RunEvent(
                    run_id=run_id, session_id=run_id, lane="run", kind="ledger",
                    status="running" if ledger_run else "not_configured",
                    title="Agent Ledger extraction triggered" if ledger_run else "Agent Ledger trigger unavailable",
                    summary=f"Ledger job run {ledger_run}" if ledger_run else "Configure DEMO_LEDGER_EXTRACT_JOB_ID",
                    visibility="operations", details={"job_run_id": ledger_run},
                )
            )
            if ledger_run:
                result_state = await self.tools.wait_for_ledger(ledger_run)
                ready = result_state == "SUCCESS"
                await self.store.append(
                    RunEvent(
                        run_id=run_id, session_id=run_id, lane="run", kind="ledger",
                        status="ready" if ready else "failed",
                        title="Agent Ledger extraction ready" if ready else "Agent Ledger extraction failed",
                        summary=f"Ledger job run {ledger_run}: {result_state}", visibility="operations",
                        details={"job_run_id": ledger_run, "result_state": result_state},
                    )
                )
        except Exception as exc:
            await self.store.append(
                RunEvent(
                    run_id=run_id, session_id=run_id, lane="run", kind="ledger", status="failed",
                    title="Agent Ledger extraction failed to start or monitor",
                    summary=f"{type(exc).__name__}: {exc}", visibility="operations",
                )
            )

    async def _run_lane(self, run_id: str, lane: str) -> dict[str, Any]:
        from agent_framework.mlflow_tracing import traces_to

        session_id = f"KYC-{lane.upper()}-{uuid.uuid4()}"
        try:
            with traces_to(experiment_name=self.tools.settings.mlflow_experiment):
                result = await self.graphs[lane].ainvoke(
                    {
                        "run_id": run_id,
                        "session_id": session_id,
                        "lane": lane,
                        "registry": self.registry,
                        "tools": self.tools,
                        "store": self.store,
                        "facts": {},
                        "documents": [],
                        "screening": {},
                        "risk": {},
                    }
                )
                await self.store.append(
                    RunEvent(
                        run_id=run_id,
                        session_id=session_id,
                        lane=lane,  # type: ignore[arg-type]
                        kind="lane",
                        status="completed",
                        title=f"{lane.title()} journey completed",
                        summary=str(result["risk"]["risk_classification"]).upper(),
                        visibility="operations",
                        details={"risk": result["risk"]},
                    )
                )
                return result
        except Exception as exc:
            await self.store.append(
                RunEvent(
                    run_id=run_id,
                    session_id=session_id,
                    lane=lane,  # type: ignore[arg-type]
                    kind="lane",
                    status="failed",
                    title=f"{lane.title()} journey failed",
                    summary=f"{type(exc).__name__}: {exc}",
                    visibility="operations",
                )
            )
            raise
