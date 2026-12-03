"""Job task: log and register fraud_ml.fraud_scoring_service (FR-9), models-from-code.

Packages the champion issuer_inhouse_xgb booster as an artifact and records its version,
ships src/ as code_paths (segments, vendor_sim, definitions, explain, contract, routing cache,
feature provider), pins pip_requirements, runs mlflow.models.predict(..., env_manager="uv") against the live online store as the
pre-deploy check (NFR-7), and only then sets alias champion.

No DatabricksLakebase resource is declared: passthrough rejects Autoscaling projects (R3 spike,
spikes/r3-results-2026-10-20.json). The endpoint authenticates to Lakebase as the scoring
service principal through secret-reference env vars (resources/serving.yml).
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from importlib.metadata import version as dist_version  # noqa: E402

import mlflow  # noqa: E402

from src.common import config  # noqa: E402
from src.serving import contract, sample_requests  # noqa: E402

SOURCE_MODEL, SERVICE = "issuer_inhouse_xgb", "fraud_scoring_service"
EXPERIMENT_DIR = "fraud-demo-mlflow"
PINNED = ["xgboost", "numpy", "pandas", "pyyaml", "psycopg", "psycopg-pool", "databricks-sdk"]


def lakebase_env(w, project, database):
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=endpoint).status.hosts.host
    return {"LAKEBASE_ENDPOINT": endpoint, "LAKEBASE_HOST": host, "LAKEBASE_DATABASE": database}


def requirements():
    reqs = []
    for d in PINNED:
        v = dist_version(d)
        reqs.append(f"psycopg[binary]=={v}" if d == "psycopg" else f"{d}=={v}")
    return reqs


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--git-sha", default="unknown")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    w = WorkspaceClient()
    user = w.current_user.me().user_name
    w.workspace.mkdirs(f"/Users/{user}/{EXPERIMENT_DIR}")
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(f"/Users/{user}/{EXPERIMENT_DIR}/{SERVICE}")
    client = mlflow.MlflowClient()
    src_name, svc_name = f"{catalog}.fraud_ml.{SOURCE_MODEL}", f"{catalog}.fraud_ml.{SERVICE}"
    champion = client.get_model_version_by_alias(src_name, "champion").version

    tmp = Path(tempfile.mkdtemp())
    booster = mlflow.xgboost.load_model(f"models:/{src_name}/{champion}")
    booster.save_model(str(tmp / "booster.json"))
    (tmp / "service_meta.json").write_text(json.dumps({"model_version": str(champion), "source_model": src_name}))
    code = tmp / "code" / "src"  # only the importable package, no job entry state
    shutil.copytree(ROOT / "src", code, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    env = lakebase_env(w, args.lakebase_project, args.lakebase_database)
    with mlflow.start_run(run_name=f"{SERVICE}-v{champion}") as run:
        mlflow.set_tags({"source_model": src_name, "source_version": str(champion), "git_sha": args.git_sha,
                         "response_shape": "nested" if contract.NESTED else "json_string"})
        info = mlflow.pyfunc.log_model(
            name="model", python_model=str(ROOT / "src" / "serving" / "scoring_model.py"),
            artifacts={"booster": str(tmp / "booster.json"), "service_meta": str(tmp / "service_meta.json")},
            code_paths=[str(code)], signature=contract.signature(), pip_requirements=requirements(),
            registered_model_name=svc_name)
    version = info.registered_model_version

    # Pre-deploy check: load in a fresh uv env and score 5 test-window requests against Lakebase.
    spark = SparkSession.builder.getOrCreate()
    rows = [r.asDict() for r in spark.sql(sample_requests.request_sql(catalog, limit=5)).collect()]
    import pandas as pd
    df = pd.DataFrame(sample_requests.to_records(rows))
    out = tmp / "predict.json"
    host = w.config.host
    token = w.config.authenticate()["Authorization"].split(" ", 1)[1]  # in-process only, for the uv subprocess
    saved = {k: os.environ.get(k) for k in [*env, "DATABRICKS_HOST", "DATABRICKS_TOKEN"]}
    import ctypes.util
    # Serverless: psycopg-binary's bundled OpenSSL fails the image's FIPS self-test, so the uv check uses the
    # pure-Python psycopg on the image's libpq. The serving container keeps the binary build.
    impl = {"PSYCOPG_IMPL": "python"} if ctypes.util.find_library("pq") else {}
    saved |= {k: os.environ.get(k) for k in impl}
    os.environ.update({**env, **impl, "DATABRICKS_HOST": host, "DATABRICKS_TOKEN": token})
    try:
        mlflow.models.predict(model_uri=f"models:/{svc_name}/{version}", input_data=df, content_type="json",
                              env_manager="uv", output_path=str(out))
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    preds = json.loads(out.read_text())
    preds = preds.get("predictions", preds) if isinstance(preds, dict) else preds
    assert len(preds) == 5, preds
    for p in preds:
        p = contract.decode(p)
        assert list(p) == contract.RESPONSE_FIELDS, list(p)
        assert len(p["scores"]) == 4 and len(p["inhouse_reasons"]) == 5, p
    client.set_registered_model_alias(svc_name, "champion", version)
    print(f"SERVICE {svc_name} v{version} @champion (issuer_inhouse_xgb v{champion}), run {run.info.run_id}; "
          f"predict check OK: {[p['authorization_id'] for p in preds]}")


if __name__ == "__main__":
    main()
