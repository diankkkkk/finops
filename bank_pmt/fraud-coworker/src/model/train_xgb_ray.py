"""Job task: train the issuer in-house XGBoost on Ray (FR-6), register it in UC and set the
`champion` alias.

Ray runs on the job's Spark cluster (ray.util.spark.setup_ray_cluster); Ray Train's
XGBoostTrainer (Ray 2.37 API) runs distributed xgboost.train across the Ray workers. Split by request day
(Data model, Splits): train for fitting, validation for early stopping. The test window is
never read here. Class imbalance via scale_pos_weight = negatives / positives in train.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import datetime as dt  # noqa: E402
import os  # noqa: E402

import mlflow  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from src.common import config  # noqa: E402
from src.features import definitions as D  # noqa: E402

CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
MODEL = "issuer_inhouse_xgb"
EXPERIMENT_DIR = "fraud-demo-mlflow"
# Capped so pred_contribs stays well under 5ms per record at serving (R2).
PARAMS = {"objective": "binary:logistic", "eval_metric": ["aucpr", "logloss"], "tree_method": "hist",
          "max_depth": 6, "eta": 0.08, "subsample": 0.9, "colsample_bytree": 0.9, "min_child_weight": 2.0, "seed": 7}
NUM_BOOST_ROUND, EARLY_STOP = 400, 40
RAY_WORKERS, CPUS_PER_NODE = 2, 4


def split_dates(cfg):
    start = dt.date.fromisoformat(cfg["start_date"])
    return {name: ((start + dt.timedelta(days=lo - 1)).isoformat(), (start + dt.timedelta(days=hi - 1)).isoformat())
            for name, (lo, hi) in cfg["splits"].items()}


def fit(train_pdf, val_pdf, params, storage_path, workers=RAY_WORKERS, cpus_per_worker=CPUS_PER_NODE - 1):
    """Ray Train XGBoostTrainer, Ray 2.37 API (datasets + label_column; the trainer runs
    xgboost.train per worker on its shard). Early stopping on the validation set. Returns
    (booster sliced to the best iteration, Ray Train result)."""
    import ray
    from ray.train import RunConfig, ScalingConfig
    from ray.train.xgboost import RayTrainReportCallback, XGBoostTrainer
    trainer = XGBoostTrainer(
        datasets={"train": ray.data.from_pandas(train_pdf), "validation": ray.data.from_pandas(val_pdf)},
        label_column="label", params=params, num_boost_round=NUM_BOOST_ROUND,
        scaling_config=ScalingConfig(num_workers=workers, resources_per_worker={"CPU": cpus_per_worker}),
        run_config=RunConfig(name=MODEL, storage_path=storage_path),
        early_stopping_rounds=EARLY_STOP, verbose_eval=25,
        callbacks=[RayTrainReportCallback(frequency=0, checkpoint_at_end=True)])
    result = trainer.fit()
    booster = RayTrainReportCallback.get_model(result.checkpoint)
    best = booster.attr("best_iteration")
    if best is not None:  # xgboost.train returns the last round; keep rounds up to the best one
        booster = booster[: int(best) + 1]
    return booster, result


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--git-sha", default="unknown")
    ap.add_argument("--dbr-ml-version", default="unknown", help="cluster spark_version (bundle var dbr_ml_version)")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    cfg = yaml.safe_load(Path(args.config).read_text())
    spark = SparkSession.builder.getOrCreate()

    import ray
    from ray.util.spark import setup_ray_cluster, shutdown_ray_cluster
    import xgboost

    feats = spark.table(config.table(catalog, "fraud_ml", "auth_features"))
    # float32 halves the Ray object store footprint; DMatrix holds features as float32 anyway.
    cols = [F.col(n).cast("float").alias(n) for n in D.MODEL_FEATURE_NAMES] + [F.col("is_fraud").cast("tinyint").alias("label")]
    train_pdf = feats.where("split = 'train'").select(*cols).toPandas()
    val_pdf = feats.where("split = 'validation'").select(*cols).toPandas()
    pos = int(train_pdf["label"].sum())
    params = dict(PARAMS, scale_pos_weight=(len(train_pdf) - pos) / max(pos, 1))
    print(f"TRAIN rows train={len(train_pdf)} (fraud {pos}) validation={len(val_pdf)} (fraud {int(val_pdf['label'].sum())})")

    setup_ray_cluster(max_worker_nodes=RAY_WORKERS, num_cpus_worker_node=CPUS_PER_NODE, num_gpus_worker_node=0)
    try:
        ray.init(ignore_reinit_error=True)
        booster, result = fit(train_pdf, val_pdf, params, f"/Volumes/{catalog}/fraud_ops/scratch/ray_train")
        ray_version = ray.__version__
        metrics = {k: float(v) for k, v in (result.metrics or {}).items() if isinstance(v, (int, float))}
    finally:
        shutdown_ray_cluster()

    from databricks.sdk import WorkspaceClient
    user = WorkspaceClient().current_user.me().user_name
    WorkspaceClient().workspace.mkdirs(f"/Users/{user}/{EXPERIMENT_DIR}")
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(f"/Users/{user}/{EXPERIMENT_DIR}/{MODEL}")
    name = f"{catalog}.fraud_ml.{MODEL}"
    splits = split_dates(cfg)
    with mlflow.start_run(run_name=f"{MODEL}-ray") as run:
        mlflow.set_tags({"trainer": "ray", "ray_version": ray_version,
                         "dbr_version": os.environ.get("DATABRICKS_RUNTIME_VERSION", "unknown"),
                         "dbr_ml_version": args.dbr_ml_version,
                         "git_sha": args.git_sha, "feature_set_hash": D.feature_set_hash(),
                         **{f"{k}_start": v[0] for k, v in splits.items()}, **{f"{k}_end": v[1] for k, v in splits.items()}})
        mlflow.log_params({**{k: str(v) for k, v in params.items()}, "num_boost_round": NUM_BOOST_ROUND,
                           "early_stopping_rounds": EARLY_STOP, "best_iteration": booster.num_boosted_rounds(),
                           "ray_workers": RAY_WORKERS, "train_rows": len(train_pdf), "train_fraud": pos})
        mlflow.log_metrics(metrics)
        example = val_pdf[D.MODEL_FEATURE_NAMES].head(5)
        info = mlflow.xgboost.log_model(
            booster, name="model", registered_model_name=name, input_example=example,
            signature=mlflow.models.infer_signature(example, booster.predict(xgboost.DMatrix(example))),
            pip_requirements=[f"xgboost=={xgboost.__version__}", f"numpy=={np.__version__}"])
    version = info.registered_model_version
    mlflow.MlflowClient().set_registered_model_alias(name, "champion", version)
    print(f"TRAIN registered {name} v{version} @champion run {run.info.run_id} rounds {booster.num_boosted_rounds()}")


if __name__ == "__main__":
    main()
