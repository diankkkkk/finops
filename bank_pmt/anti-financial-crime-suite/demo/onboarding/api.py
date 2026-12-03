"""FastAPI entrypoint for the two-screen AFC onboarding demo."""
from __future__ import annotations

import base64
import json
import asyncio
import logging
import os
import requests
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from agent_ledger.agent_ledger.backend.app import app as ledger_app
from agent_ledger.agent_ledger._metadata import dist_dir as ledger_dist_dir

from .config import Settings
from .events import STORE
from .fixtures import FixtureRegistry
from .orchestrator import Orchestrator
from .tools import DatabricksTools
from .tracing import setup_tracing
from .call_sessions import CALL_SESSIONS, CallSessionConflict
from .transcription import DatabricksTranscriber
from .risk_cases import RiskCaseStore, merge_live_decomposition
from monitoring.api import app as monitoring_app
from investigation.api import app as investigation_app
from payment_network.api import app as payment_network_app

_orchestrator: Orchestrator | None = None
_registry: FixtureRegistry | None = None
_tools: DatabricksTools | None = None
_risk_cases: RiskCaseStore | None = None
_risk_cases_seeded = False
_risk_cases_refresh_lock = asyncio.Lock()
logger = logging.getLogger(__name__)


class AlertRescoreRequest(BaseModel):
    features: dict
    trigger_alert_id: str = Field(min_length=1)
    rescore_reason: str = Field(min_length=1)
    previous_risk_profile_id: str | None = None


class CallChunkRequest(BaseModel):
    sequence: int = Field(ge=0)
    mime_type: str = Field(min_length=1, max_length=80)
    audio_b64: str = Field(min_length=1, max_length=9_000_000)


class CallCompleteRequest(BaseModel):
    mime_type: str = Field(min_length=1, max_length=80)
    audio_b64: str = Field(min_length=1, max_length=60_000_000)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _orchestrator, _registry, _tools, _risk_cases
    settings = Settings.from_env()
    _registry = FixtureRegistry(settings.fixture_root)
    _registry.verify_all()
    _tools = DatabricksTools(settings)
    setup_tracing(_tools.settings)
    async with ledger_app.router.lifespan_context(ledger_app):
        async with investigation_app.router.lifespan_context(investigation_app):
            lakebase = getattr(ledger_app.state, "lakebase", None)
            if lakebase is None:
                raise RuntimeError("Risk Model case search requires the bound Lakebase instance")
            _risk_cases = RiskCaseStore(lakebase)
            from monitoring.repository import configure_lakebase
            configure_lakebase(lakebase)
            _orchestrator = Orchestrator(
                _registry, _tools, STORE, on_all_lanes_complete=_refresh_risk_case_projection,
            )
            yield


async def _refresh_risk_case_projection(parent_run_id: str | None = None) -> None:
    """Project the latest governed lane scores plus the synthetic search population to Lakebase."""
    global _risk_cases_seeded
    if not _registry or not _tools or not _risk_cases:
        raise RuntimeError("Risk Model projection dependencies are unavailable")
    async with _risk_cases_refresh_lock:
        fixture_lanes = {
            "personal": "personal_form", "business": "business_form", "charity": "charity_form",
        }
        facts = {
            lane: json.loads(_registry.get(fixture_id).bytes())
            for lane, fixture_id in fixture_lanes.items()
        }
        customer_ids = {lane: str(item["customer_id"]) for lane, item in facts.items()}
        profiles = await asyncio.to_thread(_tools.latest_risk_profiles, customer_ids)
        live_profiles: dict[str, dict] = {}
        if parent_run_id:
            run_risk = STORE.risk_snapshot(parent_run_id)
            live_profiles = {
                lane: item["result"]
                for lane, item in run_risk["lanes"].items()
                if item.get("status") == "complete" and isinstance(item.get("result"), dict)
            }
        latest_parent_runs = (
            {}
            if parent_run_id
            else await asyncio.to_thread(_risk_cases.latest_parent_runs)
        )
        aliases = {
            "personal": "Walter White Walter H. White Walter Hartwell White Heisenberg",
            "business": "A1A A1A Car Wash Walter White Skyler White",
            "charity": "Blue Sky Trust Save Walter White Walter White Jr Flynn",
        }
        cases = []
        for lane, item in facts.items():
            name = item.get("full_name") or item.get("legal_name")
            website = item.get("website")
            search_text = " ".join(filter(None, [
                str(name), aliases[lane], str(website or ""), str(item["application_id"]),
                str(item["customer_id"]), str(item["product"]), str(item.get("address", "")),
            ]))
            cases.append({
                "application_id": str(item["application_id"]),
                "customer_id": str(item["customer_id"]),
                "lane": lane,
                "display_name": str(name),
                "aliases": aliases[lane],
                "website": str(website) if website else None,
                "product": str(item["product"]),
                "profile": merge_live_decomposition(
                    profiles.get(lane, {}), live_profiles.get(lane),
                ),
                "parent_run_id": parent_run_id or latest_parent_runs.get(lane),
                "search_text": search_text,
            })
        synthetic_cases = json.loads(_registry.get("risk_case_population").bytes())
        if not isinstance(synthetic_cases, list) or len(synthetic_cases) != 20:
            raise RuntimeError("Risk search population must contain exactly 20 synthetic cases")
        for case in synthetic_cases:
            case["parent_run_id"] = f"SYN-RUN-{str(case['application_id']).removeprefix('SYN-RISK-')}"
            case["search_text"] = " ".join(filter(None, [
                str(case["display_name"]), str(case.get("aliases", "")),
                str(case.get("website") or ""), str(case["application_id"]),
                str(case["customer_id"]), str(case["product"]), str(case.get("address", "")),
            ]))
        await asyncio.to_thread(_risk_cases.refresh, cases + synthetic_cases)
        _risk_cases_seeded = True


