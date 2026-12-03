"""Run-scoped coordination for the live charity verification call."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .events import EventStore, RunEvent


_MIME_TYPES = {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav"}
_SILENCE_FILLERS = {
    "you", "thank you", "thanks for watching", "bye", "so", "no speech",
}
MAX_CLIP_BYTES = 6_000_000
MAX_CALL_BYTES = 40_000_000


class CallSessionConflict(RuntimeError):
    """The client attempted an operation that conflicts with call-session state."""


def append_attributed_transcript(existing: str, update: str) -> str:
    """Append attributed text while coalescing adjacent turns from the same speaker."""
    turns: list[tuple[str, str]] = []
    for line in "\n".join(part for part in (existing, update) if part).splitlines():
        match = re.match(r"^(REPRESENTATIVE|WALTER):\s*(.+)$", line.strip(), re.IGNORECASE)
        if not match:
            continue
        speaker, text = match.group(1).upper(), match.group(2).strip()
        if turns and turns[-1][0] == speaker:
            turns[-1] = (speaker, f"{turns[-1][1]} {text}")
        else:
            turns.append((speaker, text))
    return "\n".join(f"{speaker}: {text}" for speaker, text in turns)


@dataclass
class TranscriptFragment:
    sequence: int
    sha256: str
    text: str
    latency_ms: int
    byte_count: int


@dataclass
class CallSession:
    run_id: str
    session_id: str
    audio_url: str
    state: str = "waiting"
    next_sequence: int = 0
    total_bytes: int = 0
    fragments: list[TranscriptFragment] = field(default_factory=list)
    digests: dict[int, str] = field(default_factory=dict)
    completed: asyncio.Event = field(default_factory=asyncio.Event)
    error: Exception | None = None
    final_transcript: str = ""
    live_transcript: str = ""
    final_audio_sha256: str | None = None

    @property
    def transcript(self) -> str:
        return self.final_transcript or self.live_transcript


class CallSessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, CallSession] = {}
        self._lock = asyncio.Lock()

    def ready(self, run_id: str, session_id: str, audio_url: str) -> CallSession:
        if run_id in self._sessions:
            raise CallSessionConflict(f"Charity call already exists for run {run_id}")
        session = CallSession(run_id=run_id, session_id=session_id, audio_url=audio_url)
        self._sessions[run_id] = session
        return session

    def get(self, run_id: str) -> CallSession:
        try:
            return self._sessions[run_id]
        except KeyError as exc:
            raise KeyError(f"Charity call is not ready for run {run_id}") from exc

    async def start(self, run_id: str) -> CallSession:
        async with self._lock:
            session = self.get(run_id)
            if session.state == "waiting":
                session.state = "playing"
            elif session.state != "playing":
                raise CallSessionConflict(f"Charity call cannot start from {session.state}")
            return session

    async def cancel(self, run_id: str) -> None:
        """Release a waiting or playing call when its parent run is cancelled."""
        async with self._lock:
            session = self._sessions.get(run_id)
            if session is None or session.state in {"complete", "cancelled"}:
                return
            session.state = "cancelled"
            session.error = RuntimeError("Verification call cancelled by operator")
            session.completed.set()

    async def add_chunk(
        self, *, run_id: str, sequence: int, mime_type: str, audio_b64: str,
        transcribe: Any, events: EventStore,
    ) -> TranscriptFragment:
        if mime_type not in _MIME_TYPES:
            raise ValueError(f"Unsupported audio MIME type: {mime_type}")
        try:
            audio = base64.b64decode(audio_b64, validate=True)
        except Exception as exc:
            raise ValueError("Audio chunk is not valid base64") from exc
        if not audio or len(audio) > MAX_CLIP_BYTES:
            raise ValueError("Audio chunk size is outside the allowed range")
        digest = hashlib.sha256(audio).hexdigest()
        async with self._lock:
            session = self.get(run_id)
            if session.state != "playing":
                raise CallSessionConflict(
                    f"Charity call is not accepting chunks from {session.state}",
                )
            if sequence in session.digests:
                if session.digests[sequence] != digest:
                    raise CallSessionConflict(
                        f"Chunk {sequence} was replayed with different audio",
                    )
                return next(fragment for fragment in session.fragments if fragment.sequence == sequence)
            if sequence != session.next_sequence:
                raise CallSessionConflict(
                    f"Expected chunk {session.next_sequence}, received {sequence}",
                )
            if session.total_bytes + len(audio) > MAX_CALL_BYTES:
                raise ValueError("Call audio exceeds the allowed total size")

        started = time.perf_counter()
        text = str(await transcribe(audio, mime_type, session.transcript)).strip()
        latency_ms = int((time.perf_counter() - started) * 1000)
        cleaned = text.strip().strip("[](){} ").lower().rstrip(".!?")
        if cleaned in _SILENCE_FILLERS or not any(character.isalpha() for character in text):
            text = ""
        fragment = TranscriptFragment(sequence, digest, text, latency_ms, len(audio))
        async with self._lock:
            session = self.get(run_id)
            if sequence != session.next_sequence:
                raise CallSessionConflict(
                    "Concurrent audio upload changed the expected sequence",
                )
            session.fragments.append(fragment)
            if text:
                session.live_transcript = append_attributed_transcript(
                    session.live_transcript, text,
                )
            session.digests[sequence] = digest
            session.next_sequence += 1
            session.total_bytes += len(audio)
        await events.append(RunEvent(
            run_id=run_id, session_id=session.session_id, lane="charity", kind="call_transcript",
            status="completed", title="Call transcription updated",
            summary=text or "Silent audio skipped", visibility="both",
            details={"sequence": sequence, "text": session.live_transcript,
                     "window_text": text, "latency_ms": latency_ms,
                     "byte_count": len(audio), "sha256": digest},
        ))
        return fragment

    async def finish(
        self, run_id: str, *, mime_type: str, audio_b64: str, transcribe: Any,
    ) -> CallSession:
        if mime_type not in _MIME_TYPES:
            raise ValueError(f"Unsupported audio MIME type: {mime_type}")
        try:
            audio = base64.b64decode(audio_b64, validate=True)
        except Exception as exc:
            raise ValueError("Final call audio is not valid base64") from exc
        if not audio or len(audio) > MAX_CALL_BYTES:
            raise ValueError("Final call audio size is outside the allowed range")
        async with self._lock:
            session = self.get(run_id)
            if session.state != "playing":
                raise CallSessionConflict(f"Charity call cannot finish from {session.state}")
            session.state = "finalizing"
        try:
            transcript = str(await transcribe(audio, mime_type, "")).strip()
            if not transcript:
                raise RuntimeError("Full-call speech recognition produced an empty transcript")
        except Exception as exc:
            async with self._lock:
                session = self.get(run_id)
                session.state = "failed"
                session.error = exc
                session.completed.set()
            raise
        async with self._lock:
            session = self.get(run_id)
            session.final_transcript = transcript
            session.final_audio_sha256 = hashlib.sha256(audio).hexdigest()
            session.state = "completed"
            session.completed.set()
            return session

    async def fail(self, run_id: str, error: Exception) -> None:
        async with self._lock:
            session = self.get(run_id)
            session.state = "failed"
            session.error = error
            session.completed.set()

    async def wait(self, run_id: str, timeout_seconds: int = 360) -> CallSession:
        session = self.get(run_id)
        try:
            await asyncio.wait_for(session.completed.wait(), timeout=timeout_seconds)
        except TimeoutError as exc:
            session.state = "failed"
            raise TimeoutError("Verification call did not complete in time") from exc
        if session.error:
            raise session.error
        if session.state != "completed":
            raise RuntimeError(f"Verification call ended in {session.state}")
        return session


CALL_SESSIONS = CallSessionStore()
