"""The dock's agent console: the SSE turn (plan steps, tokens, done), the ghost, the spend gate, and the read-only tools.

The loop itself is the kit's (fins_coworker.console); these tests pin what the fraud tile puts on it.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from fins_coworker.budgets import BudgetError  # noqa: F401 (the budget module the tile's gate sits on)

from fraud_false_decline_demo.backend.ai import chat
from fraud_false_decline_demo.backend.ai.budget import OperatorBudget
from fraud_false_decline_demo.backend.ai.chat import READ_TOOLS, LiveChat, MockChat
from fraud_false_decline_demo.backend.ai.genie import MockGenie
from fraud_false_decline_demo.backend.datasource import MockDataSource

from .test_chat import FakeServiceClient, HERO_ID, text_reply, tool_reply

USER = {"X-Forwarded-Email": "analyst@example.com", "X-Forwarded-User": "analyst"}


def frames_of(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse an SSE body into (event, data) frames."""
    out = []
    for block in text.split("\n\n"):
        event, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if event and data is not None:
            out.append((event, data))
    return out


def test_console_ask_streams_the_recorded_answer_with_its_plan_steps(client: TestClient):
    q = "Why was authorization 4100231 declined?"
    r = client.get("/api/console/ask", params={"q": q, "context": json.dumps({"route": "/auth/4100231",
                                                                              "authorization_id": HERO_ID})},
                   headers=USER)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = frames_of(r.text)
    kinds = [e for e, _ in events]
    assert kinds[-1] == "done" and "plan_step" in kinds and "token" in kinds
    running = [d for e, d in events if e == "plan_step" and d.get("phase") == "running"]
    done_steps = [d for e, d in events if e == "plan_step" and d.get("phase") == "done"]
    assert running and len(running) == len(done_steps)
    tokens = "".join(d["delta"] for e, d in events if e == "token")
    final = events[-1][1]
    assert tokens.strip() == final["answer"].strip() and final["source"] == "mock fixture"
    assert not any(c["name"] not in READ_TOOLS for c in final["tool_calls"])


def test_console_ask_on_an_unrecorded_question_says_so_and_shows_no_numbers(client: TestClient):
    r = client.get("/api/console/ask", params={"q": "What is the weather in Leeds?"}, headers=USER)
    final = frames_of(r.text)[-1][1]
    assert final["fallback_reason"] == "no_recording" and final["source"] == "no answer"
    assert final["citations"] == [] and final["tool_calls"] == []


def test_console_ghost_is_empty_in_mock_mode_so_the_pool_is_the_ghost(client: TestClient):
    r = client.get("/api/console/ghost", params={"q": "Why was Avery"}, headers=USER)
    assert r.status_code == 200 and r.json() == {"completion": ""}


def test_live_stream_emits_plan_steps_in_order_then_the_checked_answer():
    fake = FakeServiceClient([
        tool_reply(("read_scored_response", {"authorization_id": HERO_ID})),
        text_reply(f"The network score was 812.0 for authorization {HERO_ID}. The data is synthetic."),
    ])
    live = LiveChat(fake, "ep")
    frames = list(live.stream("Why was it declined?", [], chat.tools(MockDataSource(), MockGenie(), None),
                              "analyst@example.com"))
    kinds = [e for e, _ in frames]
    first_running = kinds.index("plan_step")
    assert frames[first_running][1]["phase"] == "running" and frames[first_running][1]["tool"] == "read_scored_response"
    assert frames[first_running + 1][1]["phase"] == "done"
    assert kinds.index("tool_call") > first_running and kinds.index("token") > kinds.index("tool_call")
    final = frames[-1][1]
    assert kinds[-1] == "done" and final["source"] == "AI Gateway" and final["rejected_numbers"] == []


def test_a_halted_person_is_refused_before_any_model_call():
    fake = FakeServiceClient([text_reply("never reached")])
    spent = OperatorBudget(ceiling=0)  # the person's ceiling is already reached: spent for the day
    frames = list(LiveChat(fake, "ep", spent).stream("Why was it declined?", [],
                                                      chat.tools(MockDataSource(), MockGenie(), None),
                                                      "analyst@example.com"))
    assert fake.api_client.bodies == []
    assert frames[0][0] == "refused" and frames[0][1]["reason"] == "budget_spent"
    assert frames[-1][1]["fallback_reason"] == "budget_spent" and frames[-1][1]["tool_calls"] == []


def test_the_model_is_offered_read_tools_only_and_a_write_name_runs_nothing():
    available = chat.tools(MockDataSource(), MockGenie(), None)
    tools = chat.console_tools(available)
    assert [s["function"]["name"] for s in tools.specs()] == list(READ_TOOLS)
    out = chat.execute(available, "c-9", "approve", {})
    assert out.ok is False and out.source == "none"
    assert out.result == {"error": "there is no tool named approve"}


def test_ghost_drops_the_typed_words_and_long_or_multiline_replies():
    fake = FakeServiceClient([text_reply("Why was Avery T. declined in T3PXTRV?"), text_reply("line one\nline two")])
    live = LiveChat(fake, "ep")
    assert live.ghost("Why was Avery", "analyst@example.com") == " T. declined in T3PXTRV?"
    assert live.ghost("Why was Avery", "analyst@example.com") == ""


def test_mock_stream_replays_the_recorded_turn_through_the_same_frames():
    frames = list(MockChat().stream("Why was authorization 4100231 declined?", [],
                                    chat.tools(MockDataSource(), MockGenie(), None), None))
    assert frames[-1][0] == "done" and frames[-1][1]["source"] == "mock fixture"
    assert any(e == "plan_step" for e, _ in frames)


def test_console_ask_passes_the_docks_answered_turns_to_the_model_as_history(client: TestClient):
    from fraud_false_decline_demo.backend.ai.chat import _ChatDependency
    from fraud_false_decline_demo.backend.app import app

    seen: list[list[Any]] = []
    paces: list[float] = []

    class Recording:
        def stream(self, question, history, available, analyst, context=None, pace_s=0.0):
            seen.append([(t.role, t.content) for t in history])
            paces.append(pace_s)
            yield ("done", {"answer": "ok", "source": "tools", "refused": False, "fallback_reason": None,
                            "tool_calls": [], "citations": [], "rejected_numbers": [], "proposals": [], "tokens": 0})

    app.dependency_overrides[_ChatDependency.__call__] = lambda: Recording()
    try:
        turns = [{"role": "user", "content": "Which segments?"}, {"role": "assistant", "content": "Three travel segments."}]
        client.get("/api/console/ask", params={"q": "And the next one?", "history": json.dumps(turns)}, headers=USER)
        client.get("/api/console/ask", params={"q": "Again", "history": "not json"}, headers=USER)
        many = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(20)]
        client.get("/api/console/ask", params={"q": "Trim", "history": json.dumps(many)}, headers=USER)
    finally:
        app.dependency_overrides.pop(_ChatDependency.__call__, None)
    assert seen[0] == [("user", "Which segments?"), ("assistant", "Three travel segments.")]
    assert seen[1] == []  # a malformed history is no history, never an error
    assert [c for _, c in seen[2]] == [str(i) for i in range(12, 20)]  # the newest eight turns
    assert set(paces) == {0.015}  # the dock route paces the checked answer (Rev 3 F14)