class LedgerDispatch:
    """Keep the production Ledger SPA intact while hosting it in the suite shell."""

    _ledger_pages = ("/case-types", "/use-cases", "/genie")
    _ledger_api = (
        "/api/version", "/api/current-user", "/api/genie", "/api/use-cases",
        "/api/extract", "/api/cases", "/api/review", "/api/sessions", "/api/Volumes",
    )

    def __init__(self, suite_app: FastAPI):
        self.suite_app = suite_app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if path.startswith(self._ledger_pages) and scope.get("method") == "GET":
            await FileResponse(ledger_dist_dir / "index.html")(scope, receive, send)
            return
        if (
            path.startswith(self._ledger_api)
            or path.startswith("/assets/")
            or path in {"/logo.svg", "/logo.png"}
        ):
            await ledger_app(scope, receive, send)
            return
        await self.suite_app(scope, receive, send)


suite_app = FastAPI(title="AFC Demo Onboarding", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
# The mounted Payment Network and Investigations apps track their own pages, so this shell skips those prefixes.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        Tracker.add_tracker_fastapi(suite_app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws|payment-network|investigations)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")
UI = Path(__file__).parent / "ui"

suite_app.mount("/onboarding-assets", StaticFiles(directory=UI), name="onboarding-assets")
suite_app.mount("/monitoring", monitoring_app, name="monitoring")
# The Screening scene runs in-process: payment_network.api serves both its UI and the
# /api/pn/* data (read from the afc-screening-rt Lakebase as the shell app's service principal),
# so there is no separate payment-network backend app to proxy to.
suite_app.mount("/payment-network", payment_network_app, name="payment-network")
suite_app.mount("/investigations", investigation_app, name="investigations")


@suite_app.get("/")
def index():
    return FileResponse(UI / "index.html")


@suite_app.get("/health")
def health():
    return {"status": "ok" if _orchestrator else "starting", "service": "afc-demo"}


_insights_dashboard_id: str | None = None


def _resolve_insights_dashboard_id() -> str:
    """The Insights dashboard id, resolved by display name at runtime and cached.

    The bundle cannot interpolate a ${resources.dashboards...} reference inside app env, and a
    hardcoded id is not portable across workspaces — so the app is given the dashboard's display name
    (DEMO_INSIGHTS_DASHBOARD_NAME) and looks the id up via the Lakeview API. An explicit
    DEMO_INSIGHTS_DASHBOARD_ID (a real id, not an unresolved template) takes precedence.
    """
    global _insights_dashboard_id
    if _insights_dashboard_id:
        return _insights_dashboard_id
    explicit = os.environ.get("DEMO_INSIGHTS_DASHBOARD_ID", "").strip()
    if explicit and not explicit.startswith("${"):
        _insights_dashboard_id = explicit
        return _insights_dashboard_id
    name = os.environ.get("DEMO_INSIGHTS_DASHBOARD_NAME", "").strip()
    if not name:
        raise HTTPException(503, "Insights dashboard is not configured")
    page_token = None
    while True:
        query = {"page_size": 100}
        if page_token:
            query["page_token"] = page_token
        resp = _tools.ws.api_client.do("GET", "/api/2.0/lakeview/dashboards", query=query)
        for dash in resp.get("dashboards", []):
            if dash.get("display_name") == name and dash.get("lifecycle_state") != "TRASHED":
                _insights_dashboard_id = dash["dashboard_id"]
                return _insights_dashboard_id
        page_token = resp.get("next_page_token")
        if not page_token:
            break
    raise HTTPException(503, f"Insights dashboard {name!r} not found")


@suite_app.get("/insights-2", include_in_schema=False)
def insights_2():
    if not _tools:
        raise HTTPException(503, "Application is starting")
    dashboard_id = _resolve_insights_dashboard_id()
    workspace_id = _tools.ws.get_workspace_id()
    workspace_host = _tools.ws.config.host.rstrip("/")
    return RedirectResponse(
        f"{workspace_host}/embed/dashboardsv3/{dashboard_id}?o={workspace_id}",
        status_code=307,
    )


@suite_app.get("/api/demo")
def demo_metadata():
    if not _registry:
        raise HTTPException(503, "Application is starting")
    from .graphs import lane_control_titles
    return {
        "fixtures": _registry.public_manifest(),
        "lanes": ["personal", "business", "charity"],
        "controls": lane_control_titles(),
    }


@suite_app.get("/api/evidence/{fixture_id}")
def evidence_document(fixture_id: str):
    """Render the verified source fixture itself, not its Document AI extraction."""
    if not _registry:
        raise HTTPException(503, "Application is starting")
    try:
        fixture = _registry.get(fixture_id)
    except KeyError as exc:
        raise HTTPException(404, "Evidence document not found") from exc
    if fixture.channel not in {"email_attachment", "mobile_upload", "web_upload"}:
        raise HTTPException(404, "Evidence document not found")
    return Response(
        content=fixture.bytes(),
        media_type=fixture.mime_type,
        headers={"Content-Disposition": f'inline; filename="{fixture.path.name}"'},
    )


@suite_app.post("/api/runs", status_code=202)
async def start_run():
    if not _orchestrator:
        raise HTTPException(503, "Application is starting")
    active_run = STORE.active_run()
    if active_run:
        return {"run_id": active_run, "status": "running", "existing": True}
    try:
        run_id = _orchestrator.start()
    except CallSessionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"run_id": run_id, "status": "running"}


