"""Train and register the issuer XGBoost model with Ray on AI Runtime."""

import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import mlflow
import numpy as np
import ray
import xgboost as xgb
import yaml
from serverless_gpu import ray_init

from src.features import definitions as D
from src.features import labels


CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
MODEL = "issuer_inhouse_xgb"
PARAMS = {
    "objective": "binary:logistic",
    "eval_metric": ["aucpr", "logloss"],
    "tree_method": "hist",
    "device": "cuda",
    "max_depth": 6,
    "eta": 0.08,
    "subsample": 0.9,
    "colsample_bytree": 0.9,
    "min_child_weight": 2.0,
    "seed": 7,
}
NUM_BOOST_ROUND = 400
EARLY_STOPPING_ROUNDS = 40


def label_column(cfg: dict) -> tuple[str, str]:
    # The feature build writes the label for label_mode into fraud_ml.auth_features.is_fraud (src/features/labels.py),
    # so training always reads is_fraud; the mode is logged as a tag.
    return labels.mode(cfg), labels.COLUMN


def split_dates(cfg: dict) -> dict[str, tuple[str, str]]:
    start = dt.date.fromisoformat(cfg["start_date"])
    return {
        name: (
            (start + dt.timedelta(days=lower - 1)).isoformat(),
            (start + dt.timedelta(days=upper - 1)).isoformat(),
        )
        for name, (lower, upper) in cfg["splits"].items()
    }


def roc_auc(labels: np.ndarray, scores: np.ndarray) -> float:
    order = np.argsort(scores, kind="stable")
    ranks = np.empty(len(scores), dtype=np.float64)
    ranks[order] = np.arange(1, len(scores) + 1)
    positives = labels == 1
    positive_count = int(positives.sum())
    negative_count = len(labels) - positive_count
    return float(
        (ranks[positives].sum() - positive_count * (positive_count + 1) / 2)
        / (positive_count * negative_count)
    )


@ray.remote(num_gpus=1)
def train_on_gpu(train_pdf, validation_pdf, feature_names, params):
    train_matrix = xgb.QuantileDMatrix(
        train_pdf[feature_names], label=train_pdf["label"]
    )
    validation_matrix = xgb.QuantileDMatrix(
        validation_pdf[feature_names],
        label=validation_pdf["label"],
        ref=train_matrix,
    )
    evaluations = {}
    booster = xgb.train(
        params,
        train_matrix,
        num_boost_round=NUM_BOOST_ROUND,
        evals=[(validation_matrix, "validation")],
        early_stopping_rounds=EARLY_STOPPING_ROUNDS,
        evals_result=evaluations,
        verbose_eval=25,
    )
    best_iteration = int(booster.best_iteration)
    predictions = booster.predict(validation_matrix, iteration_range=(0, best_iteration + 1))
    return {
        "model": booster.save_raw(raw_format="ubj"),
        "best_iteration": best_iteration,
        "validation_auc": roc_auc(validation_pdf["label"].to_numpy(), predictions),
        "validation_aucpr": float(evaluations["validation"]["aucpr"][best_iteration]),
        "validation_logloss": float(evaluations["validation"]["logloss"][best_iteration]),
    }


def read_split(warehouse_id: str, catalog: str, split: str, label: str):
    from databricks.sdk import WorkspaceClient
    from ray.data._internal.datasource.databricks_credentials import (
        DatabricksCredentialProvider,
    )

    class WorkspaceCredentialProvider(DatabricksCredentialProvider):
        def _client(self):
            return WorkspaceClient()

        def get_token(self):
            authorization = self._client().config.authenticate()["Authorization"]
            return authorization.removeprefix("Bearer ")

        def get_host(self):
            return self._client().config.host

        def invalidate(self):
            return None

    columns = ", ".join(
        [f"CAST(`{name}` AS FLOAT) AS `{name}`" for name in D.MODEL_FEATURE_NAMES]
        + [f"CAST(`{label}` AS TINYINT) AS label"]
    )
    query = f"SELECT {columns} FROM fraud_ml.auth_features WHERE split = '{split}'"
    return ray.data.read_databricks_tables(
        warehouse_id=warehouse_id,
        catalog=catalog,
        schema="fraud_ml",
        query=query,
        credential_provider=WorkspaceCredentialProvider(),
    ).to_pandas()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--warehouse-id", default="",
                        help="SQL warehouse id; empty picks the workspace's serverless warehouse (no id in code, FINS Gateway)")
    parser.add_argument("--config", default=str(CONFIG))
    parser.add_argument("--git-sha", default="unknown")
    return parser.parse_args()


