"""Gate job T1 latency (FR-12, NFR-1). Runs Locust in-region against the route-optimized
endpoint URL: 30s warm-up at 10 users (excluded), then 60s at 50 users, no think time, one
record per call, bodies sampled from test-window authorizations.

Reports separately (fraud_ops.t1_result, never merged with T6): end-to-end client-observed latency,
server_total and feature_lookup measured inside predict, serving overhead = e2e - server_total
per request, achieved QPS and QPS as a share of 5,000 TPS. QPS is informational: the load is
closed-loop (50 users, no think time), so it follows latency and is not a throughput test (Genie
A2). The row also records the served workload size (P1), the Lakebase CU limits and the scorer's
pool size (P3), and load-generator CPU (P9). Pass: e2e p99 < 50.0ms and zero failed requests. The live endpoint must have scale-to-zero off; the Lakebase endpoint is set to
no_suspension and min CU 4 for the run (R2) and set back to a 300s suspend timeout and its
previous floor in `finally` (R9); the run row records both settings.

Plant delay_60ms runs against the scratch endpoint (sleeps 60ms inside predict), deleted in `finally`.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

GATE = "T1"
P99_LIMIT_MS, TARGET_TPS = 50.0, 5000
# Gate 1 stated limit (prd_gate1.md, 0285671, Large, pool 16/16): e2e p99 288.0 ms at 50 clients. Recorded beside
# the 50 ms target; promotion keys on measured_cleanly, never on this number (promote_candidate.py).
STATED_LIMIT_MS = 288.0
# One Locust process (FastHttpUser on gevent, 50 users): on the serverless gate task Locust's master/worker
# channel never connects (6a8ed9e, job-726_217_446_969_167: "Gave up waiting for workers to connect", empty worker
# logs; --processes 4 uses the same channel and hung to the timeout before). The CPU sampler records whether the
# single load generator saturates (load_generator_cpu in the row).
N_BODIES, RAMP_GRACE_S, LOCUST_PROCESSES = 5000, 2.0, 1
PCTS = {"p50": 50, "p95": 95, "p99": 99}
# Load shape, handed to the Locust subprocess as env vars. The driver never imports locust: its
# gevent monkey.patch_all() after urllib3 has loaded ssl makes every later SDK call recurse.
WARMUP_S, MEASURE_S, WARM_USERS, USERS = 30, 60, 10, 50
POOL_DEFAULTS = (2, 8)  # LakebaseFeatureProvider fallbacks when LAKEBASE_POOL_MIN/MAX are unset


def summarize(samples, warmup_s, measure_s, grace_s=RAMP_GRACE_S):
    """samples: (n, 5|6) array (start_epoch, e2e_ms, ok, server_total_ms, feature_lookup_ms[, http_status]).
    Warm-up = requests started in the first warmup_s + grace_s seconds after the first request."""
    s = np.asarray(samples, float)
    t0 = s[:, 0].min()
    lo, hi = t0 + warmup_s + grace_s, t0 + warmup_s + measure_s
    m = s[(s[:, 0] >= lo) & (s[:, 0] < hi)]
    ok = m[:, 2] == 1
    window = float(min(hi, m[:, 0].max()) - lo) if len(m) else 0.0
    series = {"e2e": m[ok, 1], "server_total": m[ok, 3], "feature_lookup": m[ok, 4], "serving_overhead": m[ok, 1] - m[ok, 3]}
    out = {k: {p: float(np.percentile(v, q)) if len(v) else float("nan") for p, q in PCTS.items()} for k, v in series.items()}
    qps = float(len(m) / window) if window > 0 else 0.0
    by_status = {}
    if s.shape[1] > 5:
        codes, counts = np.unique(s[s[:, 2] != 1, 5].astype(int), return_counts=True)
        by_status = {str(c): int(n) for c, n in zip(codes, counts)}
    return {"latency": out, "n_measured": int(len(m)), "failures": int((~ok).sum()), "failures_by_status": by_status,
            "warmup_failures": int((s[s[:, 0] < lo, 2] != 1).sum()),
            "n_warmup": int((s[:, 0] < lo).sum()), "window_s": window, "qps": qps, "qps_pct_of_5000_tps": 100.0 * qps / TARGET_TPS,
            "qps_informational": True}


def measured_cleanly(summary):
    """The run measured: requests in the window and no failures, warm-up included. Independent of the 50 ms line."""
    return summary["n_measured"] > 0 and summary["failures"] == 0 and summary["warmup_failures"] == 0


def passed(summary):
    return (summary["n_measured"] > 0 and summary["latency"]["e2e"]["p99"] < P99_LIMIT_MS
            and summary["failures"] == 0 and summary["warmup_failures"] == 0)


def lakebase_no_suspension(w, endpoint_name, on, restore=None):
    """Set (on) or clear no_suspension on the Lakebase endpoint; returns the previous suspend timeout
    (None if suspension was already off). GET reports current values under `status` (its `spec` is
    None) and a suspension-free endpoint has no suspend timeout there. Each direction masks only the
    field it sets: the two are mutually exclusive and naming both is rejected."""
    from databricks.sdk.service.postgres import Endpoint, EndpointSpec
    st = w.postgres.get_endpoint(name=endpoint_name).status
    if on:
        spec, mask = EndpointSpec(endpoint_type=st.endpoint_type, no_suspension=True), "spec.no_suspension"
    else:
        spec = EndpointSpec(endpoint_type=st.endpoint_type, suspend_timeout_duration=restore)
        mask = "spec.suspend_timeout_duration"
    _update(w, endpoint_name, Endpoint(name=endpoint_name, spec=spec), mask)
    return st.suspend_timeout_duration


def lakebase_suspension_off(w, endpoint_name):
    return w.postgres.get_endpoint(name=endpoint_name).status.suspend_timeout_duration is None


def _update(w, name, endpoint, mask):
    from databricks.sdk.common.types.fieldmask import FieldMask
    w.postgres.update_endpoint(name=name, endpoint=endpoint, update_mask=FieldMask(field_mask=mask.split(","))).wait()


def _cpu_times():
    """(busy, total) jiffies across all CPUs from /proc/stat; None off Linux."""
    try:
        f = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:]]
    except (OSError, ValueError):
        return None
    idle = f[3] + (f[4] if len(f) > 4 else 0)
    return sum(f) - idle, sum(f)


class CpuSampler:
    """Load-generator CPU utilization (P9): whole-node busy share per 1s tick while Locust runs."""

    def __init__(self, every_s=1.0):
        import threading
        self.every_s, self.ticks, self._stop = every_s, [], threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        prev = _cpu_times()
        while prev and not self._stop.wait(self.every_s):
            cur = _cpu_times()
            if cur[1] > prev[1]:
                self.ticks.append(100.0 * (cur[0] - prev[0]) / (cur[1] - prev[1]))
            prev = cur

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)

    def summary(self):
        import os
        t = np.asarray(self.ticks, float)
        return {"cpus": os.cpu_count(), "locust_processes": LOCUST_PROCESSES, "ticks": int(len(t)),
                "mean_pct": float(t.mean()) if len(t) else None, "p95_pct": float(np.percentile(t, 95)) if len(t) else None,
                "max_pct": float(t.max()) if len(t) else None}


def locust_cmds(locustfile, n_workers=LOCUST_PROCESSES, port=5557):
    """The Locust commands: one headless process when n_workers is 1 (the gate default), else one master (owns the
    load shape) and n_workers worker processes on this host.

    Explicit master and workers, not `--processes`: on the serverless gate task `--processes 4` hung until the
    600 s timeout on every disputes run (10/21 to 10/23, no samples), while a master with separate worker
    processes is Locust's documented distributed mode and needs no fork of a gevent-patched process."""
    base = [sys.executable, "-m", "locust", "-f", str(locustfile), "--loglevel", "WARNING"]
    if n_workers <= 1:
        return base + ["--headless", "--only-summary"], []
    master = base + ["--headless", "--master", "--master-bind-host", "127.0.0.1", "--master-bind-port", str(port),
                     "--expect-workers", str(n_workers), "--expect-workers-max-wait", "120", "--only-summary"]
    worker = base + ["--worker", "--master-host", "127.0.0.1", "--master-port", str(port)]
    return master, [worker] * n_workers


