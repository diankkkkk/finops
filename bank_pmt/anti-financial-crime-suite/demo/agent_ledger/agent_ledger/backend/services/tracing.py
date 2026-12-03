"""Tracing service -- queries agent_summary and agent_steps from Lakebase."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from databricks.sdk import WorkspaceClient

from ..core import LakebaseClient
from ..models import (
    AgentStepOut,
    AgentSummaryOut,
    CaseOut,
    DecisionEventOut,
    EvidenceQuote,
    GraphEdgeOut,
    SpanDetailOut,
    TraceGraphOut,
)

logger = logging.getLogger(__name__)


_CASES_BASE_SQL = """
    SELECT s.session_id, s.parent_run_id, s.use_case_name, s.agent_run_timestamp,
           s.created_at, COALESCE(s.status, 'COMPLETED') AS status,
           COALESCE(s.retry_count, 0) AS retry_count,
           COALESCE(uc.display_name, s.use_case_name) AS display_name,
           COALESCE(uc.process_path, ARRAY[s.use_case_name]) AS process_path,
           CASE WHEN uc.business_key_attribute IS NULL THEN NULL
                ELSE business_decision.attributes ->> uc.business_key_attribute END AS business_key,
           initial_decision.outcome AS initial_outcome,
           current_decision.outcome AS current_outcome,
           current_decision.actor AS decision_actor,
           current_decision.decided_at,
           CASE WHEN initial_decision.event_seq IS NULL THEN NULL
                ELSE COALESCE(lower(initial_decision.attributes ->> 'requires_human') = 'true', false)
           END AS requires_human,
           CASE
             WHEN initial_decision.event_seq IS NULL THEN 'not_requested'
             WHEN COALESCE(lower(initial_decision.attributes ->> 'requires_human') = 'true', false)
                  AND human_decision.event_seq IS NULL THEN 'awaiting_human'
             WHEN human_decision.event_seq IS NOT NULL THEN 'resolved'
             ELSE 'not_requested'
           END AS human_review_state,
           COALESCE(decision_counts.event_count, 0) AS decision_event_count
    FROM agent_ledger_pg.agent_summary s
    JOIN agent_ledger_pg.registered_use_cases uc ON uc.name = s.use_case_name
    LEFT JOIN LATERAL (
      SELECT d.event_seq, d.outcome, d.attributes
      FROM agent_ledger_pg.agent_decisions d
      WHERE d.session_id = s.session_id AND lower(d.actor) = 'agent'
      ORDER BY d.event_seq ASC LIMIT 1
    ) initial_decision ON true
    LEFT JOIN LATERAL (
      SELECT d.event_seq, d.actor, d.outcome, d.attributes, d.decided_at
      FROM agent_ledger_pg.agent_decisions d
      WHERE d.session_id = s.session_id
      ORDER BY d.event_seq DESC LIMIT 1
    ) current_decision ON true
    LEFT JOIN LATERAL (
      SELECT d.attributes
      FROM agent_ledger_pg.agent_decisions d
      WHERE d.session_id = s.session_id
        AND uc.business_key_attribute IS NOT NULL
        AND d.attributes ->> uc.business_key_attribute IS NOT NULL
      ORDER BY d.event_seq DESC LIMIT 1
    ) business_decision ON true
    LEFT JOIN LATERAL (
      SELECT d.event_seq
      FROM agent_ledger_pg.agent_decisions d
      WHERE d.session_id = s.session_id AND lower(d.actor) = 'human'
      ORDER BY d.event_seq DESC LIMIT 1
    ) human_decision ON true
    LEFT JOIN LATERAL (
      SELECT COUNT(*)::int AS event_count
      FROM agent_ledger_pg.agent_decisions d
      WHERE d.session_id = s.session_id
    ) decision_counts ON true
