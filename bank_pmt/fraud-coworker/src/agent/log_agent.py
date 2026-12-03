"""Log the portfolio agent (FR-7): models-from-code ResponsesAgent registered as
<catalog>.fraud_ml.portfolio_agent with alias champion. Its resources are exactly the three UC function
tools and the two AI Gateway tier endpoints (AC-10)."""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent import graph  # noqa: E402
from src.common import config  # noqa: E402

MODEL = "portfolio_agent"
ALIAS = "champion"
# NFR-10: the same pins as the root pyproject agent group. Plain psycopg, never psycopg[binary]: its bundled
# OpenSSL fails the FIPS self-test on serverless (parent note 4).
PIP_REQUIREMENTS = ["langgraph==1.2.15", "langgraph-checkpoint-postgres==3.1.3", "databricks-langchain==0.21.0",
                    "mlflow==3.17.1", "psycopg==3.3.6", "databricks-sdk==0.154.0"]
# MLflow predicts on the input example while logging (and again to validate the serving input). Without one it
# uses its default example, mode falls back to scheduled and the whole agent runs at log time (G6). mode=validate
# answers at once, so logging needs no FRAUD_DEMO_* env, Spark or Lakebase.
INPUT_EXAMPLE = {"input": [{"role": "user", "content": "Log-time validation."}], "custom_inputs": {"mode": "validate"}}


def code_paths():
    """src, and the vendored kit package the graph runs on (pure Python, no dependencies), copied with the model."""
    import fins_coworker

    return [str(ROOT / "src"), str(Path(fins_coworker.__file__).parent)]


def resources(catalog, heavy_endpoint, fast_endpoint):
    from mlflow.models.resources import DatabricksFunction, DatabricksServingEndpoint

    return ([DatabricksFunction(function_name=f) for f in graph.function_names(catalog)]
            + [DatabricksServingEndpoint(endpoint_name=heavy_endpoint), DatabricksServingEndpoint(endpoint_name=fast_endpoint)])


def log_kwargs(catalog, heavy_endpoint, fast_endpoint):
    return dict(python_model=str(ROOT / "src/agent/responses_agent.py"), code_paths=code_paths(),
                resources=resources(catalog, heavy_endpoint, fast_endpoint), input_example=INPUT_EXAMPLE,
                pip_requirements=PIP_REQUIREMENTS)


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--llm-heavy-endpoint", required=True)
    ap.add_argument("--llm-fast-endpoint", required=True)
    # The three agent jobs share one parameter list (Rev 3 F8). The logged model declares the two endpoints as its
    # resources; the gateway service applies to the runner's calls, not to what is logged here.
    ap.add_argument("--llm-gateway-model", default="")
    args = ap.parse_args()
    catalog = config.check_catalog(args)

    import mlflow
    from mlflow import MlflowClient

    mlflow.set_registry_uri("databricks-uc")
    # Serverless script jobs have no default experiment (10/22: "Could not find experiment with ID None").
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    user = w.current_user.me().user_name
    w.workspace.mkdirs(f"/Users/{user}/fraud-demo-mlflow")
    mlflow.set_experiment(f"/Users/{user}/fraud-demo-mlflow/{MODEL}")
    name = f"{catalog}.fraud_ml.{MODEL}"
    with mlflow.start_run(run_name="log_portfolio_agent"):
        info = mlflow.pyfunc.log_model(name=MODEL, registered_model_name=name,
                                       **log_kwargs(catalog, args.llm_heavy_endpoint, args.llm_fast_endpoint))
    MlflowClient().set_registered_model_alias(name, ALIAS, info.registered_model_version)
    print(f"LOG_AGENT {name} v{info.registered_model_version} @{ALIAS}")


if __name__ == "__main__":
    main()
