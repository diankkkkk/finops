"""Gate 3 CS-3: the agent's brief (`GET /api/standup`) is built from queried facts. Each sentence names its source,
every figure in it is one the facts state, and a model phrasing that names a number the facts do not hold is
rejected for the template."""

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import coworker
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import StandupOut

from . import fakes
from .test_live_datasource import APPROVER


def test_standup_route_on_mock_names_a_source_for_every_sentence(client):
    body = client.get("/api/standup").json()
    out = StandupOut.model_validate(body)
    assert out.source == "template" and out.rejected_numbers == [] and out.data_mode == "mock"
    assert out.waiting_on_you == 1
    # Two lines (Spencer 10/26): who is hurt, then the change with its money and the ask.
    assert [s.source.split(" ")[0] for s in out.sentences] == ["fraud_ops.t4_offline_result", "fraud_ops.routing_proposal"]
    assert out.text == " ".join(s.text for s in out.sentences)
    # It names who is hurt first, and asks for the approval it needs.
    assert out.text.startswith("Good 5+ year cardholders") and "waits for your approval" in out.text


def test_figures_are_the_facts_they_cite():
    ds = MockDataSource()
    out = ds.standup("u")
    # Rev 3 §4: line 1 is the routing-segment population ("Cases like it"), not the T4 gate cohort.
    pop = ds.cases("T3PXTRV")
    gate = next(r for r in ds.gate_rows().gate_rows if r.passed).metrics
    p = next(p for p in ds.proposals().proposals if p.status == "pending_approval")
    hurt, money = out.sentences
    assert f"{100 * pop.fdr_baseline:.1f}%" in hurt.numbers and f"{100 * pop.fdr_inhouse:.1f}%" in hurt.numbers
    assert f"{round(pop.n_good * pop.fdr_baseline):,}" in hurt.numbers and f"{pop.n_good:,}" in hurt.numbers
    assert hurt.source.startswith("fraud_ops.t4_offline_result (the three routing segments") and gate is not None
    assert f"${round(p.replay.revenue_kept):,}" in money.numbers  # whole dollars, as the proposal card prints it
    assert f"{p.replay.approvals_recovered:,}" in money.numbers
    assert {f"{p.replay.fraud_caught_baseline:,}", f"{p.replay.fraud_caught_proposed:,}"} <= set(money.numbers)
    assert p.proposal_id in money.source


def test_a_phrasing_with_a_planted_wrong_number_is_rejected():
    ds = MockDataSource()
    template = ds.standup("u").text
    planted = template.replace("11.7%", "17.1%")
    assert planted != template
    out = ds.standup("u", phrase=lambda _t: planted)
    assert out.source == "template" and out.text == template and out.rejected_numbers == ["17.1%"]


def test_a_phrasing_that_keeps_only_stated_numbers_is_used():
    ds = MockDataSource()
    template = ds.standup("u").text
    out = ds.standup("u", phrase=lambda t: "Here is where we stand. " + t)
    assert out.source == "model" and out.text.startswith("Here is where we stand.") and out.rejected_numbers == []
    assert coworker.checked(None, template) == (None, [])


def test_no_pending_proposal_says_so_and_asks_nothing():
    ds = MockDataSource()
    for p in ds._proposals.values():
        p["status"] = "approved"
    out = ds.standup("u")
    assert out.waiting_on_you == 0 and "no pending proposal" in out.text and "approval" not in out.text


def test_live_standup_reads_the_feed_t4_and_proposals_as_the_user(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    plane = fakes.live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        r = c.get("/api/standup", headers=APPROVER)
    assert r.status_code == 200, r.text
    out = StandupOut.model_validate(r.json())
    assert out.data_mode == "live" and out.for_user == APPROVER["X-Forwarded-Email"]
    # Rev 3 §4: line 1 reads the routing-segment population from the T4 run's segment rows.
    assert out.sentences[0].source.startswith("fraud_ops.t4_offline_result (the three routing segments")
    # Every read ran on the signed-in user's token, never the app SP's.
    routes = {e.route for e in plane.log if e.token != fakes.SERVICE_TOKEN}
    assert {"feed", "proposals", "cases"} <= routes
    assert not [e for e in plane.log if e.token == fakes.SERVICE_TOKEN and e.route in ("feed", "proposals", "cases")]


def test_live_standup_without_a_user_token_is_refused(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    plane = fakes.live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        r = c.get("/api/standup")
    assert r.status_code == 401, r.text


def test_the_number_check_takes_whole_figures_and_spelled_out_numbers():
    # Gate-3 review L1: "540" is not allowed by "3,540", and a spelled-out number is a number.
    from fraud_false_decline_demo.backend import coworker

    template = "Replayed over the last 15 days, it approves 2,101 more good customers and keeps $65,602.42 net."
    assert coworker.checked("It approves 101 more good customers.", template) == (None, ["101"])
    assert coworker.checked("Twelve good customers came back.", template) == (None, ["twelve"])
    ok = "It keeps $65,602.42 net for 2,101 customers over 15 days."
    assert coworker.checked(ok, template) == (ok, [])