RUN_NAME_PREFIX = "train-xgb-"
_SHA = re.compile(r"^[0-9a-f]{7,40}$")


def resolve_git_sha(arg_sha, run_name):
    """(commit, source). AI Runtime sets no GIT_SHA and its deployment spec takes no env or args, so the bundle puts
    the deployed commit in the MLflow run's display name (`ai_runtime_task.mlflow_run: train-xgb-${bundle.git.commit}`,
    resources/jobs_airuntime.yml). An explicit --git-sha still wins; a name without a commit leaves "unknown"."""
    if arg_sha and arg_sha != "unknown":
        return arg_sha, "argument"
    name = run_name or ""
    if name.startswith(RUN_NAME_PREFIX) and _SHA.match(name[len(RUN_NAME_PREFIX):]):
        return name[len(RUN_NAME_PREFIX):], "mlflow_run name"
    return "unknown", "none"


def main():
    args = parse_args()
    if not args.warehouse_id:
        from src.model import air_config
        args.warehouse_id = air_config.default_warehouse_id()
    cfg = yaml.safe_load(Path(args.config).read_text())
    mode, label = label_column(cfg)

    ray_init()
    print("RAY_CLUSTER_RESOURCES " + json.dumps(ray.cluster_resources(), sort_keys=True))
    train_pdf = read_split(args.warehouse_id, args.catalog, "train", label)
    validation_pdf = read_split(args.warehouse_id, args.catalog, "validation", label)
    positives = int(train_pdf["label"].sum())
    params = dict(
        PARAMS,
        scale_pos_weight=(len(train_pdf) - positives) / max(positives, 1),
    )
    result = ray.get(
        train_on_gpu.remote(
            train_pdf, validation_pdf, list(D.MODEL_FEATURE_NAMES), params
        )
    )
    ray.shutdown()

    booster = xgb.Booster()
    booster.load_model(bytearray(result["model"]))
    mlflow.set_registry_uri("databricks-uc")
    model_name = f"{args.catalog}.fraud_ml.{MODEL}"
    splits = split_dates(cfg)
    run_id = os.environ.get("MLFLOW_RUN_ID")
    run_context = mlflow.start_run(run_id=run_id) if run_id else mlflow.start_run()
    with run_context as run:
        git_sha, git_sha_source = resolve_git_sha(args.git_sha, run.info.run_name)
        mlflow.set_tags(
            {
                "trainer": "ray",
                "compute": "ai_runtime GPU_1xA10",
                "git_sha": git_sha,
                "git_sha_source": git_sha_source,
                "feature_set_hash": D.feature_set_hash(),
                "label_mode": mode,
                **{f"{name}_start": value[0] for name, value in splits.items()},
                **{f"{name}_end": value[1] for name, value in splits.items()},
            }
        )
        mlflow.log_params(
            {
                **{name: str(value) for name, value in params.items()},
                "num_boost_round": NUM_BOOST_ROUND,
                "early_stopping_rounds": EARLY_STOPPING_ROUNDS,
                "best_iteration": result["best_iteration"],
                "ray_workers": 1,
                "train_rows": len(train_pdf),
                "train_fraud": positives,
            }
        )
        mlflow.log_metrics(
            {
                "validation_auc": result["validation_auc"],
                "validation_aucpr": result["validation_aucpr"],
                "validation_logloss": result["validation_logloss"],
            }
        )
        example = validation_pdf[D.MODEL_FEATURE_NAMES].head(5)
        booster.set_param({"device": "cpu"})
        info = mlflow.xgboost.log_model(
            booster,
            name="model",
            registered_model_name=model_name,
            input_example=example,
            signature=mlflow.models.infer_signature(
                example, booster.predict(xgb.DMatrix(example))
            ),
            pip_requirements=[f"xgboost=={xgb.__version__}", f"numpy=={np.__version__}"],
        )
    print(
        "TRAIN_RESULT "
        + json.dumps(
            {
                "run_id": run.info.run_id,
                "registered_model": model_name,
                "registered_version": str(info.registered_model_version),
                "best_iteration": result["best_iteration"],
                "validation_auc": result["validation_auc"],
                "validation_aucpr": result["validation_aucpr"],
                "validation_logloss": result["validation_logloss"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
