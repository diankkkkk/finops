"""G9: the case note and the analyst chat meter their real tokens into one kit SpendLedger, per signed-in user, and
refuse with fallback reason budget_spent and a plain message once that user's ceiling is spent. The model is not
called after the ceiling."""
from __future__ import annotations

from fraud_false_decline_demo.backend.ai import budget as B
from fraud_false_decline_demo.backend.ai import chat, note
from fraud_false_decline_demo.backend.ai.chat import LiveChat
from fraud_false_decline_demo.backend.ai.note import LiveCaseNotes, fallback_text
from fraud_false_decline_demo.backend.live import startup

from . import test_case_note as N
from . import test_chat as C

OTHER = "marc.leprince@databricks.com"
NOTE_TOKENS = 1180  # test_case_note.reply: 1000 prompt + 180 completion
CHAT_Q = "How many chargebacks in T3PXTRV?"


def chat_client(n: int = 3) -> C.FakeServiceClient:
    return C.FakeServiceClient([C.text_reply("No tool was called for this.", tokens=30) for _ in range(n)])


def test_one_ledger_per_user_across_note_and_chat(monkeypatch):
    shared = B.OperatorBudget(ceiling=100_000)
    note_client = N.FakeServiceClient(N.reply(N.RECORDED[N.HERO]["text"]))
    notes, live_chat = LiveCaseNotes(note_client, "e", shared), LiveChat(chat_client(), "e", shared)
    assert notes.note(N.response(), N.EMAIL).source == "AI Gateway"
    assert live_chat.answer(CHAT_Q, [], [], N.EMAIL).source == "AI Gateway"
    assert live_chat.answer(CHAT_Q, [], [], OTHER).source == "AI Gateway"
    assert shared.used({"analyst": N.EMAIL}) == NOTE_TOKENS + 30
    assert shared.used({"analyst": OTHER}) == 30 and shared.ledger.total() == NOTE_TOKENS + 60
    assert notes.ledger is live_chat.ledger is shared.ledger
    # Live mode builds both surfaces on the one process-wide budget, with the ceiling from the environment.
    monkeypatch.setattr(B, "_shared", None)
    monkeypatch.setattr(startup, "service_client", lambda: object())
    env = {"FRAUD_DEMO_DATA": "live", B.BUDGET_ENV: "5000"}
    n, c = note.make_case_notes(env=env), chat.make_chat(env=env)
    assert isinstance(n, LiveCaseNotes) and isinstance(c, LiveChat)
    assert n.budget is c.budget is B.shared_budget() and n.budget.ceiling == 5000


def test_spent_budget_refuses_with_a_plain_message_and_no_model_call():
    tight = B.OperatorBudget(ceiling=NOTE_TOKENS)
    note_client = N.FakeServiceClient(N.reply(N.RECORDED[N.HERO]["text"]))
    notes = LiveCaseNotes(note_client, "e", tight)
    assert notes.note(N.response(), N.EMAIL).source == "AI Gateway"
    # The same case again is the cached note (no call, no spend); another case is refused before any call.
    assert notes.note(N.response(), N.EMAIL).source == "AI Gateway"
    out = notes.note(N.response(4113982), N.EMAIL)
    assert out.fallback_reason == "budget_spent" and out.source == "response only"
    assert out.text == fallback_text(N.response(4113982))
    assert len(note_client.api_client.calls) == 1
    # The chat reads the same user's spend and refuses before its first model turn.
    fake = chat_client()
    a = LiveChat(fake, "e", tight).answer(CHAT_Q, [], [], N.EMAIL)
    assert a.fallback_reason == "budget_spent" and a.source == "no answer" and a.text == chat.NO_ANSWER["budget_spent"]
    assert fake.api_client.paths == [] and a.tokens == 0
    # Another signed-in user has their own budget.
    assert LiveChat(chat_client(), "e", tight).answer(CHAT_Q, [], [], OTHER).source == "AI Gateway"
    assert "\u2014" not in chat.NO_ANSWER["budget_spent"]
