"""The injector pick (src/sim/injector_pick.py, FR-4 S17) on its pure parts: a candidate is kept only on a
live response that declines it now in a hero segment with an issuer score below t*; the stored record has
every fraud_ops.injector_pick column and its request and context validate against the app models; the day-of
recheck fails when the endpoint no longer answers as recorded."""
import copy
import json
import re
from datetime import datetime, timezone

import pytest

from src.sim import injector_pick as ip
from src.sim import live_tables as lt
from tests.unit.test_feed_simulator import app_models, recorded  # noqa: F401 - shared fixture

T_STAR = 420.0


def hero_decline(recorded, issuer=100.0, segment="T3OXTRV", rec="decline"):  # noqa: F811
    row, resp = next((r, x) for r, x in recorded if r["is_hero_cohort"] and not r["is_fraud"])
    resp = copy.deepcopy(resp)
    resp.update(recommendation=rec, segment_code=segment)
    for s in resp["scores"]:
        if s["source"] == "issuer_inhouse":
            s["score"] = issuer
    return row, resp


def test_keeps_only_a_live_decline_in_a_hero_segment_below_t_star(recorded):  # noqa: F811
    assert ip.keeps(hero_decline(recorded)[1], T_STAR)
    assert not ip.keeps(hero_decline(recorded, rec="approve")[1], T_STAR)
    assert not ip.keeps(hero_decline(recorded, issuer=T_STAR)[1], T_STAR)  # at t* the proposal still declines
    assert not ip.keeps(hero_decline(recorded, segment="T1PDRET")[1], T_STAR)


def test_choose_sends_each_candidate_until_one_keeps(recorded):  # noqa: F811
    (r1, approve), (r2, keep) = hero_decline(recorded, rec="approve"), hero_decline(recorded)
    r2 = {**r2, "authorization_id": int(r2["authorization_id"]) + 1}
    answers = {int(r1["authorization_id"]): approve, int(r2["authorization_id"]): keep}
    sent = []

    def score(req):
        sent.append(req["authorization_id"])
        return 200, answers[req["authorization_id"]]
    row, resp = ip.choose([r1, r2], score, T_STAR)
    assert row is r2 and resp is keep and sent == [int(r1["authorization_id"]), int(r2["authorization_id"])]
    assert ip.choose([r1], score, T_STAR) == (None, None)
    assert ip.choose([r2], lambda req: (503, None), T_STAR) == (None, None)


def test_candidates_sql_narrows_to_declined_hero_good_below_t_star():
    q = ip.candidates_sql("cat_x", T_STAR)
    assert "e.is_hero_cohort AND NOT e.is_fraud" in q and "e.auth_status = 'declined'" in q
    assert "w.issuer_inhouse_score < 420.0" in q and "f.split = 'test'" in q
    # The beat 1 story ranks first (GAPS P0-3), then the clearest flip.
    assert "END, w.issuer_inhouse_score, e.authorization_id" in q


def test_pick_record_has_every_column_and_validates_against_the_app(recorded):  # noqa: F811
    row, resp = hero_decline(recorded)
    rec = ip.pick_record("123", row, resp, None, t_star=T_STAR, t4_run_id="t4-1", query="SELECT 1",
                         now=datetime(2026, 10, 22, tzinfo=timezone.utc))
    pick_ddl = lt.ddl_statements("c")[1]
    assert tuple(rec) == ip.PICK_COLUMNS == tuple(re.findall(r"^\s*`(\w+)` ", pick_ddl, flags=re.M))
    assert rec["issuer_score"] == 100.0 and rec["routing_version"] == str(resp["routing_version"])
    models = app_models()
    item = models.AuthorizationOut.model_validate({"request": json.loads(rec["request"]), "response": json.loads(rec["response"]),
                                                   "context": json.loads(rec["context"])})
    assert item.request.replay_ref == str(row["authorization_id"]) and item.context.auth_status == "declined"


def test_check_fails_when_the_endpoint_answers_differently(recorded):  # noqa: F811
    row, resp = hero_decline(recorded)
    stored = {"response": json.dumps(resp), "t_star": T_STAR}
    assert ip.check(stored, resp) == []
    moved = {**resp, "recommendation": "approve", "routing_version": "2"}
    problems = ip.check(stored, moved)
    assert any(p.startswith("recommendation") for p in problems) and any(p.startswith("routing_version") for p in problems)
    with pytest.raises(StopIteration):
        ip.issuer_score({"scores": []})


ROUTED = ("T3OXTRV", "T3PXTRV")  # prop-20261022-1: T3MXTRV stays on network rules and still declines after approval


def test_the_pick_comes_only_from_the_segments_the_proposal_routes(recorded):  # noqa: F811
    """Beat 4: an injection from a hero segment the proposal leaves on network rules (T3MXTRV) still declines
    after the approval, so it must never be picked, and a stored one fails the day-of check."""
    assert ip.keeps(hero_decline(recorded, segment="T3PXTRV")[1], T_STAR, ROUTED)
    assert not ip.keeps(hero_decline(recorded, segment="T3MXTRV")[1], T_STAR, ROUTED)
    (r1, m), (r2, o) = hero_decline(recorded, segment="T3MXTRV"), hero_decline(recorded, segment="T3OXTRV")
    r2 = {**r2, "authorization_id": int(r2["authorization_id"]) + 1}
    answers = {int(r1["authorization_id"]): m, int(r2["authorization_id"]): o}
    row, resp = ip.choose([r1, r2], lambda req: (200, answers[req["authorization_id"]]), T_STAR, ROUTED)
    assert row is r2 and resp["segment_code"] == "T3OXTRV"
    q = ip.candidates_sql("cat_x", T_STAR, ROUTED)
    assert "e.segment_code IN ('T3OXTRV', 'T3PXTRV')" in q and "T3MXTRV" not in q
    stored = {"response": json.dumps(m), "t_star": T_STAR}
    assert ip.check(stored, m, ROUTED) == ["segment T3MXTRV is not routed by the pending proposal (T3OXTRV, T3PXTRV)"]


def test_routed_segments_needs_exactly_one_current_pending_hero_proposal():
    one = {"proposal_id": "prop-1", "segment_codes": json.dumps(["T3PXTRV", "T3OXTRV"])}
    assert ip.routed_segments([one]) == ROUTED
    with pytest.raises(SystemExit, match="found 0"):
        ip.routed_segments([])
    with pytest.raises(SystemExit, match="found 2"):
        ip.routed_segments([one, {**one, "proposal_id": "prop-2"}])
    with pytest.raises(SystemExit, match="not hero segments"):
        ip.routed_segments([{**one, "segment_codes": ["T1PDRET"]}])
    with pytest.raises(SystemExit, match="not hero segments"):
        ip.routed_segments([{**one, "segment_codes": ["T3OXTRV'); DROP"]}])
