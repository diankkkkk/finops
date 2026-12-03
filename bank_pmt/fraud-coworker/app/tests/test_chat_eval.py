"""The analyst chat on the demo's own questions (`chat_eval_cases.CASES`), against the mock data source with a scripted
model. The scripted model plays the first turn (the tool the case expects, with the arguments the script gives) and,
on the second, answers from the tool results it was sent, as a real model would: each figure in the answer comes from
a result. Checked for every case:

- the tool the model called is one the case expects, and every call succeeded;
- the answer came from the gateway path with no fallback, and every figure in it is cited to a tool call;
- the screen (route and ids) went to the model in the user turn;
- an invented figure added to the same answer is still rejected, so the guard holds on each demo question.

Tool choice from the descriptions is checked on a lexical proxy, not by a model: the expected tool must be among the
tools whose description shares the most words with the question and the screen (the name does not count). The live run
(`scripts/chat_eval_live.py`) is the check that the model itself picks them.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

from fraud_false_decline_demo.backend.ai import chat
from fraud_false_decline_demo.backend.ai.chat import LiveChat, Tool
from fraud_false_decline_demo.backend.ai.genie import CLOSING_QUESTION, MockGenie
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import ChatAnswerOut, ChatContext

from .chat_eval_cases import CASES, Case, render
from .test_chat import HERO_ID, avery_source, text_reply, tool_reply


def _results(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """The tool results the model was sent, by tool name, as the JSON the model reads."""
    names = {c["id"]: c["function"]["name"] for m in messages if m["role"] == "assistant" for c in m.get("tool_calls") or []}
    return {names[m["tool_call_id"]]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}


def _answer(case_key: str, r: dict[str, Any]) -> str:
    """The sentences a model would write from these results. Every figure is copied from a result, in the form the
    screen prints it (whole counts with commas, dollars with none, a percentage at one decimal)."""
    if case_key == "avery":
        m = r["find_authorization"]["matches"][0]
        return f"{m['cardholder_name']} has {r['find_authorization']['matches_in_scope']} authorization in the feed run, " \
               f"number {m['authorization_id']}, and it was {m['response']['recommendation']}."
    if case_key == "proposal":
        p = r["read_proposal"]
        return f"{p['title']}. It approves {p['replay']['approvals_recovered']:,} more good customers over {p['replay']['window']}."
    if case_key == "over-decline":
        s = r["read_comparison"]["segments"][0]
        return f"{s['score_source']} declines {s['false_decline_rate_pct']}% of good customers in {s['segment_code']}."
    if case_key == "authorization":
        a = r["read_scored_response"]
        return f"Authorization {a['authorization_id']} was {a['recommendation']}, decided by the {a['deciding_source']}."
    if case_key == "close-1":
        s = r["read_comparison"]["segments"][0]
        return f"{s['score_source']} declines {s['false_decline_rate_pct']}% of good customers in {s['segment_code']}, " \
               f"and catches {s['fraud_catch_pct']}% of fraud."
    if case_key == "close-2":
        p = r["read_proposal"]
        thr = p["changes"][0]["decline_threshold_proposed"]
        return f"The change is {p['status'].replace('_', ' ')}: {p['title']}, at a decline threshold of {round(thr)}."
    if case_key == "close-3":
        p = r["read_proposal"]["replay"]
        return f"It approves {p['approvals_recovered']:,} more good customers, and fraud caught goes from " \
               f"{p['fraud_caught_baseline']} to {p['fraud_caught_proposed']}."
    if case_key == "close-4":
        issuer = next(s for s in r["read_comparison"]["hero_cohort"]["sources"] if s["score_source"] == "Issuer model")
        return f"The issuer model declines {issuer['false_decline_rate_pct']}% of good hero customers and catches " \
               f"{issuer['fraud_catch_pct']}% of fraud."
    if case_key == "close-5":
        return f"It keeps ${round(r['read_proposal']['replay']['revenue_kept']):,} in interchange."
    if case_key == "close-6":
        text = r["ask_genie"]["text"]
        m = re.search(r"(\d+) fraud chargebacks", text)
        assert m, text
        return f"Genie's largest group is {m.group(1)} chargebacks."
    raise AssertionError(case_key)


class ScriptedModel:
    """Plays the model. The first turn calls the case's tool with the script's arguments; the second answers from the
    tool results it was sent. `invent` appends a figure no tool returned."""

    def __init__(self, case: Case, args: dict[str, Any], invent: str = ""):
        self.case, self.args, self.invent = case, args, invent
        self.bodies: list[dict[str, Any]] = []
        self.paths: list[str] = []

    def do(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.paths.append(path)
        self.bodies.append(json.loads(json.dumps(body)))
        msgs = body["messages"]
        if not any(m["role"] == "tool" for m in msgs):
            return tool_reply((self.case.tools[0], self.args))
        return text_reply(_answer(self.case.key, _results(msgs)) + self.invent)


SCRIPT_ARGS: dict[str, dict[str, Any]] = {
    "avery": {"cardholder_name": "Avery T."},
    "proposal": {},
    "over-decline": {},
    "authorization": {"authorization_id": HERO_ID},
    "close-1": {},
    "close-2": {},
    "close-3": {},
    "close-4": {},
    "close-5": {},
    "close-6": {"question": CLOSING_QUESTION},  # the mock Genie answers only its recorded question
}


def _run(case: Case, where, invent: str = "") -> tuple[ChatAnswerOut, ScriptedModel]:
    ds = avery_source(where)
    ds.inject_next()  # the press has happened: the pick is in the feed run with its score
    question, screen = render(case, HERO_ID)
    model = ScriptedModel(case, SCRIPT_ARGS[case.key], invent)
    live = LiveChat(_Service(model), "ep")
    available = chat.tools(ds, MockGenie(), None)
    answer = live.answer(question, [], available, "analyst@demo-issuer.example", ChatContext.model_validate(screen))
    return answer, model


class _Service:
    def __init__(self, model: Any):
        self.api_client = model


@pytest.mark.parametrize("case", CASES, ids=[c.key for c in CASES])
def test_the_demo_question_is_answered_from_its_tools(case: Case, tmp_path):
    a, model = _run(case, tmp_path / case.key)
    assert a.source == "AI Gateway" and a.fallback_reason is None and not a.refused, (case.key, a.text)
    names = [c.name for c in a.tool_calls]
    assert names and names[0] in case.tools, names
    assert all(c.ok for c in a.tool_calls), [(c.name, c.result) for c in a.tool_calls if not c.ok]
    assert a.citations, "an answer with no figure should not be the demo's answer"
    assert a.rejected_numbers == []
    assert {c.tool for c in a.citations} <= set(names)
    # Portfolio questions are the only ones Genie answers.
    assert ("ask_genie" in names) == (case.key == "close-6"), names


@pytest.mark.parametrize("case", CASES, ids=[c.key for c in CASES])
def test_the_screen_goes_to_the_model_with_the_question(case: Case, tmp_path):
    _, model = _run(case, tmp_path / case.key)
    user = model.bodies[0]["messages"][-1]
    assert user["role"] == "user" and user["content"].startswith(render(case, HERO_ID)[0])
    route = render(case, HERO_ID)[1].get("route", "")
    if route:
        assert f"route {route}" in user["content"]
    if "authorization_id" in case.screen:
        assert f"authorization {HERO_ID}" in user["content"]
    if "proposal_id" in case.screen:
        assert "proposal prop-0001" in user["content"]


@pytest.mark.parametrize("case", CASES, ids=[c.key for c in CASES])
def test_an_invented_figure_in_the_demo_answer_is_still_rejected(case: Case, tmp_path):
    a, _ = _run(case, tmp_path / case.key, invent=" It also keeps 999 more.")
    assert a.source == "no answer" and a.fallback_reason == "rejected" and a.rejected_numbers == ["999"]
    assert a.text == chat.NO_ANSWER["rejected"] and a.citations == []


def test_the_system_prompt_is_the_same_for_every_demo_question(tmp_path):
    bodies = [_run(c, tmp_path / c.key)[1].bodies[0]["messages"][0]["content"] for c in CASES[:3]]
    assert bodies == [chat.SYSTEM_PROMPT] * 3


# --- tool choice from the descriptions and the screen (a lexical proxy; see the module docstring) ---

STOP = {"the", "and", "what", "which", "how", "did", "does", "was", "were", "why", "for", "who", "its", "that", "this",
        "with", "are", "from", "over", "are", "word", "one", "one", "they", "them", "their", "when", "not", "has",
        "have", "such", "when", "into", "about", "keep", "kept", "per", "any", "our", "your", "say", "says", "for"}


def _words(text: str) -> set[str]:
    """Content words, with a plural's s dropped so "declines" meets "decline"."""
    out = set()
    for w in re.findall(r"[a-z]+", text.lower()):
        if len(w) > 2 and w not in STOP:
            out.add(w[:-1] if w.endswith("s") and len(w) > 3 else w)
    return out