def run_locust(url, token, bodies_file, out_dir, cpu=None, locustfile=None, n_workers=LOCUST_PROCESSES, timeout_s=600,
               port=5557):
    import os
    import subprocess
    env = {**os.environ, "T1_URL": url, "T1_TOKEN": token, "T1_BODIES": str(bodies_file), "T1_OUT": str(out_dir),
           "T1_WARMUP_S": str(WARMUP_S), "T1_MEASURE_S": str(MEASURE_S), "T1_WARM_USERS": str(WARM_USERS), "T1_USERS": str(USERS)}
    master_cmd, worker_cmds = locust_cmds(locustfile or ROOT / "src" / "gates" / "t1_locustfile.py", n_workers, port)
    logs = [Path(out_dir) / f"locust-{name}.log" for name in ["main"] + [f"worker{i}" for i in range(len(worker_cmds))]]
    handles = [open(f, "w") for f in logs]
    procs = []
    try:
        with CpuSampler() as sampler:
            procs.append(subprocess.Popen(master_cmd, env=env, stdout=handles[0], stderr=subprocess.STDOUT))
            for cmd, h in zip(worker_cmds, handles[1:]):
                procs.append(subprocess.Popen(cmd, env=env, stdout=h, stderr=subprocess.STDOUT))
            try:
                code = procs[0].wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                code = None
            for p in procs[1:]:
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    p.kill()
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
        for h in handles:
            h.close()
    if cpu is not None:
        cpu.update(sampler.summary())
    tails = {f.name: f.read_text()[-1500:] for f in logs}  # token never echoed: only in env
    print(tails)
    if code is None:
        raise RuntimeError(f"locust did not finish in {timeout_s}s; logs: {tails}")
    files = sorted(Path(out_dir).glob("samples-*.npy"))
    if not files:
        raise RuntimeError(f"locust wrote no samples (exit {code}); logs: {tails}")
    return np.concatenate([np.load(f) for f in files])


