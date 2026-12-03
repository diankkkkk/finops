"""T6 freshness method, offline (prd_f4.md FR-F4-5, FR-F4-8, NFR-F4-2): the clock offset is
measured and applied, a moving offset is unmeasurable rather than slow, the sink_delay plant
fails the gate, and the p95 limit, sample floor and result rows hold.
"""
import datetime as dt

import numpy as np
import pytest

from src.features import stream_t6 as T

SKEW_S = 0.250  # Lakebase clock ahead of the stream job's clock


def probes_with(offset_ms, times=range(0, 601, 30), rtt_ms=4.0):
    return [(float(t), float(offset_ms), rtt_ms) for t in times]


def samples(true_latency_s, skew_s=SKEW_S, start=0.0, step=0.06):
    """(event local s, ingested server s) pairs: the server reads its own clock, skew_s ahead."""
    return [(start + i * step, start + i * step + skew_s + lat) for i, lat in enumerate(true_latency_s)]


def true_latencies(n=10_000, seed=7):
    return np.random.default_rng(seed).lognormal(mean=np.log(0.12), sigma=0.5, size=n)


def test_probe_offset_halves_the_round_trip():
    mid, offset_ms, rtt_ms = T.probe_offset(10.000, 10.105, 10.010)
    assert mid == pytest.approx(10.005)
    assert offset_ms == pytest.approx(100.0)
    assert rtt_ms == pytest.approx(10.0)


def test_probe_reads_the_server_clock_between_two_local_reads():
    ticks = iter([50.0, 50.02])
    server = dt.datetime.fromtimestamp(50.31, dt.timezone.utc)

    class Conn:
        def execute(self, sql):
            assert sql == "SELECT clock_timestamp()"
            return self

        def fetchone(self):
            return (server,)

    mid, offset_ms, rtt_ms = T.probe(Conn(), clock=lambda: next(ticks))
    assert (round(mid, 6), round(offset_ms, 6), round(rtt_ms, 6)) == (50.01, 300.0, 20.0)


def test_each_row_uses_the_latest_probe_at_or_before_its_event():
    probes = [(0.0, 10.0, 1.0), (30.0, 20.0, 1.0), (60.0, 30.0, 1.0)]
    assert T.offset_for(-5.0, probes) == 10.0  # before the first probe
    assert T.offset_for(29.9, probes) == 10.0
    assert T.offset_for(30.0, probes) == 20.0
    assert T.offset_for(500.0, probes) == 30.0


def test_offset_correction_recovers_the_true_freshness():
    true = true_latencies()
    lat = T.latencies_ms(samples(true), probes_with(SKEW_S * 1000))
    assert np.allclose(lat, true * 1000.0, atol=1e-6)
    passed, m = T.summarize(lat, probes_with(SKEW_S * 1000))
    assert passed, m["reasons"]
    assert m["p95_ms"] == pytest.approx(np.percentile(true * 1000, 95))
    # Uncorrected, the same rows read 250 ms slower: the offset is what makes T6 a measurement.
    raw = T.latencies_ms(samples(true), probes_with(0.0))
    assert np.percentile(raw, 95) == pytest.approx(m["p95_ms"] + 250.0)


def test_moving_offset_fails_as_unmeasurable_not_slow():
    true = true_latencies()
    drifting = [(float(t), 250.0 + t / 10.0, 4.0) for t in range(0, 601, 30)]  # 60 ms of drift over the run
    passed, m = T.summarize(T.latencies_ms(samples(true), drifting), drifting)
    assert not passed and not m["measurable"]
    assert m["offset_drift_ms"] == pytest.approx(60.0)
    assert [r for r in m["reasons"] if r.startswith("unmeasurable")]
    assert not [r for r in m["reasons"] if r.startswith("p95")]  # fast rows; the failure is the clock


def test_sink_delay_plant_fails_the_gate():
    true = true_latencies() + 2.0  # every row held to 2 s after its event before the sink
    lat = T.latencies_ms(samples(true), probes_with(SKEW_S * 1000))
    passed, m = T.summarize(lat, probes_with(SKEW_S * 1000), plant="sink_delay")
    assert not passed and m["p95_ms"] >= 2000.0 and m["plant"] == "sink_delay"


@pytest.mark.parametrize("n,ok", [(999, False), (1000, True)])
def test_sample_floor(n, ok):
    lat = np.full(n, 100.0)
    assert T.summarize(lat, probes_with(250.0))[0] is ok


def test_p95_limit_is_strict():
    assert not T.summarize(np.full(2000, 1000.0), probes_with(250.0))[0]
    assert T.summarize(np.full(2000, 999.9), probes_with(250.0))[0]


def test_needs_two_probes_to_bound_the_offset():
    passed, m = T.summarize(np.full(2000, 100.0), probes_with(250.0, times=[0]))
    assert not passed and "clock probes" in m["reasons"][0]


def test_bootstrap_interval_brackets_p95_and_is_reproducible():
    lat = true_latencies(5000) * 1000.0
    low, high = T.bootstrap_ci(lat, resamples=200)
    assert low <= np.percentile(lat, 95) <= high
    assert (low, high) == T.bootstrap_ci(lat, resamples=200)


def test_result_rows_match_ops_t6_result():
    _, m = T.summarize(np.full(2000, 100.0), probes_with(250.0))
    rows = T.result_rows("job-1_2", m)
    assert [r[1] for r in rows] == [50, 95, 99]
    assert all(len(r) == 5 and r[0] == "job-1_2" and r[3] == "freshness" and r[4] == 2000 for r in rows)


def test_replay_probes_every_interval_and_stops_on_a_failed_stream():
    clock = {"now": 0.0}

    class Conn:
        def execute(self, sql):
            return self

        def fetchone(self):
            return (dt.datetime.fromtimestamp(clock["now"] + 0.25, dt.timezone.utc),)

    class Query:
        failed = False

        def exception(self):
            return "boom" if self.failed else None

    def sleep(s):
        clock["now"] += s

    probes = T.replay(Conn(), Query(), 600, 30, clock=lambda: clock["now"], sleep=sleep)
    assert len(probes) == 21 and probes[-1][0] == pytest.approx(600.0)
    assert all(p[1] == pytest.approx(250.0) for p in probes)
    bad = Query()
    bad.failed = True
    with pytest.raises(SystemExit, match="stream failed"):
        T.replay(Conn(), bad, 600, 30, clock=lambda: clock["now"], sleep=sleep)


def test_unknown_plant_is_refused():
    assert T.check_plant("none") == "none" and T.check_plant("sink_delay") == "sink_delay"
    with pytest.raises(SystemExit):
        T.check_plant("delay_60ms")
