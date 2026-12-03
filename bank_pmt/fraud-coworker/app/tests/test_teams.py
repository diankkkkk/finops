"""Teams by segment in the app (coworker parity, Spencer 2026-11-13): the cross-border desk owns X segments and the HERO
cohort, the domestic desk D segments. An approval runs on the proposal's team approver role; the app refuses another
desk's approver, or a draft that spans both desks, before anything is written; the analyst's proposal list reads the
team view. Off when the deployment sets no team groups.

Planted-failure check: `test_plant_no_team_check_is_caught` removes the pre-check and shows the other-desk approval then
gets through to the broker, so the refusal test cannot pass vacuously.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import datasource as ds_mod
from fraud_false_decline_demo.backend.datasource import LiveDataSource
from fraud_false_decline_demo.backend.live.startup import LiveConfig, LiveStartupError
from fraud_false_decline_demo.backend.teams import TeamApprovers, team_of, team_of_segments

from . import fakes
from .test_live_datasource import APPROVER, live_source

XB, DOM = "fraud-xb-approvers", "fraud-dom-approvers"
HERO = ("T3PXTRV", "T3OXTRV", "T3MXTRV")
BUNDLE_SEGMENTS = Path(__file__).resolve().parents[2] / "src" / "common" / "segments.py"


# --- the rule ---------------------------------------------------------------------------------------------------------


def test_the_rule():
    assert [team_of(s) for s in HERO] == ["cross_border"] * 3
    assert team_of("T1ODRET") == "domestic" and team_of("HERO") == "cross_border"
    assert team_of("FALLBACK") is None and team_of("") is None and team_of(None) is None
    assert team_of_segments(HERO) == "cross_border"
    assert team_of_segments(["T3PXTRV", "T1ODRET"]) is None and team_of_segments(["T3PXTRV", "FALLBACK"]) is None


def test_the_app_rule_equals_the_bundles_rule():
    spec = importlib.util.spec_from_file_location("bundle_segments", BUNDLE_SEGMENTS)
    assert spec is not None and spec.loader is not None
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    for code in [*bundle.all_segments(), "HERO", "FALLBACK", ""]:
        assert team_of(code) == bundle.team_of(code), code


def test_group_for():
    t = TeamApprovers(XB, DOM)
    assert t.group_for(HERO) == XB and t.group_for(["T2MDGRO"]) == DOM and t.group_for(["T3PXTRV", "T2MDGRO"]) is None


# --- the config -------------------------------------------------------------------------------------------------------


def _env(**extra):
    env = {"DATABRICKS_WAREHOUSE_ID": "wh", "FRAUD_DEMO_CATALOG": "c", "FRAUD_DEMO_SCORING_ENDPOINT": "e",
           "LAKEBASE_ENDPOINT": "lb", "PGHOST": "h", "PGUSER": "u", "FRAUD_DEMO_FEED_JOB_ID": "1",
           "FRAUD_DEMO_AGENT_JOB_ID": "2", "FRAUD_DEMO_T5_JOB_ID": "3", "FRAUD_DEMO_AGENT_SP": "a",
           "FRAUD_DEMO_APPROVERS_GROUP": "fraud-demo-approvers"}
    env.update(extra)
    return env


def test_team_groups_are_both_or_neither(monkeypatch):
    monkeypatch.setattr("fraud_false_decline_demo.backend.live.startup.REQUIRED_ENV", ())
    off = LiveConfig.from_env(_env())
    assert (off.xb_approvers_group, off.dom_approvers_group) == ("", "")
    # The bundle's default is "off": an app env value may not be empty (a deploy failed on "" on 2026-11-17).
    off2 = LiveConfig.from_env(_env(FRAUD_DEMO_XB_APPROVERS_GROUP="off", FRAUD_DEMO_DOM_APPROVERS_GROUP="OFF"))
    assert (off2.xb_approvers_group, off2.dom_approvers_group) == ("", "")
    on = LiveConfig.from_env(_env(FRAUD_DEMO_XB_APPROVERS_GROUP=XB, FRAUD_DEMO_DOM_APPROVERS_GROUP=DOM))
    assert (on.xb_approvers_group, on.dom_approvers_group) == (XB, DOM)
    with pytest.raises(LiveStartupError, match="both team approver groups"):
        LiveConfig.from_env(_env(FRAUD_DEMO_XB_APPROVERS_GROUP=XB))


# --- the approve path -------------------------------------------------------------------------------------------------


def _teams_source(monkeypatch, groups):
    source, plane, bp = live_source(json_strings=True)
    assert team_of_segments(bp.record.segment_codes) == "cross_border"  # the fixture's hero proposal
    source._team_approvers = TeamApprovers(XB, DOM)
    monkeypatch.setattr(LiveDataSource, "caller_groups", lambda self, fresh=True: frozenset(groups))
    return source, plane, bp


def _approve(monkeypatch, source, bp):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    with TestClient(app) as c:
        app.state.datasource = source
        before = c.get("/api/routing", headers=APPROVER).json()["routing_version"]
        r = c.post(f"/api/proposals/{bp.record.proposal_id}/approve", json={"proposal_hash": bp.record.proposal_digest},
                   headers=APPROVER)
        after = c.get("/api/routing", headers=APPROVER).json()["routing_version"]
    return r, before, after


def test_the_owning_desk_approves(monkeypatch):
    source, _, bp = _teams_source(monkeypatch, {fakes.APPROVERS, XB})
    r, before, after = _approve(monkeypatch, source, bp)
    assert r.status_code == 200, r.text
    assert after != before


def test_the_other_desk_is_refused_and_nothing_is_written(monkeypatch):
    source, _, bp = _teams_source(monkeypatch, {fakes.APPROVERS, DOM})
    r, before, after = _approve(monkeypatch, source, bp)
    assert r.status_code == 403 and r.json() == {"error": "approval_denied", "reason": "other_team"}
    assert after == before


def test_a_draft_spanning_both_desks_is_refused(monkeypatch):
    source, _, bp = _teams_source(monkeypatch, {fakes.APPROVERS, XB, DOM})
    monkeypatch.setattr(TeamApprovers, "group_for", lambda self, segments: None)
    r, before, after = _approve(monkeypatch, source, bp)
    assert r.status_code == 403 and r.json()["reason"] == "cross_team"
    assert after == before


def test_without_teams_one_approvers_group_approves_as_before(monkeypatch):
    source, _, bp = live_source(json_strings=True)
    assert source._team_approvers is None
    monkeypatch.setattr(LiveDataSource, "caller_groups", lambda self, fresh=True: frozenset({fakes.APPROVERS}))
    r, _, _ = _approve(monkeypatch, source, bp)
    assert r.status_code == 200, r.text


def test_both_new_reasons_are_approval_reasons():
    assert {"cross_team", "other_team"} <= set(ds_mod.APPROVAL_REASONS)


# --- the proposal list ------------------------------------------------------------------------------------------------


def test_the_proposal_list_reads_the_team_view_only_when_teams_are_on():
    plane = fakes.live_plane()
    bound = plane.source.bind(fakes.obo_identity(APPROVER))
    bound.proposals()
    assert all("v_routing_proposal_team" not in e.statement for e in plane.log if e.route == "proposals")
    plane2 = fakes.live_plane(team_approvers=TeamApprovers(XB, DOM))
    plane2.source.bind(fakes.obo_identity(APPROVER)).proposals()
    statements = [e.statement for e in plane2.log if e.route == "proposals"]
    assert statements and all("FROM fraud_ops.v_routing_proposal_team p" in s for s in statements)


# --- planted failure --------------------------------------------------------------------------------------------------


def test_plant_no_team_check_is_caught(monkeypatch):
    monkeypatch.setattr(ds_mod.LiveDataSource, "_approve", _approve_without_team_check)
    with pytest.raises(AssertionError):
        test_the_other_desk_is_refused_and_nothing_is_written(monkeypatch)


_real_approve = ds_mod.LiveDataSource._approve


def _approve_without_team_check(self, proposal_id, proposal_hash_):  # the plant: teams off for the check
    saved, self._team_approvers = self._team_approvers, None
    try:
        return _real_approve(self, proposal_id, proposal_hash_)
    finally:
        self._team_approvers = saved
