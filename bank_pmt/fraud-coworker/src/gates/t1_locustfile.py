"""Locust user for T1 (FR-12). Plays the authorization host: one record per POST, no think time.

Inputs come from env vars set by t1_run.py on the subprocess only: T1_URL (data-plane URL),
T1_TOKEN (OAuth token minted at job start, in memory, never written to a file), T1_BODIES (JSONL
file of request records, no secrets), T1_OUT (directory for per-process latency samples) and the
shape T1_WARMUP_S/T1_MEASURE_S/T1_WARM_USERS/T1_USERS (owned by t1_run, which must not import this
file). Shape: 30s at 10 users (warm-up, excluded by t1_run), then 60s at 50 users.
"""
import json
import os
import time

import numpy as np
from locust import FastHttpUser, LoadTestShape, events, task

WARMUP_S, MEASURE_S, WARM_USERS, USERS = (int(os.environ.get(k, d)) for k, d in
                                          (("T1_WARMUP_S", 30), ("T1_MEASURE_S", 60), ("T1_WARM_USERS", 10), ("T1_USERS", 50)))
_BODIES = None
_SAMPLES = []  # (start_epoch, e2e_ms, ok, server_total_ms, feature_lookup_ms, http_status)


def bodies():
    global _BODIES
    if _BODIES is None:
        with open(os.environ["T1_BODIES"]) as f:
            _BODIES = [json.dumps({"dataframe_records": [json.loads(line)]}).encode() for line in f]
    return _BODIES


class AuthHost(FastHttpUser):
    host = os.environ.get("T1_URL", "http://localhost")
    connection_timeout, network_timeout = 10.0, 10.0

    def on_start(self):
        self.headers = {"Authorization": f"Bearer {os.environ['T1_TOKEN']}", "Content-Type": "application/json"}
        self.i = int.from_bytes(os.urandom(2), "little")

    @task
    def score(self):
        b = bodies()
        self.i = (self.i + 1) % len(b)
        start = time.time()
        t0 = time.perf_counter()
        with self.client.post("", data=b[self.i], headers=self.headers, catch_response=True, name="score") as r:
            e2e = (time.perf_counter() - t0) * 1e3
            server, lookup, ok = np.nan, np.nan, r.status_code == 200
            if ok:
                try:
                    timing = r.json()["predictions"][0]["timing_ms"]
                    timing = json.loads(timing) if isinstance(timing, str) else timing
                    server, lookup = timing["server_total"], timing["feature_lookup"]
                except Exception:  # noqa: BLE001 - malformed body counts as a failure
                    ok = False
            if not ok:
                r.failure(f"status {r.status_code}")
            _SAMPLES.append((start, e2e, ok, server, lookup, r.status_code))


class WarmupThenBurst(LoadTestShape):
    def tick(self):
        t = self.get_run_time()
        if t < WARMUP_S:
            return WARM_USERS, WARM_USERS
        if t < WARMUP_S + MEASURE_S:
            return USERS, USERS
        return None


@events.test_stop.add_listener
@events.quitting.add_listener
def dump(environment, **_):
    if _SAMPLES and os.environ.get("T1_OUT"):
        np.save(os.path.join(os.environ["T1_OUT"], f"samples-{os.getpid()}.npy"), np.array(_SAMPLES, dtype=float))