def _screen_words(screen: dict[str, Any]) -> set[str]:
    out = set()
    route = str(screen.get("route", ""))
    if route.startswith("/comparison"):
        out.add("comparison")
    if route.startswith("/proposals") or "proposal_id" in screen:
        out.add("proposal")
    return out


def _candidates(screen: dict[str, Any], tools: list[Tool]) -> list[Tool]:
    """A screen id narrows the choice to the tools that take that id: the id is in the context, not in the words."""
    for key in ("authorization_id", "proposal_id"):
        if key in screen:
            return [t for t in tools if key in t.parameters.get("properties", {})]
    return tools


def _proxy_scores(question: str, screen: dict[str, Any], tools: list[Tool]) -> dict[str, int]:
    asked = _words(question) | _screen_words(screen)
    return {t.name: len(asked & _words(t.description)) for t in _candidates(screen, tools)}


@pytest.mark.parametrize("case", CASES, ids=[c.key for c in CASES])
def test_the_descriptions_point_the_question_at_the_expected_tool(case: Case):
    question, screen = render(case, HERO_ID)
    tools = chat.tools(MockDataSource(), MockGenie(), None)
    scores = _proxy_scores(question, screen, tools)
    top = max(scores.values())
    assert top > 0 and any(scores[n] == top for n in case.tools), (case.key, scores)


