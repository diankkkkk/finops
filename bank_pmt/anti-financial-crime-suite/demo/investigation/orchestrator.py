"""Drives one investigation run: builds the agent runner, streams each step to the EventStore as it
completes, blocks at each human gate until the API resumes it, traces the whole run to MLflow (session ==
case_id), and triggers the Agent Ledger extract at the end.

The run task is detached (asyncio.create_task) so it outlives the SSE connection — navigating away cannot
cancel a running investigation. Only one case runs at a time (the concurrency guard for session==case_id).
"""
from __future__ import annotations

import asyncio
import logging
import time

from databricks.sdk.service.sql import StatementParameterListItem, StatementState

from .config import Settings
from .events import EventStore, RunEvent
from .graphs import build_runner
from .tracing import setup_tracing, tag_investigation_trace

logger = logging.getLogger(__name__)


class Orchestrator:
    def __init__(self, settings: Settings, ws, store: EventStore):
        self.settings = settings
        self.ws = ws
        self.store = store
        self.traced = setup_tracing(settings)
        self._tasks: dict[str, asyncio.Task] = {}

    # ── the warehouse SQL runner the tools + evidence resolver use ────────────────────────────────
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

    def start(self, case_id: str) -> dict:
        if self.store.active_run():
            raise RuntimeError(f"an investigation is already running: {self.store.active_run()}")
        case = self._load_case(case_id)
        self.store.create(case_id)
        self._tasks[case_id] = asyncio.create_task(self._run(case))
        return case

    def _load_case(self, case_id: str) -> dict:
        rows = self.sql(f"SELECT case_id, case_type, customer_id, case_priority, case_status "
                        f"FROM {self.settings.t('cases')} WHERE case_id = :cid",
                        [{"name": "cid", "value": case_id, "type": "STRING"}])
        if not rows:
            raise KeyError(f"case {case_id} not found")
        return rows[0]

    async def _run(self, case: dict) -> None:
        case_id = case["case_id"]
        llm = self._llm()

        async def on_step(kind, status, title, summary, details):
            await self.store.append(RunEvent(
                case_id=case_id, session_id=case_id, kind=kind, status=status, title=title,
                summary=summary, details=details or {}))

        async def on_gate(gate: dict) -> dict:
            ev = self.store.open_gate(case_id, gate)
            await ev.wait()                       # BLOCKS until the API calls resume_gate
            return self.store.gate_decision(case_id) or {"decision": "unknown"}

        try:
            await on_step("run", "running", "Investigation started",
                          f"{case_id} · {case.get('case_type')}", {"case": case})
            runner = build_runner(llm, case=case, on_step=on_step, on_gate=on_gate, sql_runner=self.sql)
            findings = await self._traced(case, runner)
            await on_step("run", "completed", "Investigation complete",
                          findings.get("recommendation", ""), {"findings": findings})
            await self._flush_and_extract()
        except Exception as exc:  # noqa: BLE001
            logger.error("investigation %s failed: %s", case_id, exc, exc_info=True)
            await on_step("run", "failed", "Investigation failed", str(exc), {})
        finally:
            await self.store.finish(case_id)

    async def _traced(self, case: dict, runner) -> dict:
        if not self.traced:
            return await runner.run()
        import mlflow
        from agent_framework.mlflow_tracing import traces_to
        # Route this case's spans to the investigation experiment's UC trace location explicitly, from the
        # location read back off the experiment. The process-wide destination is not relied on: the app
        # attaches to a pre-linked experiment (no re-link), which sets the active experiment but not the
        # exporter's resolved spans-table — so an unwrapped span exports with no table name. traces_to
        # (as onboarding does) sets the resolved destination per operation.
        with traces_to(experiment_name=self.settings.mlflow_experiment):
            with mlflow.start_span(name=f"investigation:{case['case_id']}"):
                try:
                    tag_investigation_trace(case["case_id"], case.get("customer_id"),
                                            case.get("case_type") or "full_edd")
                except Exception as exc:  # noqa: BLE001
                    logger.error("could not tag trace for %s: %s", case["case_id"], exc)
                return await runner.run()

    def _llm(self):
        from databricks_langchain import ChatDatabricks
        return ChatDatabricks(endpoint=self.settings.model_endpoint, temperature=0, max_retries=8)

    async def _flush_and_extract(self) -> None:
        try:
            import mlflow
            await asyncio.to_thread(mlflow.flush_trace_async_logging)
        except Exception as exc:  # noqa: BLE001
            logger.error("trace flush failed: %s", exc)
        # (Agent Ledger extract job trigger is wired the same way as onboarding; left to the app config.)
