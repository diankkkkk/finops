"""MLflow 3 UC-backed tracing for the demo graphs."""
from __future__ import annotations

import os

from agent_framework.schema import physical_schema, physical_table

from .config import Settings


def setup_tracing(settings: Settings) -> None:
    if not settings.warehouse_id:
        raise RuntimeError("Tracing requires a resolved SQL warehouse id")
    os.environ["DATABRICKS_WAREHOUSE_ID"] = settings.warehouse_id
    os.environ["CATALOG"] = settings.catalog
    # The wheel builds the trace location as CATALOG.KYC_TRACE_SCHEMA.<DEMO_TRACE_TABLE_PREFIX>_… ,
    # so hand it the PHYSICAL schema + table prefix. Single mode folds the trace tables into the one
    # schema (audit.demo_kyc -> <demo_schema>.audit_demo_kyc); multi mode is unchanged.
    trace_schema = physical_schema("audit")
    trace_prefix = physical_table("audit", settings.trace_table_prefix)
    os.environ["KYC_TRACE_SCHEMA"] = trace_schema
    os.environ["KYC_TRACE_CATALOG"] = settings.catalog
    os.environ["DEMO_TRACE_TABLE_PREFIX"] = trace_prefix
    os.environ["DEMO_MLFLOW_EXPERIMENT"] = settings.mlflow_experiment

    from agent_framework.mlflow_tracing import setup_mlflow_tracing

    setup_mlflow_tracing(
        experiment_var="DEMO_MLFLOW_EXPERIMENT",
        table_prefix_var="DEMO_TRACE_TABLE_PREFIX",
        suppress_graph_interrupt=False,
    )

    # Older deployments could retain the default unified-table tag even after the experiment's
    # destination path was correctly linked to a custom table prefix. Databricks' experiment UI
    # reads that tag, so the raw OTEL tables fill while the experiment appears empty. Repair only
    # this internally inconsistent legacy state; never redirect an experiment linked elsewhere.
    import mlflow
    from mlflow.tracking import MlflowClient

    experiment = mlflow.get_experiment_by_name(settings.mlflow_experiment)
    if experiment is None:
        raise RuntimeError(f"Tracing experiment {settings.mlflow_experiment!r} was not created")
    destination_path = f"{settings.catalog}.{trace_schema}.{trace_prefix}"
    storage_table = f"{destination_path}_trace_unified"
    if (
        experiment.tags.get("mlflow.experiment.databricksTraceDestinationPath") == destination_path
        and experiment.tags.get("mlflow.experiment.databricksTraceStorageTable") != storage_table
    ):
        MlflowClient().set_experiment_tag(
            experiment.experiment_id,
            "mlflow.experiment.databricksTraceStorageTable",
            storage_table,
        )


def trace_tags(run_id: str, session_id: str, lane: str) -> None:
    import mlflow

    mlflow.update_current_trace(
        metadata={"mlflow.trace.session": session_id},
        tags={
            "afc.demo": "true",
            "afc.parent_run_id": run_id,
            "afc.session_id": session_id,
            "afc.lane": lane,
            "afc.use_case": "AFC Demo Onboarding",
        },
    )
