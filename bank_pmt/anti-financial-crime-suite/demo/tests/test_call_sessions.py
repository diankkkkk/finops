from __future__ import annotations

import asyncio
import base64

import pytest

from demo.onboarding.call_sessions import (
    CallSessionConflict,
    CallSessionStore,
    append_attributed_transcript,
)
from demo.onboarding.events import EventStore


def encoded(value: bytes) -> str:
    return base64.b64encode(value).decode()


def test_adjacent_segments_from_same_speaker_become_one_turn():
    assert append_attributed_transcript(
        "WALTER: We help low-income patients",
        "WALTER: with treatment and medicine costs.",
    ) == "WALTER: We help low-income patients with treatment and medicine costs."


def test_call_session_orders_chunks_and_releases_waiter():
    async def exercise():
        calls = CallSessionStore()
        events = EventStore()
        events.create("RUN-1")
        calls.ready("RUN-1", "KYC-1", "/audio")
        await calls.start("RUN-1")

        async def transcribe(audio, mime_type, context):
            assert mime_type == "audio/webm"
            return "WALTER: Four to six thousand dollars a month."

        first = await calls.add_chunk(
            run_id="RUN-1", sequence=0, mime_type="audio/webm", audio_b64=encoded(b"audio-one"),
            transcribe=transcribe, events=events,
        )
        replay = await calls.add_chunk(
            run_id="RUN-1", sequence=0, mime_type="audio/webm", audio_b64=encoded(b"audio-one"),
            transcribe=transcribe, events=events,
        )
        assert replay.sha256 == first.sha256
        await calls.finish(
            "RUN-1", mime_type="audio/webm", audio_b64=encoded(b"complete audio"),
            transcribe=transcribe,
        )
        completed = await calls.wait("RUN-1")
        assert "Four to six thousand" in completed.transcript
        assert len(events.snapshot("RUN-1")) == 1

    asyncio.run(exercise())


def test_independent_previews_append_in_order_with_prior_context():
    async def exercise():
        calls = CallSessionStore()
        events = EventStore()
        events.create("RUN-CUMULATIVE")
        calls.ready("RUN-CUMULATIVE", "KYC-CUMULATIVE", "/audio")
        await calls.start("RUN-CUMULATIVE")

        async def transcribe(audio, mime_type, context):
            if audio == b"second-clip":
                assert context == "WALTER: first"
                return "REPRESENTATIVE: second"
            assert context == ""
            return "WALTER: first"

        await calls.add_chunk(
            run_id="RUN-CUMULATIVE", sequence=0, mime_type="audio/wav",
            audio_b64=encoded(b"first-clip"), transcribe=transcribe, events=events,
        )
        await calls.add_chunk(
            run_id="RUN-CUMULATIVE", sequence=1, mime_type="audio/wav",
            audio_b64=encoded(b"second-clip"), transcribe=transcribe, events=events,
        )
        assert calls.get("RUN-CUMULATIVE").live_transcript == (
            "WALTER: first\nREPRESENTATIVE: second"
        )

    asyncio.run(exercise())


def test_call_session_rejects_gaps_and_changed_replays():
    async def exercise():
        calls = CallSessionStore()
        events = EventStore()
        events.create("RUN-2")
        calls.ready("RUN-2", "KYC-2", "/audio")
        await calls.start("RUN-2")
        transcribe = lambda *_: asyncio.sleep(0, result="WALTER: Test")
        with pytest.raises(CallSessionConflict, match="Expected chunk 0"):
            await calls.add_chunk(
                run_id="RUN-2", sequence=1, mime_type="audio/webm", audio_b64=encoded(b"gap"),
                transcribe=transcribe, events=events,
            )
        await calls.add_chunk(
            run_id="RUN-2", sequence=0, mime_type="audio/webm", audio_b64=encoded(b"original"),
            transcribe=transcribe, events=events,
        )
        with pytest.raises(CallSessionConflict, match="different audio"):
            await calls.add_chunk(
                run_id="RUN-2", sequence=0, mime_type="audio/webm", audio_b64=encoded(b"changed"),
                transcribe=transcribe, events=events,
            )

    asyncio.run(exercise())


def test_empty_recognition_cannot_complete():
    async def exercise():
        calls = CallSessionStore()
        events = EventStore()
        events.create("RUN-3")
        calls.ready("RUN-3", "KYC-3", "/audio")
        await calls.start("RUN-3")
        await calls.add_chunk(
            run_id="RUN-3", sequence=0, mime_type="audio/webm", audio_b64=encoded(b"silence"),
            transcribe=lambda *_: asyncio.sleep(0, result="Thank you"), events=events,
        )
        with pytest.raises(RuntimeError, match="empty transcript"):
            await calls.finish(
                "RUN-3", mime_type="audio/webm", audio_b64=encoded(b"complete silence"),
                transcribe=lambda *_: asyncio.sleep(0, result=""),
            )

    asyncio.run(exercise())
