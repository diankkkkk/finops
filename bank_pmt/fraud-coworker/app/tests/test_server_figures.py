"""NFR-7: no number on screen is computed in the browser. The comparison screen's cohort tiles and the feed's
ground-truth line used to pool rates and sum interchange in React; they now come from two additive routes,
`GET /api/comparison/cohort` and `GET /api/feed/summary`, derived server side from the same rows the
existing routes serve (so a tile equals the table, and the summary equals the visible feed)."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import MockDataSource, cohort_out, feed_summary_out
from fraud_false_decline_demo.backend.models import AuthorizationOut, CohortOut, FeedSummaryOut
from fraud_false_decline_demo.backend.routing import HERO_SEGMENTS

from . import fakes

USER = {"X-Forwarded-Access-Token": "user-obo-token-for-tests", "X-Forwarded-Email": "spencer.cook@databricks.com"}
UI = Path(__file__).parents[1] / "src" / "fraud_false_decline_demo" / "ui"


def _pooled_by_hand(matrix) -> dict[str, tuple[int, int, int, int]]:
    out = {}
    for src in matrix.sources:
        rows = [r for r in matrix.rows if r.segment_code in HERO_SEGMENTS and r.source == src]
        out[src] = (sum(r.n_good for r in rows if r.fdr is not None), sum(r.n_fraud for r in rows if r.catch is not None),
                    sum(round(r.n_good * r.fdr) for r in rows if r.fdr is not None),
                    sum(round(r.n_fraud * r.catch) for r in rows if r.catch is not None))
    return out


def _assert_tiles_trace(cohort: CohortOut, matrix) -> None:
    """P0-2 (GAPS 2026-10-22): the tiles are on the matrix's basis, from the same T4 run, and sit inside its rows."""
    assert cohort.hero_segments == list(HERO_SEGMENTS) and cohort.window == matrix.window
    assert cohort.t4_run_id == matrix.t4_run_id and cohort.matrix_catch == matrix.matrix_catch
    assert [t.score_source for t in cohort.sources] == matrix.sources
    by_hand = _pooled_by_hand(matrix)
    for t in cohort.sources:
        n_good, n_fraud, dg, df = by_hand[t.score_source]
        assert (t.n_good, t.n_fraud, t.declined_good, t.declined_fraud) == (n_good, n_fraud, dg, df), t.score_source
        assert t.false_decline_rate == dg / n_good and t.fraud_catch == df / n_fraud, t.score_source
        assert t.fraud_catch is not None, "the hero cohort always holds fraud in these fixtures"
        fdrs = [r.fdr for r in matrix.rows if r.segment_code in HERO_SEGMENTS and r.source == t.score_source and r.fdr is not None]
        lo, hi = min(fdrs), max(fdrs)
        slack = len(fdrs) / n_good  # round(n * rate) moves each row's count by at most half a customer
        assert lo - slack <= t.false_decline_rate <= hi + slack, (t.score_source, lo, t.false_decline_rate, hi)


def test_mock_cohort_tiles_are_the_hero_rows_pooled():
    m = MockDataSource()
    cohort = m.cohort()
    assert cohort.source == "mock fixture"
    _assert_tiles_trace(cohort, m.source_matrix())
    # Several segments pooled, not one segment's rate passed off as the cohort's.
    seg0 = next(r for r in m.source_matrix().rows if r.segment_code == HERO_SEGMENTS[0] and r.source == "network_di")
    assert cohort.sources[0].n_good > seg0.n_good


def test_cohort_tile_sits_between_its_rows_not_above_them():
    """The audit's P0-2: an aggregate above every member row. Built by hand so the bound is checked off-fixture."""
    m = MockDataSource().source_matrix()
    rows = [r.model_copy(update={"fdr": f, "n_good": n}) if r.segment_code in HERO_SEGMENTS and r.source == "network_di" else r
            for r in m.rows
            for f, n in [{HERO_SEGMENTS[0]: (0.038, 1000), HERO_SEGMENTS[1]: (0.021, 3000)}.get(r.segment_code, (r.fdr, r.n_good))]]
    cohort = cohort_out(m.model_copy(update={"rows": rows}), source="mock fixture")
    net = next(t for t in cohort.sources if t.score_source == "network_di")
    fdrs = [r.fdr for r in rows if r.segment_code in HERO_SEGMENTS and r.source == "network_di" and r.fdr is not None]
    assert min(fdrs) <= net.false_decline_rate <= max(fdrs)