"""

_COMPLETED_FILTER = "COALESCE(s.status, 'COMPLETED') = 'COMPLETED'"
_QUARANTINED_FILTER = "COALESCE(s.status, 'COMPLETED') = 'QUARANTINED'"


def list_cases(
    db: LakebaseClient,
    *,
    use_case_name: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[CaseOut]:
    """List completed traces from agent_summary: extracted desc, then agent_run desc."""
    order = """
            ORDER BY s.created_at DESC NULLS LAST, s.agent_run_timestamp DESC NULLS LAST
            """
    if use_case_name:
        rows = db.execute(
            _CASES_BASE_SQL
            + f"WHERE {_COMPLETED_FILTER} AND s.use_case_name = %(use_case_name)s"
            + order
            + "LIMIT %(limit)s OFFSET %(offset)s",
            {"use_case_name": use_case_name, "limit": limit, "offset": offset},
        )
    else:
        rows = db.execute(
            _CASES_BASE_SQL
            + f"WHERE {_COMPLETED_FILTER}"
            + order
            + "LIMIT %(limit)s OFFSET %(offset)s",
            {"limit": limit, "offset": offset},
        )
    return [_row_to_case(r) for r in rows]


def list_review_cases(
    db: LakebaseClient,
    *,
    use_case_name: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[CaseOut]:
    """List quarantined traces pending human review."""
    order = " ORDER BY s.retry_count DESC, s.created_at DESC NULLS LAST "
    if use_case_name:
        rows = db.execute(
            _CASES_BASE_SQL
            + f"WHERE {_QUARANTINED_FILTER} AND s.use_case_name = %(use_case_name)s"
            + order
            + "LIMIT %(limit)s OFFSET %(offset)s",
            {"use_case_name": use_case_name, "limit": limit, "offset": offset},
        )
    else:
        rows = db.execute(
            _CASES_BASE_SQL
            + f"WHERE {_QUARANTINED_FILTER}"
            + order
            + "LIMIT %(limit)s OFFSET %(offset)s",
            {"limit": limit, "offset": offset},
        )
    return [_row_to_case(r) for r in rows]


def count_review_cases(db: LakebaseClient) -> int:
    """Return number of quarantined cases for the nav badge."""
    rows = db.execute(
        f"SELECT COUNT(*) AS cnt FROM agent_ledger_pg.agent_summary s WHERE {_QUARANTINED_FILTER}"
    )
    return int(rows[0]["cnt"]) if rows else 0


_SAFE_SESSION_ID = re.compile(r'^[a-zA-Z0-9_\-]{1,200}$')
_CACHED_WAREHOUSE_ID: str | None = None


def _get_warehouse_id(ws: WorkspaceClient, configured_id: str = "") -> str:
    global _CACHED_WAREHOUSE_ID
    if configured_id:
        return configured_id
    if _CACHED_WAREHOUSE_ID:
        return _CACHED_WAREHOUSE_ID
    for wh in ws.warehouses.list():
        if wh.id:
            _CACHED_WAREHOUSE_ID = wh.id
            return _CACHED_WAREHOUSE_ID
    raise RuntimeError("No SQL warehouse found in workspace")


def _run_delta_sql(ws: WorkspaceClient, warehouse_id: str, statement: str) -> None:
    from databricks.sdk.service.sql import StatementState
    result = ws.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=statement,
        wait_timeout="50s",
    )
    state = result.status.state if result.status else None
    if state != StatementState.SUCCEEDED:
        err = result.status.error if result.status else None
        raise RuntimeError(f"Delta SQL failed ({state}): {err}")


def delete_review_case(session_id: str, db: LakebaseClient, ws: WorkspaceClient, catalog: str) -> bool:
    """Permanently delete a quarantined case.

    Writes to Postgres immediately (instant UI feedback) and to Delta via
    statement_execution (source of truth, prevents re-extraction).
    """
    if not _SAFE_SESSION_ID.match(session_id):
        raise ValueError(f"Invalid session_id: {session_id!r}")

    affected = db.execute_write(
        "UPDATE agent_ledger_pg.agent_summary SET status = 'PENDING_DELETE' WHERE session_id = %s",
        (session_id,),
    )
    if not affected:
        return False

    fqn = f"{catalog}.agent_ledger"
    warehouse_id = _get_warehouse_id(ws)
    _run_delta_sql(ws, warehouse_id, f"""
        MERGE INTO {fqn}._skipped_sessions AS t
        USING (SELECT '{session_id}' AS session_id, 'human_deleted' AS reason,
                      current_timestamp() AS skipped_at) AS s
        ON t.session_id = s.session_id
        WHEN NOT MATCHED THEN INSERT *
    """)
    _run_delta_sql(ws, warehouse_id, f"DELETE FROM {fqn}.agent_summary WHERE session_id = '{session_id}'")
    _run_delta_sql(ws, warehouse_id, f"DELETE FROM {fqn}.agent_steps   WHERE session_id = '{session_id}'")
    return True


def extend_review_case(session_id: str, db: LakebaseClient, ws: WorkspaceClient, catalog: str) -> bool:
    """Give a quarantined case more retry runs.

    Resets status to IN_PROGRESS in both Postgres (instant UI feedback) and
    Delta (so the extraction notebook re-processes it on the next run).
    """
    if not _SAFE_SESSION_ID.match(session_id):
        raise ValueError(f"Invalid session_id: {session_id!r}")

    affected = db.execute_write(
        """
        UPDATE agent_ledger_pg.agent_summary
        SET status = 'IN_PROGRESS', retry_count = 0
        WHERE session_id = %s
        """,
        (session_id,),
    )
    if not affected:
        return False

    fqn = f"{catalog}.agent_ledger"
    warehouse_id = _get_warehouse_id(ws)
    _run_delta_sql(ws, warehouse_id, f"""
        UPDATE {fqn}.agent_summary
        SET status = 'IN_PROGRESS', retry_count = 0
        WHERE session_id = '{session_id}'
    """)
    return True


def complete_review_case(session_id: str, db: LakebaseClient, ws: WorkspaceClient, catalog: str) -> bool:
    """Mark a quarantined case as complete.

    Promotes to COMPLETED in both Postgres (instant UI feedback) and Delta
    (source of truth, prevents re-extraction from undoing the decision).
    """
    if not _SAFE_SESSION_ID.match(session_id):
        raise ValueError(f"Invalid session_id: {session_id!r}")

    affected = db.execute_write(
        """
        UPDATE agent_ledger_pg.agent_summary
        SET status = 'COMPLETED', retry_count = 0
        WHERE session_id = %s
        """,
        (session_id,),
    )
    if not affected:
        return False

    fqn = f"{catalog}.agent_ledger"
    warehouse_id = _get_warehouse_id(ws)
    _run_delta_sql(ws, warehouse_id, f"""
        UPDATE {fqn}.agent_summary
        SET status = 'COMPLETED', retry_count = 0
        WHERE session_id = '{session_id}'
    """)
    return True


def _row_to_case(r: dict) -> CaseOut:
    return CaseOut(
        session_id=r["session_id"],
        parent_run_id=r.get("parent_run_id"),
        use_case_name=r.get("use_case_name"),
        agent_run_timestamp=r.get("agent_run_timestamp"),
        created_at=r.get("created_at"),
        status=r.get("status") or "COMPLETED",
        retry_count=r.get("retry_count") or 0,
        display_name=r.get("display_name"),
        process_path=r.get("process_path") or [r.get("use_case_name") or "Uncategorized"],
        business_key=r.get("business_key"),
        initial_outcome=r.get("initial_outcome"),
        current_outcome=r.get("current_outcome"),
        decision_actor=r.get("decision_actor"),
        decided_at=r.get("decided_at"),
        requires_human=r.get("requires_human"),
        human_review_state=r.get("human_review_state") or "not_requested",
        decision_event_count=r.get("decision_event_count") or 0,
    )


def get_decisions(session_id: str, db: LakebaseClient) -> list[DecisionEventOut]:
    """Return the immutable decision history without interpreting producer outcomes."""
    rows = db.execute("""
        SELECT session_id, event_seq, actor, outcome, confidence, supersedes,
               COALESCE(attributes, '{}'::jsonb) AS attributes, decided_at
        FROM agent_ledger_pg.agent_decisions
        WHERE session_id = %s
        ORDER BY event_seq
    """, (session_id,))
    return [DecisionEventOut(**row) for row in rows]


def get_summary(
    session_id: str,
    db: LakebaseClient,
) -> AgentSummaryOut | None:
    """Get the agent summary for a session."""
    rows = db.execute("""
        SELECT session_id, parent_run_id, use_case_name, agent_run_timestamp, summary,
               model_name, total_input_tokens, total_output_tokens,
               total_tokens, llm_call_count, total_duration_ms,
               created_at
        FROM agent_ledger_pg.agent_summary
        WHERE session_id = %s
        LIMIT 1
    """, (session_id,))
    if not rows:
        return None
    r = rows[0]
    return AgentSummaryOut(
        session_id=r["session_id"],
        parent_run_id=r.get("parent_run_id"),
        use_case_name=r.get("use_case_name"),
        agent_run_timestamp=r.get("agent_run_timestamp"),
        summary=r.get("summary"),
        model_name=r.get("model_name"),
        total_input_tokens=r.get("total_input_tokens"),
        total_output_tokens=r.get("total_output_tokens"),
        total_tokens=r.get("total_tokens"),
        llm_call_count=r.get("llm_call_count"),
        total_duration_ms=r.get("total_duration_ms"),
        created_at=r.get("created_at"),
    )


def get_steps(
    session_id: str,
    db: LakebaseClient,
) -> list[AgentStepOut]:
    """Get all agent steps for a session, ordered by step_number."""
    rows = db.execute("""
        SELECT session_id, step_id, step_number, step_name, step_type,
               inputs_summary, key_facts, output_summary,
               reasoning, parent_steps, source_span_ids, data_sources,
               evidence_quotes, model_name, step_run_timestamp
        FROM agent_ledger_pg.agent_steps
        WHERE session_id = %s
        ORDER BY step_number
    """, (session_id,))
    return [
        AgentStepOut(
            session_id=r["session_id"],
            step_id=r["step_id"],
            step_number=r["step_number"],
            step_name=r["step_name"],
            step_type=r.get("step_type"),
            inputs_summary=r.get("inputs_summary"),
            key_facts=_parse_json_list(r.get("key_facts")),
            output_summary=r.get("output_summary"),
            reasoning=r.get("reasoning"),
            parent_steps=_parse_json_list(r.get("parent_steps")),
            source_span_ids=_parse_json_list(r.get("source_span_ids")),
            data_sources=_parse_json_list(r.get("data_sources")),
            evidence_quotes=_parse_evidence_quotes(r.get("evidence_quotes")),
            model_name=r.get("model_name"),
            step_run_timestamp=r.get("step_run_timestamp"),
        )
        for r in rows
    ]



def get_trace_graph(
    session_id: str,
    db: LakebaseClient,
) -> TraceGraphOut | None:
    """Build a step graph from agent_steps with edges derived from parent_steps."""
    steps = get_steps(session_id, db)
    if not steps:
        return None

    summary_row = get_summary(session_id, db)

    edges: list[GraphEdgeOut] = []
    for step in steps:
        for parent_id in step.parent_steps:
            if parent_id:
                edges.append(GraphEdgeOut(source=parent_id, target=step.step_id))

    if not edges and len(steps) > 1:
        for i in range(1, len(steps)):
            edges.append(GraphEdgeOut(
                source=steps[i - 1].step_id,
                target=steps[i].step_id,
            ))

    return TraceGraphOut(
        session_id=session_id,
        steps=steps,
        edges=edges,
        summary=summary_row.summary if summary_row else None,
    )


def get_span_detail(
    session_id: str,
    span_id: str,
    db: LakebaseClient,
) -> SpanDetailOut | None:
    """Fetch a single clean_span by session_id + span_id."""
    rows = db.execute("""
        SELECT span_id, trace_id, session_id, name, span_type, function_name,
               inputs, outputs, model_name,
               start_time_unix_nano, end_time_unix_nano
        FROM agent_ledger_pg.clean_spans
        WHERE session_id = %s AND span_id = %s
        LIMIT 1
    """, (session_id, span_id))
    if not rows:
        return None
    r = rows[0]
    return SpanDetailOut(
        span_id=r["span_id"],
        trace_id=r.get("trace_id", ""),
        session_id=r.get("session_id", session_id),
        name=r.get("name", ""),
        span_type=r.get("span_type"),
        function_name=r.get("function_name"),
        inputs=r.get("inputs"),
        outputs=r.get("outputs"),
        model_name=r.get("model_name"),
        start_time_unix_nano=r.get("start_time_unix_nano"),
        end_time_unix_nano=r.get("end_time_unix_nano"),
    )


def _parse_json_list(val: Any) -> list:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
    return []


def _parse_evidence_quotes(val: Any) -> list[EvidenceQuote]:
    raw = _parse_json_list(val)
    result: list[EvidenceQuote] = []
    for item in raw:
        if isinstance(item, dict) and item.get("text"):
            result.append(EvidenceQuote(
                span_id=item.get("span_id", ""),
                trace_id=item.get("trace_id", ""),
                span_name=item.get("span_name", ""),
                text=item["text"],
                field=item.get("field", "outputs"),
            ))
    return result
