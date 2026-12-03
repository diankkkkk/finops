"""Generic conversational chat-session service — Lakebase sessions + SSE streaming of a LangGraph agent.

Domain-agnostic engine plumbing: it manages chat sessions/messages in Lakebase, runs a LangGraph
agent's execution as server-sent events, renders each turn's customer-safe text, and — on the agent's
closing decision — marks the session complete and hands the verdict to a caller-supplied ``finalize``
hook (e.g. to persist governed records). It imports nothing domain-specific: the graph, the
message-rendering, the decision parsing, and the finalize side-effect are all INJECTED by the caller
(see :class:`ChatServiceHooks`). The KYC intake app wires the KYC graph + scrub + persistence in;
another agent module would wire its own.

Event types: session_created, tool_start, tool_done, agent_message, decision, error, done.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Awaitable, Callable

from langgraph.types import Command

from agent_framework.db import get_conn

logger = logging.getLogger(__name__)


async def get_customer_id_for_session(session_id: str) -> str | None:
    """The customer_id minted for a session (used by the document-upload endpoint to key the uploaded
    document to this conversation's customer). None if the session is unknown."""
    async with get_conn() as conn:
        cur = await conn.execute(
            "SELECT customer_id FROM chat_sessions WHERE session_id = %s", (session_id,))
        row = await cur.fetchone()
    return row[0] if row and row[0] else None


@dataclass
class ChatSession:
    session_id: str
    thread_id: str
    status: str = "active"
    segment: str | None = None
    # What the caller declared this conversation is ABOUT — the subject's kind, in the caller's vocabulary.
    # Declared at the start rather than inferred from how the conversation goes: only the caller knows, and a
    # value inferred from the model's own output is a value the model can get wrong.
    subject_kind: str | None = None
    customer_id: str | None = None
    client_name: str | None = None
    recommendation: str | None = None
    confidence_score: float | None = None
    risk_rating: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None


def _summarize_tool_result(tool_name: str, content: str | None) -> str:
    """A short, customer-safe label for a completed tool (never exposes tool detail)."""
    return "Reviewing details…"


@dataclass
class ChatServiceHooks:
    """The domain-specific behaviour a caller injects into the generic :class:`ChatService`.

    * ``build_graph(llm)`` — return the uncompiled LangGraph the service compiles + streams.
    * ``render_message(content)`` — the raw model content → customer-safe text (scrubbing / <say>
      extraction). Return "" to emit nothing for that turn.
    * ``parse_decision(content)`` — the raw model content → the closing decision dict, or None if the
      turn isn't a decision.
    * ``finalize(session, decision, messages)`` — async side-effect after a decision (e.g. persist the
      governed records). ``messages`` is the checkpointed conversation history. May be None (no-op).
    * ``on_undecided(session, messages)`` — async side-effect for a session that went quiet without ever
      producing a decision, found by :meth:`ChatService.sweep_undecided_sessions`. Where a caller that must
      not lose the session records it. Errors are logged, never raised.
    """
    build_graph: Callable[[Any], Any]
    render_message: Callable[[str], str]
    parse_decision: Callable[[str], dict | None]
    finalize: Callable[["ChatSession", dict, list], Awaitable[None]] | None = None
    on_undecided: Callable[["ChatSession", list], Awaitable[None]] | None = None
    # Other graphs this caller runs over the same checkpoint store, by name. A thread must be resumed by the
    # graph that suspended it, and a deployment may suspend threads in more than one — a live conversational
    # graph and a headless batch one, say. Registered here so a caller reaches them through
    # :meth:`ChatService.alternate` rather than building one per request: the compiled graph is cached per
    # NAME, and a builder constructed afresh each time would compile again and resume a thread with a graph
    # other than the one that parked it. Named rather than passed so the caller's own closures — the governed
    # write among them — stay where their imports are.
    alternate_graphs: dict[str, Callable[[Any], Any]] = field(default_factory=dict)


class ChatService:
    """Drives an injected conversational graph for one session, streaming SSE events and delegating
    the decision side-effect to the caller's ``finalize`` hook. Domain-agnostic."""

    # The status a session carries when it ended without a decision one was expected for. Distinct from
    # 'active' and 'completed' so a caller can find these sessions after the fact.
    UNDECIDED_STATUS = "ended_undecided"

    # The status of a session whose graph reached a decision and then SUSPENDED at an interrupt. It is
    # neither active (nobody is going to type anything) nor completed (the graph has not finished), and
    # conflating it with either loses something real: read as active it would be swept as abandoned, and read
    # as completed the pending step would be invisible to anyone reading the session table.
    #
    # Named after the MECHANISM, not after what any one caller is waiting FOR: an interrupt suspends for
    # whatever the graph asked for — a person's decision, an external callback — and the only thing true of
    # every case is that the graph is parked. A name borrowed from one caller's purpose reads, to the next
    # use case, as a state that belongs to that purpose.
    SUSPENDED_STATUS = "suspended"

    def __init__(self, hooks: ChatServiceHooks, llm: Any = None, checkpointer: Any = None):
        self._hooks = hooks
        self._llm = llm
        self._checkpointer = checkpointer
        self._graph = None
        # Graphs other than this service's own, compiled on demand against the same checkpointer. A thread has
        # to be resumed by the graph that suspended it, and a deployment may run several.
        self._alternates: dict[Any, Any] = {}

    def set_checkpointer(self, checkpointer: Any) -> None:
        self._checkpointer = checkpointer
        self._graph = None
        self._alternates.clear()

    def _get_graph(self):
        if self._graph is None:
            graph_def = self._hooks.build_graph(self._llm)
            self._graph = (graph_def.compile(checkpointer=self._checkpointer)
                           if self._checkpointer else graph_def.compile())
        return self._graph

    # ── session lifecycle ────────────────────────────────────────────────────
    async def create_session(self, *, segment: str, subject_kind: str,
                             customer_id: str | None = None) -> ChatSession:
        session_id = str(uuid.uuid4())
        thread_id = str(uuid.uuid4())
        # A genuine walk-in has NO customer_id yet (not in master data). We mint one now so their
        # documents / screening / identity / decision rows all share a stable key from the first turn.
        # The prefix marks it as intake-originated; the row lands in KYC's own gold tables — KYC never
        # writes silver.customers (the bank's ETL owns that; a live customer_id here is a valid gold
        # key even without a silver row, since Delta FKs are informational). A caller MAY pass an
        # existing customer_id (re-onboarding / testing a seeded customer).
        customer_id = (customer_id or "").strip() or f"KYC-{uuid.uuid4().hex[:12]}"
        # ``subject_kind`` is REQUIRED and never defaulted: what a conversation is about decides which of the
        # caller's rules apply to it, and a default silently applies the wrong set. The caller knows it at the
        # start, so an absent value is a caller defect, not a case to guess at.
        if not (subject_kind or "").strip():
            raise ValueError("create_session: subject_kind is required — what a session is about cannot be "
                             "inferred from how the conversation goes")
        async with get_conn() as conn:
            await conn.execute(
                "INSERT INTO chat_sessions"
                " (session_id, thread_id, status, segment, subject_kind, customer_id, created_at)"
                " VALUES (%s, %s, 'active', %s, %s, %s, NOW())",
                (session_id, thread_id, segment, subject_kind, customer_id))
            await conn.commit()
        return ChatSession(session_id=session_id, thread_id=thread_id, segment=segment,
                           subject_kind=subject_kind, customer_id=customer_id)

    async def get_session(self, session_id: str) -> ChatSession | None:
        async with get_conn() as conn:
            cur = await conn.execute(
                "SELECT session_id, thread_id, status, segment, subject_kind, customer_id, client_name,"
                " recommendation, confidence_score, risk_rating, created_at, completed_at"
                " FROM chat_sessions WHERE session_id = %s", (session_id,))
            row = await cur.fetchone()
        if not row:
            return None
        return ChatSession(session_id=row[0], thread_id=row[1], status=row[2], segment=row[3],
                           subject_kind=row[4], customer_id=row[5], client_name=row[6],
                           recommendation=row[7],
                           confidence_score=float(row[8]) if row[8] is not None else None,
                           risk_rating=row[9], created_at=row[10], completed_at=row[11])

    # ── streaming ──────────────────────────────────────────────────────────────
    async def stream_initial(self, session_id: str) -> AsyncGenerator[dict, None]:
        """First run — starts the graph to generate the agent's opening message. The segment carried
        in the session seeds the lane overlay and persists in the checkpoint."""
        session = await self.get_session(session_id)
        if not session:
            yield {"type": "error", "message": "Session not found"}
            return
        graph = self._get_graph()
        lg_config = {"configurable": {"thread_id": session.thread_id}}
        initial_state = {"session_id": session_id, "conversation_complete": False,
                         "segment": session.segment, "customer_id": session.customer_id or ""}
        agent_text = ""
        async for event in self._stream_graph(graph, initial_state, lg_config, session):
            if event.get("type") == "agent_message":
                agent_text = event["content"]
            yield event
        if agent_text:
            await self._save_message(session_id, "assistant", agent_text)

    async def stream_message(self, session_id: str, user_message: str,
                             uploaded_doc_type: str | None = None) -> AsyncGenerator[dict, None]:
        """Resume the graph with a user message and stream events.

        ``uploaded_doc_type`` (set by the API when the customer has just uploaded a document via
        /api/kyc/documents) turns this turn into a clear 'a document arrived' signal the agent acts on
        — so it calls the right parse tool — rather than depending on the client's free-text phrasing.
        """
        session = await self.get_session(session_id)
        if not session:
            yield {"type": "error", "message": "Session not found"}
            return
        if session.status == "completed":
            yield {"type": "error", "message": "Conversation already completed"}
            return
        if session.status == self.SUSPENDED_STATUS:
            # The graph is suspended at the human step, so a customer message has nothing to resume INTO: the
            # pending interrupt is waiting for a reviewer's decision, and feeding it a customer's text would
            # hand the review resolver a payload it must refuse. Said plainly rather than silently ignored.
            yield {"type": "error",
                   "message": "This application has been referred for a compliance decision and cannot be "
                              "continued from here"}
            return
        if uploaded_doc_type:
            # a document upload IS this turn — hand the agent an unambiguous note so it parses it
            note = (f"[The customer has just uploaded their {uploaded_doc_type.replace('_', ' ')}. "
                    f"Parse and inspect it now.]")
            user_message = (user_message + "\n\n" + note).strip() if user_message else note
        await self._save_message(session_id, "user", user_message)
        graph = self._get_graph()
        lg_config = {"configurable": {"thread_id": session.thread_id}}
        agent_text = ""
        async for event in self._stream_graph(graph, Command(resume=user_message), lg_config, session):
            if event.get("type") == "agent_message":
                agent_text = event["content"]
            yield event
        if agent_text:
            await self._save_message(session_id, "assistant", agent_text)

    async def _stream_graph(self, graph, input_data, lg_config: dict,
                            session: ChatSession) -> AsyncGenerator[dict, None]:
        tool_names_seen: set[str] = set()
        decided: dict | None = None
        try:
            async for event in graph.astream_events(input_data, config=lg_config, version="v2"):
                kind = event["event"]
                name = event.get("name", "")
                data = event.get("data", {})

                if kind == "on_tool_start":
                    if name and name not in tool_names_seen:
                        tool_names_seen.add(name)
                        yield {"type": "tool_start", "tool": name, "label": "Validating information…"}

                elif kind == "on_tool_end":
                    tool_names_seen.discard(name)
                    yield {"type": "tool_done", "tool": name,
                           "summary": _summarize_tool_result(name, None), "label": "Reviewing details…"}

                elif kind == "on_chat_model_end":
                    output = data.get("output")
                    if output is None:
                        continue
                    has_tool_calls = bool(getattr(output, "tool_calls", None))
                    content = _content_text(output.content)
                    # Customer-facing text: the injected render_message hook decides what (if anything)
                    # of this turn is safe to show the customer (e.g. <say> extraction + scrubbing).
                    clean = self._hooks.render_message(content) if content else ""
                    if clean:
                        yield {"type": "agent_message", "content": clean}
                    if not has_tool_calls:
                        decision = self._hooks.parse_decision(content) if content else None
                        if decision:
                            decided = decision
                            yield {"type": "decision",
                                   "recommendation": decision.get("recommendation"),
                                   "confidence_score": float(decision.get("confidence_score", 0.0)),
                                   "risk_rating": decision.get("risk_rating"),
                                   "evidence_summary": decision.get("evidence_summary", "")}
        except Exception as exc:  # noqa: BLE001
            logger.exception("Chat graph stream error for %s", lg_config)
            yield {"type": "error", "message": str(exc)}
        finally:
            # The session's lifecycle is settled once the graph has stopped running, never at the moment the
            # decision was emitted. A graph that suspends AFTER its decision — waiting for a person — is
            # neither finished nor abandoned, and only the state it came to rest in can tell the two apart.
            if decided is not None:
                try:
                    await self._settle_session(session, decided, lg_config)
                except Exception:  # noqa: BLE001
                    logger.exception("Could not settle session %s after its decision — the session row may "
                                     "still read as active", session.session_id)
            yield {"type": "done"}

    # ── persistence ──────────────────────────────────────────────────────────
    async def _save_message(self, session_id: str, role: str, content: str) -> None:
        async with get_conn() as conn:
            await conn.execute(
                "INSERT INTO chat_messages (id, session_id, role, content, created_at)"
                " VALUES (%s, %s, %s, %s, NOW())",
                (str(uuid.uuid4()), session_id, role, content))
            await conn.commit()

    async def _settle_session(self, session: ChatSession, decision: dict, lg_config: dict) -> None:
        """Record the session's outcome once its graph has stopped running.

        Called after the run rather than at the moment the decision was emitted, because the decision no
        longer settles the lifecycle on its own: a graph may SUSPEND after deciding, to wait for a person.
        Which of those happened is read from the state the graph came to rest in — a snapshot with a ``next``
        step is suspended, one without has finished — so the status reflects what is actually true of the
        session rather than what the last event looked like.

        The distinction matters operationally. A suspended session marked ``completed`` would hide a pending
        human decision from anyone reading the table; marked ``active`` it would be swept as abandoned and
        recorded a second time. It gets its own status, and only a session whose graph really ended is
        completed.

        The injected ``finalize`` hook is called either way and always exactly once. Where a graph performs
        its own governed write as a step (the honest ordering when a pause depends on that write's result),
        the hook is where a caller does whatever is left over — so it must not be skipped for a case that
        happens to be waiting for a reviewer.
        """
        snapshot = await self._get_graph().aget_state(lg_config)
        suspended = bool(snapshot is not None and getattr(snapshot, "next", None))
        status = self.SUSPENDED_STATUS if suspended else "completed"
        rec = decision.get("recommendation")
        async with get_conn() as conn:
            await conn.execute(
                "UPDATE chat_sessions SET status=%s, recommendation=%s, confidence_score=%s,"
                " risk_rating=%s, completed_at=%s WHERE session_id=%s",
                (status, rec, decision.get("confidence_score"), decision.get("risk_rating"),
                 None if suspended else datetime.now(timezone.utc), session.session_id))
            await conn.commit()
        if suspended:
            logger.info("Session %s decided (%s) and is suspended awaiting a human decision",
                        session.session_id, rec)
        if self._hooks.finalize is None:
            return
        messages = (snapshot.values or {}).get("messages", []) if snapshot else []
        await self._hooks.finalize(session, decision, messages)

    async def mark_session_completed(self, session_id: str) -> None:
        """Close a session whose suspended graph has now run to the end.

        Separate from :meth:`_settle_session` because it is reached from a different direction: a reviewer's
        decision resumes the graph, and once that resumed run finishes the session is genuinely over. Without
        this the row would sit at ``suspended`` for ever, describing a wait that has already ended.
        """
        async with get_conn() as conn:
            await conn.execute(
                "UPDATE chat_sessions SET status='completed', completed_at=NOW() WHERE session_id=%s",
                (session_id,))
            await conn.commit()

    def compiled(self, build_graph: Callable[[Any], Any]):
        """A graph compiled against this service's checkpointer, cached per builder.

        A thread must be resumed by the graph that suspended it. Where a caller runs more than one graph over
        one checkpoint store — a live conversational graph and a headless batch one, say — resuming with the
        wrong one routes the resumed run into the wrong node: the state validates, the run proceeds, and the
        work is done by an agent the case was never about. Failing loudly is not possible here (both graphs
        share the state by design), so the caller names which graph a thread belongs to and gets it from here.

        Keyed on the builder OBJECT, so a caller must hold one stable builder per graph. Prefer
        :meth:`alternate`, which keys on a name the caller registered and cannot get that wrong.
        """
        if build_graph not in self._alternates:
            graph_def = build_graph(self._llm)
            self._alternates[build_graph] = (graph_def.compile(checkpointer=self._checkpointer)
                                             if self._checkpointer else graph_def.compile())
        return self._alternates[build_graph]

    def alternate(self, name: str):
        """A registered alternate graph, compiled and cached. Fail-loud on a name nobody registered.

        The named form of :meth:`compiled`, and the one to use: it lets the caller keep its graph builder
        wherever its own dependencies live — including a closure over the governed write — and still get ONE
        compiled instance per graph. Building a graph per request instead compiles a new object every time and
        resumes a suspended thread with a graph other than the one that parked it, which is the exact failure
        the per-graph cache exists to prevent.

        An unregistered name raises rather than falling back to the default graph: resuming a batch thread
        with the conversational graph runs the case through an agent it was never about.
        """
        builders = self._hooks.alternate_graphs or {}
        if name not in builders:
            raise KeyError(
                f"no alternate graph registered as {name!r} — registered: {sorted(builders)}. Resuming with "
                f"the default graph instead would run the case through an agent it was never about.")
        return self.compiled(builders[name])

    async def suspended_state(self, *, thread_id: str, graph=None) -> dict:
        """The checkpointed state of a thread, or ``{}`` when there is none.

        A read-only window onto where a graph came to rest, for a caller that needs a fact the graph produced
        but nothing else does — a briefing written for a human, say. Returns empty rather than raising for an
        unknown thread: a thread that never existed and one that holds nothing are the same answer here.

        The graph is irrelevant to READING state (the checkpoint is the graph's own record of itself), so the
        default is fine here in a way it is not for resuming.
        """
        snapshot = await (graph or self._get_graph()).aget_state(
            {"configurable": {"thread_id": thread_id}})
        return (snapshot.values or {}) if snapshot else {}

    async def resume_suspended(self, *, thread_id: str, payload: dict, graph=None) -> str:
        """Resume a graph suspended at an ``interrupt``, handing it ``payload``. Says where it came to rest.

        The point of resuming — rather than only recording the decision elsewhere — is the TRACE. MLflow
        traces the resumed run under the same ``thread_id``, so whatever the graph does after the pause lands
        in the same session as the work before it. For a case escalated to a person that means the Agent
        Ledger shows one continuous journey (the diligence, the escalation, the human's judgement) rather than
        a story that ends at "escalated to a human".

        Returns one of:
          * ``"not_suspended"`` — the thread held nothing paused: a case decided twice, or one whose graph
            already ran to the end. Not an error; the caller has already recorded the governed decision, and
            resuming is what makes it VISIBLE in the trace, not what makes it true.
          * ``"finished"`` — it resumed and the graph ran to completion. Nothing is waiting on this thread.
          * ``"suspended"`` — it resumed and stopped at another pause, so the thread is still waiting.

        The last two are distinguished by asking the graph, because only the graph knows: whether a run ends
        or pauses again depends on the routing it took, and a caller predicting that from what it submitted is
        guessing at another module's edges. A session left marked as waiting when nothing waits on it never
        gets closed by anything.

        ``graph`` names WHICH graph suspended this thread (see :meth:`compiled`) and matters whenever a caller
        runs more than one over the same checkpoint store. The default is this service's own graph, which is
        right for a thread it started and wrong for one another graph did.
        """
        graph = graph or self._get_graph()
        lg_config = {"configurable": {"thread_id": thread_id}}
        snapshot = await graph.aget_state(lg_config)
        if snapshot is None or not getattr(snapshot, "next", None):
            logger.info("Thread %s has nothing suspended — not resuming", thread_id)
            return "not_suspended"
        await graph.ainvoke(Command(resume=payload), config=lg_config)
        after = await graph.aget_state(lg_config)
        still_waiting = bool(after is not None and getattr(after, "next", None))
        logger.info("Resumed thread %s after human review; it is now %s", thread_id,
                    "waiting at another pause" if still_waiting else "finished")
        return "suspended" if still_waiting else "finished"

    async def sweep_undecided_sessions(self, *, idle_minutes: int, limit: int = 500) -> list[str]:
        """Hand over every session that has gone quiet without ever producing a decision.

        A conversation can stop without a decision for reasons the service cannot distinguish and does not
        need to: the agent finished its work and failed to conclude, a turn errored, or the person simply
        closed the browser. Either way the session holds a conversation nobody recorded, and whoever it was
        about is in no queue.

        SILENCE is the signal, deliberately — not "the journey looks finished". Which steps end the work is
        a property of the graph's own prompt, so a prompt that grows a stage would silently move that line
        and start firing on live conversations. Elapsed time cannot drift out of step with anything.

        ``idle_minutes`` must be long enough that a slow typist is not swept mid-sentence. Returns the
        session ids handed over. Each session is marked before its hook runs, so one that raises is not
        retried on every later sweep, and one failure does not stop the rest.
        """
        async with get_conn() as conn:
            cur = await conn.execute(
                "SELECT s.session_id, s.thread_id, s.segment, s.subject_kind, s.customer_id,"
                "       COALESCE(max(m.created_at), s.created_at) AS last_activity "
                "  FROM chat_sessions s LEFT JOIN chat_messages m ON m.session_id = s.session_id "
                " WHERE s.status = 'active' "
                " GROUP BY s.session_id, s.thread_id, s.segment, s.subject_kind, s.customer_id, s.created_at "
                "HAVING COALESCE(max(m.created_at), s.created_at) < NOW() - make_interval(mins => %s) "
                " ORDER BY last_activity LIMIT %s",
                (idle_minutes, limit))
            rows = await cur.fetchall()
        if not rows:
            return []
        logger.warning("Sweeping %d session(s) that went quiet with no decision (idle > %d min)",
                       len(rows), idle_minutes)
        swept: list[str] = []
        for session_id, thread_id, segment, subject_kind, customer_id, last_activity in rows:
            session = ChatSession(session_id=session_id, thread_id=thread_id,
                                  status=self.UNDECIDED_STATUS, segment=segment,
                                  subject_kind=subject_kind, customer_id=customer_id)
            try:
                # Mark first: a hook that raises must not leave the session eligible on every later sweep.
                async with get_conn() as conn:
                    await conn.execute("UPDATE chat_sessions SET status=%s WHERE session_id=%s",
                                       (self.UNDECIDED_STATUS, session_id))
                    await conn.commit()
                if self._hooks.on_undecided is not None:
                    snapshot = await self._get_graph().aget_state(
                        {"configurable": {"thread_id": thread_id}})
                    messages = (snapshot.values or {}).get("messages", []) if snapshot else []
                    await self._hooks.on_undecided(session, messages)
                swept.append(session_id)
                logger.error("Session %s went quiet at %s with no decision — handed to on_undecided so it "
                             "is not left unrecorded", session_id, last_activity)
            except Exception:  # noqa: BLE001
                logger.exception("Could not hand over quiet session %s — it may be left unrecorded",
                                 session_id)
        return swept


def _content_text(content: Any) -> str:
    """Customer-visible text from an LLM message's content (drops extended-thinking reasoning
    blocks). Mirrors the graph's parser so streamed text matches the decision parse."""
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict) and b.get("type") not in ("reasoning", "thinking", "redacted_thinking"):
                t = b.get("text") or (b.get("content") if isinstance(b.get("content"), str) else "")
                if t:
                    parts.append(t)
        return " ".join(parts)
    if isinstance(content, str):
        s = content.lstrip()
        if s.startswith("[") and ('"summary_text"' in s or '"reasoning"' in s or '"thinking"' in s):
            try:
                blocks, end = json.JSONDecoder().raw_decode(s)
            except (json.JSONDecodeError, ValueError):
                return content
            trailing = s[end:].strip()
            block_text = _content_text(blocks) if isinstance(blocks, list) else ""
            return (f"{block_text} {trailing}".strip()) if block_text else trailing
        return content
    return "" if content is None else str(content)
