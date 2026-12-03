"""API router -- all data queries go to Lakebase (PostgreSQL).

Jobs and Volume files go through WorkspaceClient.
"""

from __future__ import annotations

import json
import logging

from databricks.sdk.service.iam import User as UserOut
from fastapi import HTTPException, Query, Request
from pydantic import BaseModel
from starlette.responses import Response

from .core import Dependency, create_router
from .models import (
    AgentStepOut,
    AgentSummaryOut,
    CaseOut,
    DecisionEventOut,
    SpanDetailOut,
    TraceGraphOut,
    UseCaseIn,
    UseCaseOut,
    VersionOut,
)
from .services import tracing as tracing_service
from .services import use_cases as use_cases_service



logger = logging.getLogger(__name__)
router = create_router()


# ---------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------

@router.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    return VersionOut.from_metadata()


@router.get("/current-user", response_model=UserOut, operation_id="currentUser")
def me(ws: Dependency.Client, user_ws: Dependency.UserClient = None):
    try:
        if user_ws:
            return user_ws.current_user.me()
    except Exception:
        pass
    return ws.current_user.me()




# ---------------------------------------------------------------------------
# Genie API Proxy (FSI Investigation Audit space)
# ---------------------------------------------------------------------------

AUDIT_GENIE_SPACE_TITLE = "Agent Ledger Investigation Audit"


def _find_genie_space(ws, title: str) -> str:
    """Search all pages of the Genie Spaces list for an exact title match."""
    logger.warning("Genie discovery: searching for title=%r", title)
    page_token: str | None = None
    page_num = 0
    while True:
        page_num += 1
        query: dict = {"page_size": "100"}
        if page_token:
            query["page_token"] = page_token
        try:
            body = ws.api_client.do("GET", "/api/2.0/genie/spaces", query=query)
        except Exception as e:
            logger.warning("Genie list spaces EXCEPTION on page %d: %s (type=%s)", page_num, e, type(e).__name__)
            return ""
        if not isinstance(body, dict):
            logger.warning("Genie list spaces page %d: unexpected type %s, value=%r", page_num, type(body).__name__, str(body)[:500])
            return ""
        spaces = body.get("spaces", [])
        all_titles = [s.get("title", "?") for s in spaces if isinstance(s, dict)]
        has_next = bool(body.get("next_page_token"))
        logger.warning("Genie discovery page %d: %d spaces, has_next=%s, titles=%s", page_num, len(spaces), has_next, all_titles)
        for space in spaces:
            if isinstance(space, dict) and space.get("title") == title:
                sid = space.get("space_id") or space.get("id") or ""
                logger.warning("Genie discovery: FOUND space_id=%s", sid)
                return sid
        page_token = body.get("next_page_token")
        if not page_token:
            logger.warning("Genie discovery: title %r NOT FOUND after %d pages (%d total spaces)", title, page_num, sum(len(b) for b in [spaces]))
            return ""


def _get_audit_genie_space_id(ws, config) -> str:
    """Return audit Genie space ID: from config if set, else auto-discover by title."""
    if config.audit_genie_space_id and config.audit_genie_space_id.strip():
        return config.audit_genie_space_id.strip()
    return _find_genie_space(ws, AUDIT_GENIE_SPACE_TITLE)


class GenieContentBody(BaseModel):
    """Body for Genie start-conversation and send-message."""

    content: str = "Hello"


def _normalize_question_value(q: object) -> str | None:
    """Extract a single question string from API value (string or list of strings)."""
    if isinstance(q, str) and q.strip():
        return q.strip()
    if isinstance(q, list) and len(q) > 0 and isinstance(q[0], str) and q[0].strip():
        return q[0].strip()
    return None


