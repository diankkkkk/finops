"""The warehouse SQL runner for the reporting scene.

Reporting has no agent and no MLflow tracing — it is a real approval state machine + a real Delta
Share + FinCEN schema validation. So the orchestrator is just the parameter-bound warehouse SQL runner
(the same shape investigation uses), shared by approval.py / share.py / api.py.
"""
from __future__ import annotations

import time

from databricks.sdk.service.sql import StatementParameterListItem, StatementState

from config import Settings


class Orchestrator:
    def __init__(self, settings: Settings, ws):
        self.settings = settings
        self.ws = ws

    def sql(self, statement: str, parameters: list[dict] | None = None) -> list[dict]:
        for attempt in range(4):
            resp = self.ws.statement_execution.execute_statement(
                warehouse_id=self.settings.warehouse_id, statement=statement, wait_timeout="50s",
                catalog=self.settings.catalog,
                parameters=[StatementParameterListItem.from_dict(p) for p in (parameters or [])])
            if not resp.status or resp.status.state == StatementState.SUCCEEDED:
                cols = [c.name for c in (resp.manifest.schema.columns if resp.manifest else [])]
                data = resp.result.data_array if resp.result and resp.result.data_array else []
                return [dict(zip(cols, r)) for r in data]
            detail = resp.status.error.message if resp.status.error else str(resp.status.state)
            if "Deadlock" not in detail or attempt == 3:
                raise RuntimeError(f"SQL failed: {detail}")
            time.sleep(0.5 * (2 ** attempt))
        return []
