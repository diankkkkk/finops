"""F7 segment metrics (src/eval/segment_metrics.py, FR-5) on its pure parts: 288 segment rows and 2 hero rows,
every rate in [0, 1]; the network_di and issuer_inhouse rows equal T4's own formulas on the same frame (the AC-8
trace); plaid and ews use the source-matrix threshold and fall back to version 1; the DDL carries every column
the app, the agent's read function and the job use."""
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.common import segments
from src.eval import segment_metrics as sm
from src.gates import t4_offline_eval as t4
from src.sim import live_tables as lt

ROOT = Path(__file__).resolve().parents[2]
T_STAR = 430.0


@pytest.fixture(scope="module")
def frame():
    rng = np.random.default_rng(7)
    codes = segments.all_segments()
    per = 300
    n = 72 * per
    seg = np.repeat(codes, per)
    fraud = rng.random(n) < 0.08
    fraud[::per] = True  # every segment has fraud, so every rate is defined
    df = pd.DataFrame({"segment_code": seg, "is_fraud": fraud,
                       "is_hero_cohort": np.isin(seg, segments.HERO_SEGMENTS) & (rng.random(n) < 0.5),
                       "auth_status": rng.choice(["approved", "declined", "referral"], n, p=[0.8, 0.15, 0.05])})
    for s in sm.SOURCES:
        df[s] = np.round(rng.random(n) * 999 * np.where(fraud, 1.0, 0.7), 2)
    return df


@pytest.fixture(scope="module")
def rows(frame):
    matrix = {(c, "plaid"): 500.0 for c in segments.all_segments()[:40]}
    v1 = {c: 700.0 for c in segments.all_segments()}
    return sm.compute(frame, t_star=T_STAR, matrix=matrix, v1=v1)


def test_288_segment_rows_and_2_hero_rows_with_rates_in_range(rows):
    seg = [r for r in rows if r["scope"] == "segment"]
    hero = [r for r in rows if r["scope"] == "hero"]
    assert len(seg) == 288 and {(r["segment_code"], r["score_source"]) for r in seg} == {
        (c, s) for c in segments.all_segments() for s in sm.SOURCES}
    assert [(r["segment_code"], r["score_source"]) for r in hero] == [("HERO", "network_di"), ("HERO", "issuer_inhouse")]
    for r in rows:
        assert all(0 <= r[k] <= 1 for k in ("false_decline_rate", "fraud_catch", "approval_rate"))
        assert r["n_auth"] == r["n_good"] + r["n_fraud"] and r["t_star"] == T_STAR
    assert {r["segment_code"] for r in seg if r["is_hero_segment"]} == set(segments.HERO_SEGMENTS)


def test_network_and_issuer_rows_equal_t4_formulas(frame, rows):
    by = {(r["scope"], r["segment_code"], r["score_source"]): r for r in rows}
    for code, g in frame.groupby("segment_code"):
        base = t4.rates(g["auth_status"] == "declined", g["is_fraud"])
        inh = t4.rates(g["issuer_inhouse"] >= T_STAR, g["is_fraud"])
        nd, ih = by[("segment", code, "network_di")], by[("segment", code, "issuer_inhouse")]
        assert (nd["n_good"], nd["n_fraud"]) == (base["n_good"], base["n_fraud"])
        assert nd["false_decline_rate"] == pytest.approx(base["fdr"], abs=1e-12)
        assert nd["fraud_catch"] == pytest.approx(base["catch"], abs=1e-12)
        assert ih["false_decline_rate"] == pytest.approx(inh["fdr"], abs=1e-12)
        assert ih["fraud_catch"] == pytest.approx(inh["catch"], abs=1e-12)
    hero = frame[frame["is_hero_cohort"]]
    hb, hi = t4.rates(hero["auth_status"] == "declined", hero["is_fraud"]), t4.rates(hero["issuer_inhouse"] >= T_STAR, hero["is_fraud"])
    assert by[("hero", "HERO", "network_di")]["false_decline_rate"] == pytest.approx(hb["fdr"], abs=1e-12)
    assert by[("hero", "HERO", "issuer_inhouse")]["fraud_catch"] == pytest.approx(hi["catch"], abs=1e-12)


def test_referral_is_not_approved_and_score_rules_have_no_review_band(frame, rows):
    code = segments.all_segments()[0]
    g = frame[frame.segment_code == code]
    nd = next(r for r in rows if r["segment_code"] == code and r["score_source"] == "network_di")
    assert nd["approval_rate"] == pytest.approx((g.auth_status == "approved").mean())
    ih = next(r for r in rows if r["segment_code"] == code and r["score_source"] == "issuer_inhouse")
    assert ih["approval_rate"] == pytest.approx(1 - (g.issuer_inhouse >= T_STAR).mean())


def test_plaid_and_ews_use_the_matrix_threshold_else_version_1(rows):
    codes = segments.all_segments()
    plaid = {r["segment_code"]: r for r in rows if r["score_source"] == "plaid"}
    ews = {r["segment_code"]: r for r in rows if r["score_source"] == "ews"}
    assert (plaid[codes[0]]["threshold_used"], plaid[codes[0]]["decision_rule"]) == (500.0, sm.RULE_MATRIX)
    assert (plaid[codes[50]]["threshold_used"], plaid[codes[50]]["decision_rule"]) == (700.0, sm.RULE_V1)
    assert all(r["decision_rule"] == sm.RULE_V1 for r in ews.values())


def test_window_label_and_mlflow_metric_names(rows):
    s, e = datetime(2026, 9, 6, 0, 3, tzinfo=timezone.utc), datetime(2026, 9, 20, 23, 58, tzinfo=timezone.utc)
    assert sm.window_label(s, e) == "the last 15 days"
    m = sm.mlflow_metrics(rows)
    assert len(m) == 290 * 3 and "issuer_inhouse.T3OXTRV.fdr" in m and "network_di.HERO.catch" in m


def ddl_columns(stmt):
    return re.findall(r"^\s*`(\w+)` ", stmt, flags=re.M)


def test_ddl_carries_every_column_written_and_read(rows):
    cols = ddl_columns(lt.ddl_statements("c")[2])
    written = set(rows[0]) | {"metrics_run_id", "mlflow_run_id", "t4_run_id", "computed_at", "window_start", "window_end",
                              "window_label"}
    assert set(cols) == written
    fn = (ROOT / "src" / "schema" / "functions" / "read_segment_metrics.sql").read_text()
    assert set(re.findall(r"\bm\.(\w+)", fn)) <= set(cols)
    app = (ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend" / "datasource.py").read_text()
    comparison = re.search(r"_COMPARISON_SQL = \"\"\"\s*SELECT (.*?)\s*FROM fraud\.segment_metrics", app, flags=re.S).group(1)
    assert {c.strip() for c in comparison.split(",")} <= set(cols)


def test_t4_row_is_champion_only():
    # A candidate T4 run (gate_run config candidate_version) writes plant 'none' rows too. On 10/23 the refresh took a
    # candidate t* and applied it to champion scores, which left every hero segment out of the agent's proposal.
    import re
    from src.eval import segment_metrics as sm
    from src.sim import injector_pick
    q = " ".join(sm.t4_sql("cat").split())
    assert "get_json_object(config, '$.candidate_version') IS NULL" in q and "gate_id = 'T4'" in q
    # Same champion filter as the injector's t* read, so the agent's metrics and the beat 4 pick use one t*.
    norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
    assert norm(sm.t4_sql("cat")) == norm(injector_pick.t_star_sql("cat"))
