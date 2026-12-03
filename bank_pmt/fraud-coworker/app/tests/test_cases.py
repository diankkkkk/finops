"""10/21 UI fix 4, "Cases like it": the detail screen's segment line reads the T4 segment rows (AC-8 trace).

Live reads `fraud_ops.t4_offline_result` as the calling user: the test rows of the latest passing unplanted run,
never a planted run or the validation split. Mock serves a fixture in the same row shape and says so in
`source`, so the screen can label it. The pooled rates are counts, round(n * rate) per row as AC-8 derives
them, and a single segment passes its row through unchanged."""

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import MockDataSource, cases_out
from fraud_false_decline_demo.backend.models import CasesOut
from fraud_false_decline_demo.backend.routing import HERO_SEGMENTS

from . import fakes

USER = {"X-Forwarded-Access-Token": "user-obo-token-for-tests", "X-Forwarded-Email": "spencer.cook@databricks.com"}
T4_COLUMNS = {"run_id", "run_ts", "plant", "scope", "split", "n_good", "n_fraud", "fdr_baseline", "fdr_inhouse",
              "catch_baseline", "catch_inhouse", "t_star", "relative_reduction", "ci_low", "ci_high", "passed"}


def _row(scope: str, n_good: int, n_fraud: int, fdr_b: float, fdr_i: float, c_b: float, c_i: float) -> dict:
    return {"scope": scope, "n_good": n_good, "n_fraud": n_fraud, "fdr_baseline": fdr_b, "fdr_inhouse": fdr_i,
            "catch_baseline": c_b, "catch_inhouse": c_i, "t_star": 433.0}


def test_pooling_is_the_ac8_count_rule():
    rows = [_row("A", 1000, 10, 0.1234, 0.0333, 0.9, 1.0), _row("B", 3000, 30, 0.1, 0.02, 0.8, 0.9)]
    out = cases_out(rows, ["A", "B"], t4_run_id="r", source="fraud_ops.t4_offline_result", window="the last 15 days")
    assert (out.n_good, out.n_fraud) == (4000, 40)
    assert out.fdr_baseline == (123 + 300) / 4000 and out.fdr_inhouse == (33 + 60) / 4000
    assert out.catch_baseline == (9 + 24) / 40 and out.catch_inhouse == (10 + 27) / 40
    assert out.t_star == 433.0  # the issuer threshold these rows were measured at, printed on the card
    one = cases_out(rows, ["A"], t4_run_id="r", source="fraud_ops.t4_offline_result", window="w")
    assert (one.fdr_baseline, one.catch_inhouse) == (0.1234, 1.0)
    with pytest.raises(KeyError):
        cases_out(rows, ["A", "C"], t4_run_id="r", source="fraud_ops.t4_offline_result", window="w")


def test_mock_fixture_mirrors_the_t4_rows_and_is_labeled_mock():
    rows = fakes._load("t4_offline_result")
    assert all(set(r) == T4_COLUMNS for r in rows)
    assert {r["scope"] for r in rows} >= {"hero", *HERO_SEGMENTS} and len(rows) == 73
    out = MockDataSource().cases(HERO_SEGMENTS[0])
    assert out.source == "mock fixture" and out.segment_codes == list(HERO_SEGMENTS)
    assert [r.segment_code for r in out.rows] == list(HERO_SEGMENTS)
    other = MockDataSource().cases("T1PDGRO")
    assert other.segment_codes == ["T1PDGRO"] and len(other.rows) == 1


def test_live_reads_the_passing_t4_test_rows_as_the_user():
    plane = fakes.live_plane()
    live = plane.source.bind(fakes.obo_identity(USER))
    out = live.cases(HERO_SEGMENTS[1])
    assert out.source == "fraud_ops.t4_offline_result" and out.t4_run_id == "t4-run-7"
    # The same numbers as the fixture's test rows: not the planted run's 0.5, not the validation 0.4.
    assert out.model_dump(exclude={"source", "t4_run_id"}) == MockDataSource().cases(HERO_SEGMENTS[1]).model_dump(
        exclude={"source", "t4_run_id"})
    (e,) = plane.log
    assert e.route == "cases" and e.token == USER["X-Forwarded-Access-Token"]
    assert "fraud_ops.t4_offline_result" in e.statement and e.parameters["segment_codes"] == ("STRING", ",".join(HERO_SEGMENTS))


def test_routes_mock_and_live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        r = c.get(f"/api/cases/{HERO_SEGMENTS[0]}")
        assert r.status_code == 200 and CasesOut.model_validate(r.json()).source == "mock fixture"
        assert c.get("/api/cases/T9ZZNOPE").status_code == 404

        plane = fakes.live_plane()
        app.state.datasource = plane.source
        r = c.get(f"/api/cases/{HERO_SEGMENTS[0]}")
        assert r.status_code == 401 and r.json() == {"error": "user_identity_required"} and plane.log == []
        r = c.get(f"/api/cases/{HERO_SEGMENTS[0]}", headers=USER)
        assert r.status_code == 200 and r.json()["source"] == "fraud_ops.t4_offline_result"
        plane.tables.t4_offline_result.clear()
        assert c.get(f"/api/cases/{HERO_SEGMENTS[0]}", headers=USER).status_code == 503
