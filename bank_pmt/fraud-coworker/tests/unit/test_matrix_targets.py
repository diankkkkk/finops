"""GAPS P2-18 and P2-18b: believable false-decline rates at 80% catch, offline on the configured seed
(src/data/generator/matrix_probe.py). The fast tests read the three simulated sources on the first 32 chunks. The
full test (FRAUD_PROBE_FULL=1, about 100 s) builds the issuer proxy on all 64 chunks (the trainer's parameters on
chargeback labels, the gate's own T4 math) and checks the bands set before the 10/23 calibration: issuer 1% to 6% and
network 6% to 14% per hero segment, T4 hero cut 35% to 60%, the bureau winning T1ODRET with the issuer under 35%.
Synthetic calibration to target ranges, not tuned to a headline: T4 on workspace data is the measurement."""
import os

import pytest
import yaml

from src.common import segments
from src.data.generator import matrix_probe as mp

# The segments the T4 source matrix shows (at least 30 test fraud on the full window).
MATRIX_SEGMENTS = ("T1ODRET", "T3MXTRV", "T3ODDIG", "T3ODRET", "T3OXRET", "T3OXTRV", "T3PXRET", "T3PXTRV")


@pytest.fixture(scope="module")
def probe():
    df = mp.frame(yaml.safe_load(mp.CONFIG.read_text()), 32)
    return mp.matrix(df), mp.baseline(df), float(df.is_fraud.mean())


def test_network_reads_3_to_20_percent_in_every_matrix_segment(probe):
    m, _, _ = probe
    bad = {s: round(100 * m[s]["network_di"], 1) for s in MATRIX_SEGMENTS if not 0.03 <= m[s]["network_di"] <= 0.20}
    assert not bad, bad


def test_consortium_and_bureau_stay_under_45_percent(probe):
    # The consortium score sees little of card cash-out, so it runs high in the cross-border segments.
    m, _, _ = probe
    bad = {(s, src): round(100 * m[s][src], 1) for s in MATRIX_SEGMENTS for src in ("plaid", "ews") if m[s][src] > 0.45}
    assert not bad, bad


def test_bureau_wins_young_account_online_retail(probe):
    m, _, _ = probe
    row = m["T1ODRET"]
    assert row["ews"] < row["network_di"] and row["ews"] < row["plaid"], row


def test_routing_v1_still_over_declines_the_hero_cohort(probe):
    # The hero segments carry the routing v1 bias: about 12% of good hero customers declined, far above the rest.
    _, b, _ = probe
    assert 0.08 <= b["hero"]["fdr"] <= 0.16 and b["hero"]["catch"] >= 0.80, b
    assert b["hero"]["fdr"] >= 3 * b["rest"]["fdr"], b  # the gate (test_planted_network_bias_visible_and_powered)


def test_hero_segments_are_in_the_matrix(probe):
    m, _, _ = probe
    assert set(segments.HERO_SEGMENTS) <= set(m)


def test_prevalence_stays_inside_ac4(probe):
    _, _, p = probe
    assert 0.0012 <= p <= 0.0018, p


@pytest.fixture(scope="module")
def full():
    if os.environ.get("FRAUD_PROBE_FULL") != "1":
        pytest.skip("issuer proxy on 64 chunks takes about 100 s; set FRAUD_PROBE_FULL=1")
    a, X = mp.issuer_frame(yaml.safe_load(mp.CONFIG.read_text()), 64)
    a["issuer_inhouse"] = mp.issuer_proxy(a, X)
    res, rows = mp.t4_offline(a, min_fraud=30)
    return res, {(r["segment_code"], r["source"]): r for r in rows}


@pytest.mark.timeout(600)
def test_t4_hero_cut_is_believable(full):
    res, _ = full
    assert res["passed"] and 0.35 <= res["relative_reduction"] <= 0.60, res["relative_reduction"]


@pytest.mark.timeout(600)
def test_hero_segments_issuer_good_not_perfect_and_network_worse(full):
    _, m = full
    for seg in segments.HERO_SEGMENTS:
        issuer, network = m[(seg, "issuer_inhouse")]["fdr"], m[(seg, "network_di")]["fdr"]
        assert 0.01 <= issuer <= 0.06 and 0.06 <= network <= 0.14 and issuer < network, (seg, issuer, network)


@pytest.mark.timeout(600)
def test_bureau_wins_t1odret_and_issuer_reads_defensible(full):
    _, m = full
    fdr = {src: m[("T1ODRET", src)]["fdr"] for src in mp.SOURCES + ("issuer_inhouse",)}
    assert min(fdr, key=fdr.get) == "ews" and fdr["issuer_inhouse"] < 0.35, fdr