def run_one(w, endpoint, records, tmp, settings):
    import json

    from src.gates.endpoint_client import EndpointClient
    target = w.serving_endpoints.get(endpoint)
    settings["workload_size"] = [str(e.workload_size) for e in target.config.served_entities]
    client = EndpointClient(w, endpoint)
    status, preds = client.query(records[:1])  # readiness and contract smoke before the burst
    if status != 200:
        raise RuntimeError(f"smoke request to {endpoint} returned {status}")
    bodies = Path(tmp) / "bodies.jsonl"
    bodies.write_text("\n".join(json.dumps(r) for r in records))
    out = Path(tmp) / "samples"
    out.mkdir()
    cpu = {}
    report = summarize(run_locust(client.url, client.token(), bodies, out, cpu), WARMUP_S, MEASURE_S)
    report["load_generator_cpu"] = cpu
    return report


def lakebase_settings(w, endpoint_name, served):
    """Lakebase CU limits (P3) and the scorer's per-worker pool bounds, read from the served
    entity's LAKEBASE_POOL_MIN/MAX env vars (the provider's fallbacks when they are unset)."""
    st = w.postgres.get_endpoint(name=endpoint_name).status
    env = [e.environment_vars or {} for e in served.config.served_entities]
    return {"lakebase_min_cu": st.autoscaling_limit_min_cu, "lakebase_max_cu": st.autoscaling_limit_max_cu,
            "pool_min_size": [int(v.get("LAKEBASE_POOL_MIN", POOL_DEFAULTS[0])) for v in env],
            "pool_max_size": [int(v.get("LAKEBASE_POOL_MAX", POOL_DEFAULTS[1])) for v in env]}


def lakebase_min_cu(w, endpoint_name, cu, max_cu=None):
    """Set the Lakebase endpoint's autoscaling floor, and its ceiling when one is given (a floor above the ceiling is
    refused); returns the previous (floor, ceiling)."""
    from databricks.sdk.service.postgres import Endpoint, EndpointSpec
    st = w.postgres.get_endpoint(name=endpoint_name).status
    if max_cu is None:
        spec = EndpointSpec(endpoint_type=st.endpoint_type, autoscaling_limit_min_cu=float(cu))
        mask = "spec.autoscaling_limit_min_cu"
    else:
        spec = EndpointSpec(endpoint_type=st.endpoint_type, autoscaling_limit_min_cu=float(cu), autoscaling_limit_max_cu=float(max_cu))
        mask = "spec.autoscaling_limit_min_cu,spec.autoscaling_limit_max_cu"
    _update(w, endpoint_name, Endpoint(name=endpoint_name, spec=spec), mask)
    return st.autoscaling_limit_min_cu, st.autoscaling_limit_max_cu


def suspend_after(seconds):
    from google.protobuf.duration_pb2 import Duration
    d = Duration()
    d.FromSeconds(int(seconds))
    return d


