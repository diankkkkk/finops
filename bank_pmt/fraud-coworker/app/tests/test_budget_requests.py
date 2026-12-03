"""AI budget requests and approvals, on the kit's budget module (issue #82): the routes, self-approval, the durable log
round trip, the cache that makes a raise reach the ceiling without a redeploy, and the fail-soft read."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from fins_coworker.budgets import BudgetEvent, MemoryBudgetStore, ceiling_for

from fraud_false_decline_demo.backend.ai import budget as budget_mod
from fraud_false_decline_demo.backend.ai.budget import GRANT_CACHE_SECONDS, OperatorBudget
from fraud_false_decline_demo.backend.ai.budget_store import INSERT_SQL, WarehouseBudgetStore
from fraud_false_decline_demo.backend import datasource as dsm

EMAIL = "fraud.analyst@demo-issuer.example"  # the mock user (router.MOCK_USER)
APPROVERS = "fraud-demo-approvers"
AS_EMAIL = {"X-Forwarded-Email": EMAIL}
CO_APPROVER = "fraud.coapprover@demo-issuer.example"  # a second person in the approvers group (four-eyes)
AS_CO_APPROVER = {"X-Forwarded-Email": CO_APPROVER}
# The budget's day is the real UTC day, as in production; the routes stamp real time, so a fixed day would close early.
TODAY = datetime.now(UTC).date().isoformat()
NOW = datetime.fromisoformat(f"{TODAY}T12:00:00+00:00")


class Clock:
    def __init__(self, t: float = 0.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def _budget(monkeypatch, store=None, *, ceiling: int = 1000, clock: Clock | None = None) -> OperatorBudget:
    b = OperatorBudget(ceiling=ceiling, today=lambda: TODAY, clock=clock or Clock())
    b.attach_store(store or MemoryBudgetStore(), approvers_group=APPROVERS)
    monkeypatch.setattr(budget_mod, "_shared", b)
    return b


# --- the routes -------------------------------------------------------------------------------------------------------


def test_a_person_asks_for_more_and_an_approver_approves_and_the_ceiling_rises(client, monkeypatch):
    b = _budget(monkeypatch)
    b.meter({"usage": {"total_tokens": 1200}}, {"analyst": EMAIL})
    assert b.spent({"analyst": EMAIL}) is True  # the chat's 429 check reads this

    asked = client.post("/api/budget/requests", json={"tokens": 500, "reason": "Disputes review"}, headers=AS_EMAIL)
    assert asked.status_code == 200 and asked.json()["status"] == "pending"
    assert asked.json()["deduplicated"] is False

    approved = client.post(f"/api/budget/requests/{asked.json()['request_id']}/approve",
                           json={"reason": "Approved for the call"}, headers=AS_CO_APPROVER)
    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "approved" and body["decided_by"] == CO_APPROVER
    assert body["self_approved"] is False  # four-eyes: a second person approved
    assert body["already_decided"] is False

    # The raise applies with no redeploy: the next check and the spend tile both see 1500.
    assert b.ceiling_of({"analyst": EMAIL}) == 1500
    assert b.spent({"analyst": EMAIL}) is False
    spend = client.get("/api/spend", headers=AS_EMAIL).json()
    assert spend["you"]["ceiling"] == 1500


def test_a_request_already_pending_is_returned_not_doubled(client, monkeypatch):
    _budget(monkeypatch)
    first = client.post("/api/budget/requests", json={"tokens": 100000, "reason": "one"}, headers=AS_EMAIL).json()
    again = client.post("/api/budget/requests", json={"tokens": 250000, "reason": "two"}, headers=AS_EMAIL).json()
    assert again["request_id"] == first["request_id"] and again["deduplicated"] is True
    assert again["tokens"] == 100000


def test_a_second_approval_of_a_decided_request_changes_nothing(client, monkeypatch):
    b = _budget(monkeypatch)
    rid = client.post("/api/budget/requests", json={"tokens": 400, "reason": "need"}, headers=AS_EMAIL).json()["request_id"]
    client.post(f"/api/budget/requests/{rid}/approve", json={"reason": "first"}, headers=AS_CO_APPROVER)
    again = client.post(f"/api/budget/requests/{rid}/approve", json={"reason": "second"}, headers=AS_CO_APPROVER)
    assert again.status_code == 200 and again.json()["already_decided"] is True
    assert again.json()["decision_reason"] == "first"
    assert b.ceiling_of({"analyst": EMAIL}) == 1400  # counted once


def test_a_person_outside_the_approvers_group_cannot_approve_or_open_the_panel(client, monkeypatch):
    _budget(monkeypatch)
    rid = client.post("/api/budget/requests", json={"tokens": 400, "reason": "need"}, headers=AS_EMAIL).json()["request_id"]
    monkeypatch.setattr(dsm.MockDataSource, "caller_groups", lambda self, *, fresh=True: frozenset())
    refused = client.post(f"/api/budget/requests/{rid}/approve", json={"reason": "me too"}, headers=AS_EMAIL)
    assert refused.status_code == 403 and refused.json()["error"] == "approvers_only"
    assert client.get("/api/budget/admin").status_code == 403
    assert client.get("/api/budget", headers=AS_EMAIL).json()["is_approver"] is False


def test_the_panel_lists_each_persons_spend_and_ceiling_and_the_pending_requests(client, monkeypatch):
    b = _budget(monkeypatch)
    b.meter({"usage": {"total_tokens": 1200}}, {"analyst": EMAIL})
    b.meter({"usage": {"total_tokens": 30}}, {"analyst": "someone.else@x"})
    client.post("/api/budget/requests", json={"tokens": 500, "reason": "need it"}, headers=AS_EMAIL)
    admin = client.get("/api/budget/admin").json()
    rows = {r["principal"]: r for r in admin["rows"]}
    assert rows[EMAIL]["spent_tokens"] == 1200 and rows[EMAIL]["ceiling_tokens"] == 1000 and rows[EMAIL]["halted"] is True
    assert rows["someone.else@x"]["halted"] is False
    assert [r["status"] for r in admin["requests"]] == ["pending"]
    assert admin["price_label"] == "illustrative, not a quote"


@pytest.mark.parametrize(("path", "payload"), [
    ("/api/budget/requests", {"tokens": 0, "reason": "need it"}),
    ("/api/budget/requests", {"tokens": 5, "reason": "x"}),
    ("/api/budget/requests", {"tokens": 5, "reason": "need it", "extra": 1}),
])
def test_a_malformed_request_is_refused_before_anything_is_written(client, monkeypatch, path, payload):
    b = _budget(monkeypatch)
    assert client.post(path, json=payload, headers=AS_EMAIL).status_code == 422
    assert b.store is not None and b.store.events(TODAY) == []


def test_a_request_with_no_record_attached_is_unavailable_not_silent(client, monkeypatch):
    b = OperatorBudget(ceiling=1000, today=lambda: TODAY)
    monkeypatch.setattr(budget_mod, "_shared", b)
    r = client.post("/api/budget/requests", json={"tokens": 5, "reason": "need it"}, headers=AS_EMAIL)
    assert r.status_code == 503 and r.json()["error"] == "unavailable"


# --- the kit's rules, through the budget object ------------------------------------------------------------------------


def test_an_approval_after_the_request_expired_is_refused(monkeypatch):
    b = _budget(monkeypatch)
    req, _ = b.request_more({"analyst": EMAIL}, 500, "need", now=NOW)
    with pytest.raises(Exception) as expired:
        b.approve_request(req.request_id, {"email": CO_APPROVER, "groups": [APPROVERS]}, "late",
                          now=NOW + timedelta(minutes=20))  # the request lives 900 seconds
    assert getattr(expired.value, "code", "") == "expired"


def test_the_ceiling_reads_a_raise_written_by_another_process_only_after_the_cache_window(monkeypatch):
    store = MemoryBudgetStore()
    clock = Clock(0.0)
    b = _budget(monkeypatch, store, clock=clock)
    assert b.ceiling_of({"analyst": EMAIL}) == 1000
    # A second process approves a raise straight into the shared log.
    req, _ = b.request_more({"analyst": EMAIL}, 700, "need", now=NOW)
    store.append(BudgetEvent(kind="approve", event_id="other-proc", request_id=req.request_id, principal=EMAIL,
                             budget_window=TODAY, at=NOW, actor=EMAIL, tokens=700, reason="other"))
    assert b.ceiling_of({"analyst": EMAIL}) == 1000  # within the cache window: the old value
    clock.t = GRANT_CACHE_SECONDS + 1
    assert b.ceiling_of({"analyst": EMAIL}) == 1700


def test_an_unreadable_log_keeps_the_base_ceiling_and_never_invents_a_raise(monkeypatch):
    class Broken:
        def append(self, event):
            raise RuntimeError("warehouse down")

        def events(self, budget_window):
            raise RuntimeError("warehouse down")

    b = _budget(monkeypatch, Broken())
    assert b.ceiling_of({"analyst": EMAIL}) == 1000


# --- the warehouse store --------------------------------------------------------------------------------------------


class _FakeWarehouse:
    """Stands in for the app SP session: records the INSERT's JSON rows, and answers the day read from them as the
    warehouse would, with timestamps that come back without a zone."""

    def __init__(self):
        self.rows: list[dict] = []
        self.statements: list[str] = []

    def query(self, name, sql, **params):
        self.statements.append(name)
        if sql == INSERT_SQL:
            for record in json.loads(params["rows_json"]):
                self.rows.append({**record, "at": record["event_at"].replace("+00:00", "")})
                self.rows[-1].pop("event_at")
                self.rows[-1]["expires_at"] = (record.get("expires_at") or "").replace("+00:00", "") or None
            return []
        return [r for r in self.rows if r["budget_window"] == params["day"]]


def test_the_warehouse_store_round_trips_the_rows_and_reads_naive_timestamps_as_utc():
    wh = _FakeWarehouse()
    store = WarehouseBudgetStore(lambda: wh)
    b = OperatorBudget(ceiling=1000, today=lambda: TODAY)
    b.attach_store(store, approvers_group=APPROVERS)
    req, _ = b.request_more({"analyst": EMAIL}, 300, "need it", now=NOW)
    b.approve_request(req.request_id, {"email": CO_APPROVER, "groups": [APPROVERS]}, "ok", now=NOW + timedelta(minutes=1))
    events = store.events(TODAY)
    assert [e.kind for e in events] == ["request", "approve"]
    assert all(e.at.tzinfo is not None for e in events)
    assert ceiling_for(store, b.policy(), EMAIL, TODAY) == 1300
    assert set(wh.statements) == {"ai_budget_insert", "ai_budget_day"}


def test_the_insert_is_one_statement_over_the_declared_columns():
    assert "fraud_ops.ai_budget_events" in INSERT_SQL
    for column in ("event_id", "kind", "request_id", "principal", "budget_window", "`at`", "tokens", "self_approved"):
        assert column in INSERT_SQL


def test_the_budget_policy_is_the_base_ceiling_and_refuses_self_approval(monkeypatch):
    b = _budget(monkeypatch, ceiling=777)
    policy = b.policy()
    assert policy.base_tokens == 777 and policy.allow_self_approval is False
    assert policy.is_approver({"email": "x", "groups": [APPROVERS]}) is True
    assert policy.is_approver({"email": "x", "groups": ["other"]}) is False


def test_the_last_run_label_follows_the_current_status_of_its_draft():
    from fraud_false_decline_demo.backend.datasource import outcome_from_statuses

    assert outcome_from_statuses({"pending_approval"}) == "pending_approval"
    assert outcome_from_statuses({"approved", "superseded"}) == "approved"
    assert outcome_from_statuses({"superseded"}) == "superseded"
    assert outcome_from_statuses(set()) is None  # nothing to read: the cached label stays


def test_no_tile_defines_its_own_price_table_the_kit_one_is_the_only_one():
    # Issue #84, done when: the fraud app imports the kit's illustrative price table and keeps no copy of it.
    import inspect

    from fraud_false_decline_demo.backend import datasource as dsm
    from fins_coworker.mechanics import gateway

    assert dsm.ILLUSTRATIVE_PRICE_TABLE is gateway.ILLUSTRATIVE_PRICE_TABLE
    assert not hasattr(dsm, "TOKEN_PRICE_PER_1K") and not hasattr(dsm, "_price_per_1k")
    assert "0.012" not in inspect.getsource(dsm)  # no rate typed in the tile


def test_a_budget_record_that_cannot_be_written_is_a_503_the_person_can_read(client, monkeypatch):
    class DownSession:
        def query(self, name, sql, **params):
            raise RuntimeError("table not found")

    _budget(monkeypatch, WarehouseBudgetStore(lambda: DownSession()))
    asked = client.post("/api/budget/requests", json={"tokens": 5, "reason": "need it"}, headers=AS_EMAIL)
    assert asked.status_code == 503 and asked.json()["error"] == "unavailable"
    assert client.get("/api/budget", headers=AS_EMAIL).status_code == 503


def test_the_requester_cannot_approve_their_own_raise(client, monkeypatch):
    b = _budget(monkeypatch)
    asked = client.post("/api/budget/requests", json={"tokens": 500, "reason": "Disputes review"}, headers=AS_EMAIL).json()
    refused = client.post(f"/api/budget/requests/{asked['request_id']}/approve",
                          json={"reason": "my own"}, headers=AS_EMAIL)
    assert refused.status_code == 403 and refused.json()["error"] == "self-approval-disallowed"
    assert b.ceiling_of({"analyst": EMAIL}) == 1000  # nothing was granted
    panel = client.get("/api/budget/admin", headers=AS_CO_APPROVER).json()
    assert [(r["request_id"], r["status"]) for r in panel["requests"]] == [(asked["request_id"], "pending")]