def test_cohort_catch_is_none_with_no_fraud_in_window():
    """Lane A3: a catch over zero fraud is undefined. The tile says "no fraud in window", never 0%."""
    m = MockDataSource().source_matrix()
    rows = [r.model_copy(update={"n_fraud": 0, "catch": None}) if r.source == "plaid" else r for r in m.rows]
    cohort = cohort_out(m.model_copy(update={"rows": rows}), source="mock fixture")
    by_src = {t.score_source: t for t in cohort.sources}
    assert by_src["plaid"].fraud_catch is None and by_src["plaid"].n_fraud == 0
    assert all(t.fraud_catch is not None for s, t in by_src.items() if s != "plaid")


def test_live_cohort_reads_the_source_matrix_as_the_user():
    plane = fakes.live_plane()
    src = plane.source.bind(fakes.obo_identity(USER))
    cohort = src.cohort()
    assert cohort.source == "fraud_ops.t4_source_matrix"
    _assert_tiles_trace(cohort, src.source_matrix())
    assert {e.route for e in plane.log} == {"source_matrix"}
    assert all(e.token == USER["X-Forwarded-Access-Token"] for e in plane.log)


def test_feed_summary_counts_the_rows_in_view():
    m = MockDataSource()
    m.start_feed()
    for src in (m, fakes.live_plane().source.bind(fakes.obo_identity(USER))):
        feed = src.feed(60)
        s = src.feed_summary(60)
        declined_good = [a for a in feed.items if a.context.auth_status == "declined" and not a.context.is_fraud]
        assert s.cursor == feed.cursor and s.in_view == len(feed.items) and s.declined_good == len(declined_good)
        assert s.interchange_rate == 0.02
        assert s.interchange_lost == round(sum(a.request.amount_requested for a in declined_good) * 0.02, 2)
    assert s.declined_good > 0, "vacuous: the live fakes hold no false decline"


def test_feed_summary_counts_only_good_customers_declined():
    """A declined fraud is a catch, not a false decline, and an approved good customer lost no interchange."""
    feed = MockDataSource().feed(1)
    auths = [AuthorizationOut.model_validate(a) for a in fakes._load("authorizations")]
    pick = {}
    for a in auths:
        kind = ("declined" if a.context.auth_status == "declined" else "other", a.context.is_fraud)
        pick.setdefault(kind, a)
    assert set(pick) == {("declined", False), ("declined", True), ("other", False), ("other", True)}
    s = feed_summary_out(feed.model_copy(update={"items": list(pick.values())}))
    good_declined = pick[("declined", False)].request.amount_requested
    assert (s.in_view, s.declined_good, s.interchange_lost) == (4, 1, round(good_declined * 0.02, 2))


def test_routes_mock_and_live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        assert CohortOut.model_validate(c.get("/api/comparison/cohort").json()).source == "mock fixture"
        assert FeedSummaryOut.model_validate(c.get("/api/feed/summary", params={"limit": 60}).json()).in_view >= 0
        assert c.get("/api/feed/summary", params={"limit": 0}).status_code == 422

        plane = fakes.live_plane()
        app.state.datasource = plane.source
        for path in ("/api/comparison/cohort", "/api/feed/summary"):
            r = c.get(path)
            assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}, path
        assert plane.log == []
        assert c.get("/api/comparison/cohort", headers=USER).json()["source"] == "fraud_ops.t4_source_matrix"
        assert c.get("/api/feed/summary", headers=USER).status_code == 200
        plane.tables.t4_source_matrix.clear()
        assert c.get("/api/comparison/cohort", headers=USER).status_code == 503


def test_feed_and_comparison_screens_do_no_arithmetic_on_figures():
    for name in ("comparison.tsx", "index.tsx"):
        text = (UI / "routes" / name).read_text()
        assert ".reduce(" not in text, name
        assert "INTERCHANGE_RATE" not in text, name
        # A rate built from two fields, e.g. declined_good / n_good.
        assert not re.search(r"\b(declined_\w+|n_\w+)\b[^\n;]*\s/\s", text), name