def main():
    import datetime as dt
    import tempfile

    from src.common import config
    from src.gates import gate_record, plants
    ap = gate_record.parser(__doc__, GATE)
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-no-suspension", default="true")
    ap.add_argument("--lakebase-min-cu", default="4", help="Lakebase autoscaling floor during the run (R2)")
    ap.add_argument("--lakebase-max-cu", default="", help="Lakebase autoscaling ceiling during the run; empty keeps the floor's")
    ap.add_argument("--lakebase-suspend-s", default="300", help="suspend timeout restored after the run (R9)")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    plant = plants.check(GATE, args.plant)
    rid = gate_record.run_id(args)

    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    from src.gates.scratch_endpoint import scratch
    from src.serving import sample_requests
    spark = SparkSession.builder.getOrCreate()
    w = WorkspaceClient()
    records = sample_requests.to_records(
        [r.asDict() for r in spark.sql(sample_requests.request_sql(catalog, limit=N_BODIES, salt=11)).collect()])
    lb_endpoint = f"projects/{args.lakebase_project}/branches/production/endpoints/primary"
    report, settings, prev_cu, toggled = {}, {}, None, False
    try:
        live = w.serving_endpoints.get(args.endpoint)
        settings["scale_to_zero"] = [bool(e.scale_to_zero_enabled) for e in live.config.served_entities]
        settings["route_optimized"] = bool(live.route_optimized)
        if plant == plants.NONE and any(settings["scale_to_zero"]):
            raise RuntimeError("scale-to-zero is on for the live endpoint; deploy with scoring_scale_to_zero=false (NFR-1)")
        if str(args.lakebase_no_suspension).lower() == "true":
            toggled = True
            lakebase_no_suspension(w, lb_endpoint, True)
        cu = float(args.lakebase_min_cu)
        prev_cu, prev_max = lakebase_min_cu(w, lb_endpoint, cu, max_cu=max(cu, float(args.lakebase_max_cu or cu)))
        settings["lakebase_no_suspension"] = lakebase_suspension_off(w, lb_endpoint)
        settings.update(lakebase_settings(w, lb_endpoint, live))
        with tempfile.TemporaryDirectory() as tmp:
            if plant == plants.NONE:
                report["endpoint"] = args.endpoint
                report.update(run_one(w, args.endpoint, records, tmp, settings))
            else:
                with scratch(w, args.endpoint, plant, report) as name:
                    report["endpoint"] = name
                    report.update(run_one(w, name, records, tmp, settings))
    except Exception as e:  # noqa: BLE001 - record the failed run, then exit non-zero
        report["error"] = f"{type(e).__name__}: {e}"
    finally:
        # Restore to the R9 resting state whatever the starting state was: suspension on, old floor.
        try:
            if toggled:
                lakebase_no_suspension(w, lb_endpoint, False, restore=suspend_after(args.lakebase_suspend_s))
            if prev_cu is not None:
                lakebase_min_cu(w, lb_endpoint, prev_cu, max_cu=prev_max)
            settings["lakebase_restored"] = (lakebase_suspension_off(w, lb_endpoint) is False
                                             and lakebase_settings(w, lb_endpoint, live)["lakebase_min_cu"] == prev_cu)
        except Exception as e:  # noqa: BLE001
            settings["lakebase_restored"] = f"{type(e).__name__}: {e}"
    report["settings"] = settings
    ok = "error" not in report and passed(report)
    report["measured_cleanly"] = "error" not in report and "latency" in report and measured_cleanly(report)
    report["stated_limit_ms"] = STATED_LIMIT_MS
    if "latency" in report:
        report["p99_minus_stated_limit_ms"] = report["latency"]["e2e"]["p99"] - STATED_LIMIT_MS

    if "latency" in report:
        from pyspark.sql import types as T
        schema = spark.table(config.table(catalog, "fraud_ops", "t1_result")).schema
        now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        rows = [(rid, now, plant, k, p, v) for k, d in report["latency"].items() for p, v in d.items()]
        rows += [(rid, now, plant, k, None, float(report[k])) for k in ("qps", "qps_pct_of_5000_tps", "failures")]
        spark.createDataFrame(rows, T.StructType(list(schema))).select(*[F.col(f.name) for f in schema]) \
            .write.insertInto(config.table(catalog, "fraud_ops", "t1_result"))
    run_cfg = {"catalog": catalog, "users": USERS, "warmup_users": WARM_USERS, "warmup_s": WARMUP_S, "measure_s": MEASURE_S, "think_time": 0,
               "records_per_call": 1, "n_bodies": N_BODIES, "split": "test", "p99_limit_ms": P99_LIMIT_MS,
               "stated_limit_ms": STATED_LIMIT_MS,
               "locust_processes": LOCUST_PROCESSES, "ramp_grace_s": RAMP_GRACE_S, **settings}
    gate_record.write(spark, catalog, args, rid, ok, report, run_cfg)
    if not ok:
        raise SystemExit(f"T1 failed (plant={plant}): {report.get('error') or report.get('latency', {}).get('e2e')}")


if __name__ == "__main__":
    main()
