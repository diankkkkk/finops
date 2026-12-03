import asyncio

import pytest

from demo.onboarding.events import EventStore
from demo.onboarding.orchestrator import Orchestrator


class _Registry:
    def verify_all(self):
        raise FileNotFoundError("required configuration is missing")


def test_early_orchestration_failure_finishes_and_propagates():
    async def exercise():
        store = EventStore()
        orchestrator = Orchestrator(_Registry(), object(), store)
        run_id = orchestrator.start()
        with pytest.raises(FileNotFoundError, match="required configuration"):
            await orchestrator.wait(run_id)
        assert not store.active(run_id)
        failures = [event for event in store.snapshot(run_id) if event["status"] == "failed"]
        assert failures[-1]["kind"] == "run"
        assert "FileNotFoundError" in failures[-1]["summary"]

    asyncio.run(exercise())


def test_orchestrator_flushes_traces_before_ledger_trigger():
    source = __import__("inspect").getsource(Orchestrator._run_ledger)
    assert "flush_trace_async_logging" in source
    assert source.index("flush_trace_async_logging") < source.index("trigger_ledger")


def test_lanes_start_only_when_the_narrative_advances():
    class Registry:
        def verify_all(self):
            return 15

    class SequencingOrchestrator(Orchestrator):
        def __init__(self, store):
            super().__init__(Registry(), object(), store)
            self.started = []
            self.gates = {lane: asyncio.Event() for lane in ("personal", "business", "charity")}

        async def _run_lane(self, run_id, lane):
            self.started.append(lane)
            await self.gates[lane].wait()
            return {"risk": {"risk_classification": "low"}}

    async def exercise():
        store = EventStore()
        orchestrator = SequencingOrchestrator(store)
        run_id = orchestrator.start()
        await asyncio.sleep(0.01)
        assert orchestrator.started == ["personal"]
        await orchestrator.start_lane(run_id, "business")
        await asyncio.sleep(0.01)
        assert orchestrator.started == ["personal", "business"]
        await orchestrator.start_lane(run_id, "charity")
        await asyncio.sleep(0.01)
        assert orchestrator.started == ["personal", "business", "charity"]
        orchestrator._tasks[run_id].cancel()
        with pytest.raises(asyncio.CancelledError):
            await orchestrator._tasks[run_id]

    asyncio.run(exercise())


def test_projection_refresh_runs_after_all_lanes_complete():
    class Registry:
        def verify_all(self):
            return 16

    refreshed = []

    async def refresh(run_id):
        refreshed.append(run_id)

    class CompletingOrchestrator(Orchestrator):
        async def _run_lane(self, run_id, lane):
            return {"risk": {"risk_classification": "low"}}

        async def _run_ledger(self, run_id):
            return None

    async def exercise():
        store = EventStore()
        orchestrator = CompletingOrchestrator(
            Registry(), object(), store, on_all_lanes_complete=refresh,
        )
        run_id = orchestrator.start()
        await orchestrator.start_lane(run_id, "business")
        await orchestrator.start_lane(run_id, "charity")
        await orchestrator.wait(run_id)
        assert refreshed == [run_id]
        terminal = [event for event in store.snapshot(run_id) if event["kind"] == "run"][-1]
        assert terminal["status"] == "completed"

    asyncio.run(exercise())
