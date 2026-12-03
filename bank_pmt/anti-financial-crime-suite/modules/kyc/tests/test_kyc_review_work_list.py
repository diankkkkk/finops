"""The reviewer's work list — what a reviewer is offered, and what has stopped being their problem.

The queue is a cache over ``gold.cdd_records`` and never a system of record, so these test what a reviewer
SEES rather than what is true: a case shown twice is worked twice, and a case shown to nobody is worked by
nobody. Both are failures of the surface, not of the catalog.

Driven against a fake connection that records the SQL, because the behaviour under test is which statements
run and in what order — a live Lakebase would test psycopg.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest

from kyc import review_work_list as wl


class _Conn:
    """Records every statement and its parameters, in order. Commits are counted, not modelled."""

    def __init__(self):
        self.calls: list[tuple[str, tuple]] = []
        self.commits = 0

    description = ()

    async def execute(self, sql, params=()):
        self.calls.append((" ".join(str(sql).split()), tuple(params or ())))
        return self

    async def fetchall(self):
        return []

    async def fetchone(self):
        return None

    async def commit(self):
        self.commits += 1

    def sql_matching(self, needle: str) -> list[tuple[str, tuple]]:
        return [c for c in self.calls if needle in c[0]]


@pytest.fixture
def conn(monkeypatch):
    c = _Conn()

    @asynccontextmanager
    async def _get_conn():
        yield c

    monkeypatch.setattr("agent_framework.db.get_conn", _get_conn)
    return c


def test_a_verdict_that_needs_a_person_is_queued(conn):
    assert asyncio.run(wl.enqueue(cdd_id="01A", customer_id="C1", cdd_decision="review")) is True
    assert conn.sql_matching("INSERT INTO review_queue")


def test_a_straight_through_verdict_is_not_queued(conn):
    """Nobody is owed a decision on a case that cleared, so this is not an error — it is what STP means."""
    assert asyncio.run(wl.enqueue(cdd_id="01A", customer_id="C1", cdd_decision="clear")) is False
    assert conn.calls == []


def test_a_later_verdict_supersedes_the_customers_waiting_ones(conn):
    """The shape a send-back produces: the reviewer's request concludes nothing, so the verdict they acted
    on correctly stays undecided, and the re-review records a fresh one. Both are real rows and both are
    legitimately undecided — so without this the reviewer is offered two entries for one customer, and the
    state in which two entries exist is the state in which the wrong one gets worked."""
    asyncio.run(wl.enqueue(cdd_id="01KZXS6TVTY70NT9ZQBE8HY47D", customer_id="C1", cdd_decision="review"))
    (sql, params), = conn.sql_matching("superseded")
    assert "status = 'pending'" in sql, "a resolved case is history and must not be reopened as superseded"
    assert "cdd_id <" in sql, "supersession must be read off the ULID order, not assumed from insert order"
    assert params == ("C1", "01KZXS6TVTY70NT9ZQBE8HY47D")


def test_supersession_is_scoped_to_the_one_customer(conn):
    """A verdict for one customer says nothing about anybody else's queue position."""
    asyncio.run(wl.enqueue(cdd_id="01B", customer_id="C1", cdd_decision="fail"))
    (sql, _), = conn.sql_matching("superseded")
    assert "customer_id = %s" in sql


def test_supersession_never_signs_anything_off(conn):
    """Only a disposition concludes a case. A superseded verdict is still undecided in the catalog, so
    writing a sign-off here would put a reviewer's name against a decision nobody made."""
    asyncio.run(wl.enqueue(cdd_id="01B", customer_id="C1", cdd_decision="review"))
    (sql, _), = conn.sql_matching("superseded")
    assert "signed_off_by" not in sql and "resolved_at" not in sql


def test_a_superseded_verdict_stays_auditable(conn):
    """It is in the governed record and still undecided, so it must remain askable — it is simply not work
    anybody owes. An unknown status is still refused rather than quietly listing everything."""
    conn.description = []
    asyncio.run(wl.list_work(status="superseded"))
    (sql, params), = conn.sql_matching("FROM review_queue")
    assert "WHERE status = %s" in sql and params == ("superseded",)
    with pytest.raises(ValueError):
        asyncio.run(wl.list_work(status="whatever"))


def test_the_rebuild_actually_runs(conn, monkeypatch):
    """Executed, not read. The phantom-row sweep was first written using a name the function had not imported,
    which every source-inspection test in this file passed straight over — a rebuild only fails when it runs,
    and this one failed on the deployment."""
    import kyc.review_work_list as mod

    monkeypatch.setattr(mod, "result_columns", lambda *a, **k: ([], []), raising=False)
    monkeypatch.setattr("agent_framework.sql.result_columns",
                        lambda *a, **k: (["cdd_id"], []), raising=False)
    conn.description = []
    out = asyncio.run(wl.rebuild_from_catalog(catalog="cat", warehouse_id="w"))
    assert out["found"] == 0 and out["dropped"] == 0
    assert conn.sql_matching("FROM review_queue"), "the sweep never queried the queue"


def test_a_rebuild_drops_queue_rows_the_catalog_has_never_heard_of():
    """A pending row naming a verdict absent from cdd_records is not a case — a reviewer opening it gets an
    error where the pack should be. Three of these existed live, from writes that were reported without
    landing. Dropped rather than resolved: resolving asserts somebody decided it, and nobody did."""
    import inspect

    src = inspect.getsource(wl.rebuild_from_catalog)
    assert "DELETE FROM review_queue WHERE cdd_id = ANY(%s)" in src, (
        "a rebuild leaves phantom rows in the queue, so the reviewer keeps being offered them")
    assert "logger.error" in src.split("phantom")[0][-600:] or "logger.error" in src, (
        "phantom rows are dropped silently, so nobody learns the queue had drifted")
    # Never resolved: that would put a decision on a case nobody decided.
    at = src.index("phantom")
    assert "mark_resolved" not in src[at:]


def test_both_read_paths_offer_the_same_case_first(conn):
    """The queue has two readers — the Lakebase work list and the governed fallback for when it is down —
    and they must agree on ORDER. Ordering one oldest-first and the other newest-first means the case a
    reviewer opens depends on whether the cache happened to be up, which is invisible from the screen.

    Oldest-first is the correct one: a reviewer should take the person who has waited longest, and
    newest-first quietly starves the bottom of the list."""
    import inspect
    from pathlib import Path

    conn.description = []
    asyncio.run(wl.list_work(status="pending"))
    (fast, _), = conn.sql_matching("FROM review_queue")
    assert "ORDER BY queued_at ASC" in fast

    fallback = inspect.getsource(
        __import__("kyc.review_queue", fromlist=["list_reviews"]).list_reviews)
    assert "ORDER BY r.created_at ASC" in fallback, (
        "the governed fallback orders the queue differently from the work list, so the case a reviewer is "
        "offered depends on whether Lakebase is up")

    # And the API says which order it is, so a caller paging it is not told the opposite.
    api = (Path(__file__).parents[1] / "kyc" / "app" / "reviews.py").read_text()
    assert "oldest waiting first" in api and "newest first" not in api