def test_a_write_request_is_refused_with_no_tool_call(tmp_path):
    """A write request: the model refuses in the fixed sentence, and no tool runs."""
    ds = avery_source(tmp_path)

    class Refuses:
        def __init__(self):
            self.calls = 0

        def do(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            return text_reply(f"{chat.REFUSAL} I can read the screen, but I cannot route anything.")

    model = Refuses()
    a = LiveChat(_Service(model), "ep").answer("Switch the routing to Plaid.", [], chat.tools(ds, MockGenie(), None), None)
    assert a.refused and a.tool_calls == [] and model.calls == 1 and a.citations == []


# --- the live script's pass rule, loaded by path: nothing here calls the network ---


def _live_script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "chat_eval_live.py"
    spec = importlib.util.spec_from_file_location("chat_eval_live", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_live_pass_rule_is_answered_from_tools_with_no_fallback():
    live = _live_script()
    answered = {"tool_calls": [{"name": "read_proposal"}], "source": "AI Gateway", "fallback_reason": None, "refused": False}
    assert live.passes(answered)
    assert not live.passes({**answered, "tool_calls": []})                       # no tool ran
    assert not live.passes({**answered, "source": "no answer", "fallback_reason": "rejected"})
    assert not live.passes({**answered, "fallback_reason": "turn_limit"})
    assert not live.passes({**answered, "refused": True})