@suite_app.post("/api/runs/{run_id}/lanes/{lane}/start", status_code=202)
async def start_lane(run_id: str, lane: str):
    if not _orchestrator:
        raise HTTPException(503, "Application is starting")
    try:
        started = await _orchestrator.start_lane(run_id, lane)
    except KeyError as exc:
        raise HTTPException(404, "Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"run_id": run_id, "lane": lane, "status": "started", "existing": not started}


@suite_app.post("/api/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    if not _orchestrator:
        raise HTTPException(503, "Application is starting")
    try:
        await CALL_SESSIONS.cancel(run_id)
        await _orchestrator.cancel(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Active run not found") from exc
    return {"run_id": run_id, "status": "cancelled"}


@suite_app.post("/api/reset")
def reset_presentation():
    active_run = STORE.active_run()
    if active_run:
        raise HTTPException(409, f"Run {active_run} is still active")
    return {"status": "reset", "cleared_runs": STORE.reset_completed()}


@suite_app.get("/api/runs/{run_id}")
def run_snapshot(run_id: str):
    try:
        events = STORE.snapshot(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Run not found") from exc
    return {
        "run_id": run_id,
        "active": STORE.active(run_id),
        "risk": STORE.risk_snapshot(run_id),
        "events": events,
    }


@suite_app.get("/api/risk/latest")
async def latest_governed_risk():
    """Restore durable headline scores when an app restart clears presentation events."""
    if not _registry or not _tools:
        raise HTTPException(503, "Application is starting")
    fixture_lanes = {
        "personal": "personal_form", "business": "business_form", "charity": "charity_form",
    }
    customer_ids = {
        lane: str(json.loads(_registry.get(fixture_id).bytes())["customer_id"])
        for lane, fixture_id in fixture_lanes.items()
    }
    profiles = await asyncio.to_thread(_tools.latest_risk_profiles, customer_ids)
    history = await asyncio.to_thread(_tools.risk_profile_history, customer_ids)
    lanes = {
        lane: ({"status": "complete", "source": "governed_history", "result": profiles[lane]}
               if lane in profiles else {"status": "not_started"})
        for lane in fixture_lanes
    }
    return {"source": "governed_history", "history": history,
            "risk": {"status": "complete" if len(profiles) == 3 else "partial", "lanes": lanes}}


@suite_app.get("/api/risk/cases")
async def search_risk_cases(q: str = Query(default="", max_length=200)):
    """Search the Lakebase Risk Model read model, refreshing it from governed profiles."""
    global _risk_cases_seeded
    if not _registry or not _tools or not _risk_cases:
        raise HTTPException(503, "Application is starting")
    if not _risk_cases_seeded:
        await _refresh_risk_case_projection()
    rows = await asyncio.to_thread(_risk_cases.search, q)
    return {"query": q, "count": len(rows), "cases": rows, "source": "lakebase"}


@suite_app.post("/api/risk/rescore")
async def alert_triggered_rescore(request: AlertRescoreRequest):
    """Risk Engine online boundary called after monitoring has persisted an alert."""
    if not _tools:
        raise HTTPException(503, "Application is starting")
    try:
        result = await _tools.rescore_risk(
            features=request.features, trigger_alert_id=request.trigger_alert_id,
            rescore_reason=request.rescore_reason,
            previous_risk_profile_id=request.previous_risk_profile_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"status": "complete", "result": result}


@suite_app.get("/api/runs/{run_id}/risk")
def run_risk_snapshot(run_id: str):
    try:
        return {"run_id": run_id, "risk": STORE.risk_snapshot(run_id)}
    except KeyError as exc:
        raise HTTPException(404, "Run not found") from exc


@suite_app.get("/api/runs/{run_id}/charity-call/audio")
def charity_call_audio(run_id: str):
    if not _registry:
        raise HTTPException(503, "Application is starting")
    try:
        STORE.snapshot(run_id)
        fixture = _registry.get("charity_call_audio")
        fixture.bytes()
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(fixture.path, media_type=fixture.mime_type, filename="verification-call.m4a")


@suite_app.post("/api/runs/{run_id}/charity-call/start")
async def start_charity_call(run_id: str):
    try:
        session = await CALL_SESSIONS.start(run_id)
    except KeyError as exc:
        raise HTTPException(409, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"status": session.state, "next_sequence": session.next_sequence}


@suite_app.post("/api/runs/{run_id}/charity-call/chunks")
async def transcribe_charity_chunk(run_id: str, request: CallChunkRequest):
    if not _tools:
        raise HTTPException(503, "Application is starting")
    transcriber = DatabricksTranscriber(
        _tools.ws, _tools.settings.transcription_endpoint, _tools.settings.model_endpoint,
    )
    try:
        fragment = await CALL_SESSIONS.add_chunk(
            run_id=run_id, sequence=request.sequence, mime_type=request.mime_type,
            audio_b64=request.audio_b64, transcribe=transcriber.transcribe, events=STORE,
        )
    except (KeyError, CallSessionConflict) as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("Charity-call chunk transcription failed", extra={
            "run_id": run_id, "sequence": request.sequence,
        })
        raise HTTPException(502, f"Speech recognition failed: {exc}") from exc
    return {"status": "accepted", "sequence": fragment.sequence, "text": fragment.text,
            "latency_ms": fragment.latency_ms, "sha256": fragment.sha256}


@suite_app.post("/api/runs/{run_id}/charity-call/complete")
async def complete_charity_call(run_id: str, request: CallCompleteRequest):
    if not _tools:
        raise HTTPException(503, "Application is starting")
    transcriber = DatabricksTranscriber(
        _tools.ws, _tools.settings.transcription_endpoint, _tools.settings.model_endpoint,
    )
    try:
        session = await CALL_SESSIONS.finish(
            run_id, mime_type=request.mime_type, audio_b64=request.audio_b64,
            transcribe=transcriber.transcribe,
        )
    except (KeyError, CallSessionConflict) as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("Charity-call final transcription failed", extra={"run_id": run_id})
        raise HTTPException(502, f"Speech recognition failed: {exc}") from exc
    return {"status": session.state, "clip_count": len(session.fragments),
            "transcript_length": len(session.transcript),
            "audio_sha256": session.final_audio_sha256}


@suite_app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, after: int = Query(default=0, ge=0)):
    try:
        STORE.snapshot(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Run not found") from exc

    async def stream():
        async for event in STORE.stream(run_id, after=after):
            if event is None:
                yield ": keep-alive\n\n"
            else:
                yield f"id: {event.sequence}\nevent: progress\ndata: {json.dumps(event.to_dict())}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


app = LedgerDispatch(suite_app)
