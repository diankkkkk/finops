"""Strict runtime configuration for the Scene 4 investigation demo.

Mirrors onboarding/config.py: fail-loud env resolution, no silent defaults. The investigation scene is
self-contained in a schema we own (``<catalog>.<schema>``) — it reads AND writes only there.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from agent_framework.schema import fq, physical_schema, physical_table


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Settings:
    catalog: str
    schema: str                       # the logical schema we own — reads + writes land here
    warehouse_id: str | None
    warehouse_name: str | None
    model_endpoint: str               # supervisor agent + adversarial judge
    mlflow_experiment: str
    trace_schema: str
    trace_table_prefix: str
    ledger_extract_job_id: str | None
    ledger_extract_job_name: str | None

    @property
    def fq_schema(self) -> str:
        """The physical schema this scene writes to (single-mode aware). Use :meth:`t` for tables."""
        return fq(self.catalog, self.schema)

    @property
    def physical_schema(self) -> str:
        """The bare physical schema name (for display / deep links)."""
        return physical_schema(self.schema)

    def t(self, table: str) -> str:
        """Fully-qualified name of a table in this scene's schema, single-mode aware."""
        return fq(self.catalog, self.schema, table)

    def trace_table(self, name: str = "otel_spans") -> str:
        """Fully-qualified name of an MLflow trace table (``<trace_table_prefix>_<name>``)."""
        return fq(self.catalog, self.trace_schema, f"{self.trace_table_prefix}_{name}")

    def explore(self, table: str | None = None) -> str:
        """UC Explorer path suffix (``catalog/schema[/table]``) for a table in this scene's schema."""
        ps = physical_schema(self.schema)
        if table is None:
            return f"{self.catalog}/{ps}"
        return f"{self.catalog}/{ps}/{physical_table(self.schema, table)}"

    def explore_trace(self, name: str = "otel_spans") -> str:
        """UC Explorer path suffix for an MLflow trace table."""
        ps = physical_schema(self.trace_schema)
        pt = physical_table(self.trace_schema, f"{self.trace_table_prefix}_{name}")
        return f"{self.catalog}/{ps}/{pt}"

    @classmethod
    def from_env(cls) -> "Settings":
        warehouse_id = os.environ.get("DEMO_WAREHOUSE_ID", "").strip() or None
        warehouse_name = os.environ.get("DEMO_WAREHOUSE_NAME", "").strip() or None
        if not warehouse_id and not warehouse_name:
            raise RuntimeError("Set DEMO_WAREHOUSE_ID or DEMO_WAREHOUSE_NAME")
        return cls(
            catalog=_required("DEMO_CATALOG"),
            schema=os.environ.get("INV_SCHEMA", "investigations_demo").strip(),
            warehouse_id=warehouse_id,
            warehouse_name=warehouse_name,
            model_endpoint=_required("DEMO_MODEL_ENDPOINT"),
            mlflow_experiment=_required("INV_MLFLOW_EXPERIMENT"),
            trace_schema=os.environ.get("INV_TRACE_SCHEMA", "audit").strip(),
            trace_table_prefix=os.environ.get("INV_TRACE_TABLE_PREFIX", "demo_inv").strip(),
            ledger_extract_job_id=os.environ.get("DEMO_LEDGER_EXTRACT_JOB_ID") or None,
            ledger_extract_job_name=os.environ.get("DEMO_LEDGER_EXTRACT_JOB_NAME") or None,
        )
