"""FR-6: the replay_routing reference on fixed inputs, and the SQL function kept in step with it.
The workspace equality on 3 fixed inputs is AC-9 (tests/gates/test_gate2_agent.py)."""
import datetime as dt
import re
from pathlib import Path

import pytest

from src.agent import replay_reference as rr
from src.common import segments

SQL = (Path(__file__).resolve().parents[2] / "src/schema/functions/replay_routing.sql").read_text()
V1 = {"deciding_source": "network_di_rules", "decline_threshold": 700.0}
CUR = {code: V1 for code in segments.HERO_SEGMENTS + ("T3PDTRV",)}
D = dt.datetime(2026, 9, 28)
START, END = D, D + dt.timedelta(days=15)


def auth(seg, fraud, amount, fraud_score, inhouse, day=0, **other):
    scores = {"network_di_score": other.get("network_di"), "plaid_score": other.get("plaid"), "ews_score": other.get("ews")}
    return {"segment_code": seg, "request_timestamp": D + dt.timedelta(days=day), "amount_requested": amount,
            "is_fraud": fraud, "fraud_score": fraud_score, "issuer_inhouse_score": inhouse, **scores}


ROWS = [
    # T3OXTRV: two good declined by v1 and approved by the issuer model, one good newly declined, two fraud.
    auth("T3OXTRV", False, "120.00", 760.0, 210.0),
    auth("T3OXTRV", False, "80.50", 705.0, 300.0),
    auth("T3OXTRV", False, "40.00", 300.0, 820.0),
    auth("T3OXTRV", False, "60.00", 200.0, 100.0),
    auth("T3OXTRV", True, "900.00", 720.0, 910.0),
    auth("T3OXTRV", True, "450.25", 640.0, 905.0),
    # T3MXTRV: one good declined by v1, approved; one fraud caught by both.
    auth("T3MXTRV", False, "99.99", 700.0, 699.99),
    auth("T3MXTRV", True, "300.00", 701.0, 700.0),
    # Outside the window (day 15 = window_end, half-open) and outside the segment list.
    auth("T3OXTRV", False, "500.00", 900.0, 10.0, day=15),
    auth("T3OXTRV", False, "500.00", 900.0, 10.0, day=-1),
    auth("T3PDTRV", False, "500.00", 900.0, 10.0),
]


def run(**kw):
    args = {"segment_codes": list(segments.HERO_SEGMENTS), "deciding_source": "issuer_inhouse",
            "decline_threshold": 700.0, "review_threshold": 700.0, "window_start": START, "window_end": END, **kw}
    return {r["segment_code"]: r for r in rr.replay(ROWS, CUR, **args)}


def test_counts_per_segment_and_all():
    out = run()
    assert list(out) == ["T3MXTRV", "T3OXTRV", "ALL"]
    ox, mx, al = out["T3OXTRV"], out["T3MXTRV"], out["ALL"]
    assert (ox["n_auth"], ox["n_good"], ox["n_fraud"]) == (6, 4, 2)
    assert (ox["declined_good_current"], ox["declined_good_proposed"]) == (2, 1)
    assert (ox["approvals_recovered"], ox["newly_declined_good"], ox["net_good_declines_avoided"]) == (2, 1, 1)
    assert (ox["fraud_caught_current"], ox["fraud_caught_proposed"]) == (1, 2)
    assert (mx["approvals_recovered"], mx["net_good_declines_avoided"], mx["fraud_caught_proposed"]) == (1, 1, 1)
    for k in ("n_auth", "n_good", "n_fraud", "approvals_recovered", "newly_declined_good", "net_good_declines_avoided",
              "fraud_caught_current", "fraud_caught_proposed"):
        assert al[k] == ox[k] + mx[k], k
    assert al["net_good_declines_avoided"] == al["approvals_recovered"] - al["newly_declined_good"]


