"""G9: a person's AI budget is a UTC-day window. Each metered call is appended to fraud_ops.ai_spend after the response has
gone, the budget is seeded from today's rows at start, a spent budget is refused with a 429 before any model call,
and dollars appear only from a configured rate that names its source."""

from __future__ import annotations

import json
import threading
import time
from typing import Any

from fraud_false_decline_demo.backend.ai import budget as budget_mod
from fraud_false_decline_demo.backend.ai import spend_store
from fraud_false_decline_demo.backend.ai.budget import OperatorBudget
from fraud_false_decline_demo.backend.ai.chat import REFUSAL, LiveChat
from fraud_false_decline_demo.backend.models import SpendOut

from . import test_chat as C

EMAIL = "fraud.analyst@demo-issuer.example"  # the mock user (router.MOCK_USER)
OTHER = "marc.leprince@databricks.com"
D1, D2 = "2026-10-24", "2026-10-25"
CHAT_Q = "How many chargebacks in T3PXTRV?"
AS_EMAIL = {"X-Forwarded-Email": EMAIL}  # live mode always carries the signed-in user; the mock needs it named here


class Clock:
    """A UTC day we control."""

    def __init__(self, day: str):
        self.day = day

    def __call__(self) -> str:
        return self.day


class FakeSession:
    """The app SP's warehouse session: records each statement, returns canned rows for the startup read."""

    def __init__(self, rows: list[dict[str, Any]] | None = None, fail: bool = False, block: threading.Event | None = None):
        self.rows, self.fail, self.block = rows or [], fail, block
        self.statements: list[tuple[str, str, dict[str, Any]]] = []

    def query(self, route: str, sql: str, **params: Any) -> list[dict[str, Any]]:
        if self.block is not None:
            self.block.wait(5)
        self.statements.append((route, sql, params))
        if self.fail:
            raise RuntimeError("warehouse down")
        return self.rows if route == "ai_spend_today" else []


def _shared(monkeypatch, b: OperatorBudget) -> None:
    monkeypatch.setattr(budget_mod, "_shared", b)


def test_the_row_is_queued_after_the_response_and_written_as_one_statement():
    session = FakeSession()
    writer = spend_store.SpendWriter(lambda: session, start=False)
    b = OperatorBudget(ceiling=10_000, today=Clock(D1))
    b.writer = writer
    fake = C.FakeServiceClient([C.text_reply("No tool was called for this.", tokens=30)])
    a = LiveChat(fake, "e", b).answer(CHAT_Q, [], [], EMAIL)
    assert a.source == "AI Gateway" and a.tokens == 30
    # The request has returned and nothing has reached the warehouse: the row is still on the queue.
    assert session.statements == [] and writer.pending() == 1
    writer.drain_batch()
    route, sql, params = session.statements[0]
    rows = json.loads(params["rows_json"])
    assert route == "ai_spend_insert" and "INSERT INTO fraud_ops.ai_spend" in sql and len(rows) == 1
    assert (rows[0]["analyst"], rows[0]["feature"], rows[0]["tokens"], rows[0]["usage_day"], rows[0]["endpoint"]) == (
        EMAIL, "analyst_chat", 30, D1, "e")
    assert writer.written == 1 and writer.pending() == 0


def test_a_slow_warehouse_does_not_hold_the_answer():
    gate = threading.Event()
    session = FakeSession(block=gate)  # every write waits up to 5 s on the warehouse
    writer = spend_store.SpendWriter(lambda: session)
    b = OperatorBudget(ceiling=10_000, today=Clock(D1))
    b.writer = writer
    fake = C.FakeServiceClient([C.text_reply("No tool was called for this.", tokens=30)])
    try:
        started = time.monotonic()
        a = LiveChat(fake, "e", b).answer(CHAT_Q, [], [], EMAIL)
        assert a.source == "AI Gateway"
        assert time.monotonic() - started < 2.0, "the answer waited on the warehouse write"
    finally:
        gate.set()
    writer.flush()
    assert writer.written == 1


def test_restart_restores_todays_spend_and_a_new_day_starts_clean():
    session = FakeSession(rows=[{"analyst": EMAIL, "tokens": 1000}, {"analyst": OTHER, "tokens": 40}])
    clock = Clock(D1)
    b = OperatorBudget(ceiling=1000, today=clock)
    assert spend_store.restore_today(b, session, D1) == 1040
    assert b.spent({"analyst": EMAIL}) and not b.spent({"analyst": OTHER})
    assert b.used({"analyst": OTHER}) == 40 and b.used_today() == 1040  # the app total is every person today
    assert b.persistence.startswith("fraud_ops.ai_spend")
    _, sql, params = session.statements[0]
    assert params == {"day": D1} and "CAST(:day AS DATE)" in sql
    clock.day = D2  # the next UTC day: yesterday's tokens do not count
    assert not b.spent({"analyst": EMAIL}) and b.used({"analyst": EMAIL}) == 0 and b.used_today() == 0


