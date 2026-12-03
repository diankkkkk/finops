"""Resuming a suspended graph reports where the graph came to REST, not what was submitted to it.

A caller has to know whether anything is still waiting on a thread, because that is what decides whether the
session it belongs to should still say it is waiting. The only authority on that is the graph: whether a
resumed run ends or stops at another pause depends on the routing it took, so a caller predicting it from the
payload it sent is guessing at another module's edges.

The KYC review endpoint did exactly that — it inferred "finished" from the disposition's NAME, and every
outcome that resumed the graph without concluding the review (a reroute) left its session marked as waiting
forever: nothing resumes it again, and the undecided sweep only looks at active sessions.

Run: ``python3 -m pytest libs/tests/test_resume_outcome.py``.
"""
from __future__ import annotations

from typing import Annotated, TypedDict

import pytest
from langgraph.graph import END, StateGraph
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt

from agent_framework.chat_service import ChatService, ChatServiceHooks


class _State(TypedDict, total=False):
    steps: Annotated[list, lambda a, b: (a or []) + (b or [])]
    decision: dict


def _graph(*, pause_again: bool):
    """A graph that pauses, takes a decision, and either ends or pauses a second time."""
    def first_pause(state: _State) -> dict:
        return {"decision": interrupt("who decides?"), "steps": ["first_pause"]}

    def second_pause(state: _State) -> dict:
        interrupt("and now who?")
        return {"steps": ["second_pause"]}

    g = StateGraph(_State)
    g.add_node("first_pause", first_pause)
    g.add_node("second_pause", second_pause)
    g.set_entry_point("first_pause")
    g.add_edge("first_pause", "second_pause" if pause_again else END)
    g.add_edge("second_pause", END)
    return g.compile(checkpointer=InMemorySaver())


def _service():
    return ChatService(hooks=ChatServiceHooks(
        build_graph=lambda llm: None, render_message=str, parse_decision=lambda c: None))


@pytest.mark.asyncio
async def test_a_run_that_ends_reports_finished():
    graph = _graph(pause_again=False)
    cfg = {"configurable": {"thread_id": "t-ends"}}
    await graph.ainvoke({}, config=cfg)                      # runs to the pause and stops there

    outcome = await _service().resume_suspended(
        thread_id="t-ends", payload={"outcome": "concur"}, graph=graph)
    assert outcome == "finished", (
        "the graph ran to the end, so nothing is waiting on this thread and the session must be closable")


@pytest.mark.asyncio
async def test_a_run_that_stops_at_another_pause_reports_suspended():
    """The case a name-based reading gets wrong in the other direction: still waiting, and it must say so."""
    graph = _graph(pause_again=True)
    cfg = {"configurable": {"thread_id": "t-pauses"}}
    await graph.ainvoke({}, config=cfg)

    outcome = await _service().resume_suspended(
        thread_id="t-pauses", payload={"outcome": "request_info"}, graph=graph)
    assert outcome == "suspended", (
        "the graph stopped at a second pause, so somebody is still owed a decision here")


@pytest.mark.asyncio
async def test_a_thread_holding_nothing_is_not_resumed():
    """Distinct from both: there was nothing to resume, so no conclusion about the graph can be drawn."""
    graph = _graph(pause_again=False)
    outcome = await _service().resume_suspended(
        thread_id="never-started", payload={"outcome": "concur"}, graph=graph)
    assert outcome == "not_suspended"


@pytest.mark.asyncio
async def test_the_three_outcomes_are_distinguishable():
    """A boolean cannot carry this: "did not resume" and "resumed and finished" are different facts, and the
    old signature collapsed "resumed" into one value that said nothing about where the graph stopped."""
    ends, pauses = _graph(pause_again=False), _graph(pause_again=True)
    await ends.ainvoke({}, config={"configurable": {"thread_id": "a"}})
    await pauses.ainvoke({}, config={"configurable": {"thread_id": "b"}})
    svc = _service()
    # A populated payload, because LangGraph treats a falsy ``resume`` value as nothing to resume WITH and
    # leaves the graph at its pause — which the outcome then correctly reports as still suspended.
    decision = {"outcome": "concur", "reviewer": "someone"}
    got = {
        await svc.resume_suspended(thread_id="a", payload=decision, graph=ends),
        await svc.resume_suspended(thread_id="b", payload=decision, graph=pauses),
        await svc.resume_suspended(thread_id="c", payload=decision, graph=ends),
    }
    assert got == {"finished", "suspended", "not_suspended"}