def _extract_sample_questions_from_space(space: dict) -> list[str]:
    """Extract sample/benchmark question strings from Genie space or serialized_space."""
    questions: list[str] = []
    try:
        # Top-level benchmark_questions (e.g. from GET space response)
        for key in ("benchmark_questions", "sample_questions", "suggested_questions"):
            raw = space.get(key)
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, str):
                        questions.append(item.strip())
                    elif isinstance(item, dict):
                        q = item.get("question") or item.get("text") or item.get("content")
                        normalized = _normalize_question_value(q) if q is not None else None
                        if normalized:
                            questions.append(normalized)
                if questions:
                    return questions[:5]
        # serialized_space is a JSON string (Genie space config: version, data_sources, instructions, config)
        serialized = space.get("serialized_space")
        if isinstance(serialized, str):
            data = json.loads(serialized)
            if not isinstance(data, dict):
                return questions
            # Top-level keys in serialized_space
            for key in ("benchmark_questions", "sample_questions", "suggested_questions", "benchmarks"):
                raw = data.get(key)
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, str):
                            questions.append(item.strip())
                        elif isinstance(item, dict):
                            q = item.get("question") or item.get("text") or item.get("content")
                            normalized = _normalize_question_value(q) if q is not None else None
                            if normalized:
                                questions.append(normalized)
                    if questions:
                        return questions[:5]
            # FSI Investigation Audit space uses config.sample_questions with "question": [string]
            config = data.get("config") or {}
            for key in ("sample_questions", "benchmark_questions", "suggested_questions"):
                raw = config.get(key)
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, str):
                            questions.append(item.strip())
                        elif isinstance(item, dict):
                            q = item.get("question") or item.get("text") or item.get("content")
                            normalized = _normalize_question_value(q) if q is not None else None
                            if normalized:
                                questions.append(normalized)
                    if questions:
                        return questions[:5]
    except Exception:
        pass
    return questions


@router.get("/genie/config", operation_id="genieConfig")
def genie_config(ws: Dependency.Client, config: Dependency.Config, request: Request):
    """Return Genie configuration for the frontend (configured, space_id, etc.)."""
    space_id = _get_audit_genie_space_id(ws, config) if ws else ""
    configured = bool(space_id)
    return {
        "configured": configured,
        "workspace": getattr(ws.config, "host", "") or "" if ws else "",
        "space_id": space_id,
        "user": request.headers.get("X-Forwarded-Email"),
        "has_sp_client": bool(ws),
    }


@router.get("/genie/sample-questions", operation_id="genieSampleQuestions")
def genie_sample_questions(ws: Dependency.Client, config: Dependency.Config):
    """Return sample questions from the Genie space (e.g. benchmark questions) for suggestion chips."""
    space_id = _get_audit_genie_space_id(ws, config) if ws else ""
    if not space_id:
        return {"sample_questions": []}
    try:
        path = f"/api/2.0/genie/spaces/{space_id}?include_serialized_space=true"
        result = ws.api_client.do("GET", path)
        if isinstance(result, dict):
            questions = _extract_sample_questions_from_space(result)
            return {"sample_questions": questions}
    except Exception as e:
        logger.warning("Genie sample-questions fetch failed: %s", e)
    return {"sample_questions": []}


@router.post("/genie/start-conversation", operation_id="genieStartConversation")
def genie_start_conversation(body: GenieContentBody, ws: Dependency.Client, config: Dependency.Config):
    """Start a new Genie conversation with the given content."""
    space_id = _get_audit_genie_space_id(ws, config) if ws else ""
    if not space_id:
        raise HTTPException(
            status_code=503,
            detail="Genie is not configured. Ensure a Genie space titled 'Agent Ledger Investigation Audit' exists or set AGENT_LEDGER_AUDIT_GENIE_SPACE_ID.",
        )
    try:
        result = ws.api_client.do(
            "POST",
            f"/api/2.0/genie/spaces/{space_id}/start-conversation",
            body={"content": body.content},
        )
        return result
    except Exception as e:
        logger.exception("Genie start-conversation failed")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/genie/conversations/{conversation_id}/messages", operation_id="genieSendMessage")