def test_an_unreadable_table_at_start_starts_at_zero_and_says_so():
    b = OperatorBudget(ceiling=1000, today=Clock(D1))
    assert spend_store.restore_today(b, FakeSession(fail=True), D1) == 0
    assert not b.spent({"analyst": EMAIL}) and "not restored" in b.persistence


def test_a_failed_write_is_retried_then_dropped_and_the_budget_still_counts_it():
    session = FakeSession(fail=True)
    writer = spend_store.SpendWriter(lambda: session, start=False, backoff_s=0)
    b = OperatorBudget(ceiling=1000, today=Clock(D1))
    b.writer = writer
    b.meter({"usage": {"total_tokens": 300}}, {"analyst": EMAIL}, feature="case_note")
    writer.drain_batch()
    assert len(session.statements) == spend_store.ATTEMPTS and writer.dropped == 1 and writer.written == 0
    assert b.used({"analyst": EMAIL}) == 300  # the running budget is unchanged by a failed write


def test_several_queued_rows_go_in_one_statement():
    session = FakeSession()
    writer = spend_store.SpendWriter(lambda: session, start=False)
    b = OperatorBudget(ceiling=1000, today=Clock(D1))
    b.writer = writer
    for n in (10, 20, 30):
        b.meter({"usage": {"total_tokens": n}}, {"analyst": EMAIL}, feature="case_note", ref=f"case-note-{n}")
    assert writer.drain_batch() == 3 and len(session.statements) == 1
    assert [r["tokens"] for r in json.loads(session.statements[0][2]["rows_json"])] == [10, 20, 30]


def test_attach_seeds_the_budget_from_the_table_and_starts_the_writer(monkeypatch):
    session = FakeSession(rows=[{"analyst": EMAIL, "tokens": 250}])

    class Warehouse:
        def as_app(self) -> FakeSession:
            return session

    b = OperatorBudget(ceiling=1000, today=Clock(D1))
    spend_store.attach(b, Warehouse())
    assert b.used({"analyst": EMAIL}) == 250 and isinstance(b.writer, spend_store.SpendWriter)


def test_over_todays_ceiling_the_chat_is_refused_with_a_429_and_no_model_call(client):
    b = OperatorBudget(ceiling=30, today=Clock(D1))
    b.meter({"usage": {"total_tokens": 30}}, {"analyst": EMAIL}, feature="case_note")
    fake = C.FakeServiceClient([C.text_reply("No tool was called for this.", tokens=5)])
    client.app.state.chat = LiveChat(fake, "e", b)
    r = client.post("/api/chat", json={"question": CHAT_Q}, headers=AS_EMAIL)
    assert r.status_code == 429, r.text
    body = r.json()
    assert body["error"] == "budget_spent" and "resets at 00:00 UTC" in body["detail"] and REFUSAL not in body["detail"]
    assert fake.api_client.paths == []  # the model was not called


def test_under_the_ceiling_the_chat_still_answers(client):
    b = OperatorBudget(ceiling=30, today=Clock(D1))
    b.meter({"usage": {"total_tokens": 29}}, {"analyst": EMAIL}, feature="case_note")
    fake = C.FakeServiceClient([C.text_reply("No tool was called for this.", tokens=5)])
    client.app.state.chat = LiveChat(fake, "e", b)
    r = client.post("/api/chat", json={"question": CHAT_Q}, headers=AS_EMAIL)
    assert r.status_code == 200 and r.json()["source"] == "AI Gateway" and len(fake.api_client.paths) == 1


def test_dollars_use_the_tile_price_and_say_it_is_illustrative(client, monkeypatch):
    from fraud_false_decline_demo.backend import datasource as dsm
    b = OperatorBudget(ceiling=100_000)
    _shared(monkeypatch, b)
    b.meter({"usage": {"total_tokens": 2000}}, {"analyst": EMAIL}, feature="case_note")
    monkeypatch.setitem(dsm.ILLUSTRATIVE_PRICE_TABLE, "claude", 0.5)
    out = SpendOut.model_validate(client.get("/api/spend").json())
    assert out.you.usd == 1.0 and out.app_total_usd == 1.0 and out.usd_per_1k_tokens == 0.5
    assert out.usd_rate_source == dsm.USD_RATE_SOURCE and "not a quote" in out.usd_rate_source


def test_the_app_runs_one_worker_because_the_budget_is_per_process():
    # Each uvicorn worker has its own SpendLedger and writer. Two workers would count a person's tokens twice over.
    from .conftest import APP_DIR

    text = (APP_DIR.parent / "resources" / "app.yml").read_text()
    assert '"fraud_false_decline_demo.backend.app:app", "--workers", "1"]' in text
    assert '"--workers", "2"' not in text
