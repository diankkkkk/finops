"""Strict runtime configuration for the standalone AFC onboarding demo."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Settings:
    catalog: str
    warehouse_id: str | None
    warehouse_name: str | None
    model_endpoint: str
    risk_endpoint: str
    risk_challenger_endpoint: str
    transcription_endpoint: str
    payment_network_app_name: str
    mlflow_experiment: str
    trace_table_prefix: str
    ledger_extract_job_id: str | None
    ledger_extract_job_name: str | None
    fixture_root: Path

    @classmethod
    def from_env(cls) -> "Settings":
        warehouse_id = os.environ.get("DEMO_WAREHOUSE_ID", "").strip() or None
        warehouse_name = os.environ.get("DEMO_WAREHOUSE_NAME", "").strip() or None
        if not warehouse_id and not warehouse_name:
            raise RuntimeError("Set DEMO_WAREHOUSE_ID or DEMO_WAREHOUSE_NAME")
        return cls(
            catalog=_required("DEMO_CATALOG"),
            warehouse_id=warehouse_id,
            warehouse_name=warehouse_name,
            model_endpoint=_required("DEMO_MODEL_ENDPOINT"),
            risk_endpoint=_required("DEMO_RISK_ENDPOINT"),
            risk_challenger_endpoint=_required("DEMO_RISK_CHALLENGER_ENDPOINT"),
            transcription_endpoint=_required("DEMO_TRANSCRIPTION_ENDPOINT"),
            payment_network_app_name=_required("DEMO_PAYMENT_NETWORK_APP_NAME"),
            mlflow_experiment=_required("DEMO_MLFLOW_EXPERIMENT"),
            trace_table_prefix=os.environ.get("KYC_TRACE_TABLE_PREFIX", "demo_kyc").strip(),
            ledger_extract_job_id=os.environ.get("DEMO_LEDGER_EXTRACT_JOB_ID") or None,
            ledger_extract_job_name=os.environ.get("DEMO_LEDGER_EXTRACT_JOB_NAME") or None,
            fixture_root=Path(os.environ.get("DEMO_FIXTURE_ROOT", "fixtures")),
        )
