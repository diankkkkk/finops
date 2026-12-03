from __future__ import annotations

import asyncio

import pytest

from demo.onboarding.events import EventStore, RunEvent


def test_event_sequences_are_monotonic_and_views_share_one_store():
    async def exercise():
        store = EventStore()
        store.create("RUN-1")
        first = await store.append(RunEvent(
            run_id="RUN-1", session_id="KYC-1", lane="personal", kind="customer",
            status="completed", title="Form", summary="Submitted", visibility="customer"))
        second = await store.append(RunEvent(
            run_id="RUN-1", session_id="KYC-1", lane="personal", kind="step",
            status="completed", title="Screen", summary="Clear", visibility="operations"))
        assert (first.sequence, second.sequence) == (1, 2)
        snapshot = store.snapshot("RUN-1")
        assert [row["visibility"] for row in snapshot] == ["customer", "operations"]
        await store.finish("RUN-1")

    asyncio.run(exercise())


def test_stream_replays_after_sequence_without_duplication():
    async def exercise():
        store = EventStore()
        store.create("RUN-2")
        for number in range(3):
            await store.append(RunEvent(
                run_id="RUN-2", session_id="KYC-2", lane="business", kind="step",
                status="completed", title=str(number), summary="done", visibility="operations"))
        await store.finish("RUN-2")
        replay = [event async for event in store.stream("RUN-2", after=1)]
        assert [event.sequence for event in replay] == [2, 3]

    asyncio.run(exercise())


def test_reset_clears_only_completed_presentation_state():
    async def exercise():
        store = EventStore()
        store.create("RUN-DONE")
        await store.finish("RUN-DONE")
        store.create("RUN-ACTIVE")
        assert store.reset_completed() == 1
        assert store.active("RUN-ACTIVE")
        with pytest.raises(KeyError):
            store.snapshot("RUN-DONE")

    asyncio.run(exercise())


def test_terminal_run_event_immediately_releases_the_active_run():
    async def exercise():
        store = EventStore()
        store.create("RUN-COMPLETE")
        await store.append(RunEvent(
            run_id="RUN-COMPLETE", session_id="RUN-COMPLETE", lane="run", kind="run",
            status="completed", title="Done", summary="All lanes completed", visibility="both"))
        assert not store.active("RUN-COMPLETE")
        assert store.active_run() is None

    asyncio.run(exercise())


def test_risk_snapshot_distinguishes_missing_running_and_complete_results():
    async def exercise():
        store = EventStore()
        store.create("RUN-RISK")
        await store.append(RunEvent(
            run_id="RUN-RISK", session_id="KYC-P", lane="personal", kind="step",
            status="running", title="Score risk", summary="In progress", visibility="operations"))
        await store.append(RunEvent(
            run_id="RUN-RISK", session_id="KYC-B", lane="business", kind="step",
            status="completed", title="Score business risk", summary="LOW", visibility="operations",
            details={"features": {"customer_id": "B"}, "result": {"residual_risk": 1.5},
                     "serving_endpoint": "risk"}))
        snapshot = store.risk_snapshot("RUN-RISK")
        assert snapshot["status"] == "running"
        assert snapshot["lanes"]["personal"]["status"] == "running"
        assert snapshot["lanes"]["business"]["result"]["residual_risk"] == 1.5
        assert snapshot["lanes"]["charity"]["status"] == "not_started"

    asyncio.run(exercise())
