# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["databricks-sdk>=0.40", "mlflow[databricks]>=3.1", "pandas", "cloudpickle"]
# ///
"""Gate 0 compute preflight (DEMO-PRD §10, BUILD-SPEC D8).

Runs three hello-world checks in the demo workspace and cleans up after itself:
  1. Classic RTM on DBR 18.3+ (fixed size, Photon off, dedicated, RTM conf on)
  2. Classic Ray on the latest ML runtime
  3. Serverless Model Serving: register a trivial pyfunc in UC, serve it, call it
     from this machine (the auth-host position), record client-side latency.

Usage: uv run preflight/run_preflight.py --profile fraud-demo [--catalog CAT]
Writes preflight/results-<date>.json. Exits non-zero if any check fails.
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import catalog as catalog_mod
from databricks.sdk.service import compute, jobs, serving, workspace

HERE = Path(__file__).parent


def pick_versions(w):
    keys = [v.key for v in w.clusters.spark_versions().versions]

    def ver(k):
        m = re.match(r"(\d+)\.(\d+)\.x-", k)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

    plain = [k for k in keys if re.fullmatch(r"\d+\.\d+\.x-scala[\d.]+", k)]
    ml = [k for k in keys if re.fullmatch(r"\d+\.\d+\.x-cpu-ml-scala[\d.]+", k)]
    rtm = max((k for k in plain if ver(k) >= (18, 3)), key=ver, default=None)
    ray = max(ml, key=ver, default=None)
    return rtm, ray


def cluster(spark_version, node, user, rtm):
    c = compute.ClusterSpec(
        spark_version=spark_version,
        node_type_id=node,
        num_workers=1,
        data_security_mode=compute.DataSecurityMode.SINGLE_USER,
        single_user_name=user,
        aws_attributes=compute.AwsAttributes(availability=compute.AwsAvailability.ON_DEMAND),
    )
    if rtm:
        c.runtime_engine = compute.RuntimeEngine.STANDARD
        c.spark_conf = {"spark.databricks.streaming.realTimeMode.enabled": "true"}
    return c


def run_jobs(w, user, specs, node, ckpt):
    base = f"/Users/{user}/preflight"
    w.workspace.mkdirs(base)
    for f in ("rtm_hello.py", "ray_hello.py"):
        w.workspace.upload(f"{base}/{f}", (HERE / f).read_bytes(), format=workspace.ImportFormat.AUTO, overwrite=True)
    tasks = [
        jobs.SubmitTask(
            task_key=key,
            new_cluster=cluster(v, node, user, rtm=key.startswith("rtm")),
            spark_python_task=jobs.SparkPythonTask(
                python_file=f"{base}/{key.split('_')[0]}_hello.py",
                source=jobs.Source.WORKSPACE,
                parameters=[ckpt] if key.startswith("rtm") else [],
            ),
            timeout_seconds=1800,
        )
        for key, v in specs
    ]
    return w.jobs.submit(run_name="fraud-demo gate 0 preflight", tasks=tasks)


def job_results(w, waiter):
    try:
        waiter.result(timeout=dt.timedelta(minutes=40))
    except Exception:  # a failed task must not hide the others
        pass
    run = w.jobs.get_run(waiter.run_id)
    out = {}
    for t in run.tasks:
        o = w.jobs.get_run_output(t.run_id)
        line = next((l for l in (o.logs or "").splitlines() if l.startswith("PREFLIGHT_")), None)
        detail = json.loads(line.split(" ", 1)[1]) if line else None
        out[t.task_key] = {
            "result_state": str(t.state.result_state),
            "detail": detail,
            "error": o.error,
            "pass": bool(detail and detail.get("pass")) and "SUCCESS" in str(t.state.result_state),
        }
    return out


def pick_catalog(w, wanted):
    if wanted:
        return wanted
    skip = {"system", "samples", "hive_metastore", "__databricks_internal"}
    cats = [c.name for c in w.catalogs.list() if c.name not in skip]
    if not cats:
        sys.exit("No usable catalog; pass --catalog")
    return cats[0]


def ensure_schema_and_volume(w, catalog):
    if not any(s.name == "preflight" for s in w.schemas.list(catalog_name=catalog)):
        w.schemas.create(name="preflight", catalog_name=catalog)
    if not any(v.name == "checkpoints" for v in w.volumes.list(catalog_name=catalog, schema_name="preflight")):
        w.volumes.create(catalog_name=catalog, schema_name="preflight", name="checkpoints", volume_type=catalog_mod.VolumeType.MANAGED)
    return f"/Volumes/{catalog}/preflight/checkpoints"


def serving_check(w, profile, catalog, user):
    import mlflow
    import pandas as pd

    os.environ["DATABRICKS_CONFIG_PROFILE"] = profile
    mlflow.set_tracking_uri("databricks")
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(f"/Users/{user}/fraud_demo_preflight_experiment")  # not the job-files folder

    class Double(mlflow.pyfunc.PythonModel):
        def predict(self, context, model_input):
            return model_input * 2

    name = f"{catalog}.preflight.hello"
    ex = pd.DataFrame({"x": [1.0, 2.0]})
    with mlflow.start_run(run_name="gate0-preflight"):
        info = mlflow.pyfunc.log_model(name="model", python_model=Double(), input_example=ex, registered_model_name=name)
    version = info.registered_model_version
    ep = "fraud-demo-preflight"
    t0 = time.time()
    w.serving_endpoints.create_and_wait(
        name=ep,
        config=serving.EndpointCoreConfigInput(
            name=ep,
            served_entities=[serving.ServedEntityInput(entity_name=name, entity_version=str(version), workload_size="Small", scale_to_zero_enabled=True)]
        ),
        timeout=dt.timedelta(minutes=30),
    )
    ready_s = round(time.time() - t0)
    lat, ok = [], True
    try:
        for i in range(30):
            s = time.perf_counter()
            r = w.serving_endpoints.query(name=ep, dataframe_records=[{"x": float(i)}])
            lat.append((time.perf_counter() - s) * 1000)
            ok &= abs(float(r.predictions[0]["x"] if isinstance(r.predictions[0], dict) else r.predictions[0]) - 2 * i) < 1e-6
    finally:
        w.serving_endpoints.delete(ep)
    warm = sorted(lat[5:])
    return {
        "endpoint_ready_seconds": ready_s,
        "client_latency_ms_p50": round(statistics.median(warm), 1),
        "client_latency_ms_max": round(max(warm), 1),
        "note": "client-side from the laptop over the internet; not the T1 measurement",
        "pass": ok,
        "endpoint_deleted": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--catalog")
    ap.add_argument("--rtm-runtime", help="override, e.g. 19.x-scala2.13")
    ap.add_argument("--ray-runtime", help="override, e.g. 19.x-cpu-ml-scala2.13")
    ap.add_argument("--serving-only", action="store_true", help="rerun only the serving check; merge into today's results")
    ap.add_argument("--probe-runtime", action="append", default=[], help="extra RTM run on this runtime, informational")
    a = ap.parse_args()
    w = WorkspaceClient(profile=a.profile)
    user = w.current_user.me().user_name
    rtm_v, ray_v = pick_versions(w)
    rtm_v, ray_v = a.rtm_runtime or rtm_v, a.ray_runtime or ray_v
    node = w.clusters.select_node_type(min_cores=4, local_disk=True)
    res = {"date": dt.date.today().isoformat(), "host": w.config.host, "rtm_runtime": rtm_v, "ray_runtime": ray_v, "node_type": node}
    if a.serving_only:
        out = HERE / f"results-{res['date']}.json"
        prev = json.loads(out.read_text()) if out.exists() else {}
        try:
            prev["serving"] = serving_check(w, a.profile, pick_catalog(w, a.catalog), user)
        except Exception as e:
            prev["serving"] = {"pass": False, "error": repr(e)}
        prev["pass"] = all(prev.get(k, {}).get("pass") for k in ("rtm", "ray", "serving"))
        out.write_text(json.dumps(prev, indent=2, default=str))
        print(json.dumps(prev["serving"], indent=2, default=str))
        sys.exit(0 if prev["pass"] else 1)
    if not rtm_v or not ray_v:
        res["fatal"] = "required runtime not available (RTM needs 18.3+)"
    else:
        specs = [("rtm", rtm_v), ("ray", ray_v)] + [(f"rtm_probe{i}", v) for i, v in enumerate(a.probe_runtime)]
        res["probe_runtimes"] = a.probe_runtime
        cat = pick_catalog(w, a.catalog)
        waiter = run_jobs(w, user, specs, node, ensure_schema_and_volume(w, cat))
        res["job_run_id"] = waiter.run_id
        try:
            res["serving"] = serving_check(w, a.profile, cat, user)
        except Exception as e:  # report, don't hide
            res["serving"] = {"pass": False, "error": repr(e)}
        res.update(job_results(w, waiter))
    checks = [res.get(k, {}).get("pass") for k in ("rtm", "ray", "serving")]
    res["pass"] = all(checks) and "fatal" not in res
    out = HERE / f"results-{res['date']}.json"
    out.write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=2, default=str))
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