def test_money_rounded_and_revenue_net_of_the_fraud_loss_change():
    """Revenue kept (DEMO-PRD S14-S16, Spencer 10/21): fewer good customers declined x the mean recovered
    ticket x 2%, minus the fraud-loss change. Recovered = good, declined today, not declined as proposed."""
    out = run()
    ox, al = out["T3OXTRV"], out["ALL"]
    assert ox["fraud_loss_current"] == 450.25 and ox["fraud_loss_proposed"] == 0.0 and ox["fraud_loss_delta"] == -450.25
    assert ox["avg_ticket"] == 100.25  # (120 + 80.5) / 2: the two recovered goods, not all four
    assert ox["revenue_kept"] == 452.26  # 1 * 100.25 * 0.02 + 450.25 = 452.255, half up
    assert al["avg_ticket"] == 100.16  # (120 + 80.5 + 99.99) / 3 = 100.1633
    assert al["revenue_kept"] == 454.26  # 2 * 100.16 * 0.02 + 450.25 = 454.2564
    assert al["revenue_kept"] == rr.money(al["net_good_declines_avoided"] * al["avg_ticket"] * 0.02
                                          - al["fraud_loss_delta"])


def test_no_recovered_goods_keeps_only_the_fraud_loss_change():
    out = run(decline_threshold=50.0, review_threshold=50.0)  # declines every good: nothing recovered
    ox = out["T3OXTRV"]
    assert ox["avg_ticket"] is None
    assert ox["revenue_kept"] == rr.money(-ox["fraud_loss_delta"])


def test_review_band_splits_recovered_from_not_declined():
    out = run(review_threshold=250.0)  # 300.0 sits in the band: no longer declined, not approved either
    assert out["T3OXTRV"]["approvals_recovered"] == 1
    assert out["T3OXTRV"]["net_good_declines_avoided"] == 1


def test_current_follows_the_active_row():
    cur = {**CUR, "T3OXTRV": {"deciding_source": "issuer_inhouse", "decline_threshold": 700.0}}
    out = {r["segment_code"]: r for r in rr.replay(ROWS, cur, list(segments.HERO_SEGMENTS), "issuer_inhouse", 700.0, 700.0, START, END)}
    assert out["T3OXTRV"]["net_good_declines_avoided"] == 0 and out["T3OXTRV"]["approvals_recovered"] == 0


@pytest.mark.parametrize("kw", [{"deciding_source": "network_di_rules"}, {"deciding_source": "x"},
                                {"review_threshold": 701.0}, {"decline_threshold": 1000.0, "review_threshold": 1000.0}])
def test_bad_arguments_refused(kw):
    with pytest.raises(ValueError):
        run(**kw)


def test_sql_returns_the_reference_columns_in_order():
    returns = re.search(r"RETURNS TABLE \((.*?)\)\nCOMMENT", SQL, re.S).group(1)
    assert tuple(re.findall(r"(\w+) (?:STRING|BIGINT|DOUBLE)", returns)) == rr.COLUMNS
    final = SQL[SQL.rindex("\nSELECT "):]
    for col in rr.COLUMNS:
        assert re.search(rf"\b{col}\b", final), col


def test_sql_matches_reference_semantics():
    body = SQL.split("RETURN\n", 1)[1]
    assert "e.request_timestamp >= replay_routing.window_start" in body
    assert "e.request_timestamp < replay_routing.window_end" in body
    assert "prop_score >= replay_routing.decline_threshold" in body
    assert "prop_score < replay_routing.review_threshold" in body
    assert "WHEN 'network_di_rules' THEN CAST(e.fraud_score AS DOUBLE)" in body
    allowed = re.search(r"deciding_source IN \(([^)]*)\)", body).group(1)
    assert tuple(s.strip(" '") for s in allowed.split(",")) == rr.PROPOSED_SOURCES
    assert "rule_version_status = 'active'" in body and "* 0.02" in body
    # Revenue kept: mean recovered ticket, net of the fraud-loss change (the reference's _summary).
    assert "avg(CASE WHEN NOT is_fraud AND cur_declined AND NOT prop_declined THEN amount END)" in body
    assert "* 0.02 - (loss_prop - loss_cur)" in body


def test_sql_is_read_only():
    body = re.sub(r"--.*", "", SQL.split("RETURN\n", 1)[1]).upper()
    for verb in ("INSERT", "UPDATE", "DELETE", "MERGE", "DROP", "ALTER", "CREATE", "GRANT", "TRUNCATE", "COPY INTO"):
        assert not re.search(rf"\b{verb}\b", body), verb
