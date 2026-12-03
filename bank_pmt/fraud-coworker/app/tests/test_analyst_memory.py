"""Per-analyst memory (coworker parity, 2026-11-13): decisions are remembered per analyst across sessions, recall is
grounded only in recorded rows, and the live store runs the kit's analyst_memory SQL in schema `coworker`.

Planted-failure checks: `test_plant_recall_ignores_segments_is_caught` and `test_plant_no_record_on_approve_is_caught`
break the rule under test and show the assertions then fail.
"""

from __future__ import annotations

import pytest

from fraud_false_decline_demo.backend import memory
from fraud_false_decline_demo.backend.memory import InProcessMemory, KitLakebaseMemory

ANALYST = "fraud.analyst@demo-issuer.example"  # the mock user (router.MOCK_USER)
OTHER = "someone.else@demo-issuer.example"
PROPOSAL = "prop-0001"
SEGMENTS = ["T3PXTRV", "T3OXTRV", "T3MXTRV"]


@pytest.fixture(autouse=True)
def fresh_memory():
    store = InProcessMemory()
    memory.set_memory(store)
    yield store
    memory.drain()
    memory.set_memory(InProcessMemory())


def _recall(client, headers=None):
    r = client.get(f"/api/proposals/{PROPOSAL}/recall", headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def _approve(client):
    p = client.get("/api/proposals").json()["proposals"][0]
    r = client.post(f"/api/proposals/{PROPOSAL}/approve", json={"proposal_hash": p["proposal_hash"]})
    assert r.status_code == 200, r.text
    memory.drain()


# --- recall is grounded only in recorded decisions -------------------------------------------------------------------


def test_no_prior_decision_means_no_recall(client):
    body = _recall(client)
    assert body == {"proposal_id": PROPOSAL, "recall": None, "decided": 0, "overrides": 0, "label": None}


def test_an_earlier_decision_on_the_same_segments_is_recalled(client):
    memory.record_decision(ANALYST, "prop-0000", "an earlier change", ["T3PXTRV"])
    body = _recall(client)
    assert body["recall"] == "You decided 1 earlier proposal for these segments."
    assert body["decided"] == 1 and body["overrides"] == 0
    assert body["label"] == memory.RECALL_LABEL


def test_an_earlier_override_leads_the_recall(client):
    memory.record_decision(ANALYST, "prop-0000", "an earlier change", ["T3OXTRV"])
    memory.record_decision(ANALYST, "prop-0002", "another", ["T3MXTRV"], override_reason="travel spike was real")
    body = _recall(client)
    assert body["overrides"] == 1 and body["decided"] == 2
    assert body["recall"].startswith("You overrode the agent on 1 earlier proposal for these segments.")


def test_other_segments_other_analysts_and_this_proposal_are_not_recalled(client):
    memory.record_decision(ANALYST, "prop-0003", "different segment", ["T9ZZZZZ"])
    memory.record_decision(OTHER, "prop-0004", "someone else's", ["T3PXTRV"])
    memory.record_decision(ANALYST, PROPOSAL, "this one", SEGMENTS)
    assert _recall(client)["recall"] is None


def test_each_analyst_reads_only_their_own_rows(client):
    memory.record_decision(OTHER, "prop-0004", "someone else's", ["T3PXTRV"])
    assert _recall(client)["recall"] is None
    assert _recall(client, {"X-Forwarded-Email": OTHER})["decided"] == 1


def test_an_unknown_proposal_is_404(client):
    assert client.get("/api/proposals/prop-9999/recall").status_code == 404


# --- the decision paths write the event ------------------------------------------------------------------------------


def test_an_approval_records_one_event_for_the_approver(client, fresh_memory):
    _approve(client)
    rows = fresh_memory.load(ANALYST)
    assert len(rows) == 1 and rows[0]["kind"] == "event" and rows[0]["case_id"] == PROPOSAL
    assert rows[0]["content"].startswith("Approved ") and "[seg:T3MXTRV,T3OXTRV,T3PXTRV]" in rows[0]["content"]
    assert fresh_memory.load(OTHER) == []


def test_an_override_records_the_reason(client, fresh_memory):
    p = client.get("/api/proposals").json()["proposals"][0]
    r = client.post(f"/api/proposals/{PROPOSAL}/override", json={"proposal_hash": p["proposal_hash"], "reason": "known travel pattern"})
    assert r.status_code == 200, r.text
    memory.drain()
    rows = fresh_memory.load(ANALYST)
    assert len(rows) == 1 and rows[0]["content"].startswith("Overrode the agent on ")
    assert "known travel pattern" in rows[0]["content"]


def test_a_memory_failure_never_fails_the_approval(client):
    class Broken:
        def append(self, *a, **k):
            raise RuntimeError("lakebase down")

        def load(self, *a, **k):
            raise RuntimeError("lakebase down")

    memory.set_memory(Broken())
    _approve(client)  # 200, and drain() sees no exception: record_decision is fail-soft
    assert _recall(client)["recall"] is None


# --- the in-process store follows the kit's rules ---------------------------------------------------------------------


def test_an_identical_last_row_is_not_appended_twice_and_load_is_newest_first(fresh_memory):
    fresh_memory.append(ANALYST, "event", "one", "p1")
    fresh_memory.append(ANALYST, "event", "one", "p1")
    fresh_memory.append(ANALYST, "event", "two", "p2")
    assert [r["content"] for r in fresh_memory.load(ANALYST)] == ["two", "one"]


def test_content_is_one_bounded_line():
    assert memory.scrub("a\nb\x00c   d") == "a b c d"
    assert len(memory.scrub("x" * 2000)) == memory.CONTENT_MAX


# --- the live store: the kit's SQL, in schema coworker ----------------------------------------------------------------


class _Conn:
    def __init__(self, log, rows):
        self.log, self.rows = log, rows

    def execute(self, sql, params=None):
        self.log.append((sql, params))
        return self

    def fetchall(self):
        return self.rows

    def transaction(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Pool:
    def __init__(self, rows=()):
        self.log: list = []
        self.rows = list(rows)

    def connection(self):
        return _Conn(self.log, self.rows)


def test_the_live_store_creates_its_own_schema_and_runs_the_kit_sql_there():
    from fins_coworker.mechanics import memory as kit

    pool = _Pool()
    store = KitLakebaseMemory(pool)
    assert store.append(ANALYST, "event", "Approved x [seg:A]", "p1") is True
    sqls = [s for s, _ in pool.log]
    assert sqls[0] == "CREATE SCHEMA IF NOT EXISTS coworker"
    assert sqls[1] == "SET LOCAL search_path TO coworker"
    assert sqls[2:2 + len(kit.ANALYST_MEMORY_DDL)] == list(kit.ANALYST_MEMORY_DDL)
    assert sqls[-2] == "SET LOCAL search_path TO coworker" and sqls[-1].startswith("INSERT INTO analyst_memory")
    assert not any("routing" in s for s in sqls)  # memory never touches routing


def test_the_live_store_loads_newest_first_through_the_kit():
    pool = _Pool(rows=[(2, "event", "b", "p2", "2026-11-13 10:00:00"), (1, "event", "a", "p1", "2026-11-12 10:00:00")])
    rows = KitLakebaseMemory(pool).load(ANALYST, limit=5)
    assert [r["content"] for r in rows] == ["b", "a"]
    assert pool.log[-1][1] == (ANALYST, 5)


# --- planted failures -------------------------------------------------------------------------------------------------


def test_plant_recall_ignores_segments_is_caught(client, monkeypatch):
    real = memory.recall

    def plant(analyst_id, proposal_id, segments, **kw):  # the plant: recall every decision, whatever its segments
        return real(analyst_id, proposal_id, ["T9ZZZZZ", *segments], **kw)

    memory.record_decision(ANALYST, "prop-0003", "different segment", ["T9ZZZZZ"])
    monkeypatch.setattr(memory, "recall", plant)
    with pytest.raises(AssertionError):
        test_other_segments_other_analysts_and_this_proposal_are_not_recalled(client)


def test_plant_no_record_on_approve_is_caught(client, fresh_memory, monkeypatch):
    monkeypatch.setattr(memory, "record_decision_later", lambda *a, **k: None)  # the plant: forget the approval
    with pytest.raises(AssertionError):
        test_an_approval_records_one_event_for_the_approver(client, fresh_memory)
