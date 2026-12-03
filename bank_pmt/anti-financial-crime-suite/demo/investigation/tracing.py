"""MLflow 3 UC-backed tracing for the investigation scene.

Mirrors onboarding/tracing.py. The investigation gets its OWN experiment + trace-table prefix (MLflow 3
links an experiment to one UC trace location permanently, so it cannot share onboarding's). session_id ==
case_id, so the Agent Ledger and the workbench join the trace to the case.
"""
from __future__ import annotations

import logging
import os

from agent_framework.schema import physical_schema, physical_table

from .config import Settings

logger = logging.getLogger(__name__)


def setup_tracing(settings: Settings) -> bool:
    if not settings.warehouse_id:
        raise RuntimeError("Tracing requires a resolved SQL warehouse id")
    os.environ["DATABRICKS_WAREHOUSE_ID"] = settings.warehouse_id
    os.environ["CATALOG"] = settings.catalog
    # The wheel builds the trace location as CATALOG.KYC_TRACE_SCHEMA.<INV_TRACE_TABLE_PREFIX>_… ,
    # so hand it the PHYSICAL schema + table prefix. In single-schema mode this folds the trace
    # tables into the one schema (audit.demo_inv -> <demo_schema>.audit_demo_inv); in multi mode
    # these resolve to the unchanged logical values.
    trace_schema = physical_schema(settings.trace_schema)
    trace_prefix = physical_table(settings.trace_schema, settings.trace_table_prefix)
    os.environ["KYC_TRACE_SCHEMA"] = trace_schema
    os.environ["KYC_TRACE_CATALOG"] = settings.catalog
    os.environ["INV_TRACE_TABLE_PREFIX"] = trace_prefix
    os.environ["INV_MLFLOW_EXPERIMENT"] = settings.mlflow_experiment
    try:
        from agent_framework.mlflow_tracing import setup_mlflow_tracing
        setup_mlflow_tracing(
            experiment_var="INV_MLFLOW_EXPERIMENT", table_prefix_var="INV_TRACE_TABLE_PREFIX",
            suppress_graph_interrupt=False)
    except Exception as exc:  # noqa: BLE001
        logger.error("investigation tracing unavailable — cases decided but not traced: %s", exc,
                     exc_info=True)
        return False

    import mlflow
    from mlflow.tracking import MlflowClient
    experiment = mlflow.get_experiment_by_name(settings.mlflow_experiment)
    if experiment is None:
        raise RuntimeError(f"Tracing experiment {settings.mlflow_experiment!r} was not created")
    destination_path = f"{settings.catalog}.{trace_schema}.{trace_prefix}"
    storage_table = f"{destination_path}_trace_unified"
    if (experiment.tags.get("mlflow.experiment.databricksTraceDestinationPath") == destination_path
            and experiment.tags.get("mlflow.experiment.databricksTraceStorageTable") != storage_table):
        MlflowClient().set_experiment_tag(experiment.experiment_id,
                                          "mlflow.experiment.databricksTraceStorageTable", storage_table)
    return True


def tag_investigation_trace(case_id: str, customer_id: str | None, case_type: str) -> None:
    import mlflow
    mlflow.update_current_trace(
        metadata={"mlflow.trace.session": case_id},
        tags={"afc.demo": "true", "afc.session_id": case_id, "case_id": case_id,
              "customer_id": customer_id or "", "case_type": case_type,
              "afc.use_case": "AFC Demo Investigation"})