def genie_send_message(conversation_id: str, body: GenieContentBody, ws: Dependency.Client, config: Dependency.Config):
    """Send a message in an existing Genie conversation."""
    space_id = _get_audit_genie_space_id(ws, config) if ws else ""
    if not space_id:
        raise HTTPException(status_code=503, detail="Genie is not configured.")
    try:
        result = ws.api_client.do(
            "POST",
            f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages",
            body={"content": body.content},
        )
        return result
    except Exception as e:
        logger.exception("Genie send message failed")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/genie/conversations/{conversation_id}/messages/{message_id}", operation_id="genieGetMessage")
def genie_get_message(conversation_id: str, message_id: str, ws: Dependency.Client, config: Dependency.Config):
    """Get a Genie message; enrich attachments with query results when status is COMPLETED."""
    space_id = _get_audit_genie_space_id(ws, config) if ws else ""
    if not space_id:
        raise HTTPException(status_code=503, detail="Genie is not configured.")
    try:
        result = ws.api_client.do(
            "GET",
            f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}",
        )
    except Exception as e:
        logger.exception("Genie get message failed")
        raise HTTPException(status_code=500, detail=str(e))

    if result.get("status") in ("COMPLETED", "EXECUTING_QUERY"):
        attachments = result.get("attachments") or []
        for attachment in attachments:
            attachment_id = (
                attachment.get("id")
                or attachment.get("attachment_id")
                or (attachment.get("query") or {}).get("id")
            )
            if attachment.get("query") and attachment_id:
                try:
                    try:
                        query_result = ws.api_client.do(
                            "GET",
                            f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}/attachments/{attachment_id}/query-result",
                        )
                    except Exception:
                        query_result = ws.api_client.do(
                            "POST",
                            f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}/attachments/{attachment_id}/execute-query",
                        )
                    # Genie API returns { "statement_response": { "manifest", "result" } }; frontend expects { "manifest", "result" }
                    if isinstance(query_result, dict) and "statement_response" in query_result:
                        attachment["query_result"] = query_result["statement_response"]
                    else:
                        attachment["query_result"] = query_result
                except Exception as ee:
                    attachment["query_result_error"] = str(ee)
    return result


# ---------------------------------------------------------------------------
# Use Case Registration
# ---------------------------------------------------------------------------

@router.get("/use-cases", response_model=list[UseCaseOut], operation_id="listUseCases")
def list_use_cases(db: Dependency.DB):
    """List all registered use cases."""
    return use_cases_service.list_use_cases(db)


@router.post("/use-cases", response_model=UseCaseOut, status_code=201, operation_id="createUseCase")
def create_use_case(body: UseCaseIn, db: Dependency.DB):
    """Register a new use case."""
    from psycopg.errors import UniqueViolation
    try:
        return use_cases_service.create_use_case(db, body)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Use case '{body.name}' already exists")


@router.put("/use-cases/{use_case_id}", response_model=UseCaseOut, operation_id="updateUseCase")
def update_use_case(use_case_id: int, body: UseCaseIn, db: Dependency.DB):
    """Update a registered use case."""
    from psycopg.errors import UniqueViolation
    try:
        updated = use_cases_service.update_use_case(db, use_case_id, body)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Use case '{body.name}' already exists")
    if not updated:
        raise HTTPException(status_code=404, detail="Use case not found")
    return updated


