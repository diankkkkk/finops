"""Beat 2 source matrix (parent note 10/21, gate 1 AC-25): which source has the fewest false declines in each
segment when every source is held to the same fraud catch.

Live reads `fraud_ops.t4_source_matrix` as the calling user: the rows of the latest passing unplanted T4 run, never
a planted run's. Mock serves a fixture in the same row shape and says so in `source`. The winner flag is the
T4 job's `is_lowest_fdr`, passed through, never recomputed."""

from collections import defaultdict

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import SourceMatrixOut
from fraud_false_decline_demo.backend.routing import HERO_SEGMENTS

from . import fakes

USER = {"X-Forwarded-Access-Token": "user-obo-token-for-tests", "X-Forwarded-Email": "spencer.cook@databricks.com"}
MATRIX_COLUMNS = {"run_id", "run_ts", "plant", "segment_code", "source", "n_good", "n_fraud", "threshold_used", "fdr",
                  "catch", "is_lowest_fdr"}
SOURCES = ["network_di", "plaid", "ews", "issuer_inhouse"]


def _winners(rows) -> dict[str, set[str]]:
    win = defaultdict(set)
    for r in rows:
        if r["is_lowest_fdr"]:
            win[r["segment_code"]].add(r["source"])
    return win


def test_mock_fixture_mirrors_the_t4_matrix_rows_and_is_labeled_mock():
    rows = fakes._load("t4_source_matrix")
    assert rows and all(set(r) == MATRIX_COLUMNS for r in rows)
    by_seg = defaultdict(list)
    for r in rows:
        by_seg[r["segment_code"]].append(r)
    for seg, rs in by_seg.items():
        assert sorted(r["source"] for r in rs) == sorted(SOURCES), seg
        assert all(r["n_fraud"] >= 30 for r in rs), seg  # gate 1 MATRIX_MIN_FRAUD
        best = min(r["fdr"] for r in rs)
        assert {r["source"] for r in rs if r["is_lowest_fdr"]} == {r["source"] for r in rs if r["fdr"] == best}, seg
    win = _winners(rows)
    # The same two facts the gate 1 test asserts on the real run.
    assert all(win[s] == {"issuer_inhouse"} for s in HERO_SEGMENTS)
    assert any("issuer_inhouse" not in w for w in win.values()), "no segment won by another source"

    out = MockDataSource().source_matrix()
    assert out.source == "mock fixture" and out.sources == SOURCES and out.hero_segments == list(HERO_SEGMENTS)
    assert [r.segment_code for r in out.rows[:8]] == [HERO_SEGMENTS[0]] * 4 + [HERO_SEGMENTS[1]] * 4
    assert [r.source for r in out.rows[:4]] == SOURCES
    assert len(out.rows) == len(rows)


def test_live_reads_the_passing_run_matrix_as_the_user():
    plane = fakes.live_plane()
    out = plane.source.bind(fakes.obo_identity(USER)).source_matrix()
    assert out.source == "fraud_ops.t4_source_matrix" and out.t4_run_id == "t4-run-7"
    # The passing run's flags, not the planted run's (where the network score "wins" everywhere).
    assert out.model_dump(exclude={"source", "t4_run_id"}) == MockDataSource().source_matrix().model_dump(
        exclude={"source", "t4_run_id"})
    (e,) = plane.log
    assert e.route == "source_matrix" and e.token == USER["X-Forwarded-Access-Token"]
    assert "fraud_ops.t4_source_matrix" in e.statement and e.parameters == {}


def test_routes_mock_and_live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        r = c.get("/api/source-matrix")
        assert r.status_code == 200 and SourceMatrixOut.model_validate(r.json()).source == "mock fixture"

        plane = fakes.live_plane()
        app.state.datasource = plane.source
        r = c.get("/api/source-matrix")
        assert r.status_code == 401 and r.json() == {"error": "user_identity_required"} and plane.log == []
        r = c.get("/api/source-matrix", headers=USER)
        assert r.status_code == 200 and r.json()["source"] == "fraud_ops.t4_source_matrix"
        plane.tables.t4_source_matrix.clear()
        assert c.get("/api/source-matrix", headers=USER).status_code == 503
