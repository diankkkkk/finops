"""Gate 3 CS-4: `GET /api/queue` lists what waits on the signed-in user under their OBO: each pending proposal,
then the newest good hero customers the current routing declined, one action each, with no engineering names."""

import re

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import coworker
from fraud_false_decline_demo.backend.datasource import STANDUP_FEED_ROWS, MockDataSource
from fraud_false_decline_demo.backend.models import AuthorizationOut, InjectorPickOut, QueueOut

from . import fakes
from .test_live_datasource import APPROVER

RAW = re.compile(r"\b(?:plaid|ews|network_di\w*|issuer_inhouse)\b")


def test_queue_on_mock_lists_the_pending_proposal_then_hero_false_declines(client):
    out = QueueOut.model_validate(client.get("/api/queue").json())
    kinds = [i.kind for i in out.items]
    assert kinds[0] == "proposal" and set(kinds[1:]) <= {"false_decline"} and len(kinds) <= 1 + coworker.QUEUE_DECLINES
    p = out.items[0]
    assert p.action_href == "/proposals" and p.source.startswith("fraud_ops.routing_proposal")
    for i in out.items[1:]:
        assert i.action_href == f"/auth/{i.id}" and i.action_label == "Open"
    assert not [i for i in out.items if RAW.search(i.title + i.detail)]


def test_every_false_decline_is_a_hero_decline_the_issuer_model_scored_low():
    ds = MockDataSource()
    feed = {str(i.request.authorization_id): i for i in ds.feed(200).items}
    for item in ds.queue().items:
        if item.kind == "false_decline":
            a = feed[item.id]
            assert a.context.is_hero_cohort and a.response.recommendation == "decline"
            score = coworker.issuer_score(a.response)
            assert score is not None and score < coworker.ISSUER_LOW
            assert "simulator" not in item.detail.lower() and "simulator" in item.source


def test_no_pending_proposal_leaves_only_declines():
    ds = MockDataSource()
    for p in ds._proposals.values():
        p["status"] = "approved"
    assert [i.kind for i in ds.queue().items if i.kind == "proposal"] == []


def test_live_queue_reads_as_the_user(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    plane = fakes.live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        r = c.get("/api/queue", headers=APPROVER)
        assert c.get("/api/queue").status_code == 401
    assert r.status_code == 200, r.text
    out = QueueOut.model_validate(r.json())
    assert out.data_mode == "live" and out.items and out.items[0].kind == "proposal"
    assert not [e for e in plane.log if e.token == fakes.SERVICE_TOKEN and e.route in ("feed", "proposals")]


# --- P0 #1: the beat 1 hero is pinned first while her current detail reads a decline, once, and drops off when approved ---

def _pick(ds: MockDataSource) -> InjectorPickOut:
    pick = ds.injector_pick()
    assert pick is not None
    return pick


def _pinned(ds: MockDataSource) -> AuthorizationOut:
    pinned = ds.pinned_hero()
    assert pinned is not None
    return pinned


MOCK_PICK_INDEX = 105  # a hero decline the issuer model scored low (fixtures authorizations.json)


def _moved_on(ds: MockDataSource, pick_index: int) -> None:
    """The feed has run past the hero: the newest 200 rows no longer include her."""
    ds._pick = pick_index
    ds._frozen = pick_index + 300


def test_pinned_hero_is_first_when_her_current_detail_is_a_decline():
    ds = MockDataSource()
    _moved_on(ds, MOCK_PICK_INDEX)
    pick = _pick(ds)
    feed_ids = [i.request.authorization_id for i in ds.feed(STANDUP_FEED_ROWS).items]
    assert pick.authorization_id not in feed_ids
    declines = [i for i in ds.queue().items if i.kind == "false_decline"]
    assert declines[0].id == str(pick.authorization_id)
    assert declines[0].action_href == f"/auth/{pick.authorization_id}"
    assert len(declines) <= coworker.QUEUE_DECLINES


def test_pinned_hero_is_not_pinned_once_approved():
    ds = MockDataSource()
    _moved_on(ds, MOCK_PICK_INDEX)
    pid = next(iter(ds._proposals))
    ds.approve(pid, ds._drafted[pid], "approver@databricks.com")
    ds._frozen = ds._cursor()
    ds.inject_next()  # the recorded pick scored at the new routing version: an approval
    pick = _pick(ds)
    assert _pinned(ds).response.recommendation == "approve"
    ids = [i.id for i in ds.queue().items if i.kind == "false_decline"]
    assert str(pick.authorization_id) not in ids


def test_pinned_hero_is_listed_once_when_she_is_also_in_the_newest_rows():
    ds = MockDataSource()
    _moved_on(ds, MOCK_PICK_INDEX)
    ds._frozen = MOCK_PICK_INDEX + 1  # the hero is the newest stream row
    pick = _pick(ds)
    ds.inject_next()  # and an injected copy of her is the newest row of all
    feed_ids = [i.request.authorization_id for i in ds.feed(STANDUP_FEED_ROWS).items]
    assert feed_ids.count(pick.authorization_id) >= 2
    ids = [i.id for i in ds.queue().items if i.kind == "false_decline"]
    assert ids.count(str(pick.authorization_id)) <= 1


def test_the_flag_ignores_the_simulator_label_and_needs_a_low_issuer_score():
    ds = MockDataSource()
    base = AuthorizationOut.model_validate(ds._scored(MOCK_PICK_INDEX))
    fraud_label = base.model_copy(update={"context": base.context.model_copy(update={"is_fraud": True})})
    assert coworker.flagged_decline(fraud_label)  # the label is not an input
    high_issuer = base.model_copy(update={"response": base.response.model_copy(update={"scores": [
        s.model_copy(update={"score": 40.0}) if s.source == "issuer_inhouse" else s for s in base.response.scores]})})
    assert not coworker.flagged_decline(high_issuer)


# --- P1 #2: the Comparison headline is the champion T4 row, and its 42.7% is the row's own relative_reduction ---


def test_t4_headline_is_the_champion_row_with_its_own_relative_reduction(client):
    from fraud_false_decline_demo.backend.models import T4HeadlineOut

    out = T4HeadlineOut.model_validate(client.get("/api/comparison/t4").json())
    row = next(r for r in MockDataSource()._t4 if r["scope"] == "hero")
    assert out.run_id == row["run_id"] and out.run_ts == row["run_ts"]
    assert out.relative_reduction == row["relative_reduction"]
    assert (out.false_decline_baseline, out.false_decline_inhouse) == (row["fdr_baseline"], row["fdr_inhouse"])
    assert (out.catch_baseline, out.catch_inhouse) == (row["catch_baseline"], row["catch_inhouse"])


def test_t4_headline_is_not_ready_without_a_passing_run(client, monkeypatch):
    from fraud_false_decline_demo.backend.models import GateRowsOut, GateRunRowOut

    def failed_only(self):
        return GateRowsOut(source="mock fixture", matrix_run_id="", matrix_rows=[], gate_rows=[GateRunRowOut(
            gate_id="T4", run_id="t4-x", run_ts="2026-10-26T00:00:00Z", git_sha="x", passed=False, metrics={})])

    monkeypatch.setattr(MockDataSource, "gate_rows", failed_only)
    r = client.get("/api/comparison/t4")
    assert r.status_code == 503 and r.json()["error"] == "not_ready"