@router.delete("/use-cases/{use_case_id}", status_code=204, operation_id="deleteUseCase")
def delete_use_case(use_case_id: int, db: Dependency.DB):
    """Delete a registered use case."""
    deleted = use_cases_service.delete_use_case(db, use_case_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Use case not found")


# ---------------------------------------------------------------------------
# Extraction Job Trigger
# ---------------------------------------------------------------------------

EXTRACTION_JOB_NAME = "Agent Ledger - Extract Agentic Steps"
_CACHED_EXTRACTION_JOB_ID: int | None = None


class ExtractRequestBody(BaseModel):
    """Body for triggering extraction."""
    use_case_name: str = ""


def _find_extraction_job_id(ws) -> int:
    """Resolve and cache the extraction job ID. The first call hits the Jobs API;
    subsequent calls return the cached value. If the job is renamed the app must
    be restarted (preferable to a 500 at request time with no diagnostic)."""
    global _CACHED_EXTRACTION_JOB_ID
    if _CACHED_EXTRACTION_JOB_ID is not None:
        return _CACHED_EXTRACTION_JOB_ID
    for job in ws.jobs.list(name=EXTRACTION_JOB_NAME):
        if job.settings and job.settings.name == EXTRACTION_JOB_NAME:
            _CACHED_EXTRACTION_JOB_ID = job.job_id
            return _CACHED_EXTRACTION_JOB_ID
    raise HTTPException(
        status_code=404,
        detail=f"Job '{EXTRACTION_JOB_NAME}' not found in workspace",
    )


@router.post("/extract", operation_id="triggerExtraction")
def trigger_extraction(body: ExtractRequestBody, ws: Dependency.Client):
    """Trigger the extraction job, optionally for a specific use case."""
    job_id = _find_extraction_job_id(ws)
    notebook_params = {}
    if body.use_case_name.strip():
        notebook_params["use_case_name"] = body.use_case_name.strip()
    run = ws.jobs.run_now(job_id=job_id, notebook_params=notebook_params)
    return {"run_id": run.run_id, "job_id": job_id}


@router.get("/extract/active", operation_id="getActiveExtractionRuns")
def get_active_extraction_runs(ws: Dependency.Client):
    """Return any currently active runs of the extraction job."""
    job_id = _find_extraction_job_id(ws)
    active: list[dict] = []
    for run in ws.jobs.list_runs(job_id=job_id, active_only=True):
        use_case = ""
        if run.overriding_parameters and run.overriding_parameters.notebook_params:
            use_case = run.overriding_parameters.notebook_params.get("use_case_name", "")
        active.append({
            "run_id": run.run_id,
            "use_case_name": use_case,
            "state": run.state.life_cycle_state.value if run.state and run.state.life_cycle_state else "UNKNOWN",
        })
    return active


@router.get("/extract/{run_id}/status", operation_id="getExtractionStatus")
def get_extraction_status(run_id: int, ws: Dependency.Client):
    """Poll the status of an extraction run."""
    from databricks.sdk.errors import NotFound
    try:
        run = ws.jobs.get_run(run_id=run_id)
    except NotFound:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    state = run.state
    return {
        "run_id": run_id,
        "state": state.life_cycle_state.value if state and state.life_cycle_state else "UNKNOWN",
        "result_state": state.result_state.value if state and state.result_state else None,
        "state_message": state.state_message if state else None,
    }


# ---------------------------------------------------------------------------
# Cases (from agent_ledger tables)
# ---------------------------------------------------------------------------

@router.get("/cases", response_model=list[CaseOut], operation_id="listCases")
def list_cases(
    db: Dependency.DB,
    use_case_name: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
):
    """List completed cases from agent_summary, optionally filtered by use_case_name."""
    return tracing_service.list_cases(db, use_case_name=use_case_name, limit=limit, offset=offset)


# ---------------------------------------------------------------------------
# Review queue (quarantined / incomplete traces)
# ---------------------------------------------------------------------------

@router.get("/review", response_model=list[CaseOut], operation_id="listReviewCases")
def list_review_cases(
    db: Dependency.DB,
    use_case_name: str | None = Query(default=None),
    limit: int = Query(default=200, le=500),
    offset: int = Query(default=0, ge=0),
):
    """List quarantined cases pending human review."""
    return tracing_service.list_review_cases(db, use_case_name=use_case_name, limit=limit, offset=offset)


@router.get("/review/count", operation_id="countReviewCases")
def count_review_cases(db: Dependency.DB):
    """Return count of quarantined cases for the nav badge."""
    return {"count": tracing_service.count_review_cases(db)}


@router.post("/review/{session_id}/delete", status_code=204, operation_id="deleteReviewCase")
def delete_review_case(session_id: str, db: Dependency.DB, ws: Dependency.Client, catalog: Dependency.Catalog):
    """Permanently delete a quarantined case (human rejected it)."""
    found = tracing_service.delete_review_case(session_id, db, ws, catalog)
    if not found:
        raise HTTPException(status_code=404, detail="Session not found in review queue")


@router.post("/review/{session_id}/extend", status_code=204, operation_id="extendReviewCase")
def extend_review_case(session_id: str, db: Dependency.DB, ws: Dependency.Client, catalog: Dependency.Catalog):
    """Give a quarantined case more retry runs (human wants to wait longer)."""
    found = tracing_service.extend_review_case(session_id, db, ws, catalog)
    if not found:
        raise HTTPException(status_code=404, detail="Session not found in review queue")


@router.post("/review/{session_id}/complete", status_code=204, operation_id="completeReviewCase")
def complete_review_case(session_id: str, db: Dependency.DB, ws: Dependency.Client, catalog: Dependency.Catalog):
    """Mark a quarantined case as complete (human confirms it reached a final outcome)."""
    found = tracing_service.complete_review_case(session_id, db, ws, catalog)
    if not found:
        raise HTTPException(status_code=404, detail="Session not found in review queue")


@router.get("/sessions/{session_id}/summary", response_model=AgentSummaryOut, operation_id="getTraceSummary")
def get_trace_summary(session_id: str, db: Dependency.DB):
    """Get the agent summary for a session."""
    summary = tracing_service.get_summary(session_id, db)
    if not summary:
        raise HTTPException(status_code=404, detail="No summary found for this session")
    return summary


@router.get("/sessions/{session_id}/steps", response_model=list[AgentStepOut], operation_id="getTraceSteps")
def get_trace_steps(session_id: str, db: Dependency.DB):
    """Get all agent steps for a session."""
    return tracing_service.get_steps(session_id, db)


@router.get(
    "/sessions/{session_id}/decisions",
    response_model=list[DecisionEventOut],
    operation_id="getTraceDecisions",
)
def get_trace_decisions(session_id: str, db: Dependency.DB):
    """Get the immutable producer-defined decision history for a session."""
    return tracing_service.get_decisions(session_id, db)


@router.get("/sessions/{session_id}/spans/{span_id}", response_model=SpanDetailOut, operation_id="getSpanDetail")
def get_span_detail(session_id: str, span_id: str, db: Dependency.DB):
    """Get full detail of a single clean_span."""
    result = tracing_service.get_span_detail(session_id, span_id, db)
    if not result:
        raise HTTPException(status_code=404, detail="Span not found")
    return result


@router.get("/sessions/{session_id}/graph", response_model=TraceGraphOut, operation_id="getTraceGraph")
def get_trace_graph(session_id: str, db: Dependency.DB):
    """Get step graph with edges derived from parent_steps."""
    graph = tracing_service.get_trace_graph(session_id, db)
    if not graph:
        raise HTTPException(status_code=404, detail="No steps found for this session")
    return graph


# ---------------------------------------------------------------------------
# Volume File Proxy
# ---------------------------------------------------------------------------

_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".csv": "text/csv",
    ".json": "application/json",
}


@router.get("/Volumes/{file_path:path}", operation_id="getVolumeFile")
def get_volume_file(file_path: str, ws: Dependency.Client):
    """Proxy a Unity Catalog Volume file to the browser."""
    volume_path = f"/Volumes/{file_path}"
    ext = "." + file_path.rsplit(".", 1)[-1].lower() if "." in file_path else ""
    content_type = _MIME_TYPES.get(ext, "application/octet-stream")

    try:
        resp = ws.files.download(volume_path)
        content = resp.contents.read()
        return Response(
            content=content,
            media_type=content_type,
            headers={"Content-Disposition": f'inline; filename="{file_path.split("/")[-1]}"'},
        )
    except Exception as e:
        logger.warning(f"Volume file not found: {volume_path} -- {e}")
        raise HTTPException(status_code=404, detail=f"File not found: {volume_path}")
