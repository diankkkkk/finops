"""T1 summary math: warm-up excluded, overhead = e2e - server_total per request, QPS vs 5,000 TPS."""
import ast
from pathlib import Path

import numpy as np

from src.gates import t1_run


def samples(n_warm=300, n_meas=6000, e2e=20.0, server=8.0, fail_at=None):
    rng = np.random.default_rng(0)
    warm = np.c_[rng.uniform(0, 30, n_warm), np.full(n_warm, 999.0), np.ones(n_warm), np.full(n_warm, 900.0), np.ones(n_warm)]
    t = np.sort(rng.uniform(32, 90, n_meas))
    meas = np.c_[t, np.full(n_meas, e2e), np.ones(n_meas), np.full(n_meas, server), np.full(n_meas, 2.0)]
    meas[0, 0] = 0.0  # anchor t0 at 0
    meas[0, 1:] = (999.0, 1.0, 900.0, 1.0)
    if fail_at is not None:
        meas[fail_at, 2] = 0
    return np.r_[warm, meas] + np.array([1.7e9, 0, 0, 0, 0])


def test_warmup_excluded_and_overhead_separate():
    s = t1_run.summarize(samples(), 30, 60)
    assert s["latency"]["e2e"]["p99"] == 20.0  # the 999ms warm-up requests are excluded
    assert s["latency"]["serving_overhead"]["p50"] == 12.0
    assert s["latency"]["feature_lookup"]["p95"] == 2.0
    assert s["failures"] == 0 and t1_run.passed(s)
    assert abs(s["qps_pct_of_5000_tps"] - 100 * s["qps"] / 5000) < 1e-9 and s["qps"] > 90


def test_slow_or_failed_requests_fail():
    assert not t1_run.passed(t1_run.summarize(samples(e2e=61.0), 30, 60))
    assert not t1_run.passed(t1_run.summarize(samples(fail_at=100), 30, 60))


def test_failures_counted_by_status():
    s6 = samples(fail_at=100)
    s6 = np.c_[s6, np.where(s6[:, 2] == 1, 200, 429)]
    s = t1_run.summarize(s6, 30, 60)
    assert s["failures_by_status"] == {"429": 1} and not t1_run.passed(s)
    assert s["qps_informational"] is True


def test_cpu_sampler_reports_node_share():
    import time
    with t1_run.CpuSampler(every_s=0.05) as c:
        time.sleep(0.3)
    out = c.summary()
    assert out["cpus"] >= 1 and out["locust_processes"] == t1_run.LOCUST_PROCESSES
    if t1_run._cpu_times() is not None:  # /proc/stat exists on the job cluster, not on macOS
        assert out["ticks"] > 0 and 0 <= out["mean_pct"] <= 100


def test_driver_never_imports_locust():
    """locust gevent-patches ssl on import; in the job driver that breaks every later SDK call
    (RecursionError, then a hang). t1_run must reach Locust only through the subprocess."""
    tree = ast.parse(Path(t1_run.__file__).read_text())
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {f"{n.module}.{a.name}" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module for a in n.names}
    assert not any("locust" in x for x in names), names


def test_measured_cleanly_is_independent_of_the_50ms_line():
    # Decision 1 (2026-10-23): a clean run above the target reads passed false and measured_cleanly true.
    slow = t1_run.summarize(samples(e2e=290.0), 30, 60)
    assert not t1_run.passed(slow) and t1_run.measured_cleanly(slow)
    assert not t1_run.measured_cleanly(t1_run.summarize(samples(fail_at=100), 30, 60))
    assert t1_run.STATED_LIMIT_MS == 288.0
