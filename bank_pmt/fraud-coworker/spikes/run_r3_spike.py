# /// script
# requires-python = ">=3.11,<3.14"
# ///
"""R3 spike (PRD Risks): does Model Serving auth passthrough reach a Lakebase Autoscaling
project? Logs spikes/r3_model.py with resources=[DatabricksLakebase(<project id>)], serves it
on a scratch endpoint, calls it once, and records the diagnostics. The scratch endpoint and
the scratch model are deleted in `finally`.

    uv run --python 3.12 python spikes/run_r3_spike.py --profile fraud-demo
Writes spikes/r3-results-<date>.json.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
EP = "fraud-demo-spike-r3"


def _diagnose(w):
    """Endpoint state, served-entity state messages and log tails, captured before cleanup."""
    d = {}
    try:
        ep = w.serving_endpoints.get(EP)
        d["state"] = str(ep.state)
        cfg = ep.pending_config or ep.config
        ents = (cfg.served_entities or []) if cfg else []
        d["entities"] = [{"name": s.name, "state": str(getattr(s, "state", None))} for s in ents]
        for s in ents:
            for kind, fn in (("build_logs", w.serving_endpoints.build_logs), ("logs", w.serving_endpoints.logs)):
                try:
                    d[f"{kind}_{s.name}"] = (fn(EP, s.name).logs or "")[-2500:]
                except Exception as e:  # noqa: BLE001
                    d[f"{kind}_{s.name}"] = f"{type(e).__name__}: {str(e)[:300]}"
    except Exception as e:  # noqa: BLE001
        d["get_error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="fraud-demo")
    args = ap.parse_args()
    import mlflow
    import pandas as pd
    import psycopg
    import yaml
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service import serving
    from mlflow.models.resources import DatabricksLakebase

    v = yaml.safe_load((REPO / "databricks.yml").read_text())["variables"]
    catalog, project = v["catalog"]["default"], v["lakebase_project_id"]["default"]
    w = WorkspaceClient(profile=args.profile)
    user = w.current_user.me().user_name
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=endpoint).status.hosts.host
    os.environ["DATABRICKS_CONFIG_PROFILE"] = args.profile
    mlflow.set_tracking_uri("databricks")
    mlflow.set_registry_uri("databricks-uc")
    w.workspace.mkdirs(f"/Users/{user}/fraud-demo-mlflow")
    mlflow.set_experiment(f"/Users/{user}/fraud-demo-mlflow/spike_r3")
    name = f"{catalog}.fraud_ml.spike_r3_lakebase_auth"
    res = {"date": dt.date.today().isoformat(), "project": project, "endpoint_resource": endpoint, "variant": "DatabricksLakebase(project_id)"}
    created = False
    try:
        with mlflow.start_run(run_name="spike-r3"):
            info = mlflow.pyfunc.log_model(
                name="model", python_model=str(HERE / "r3_model.py"), registered_model_name=name,
                input_example=pd.DataFrame({"x": [1.0]}),
                pip_requirements=[f"databricks-sdk=={__import__('databricks.sdk.version', fromlist=['__version__']).__version__}",
                                  f"psycopg[binary]=={psycopg.__version__}", "pandas"],
                resources=[DatabricksLakebase(database_instance_name=project)])
        res["model_version"] = info.registered_model_version
        t0 = time.time()
        created = True
        w.serving_endpoints.create_and_wait(
            name=EP,
            config=serving.EndpointCoreConfigInput(name=EP, served_entities=[serving.ServedEntityInput(
                entity_name=name, entity_version=str(info.registered_model_version), workload_size="Small",
                scale_to_zero_enabled=True,
                environment_vars={"LAKEBASE_ENDPOINT": endpoint, "LAKEBASE_HOST": host, "LAKEBASE_DATABASE": "databricks_postgres"})]),
            timeout=dt.timedelta(minutes=40))
        res["endpoint_ready_seconds"] = round(time.time() - t0)
        r = w.serving_endpoints.query(name=EP, dataframe_records=[{"x": 1.0}])
        res["probe"] = r.predictions[0] if r.predictions else None
        res["pass"] = bool(res["probe"] and res["probe"].get("select_1") == 1)
    except Exception as e:  # noqa: BLE001  report, don't hide
        res["error"] = f"{type(e).__name__}: {str(e)[:1500]}"
        res["pass"] = False
        if created:
            res["diagnostics"] = _diagnose(w)
    finally:
        if created:
            try:
                w.serving_endpoints.delete(EP)
            except Exception as e:  # noqa: BLE001
                res["endpoint_delete_error"] = repr(e)[:300]
        res["endpoint_deleted"] = not any(e.name == EP for e in w.serving_endpoints.list())
        try:
            mlflow.MlflowClient().delete_registered_model(name)
            res["model_deleted"] = True
        except Exception as e:  # noqa: BLE001
            res["model_deleted"] = f"{type(e).__name__}: {str(e)[:200]}"
        out = HERE / f"r3-results-{res['date']}.json"
        out.write_text(json.dumps(res, indent=2, default=str) + "\n")
        print("SPIKE_R3 " + json.dumps(res, default=str))
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
