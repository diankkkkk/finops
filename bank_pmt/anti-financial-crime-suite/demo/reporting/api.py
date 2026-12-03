"""FastAPI entrypoint for the Scene 5 reporting demo.

Sibling to investigation/api.py. Serves the S5 approval-swimlane UI and exposes: the approval state
machine (read + advance), the FinCEN SAR Form 111 (real-schema-validated), the live Delta Share panel,
the "prove it in Databricks" surfaces, and an SSE stream so the committee click animates the swimlane.
"""
from __future__ import annotations
import os

import json
from contextlib import asynccontextmanager
from pathlib import Path

from databricks.sdk import WorkspaceClient
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import sar_form
from approval import Approval
from config import Settings
from events import STORE, StepEvent
from orchestrator import Orchestrator
from share import Share

_orch: Orchestrator | None = None
_approval: Approval | None = None
_share: Share | None = None
_settings: Settings | None = None
_ws = None

CASE_ID = "CASE-2026-04417"


class StepDecision(BaseModel):
    decision: str = Field(min_length=1, max_length=40)     # approve | return_evidence | close_no_filing
    actor: str = Field(default="SAR Review Committee", max_length=120)


def _resolve_warehouse(settings: Settings, ws: WorkspaceClient) -> Settings:
    if settings.warehouse_id:
        return settings
    from dataclasses import replace
    matches = [w for w in ws.warehouses.list() if w.name and (
        w.name == settings.warehouse_name or w.name.endswith(f"] {settings.warehouse_name}"))]
    if len(matches) != 1:
        raise RuntimeError(f"expected one warehouse matching {settings.warehouse_name!r}, found {len(matches)}")
    return replace(settings, warehouse_id=matches[0].id)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _orch, _approval, _share, _settings, _ws
    ws = WorkspaceClient()
    _ws = ws
    _settings = _resolve_warehouse(Settings.from_env(), ws)
    _orch = Orchestrator(_settings, ws)
    _approval = Approval(_settings, _orch.sql)
    _share = Share(_settings, _orch.sql, ws)
    yield


app = FastAPI(title="AFC Demo Reporting", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")
UI = Path(__file__).parent / "ui"
app.mount("/reporting-assets", StaticFiles(directory=UI), name="reporting-assets")


@app.get("/")
def index():
    return FileResponse(UI / "index.html")


@app.get("/health")
def health():
    return {"status": "ok" if _orch else "starting", "service": "afc-demo-reporting"}


@app.get("/api/case")
def default_case():
    """The case this scene opens on — read from the investigation schema."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    rows = _orch.sql(f"SELECT case_id, case_type, customer_id, case_status "
                     f"FROM {_settings.inv_t('cases')} WHERE case_id = :cid",
                     [{"name": "cid", "value": CASE_ID, "type": "STRING"}])
    if not rows:
        raise HTTPException(404, "case not found")
    out = rows[0]
    out.update({"customer_name": "Walter H. White", "residual_risk": "3.64", "risk_band": "SEVERE",
                "business_day": 172})
    return out


@app.get("/api/approval")
def approval_state():
    if not _approval:
        raise HTTPException(503, "starting")
    return _approval.state(CASE_ID)


@app.post("/api/approval/step/{seq}")
async def approval_step(seq: int, decision: StepDecision):
    """Record a decision at a step. Committee approval at 5 advances 6 (File SAR) + 7 (Exit)."""
    if not _approval:
        raise HTTPException(503, "starting")
    state = _approval.state(CASE_ID)
    step = next((s for s in state["steps"] if s["step_seq"] == seq), None)
    if not step:
        raise HTTPException(404, f"step {seq} not found")
    if step["step_state"] not in ("awaiting",):
        raise HTTPException(409, f"step {seq} is {step['step_state']}, not awaiting")
    changed = _approval.record(CASE_ID, seq, decision.decision, decision.actor)
    for c in changed:
        await STORE.append(StepEvent(
            case_id=CASE_ID, seq=c["seq"], step_state="complete", actor=c["actor"],
            decision=c["decision"], summary=f"{c['actor']} · {c['decision']}"))
    return {"status": "advanced", "changed": changed}


@app.get("/api/approval/events")
async def approval_events(after: int = Query(default=0, ge=0)):
    async def stream():
        async for event in STORE.stream(after=after):
            if event is None:
                yield ": keep-alive\n\n"
            else:
                yield f"id: {event.sequence}\nevent: step\ndata: {json.dumps(event.to_dict())}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/api/reset")
def reset():
    if not _approval:
        raise HTTPException(503, "starting")
    _approval.reset(CASE_ID)
    return {"status": "reset"}


@app.get("/api/sar")
def sar():
    """The FinCEN SAR Form 111 — real-schema-validated (see sar_form.py honesty line)."""
    if not _orch or not _settings:
        raise HTTPException(503, "starting")
    rows = _orch.sql(
        f"SELECT filing_institution, activity_from_day, activity_to_day, activity_category, "
        f"activity_subtype, total_suspicious_amount, ctr_count, ack_state, retention_years, "
        f"recordkeeping_ref FROM {_settings.t('sar_filing')} WHERE case_id = :cid",
        [{"name": "cid", "value": CASE_ID, "type": "STRING"}])
    if not rows:
        raise HTTPException(404, "SAR filing not seeded")
    facts = rows[0]
    # SQL returns numbers as strings — coerce the two ints
    facts["total_suspicious_amount"] = int(facts["total_suspicious_amount"])
    facts["ctr_count"] = int(facts["ctr_count"])
    facts["activity_from_day"] = int(facts["activity_from_day"])
    facts["activity_to_day"] = int(facts["activity_to_day"])
    facts["retention_years"] = int(facts["retention_years"])
    return sar_form.render(facts)


@app.get("/api/share")
def share_panel():
    if not _share:
        raise HTTPException(503, "starting")
    return _share.state()


@app.get("/api/share/proof")
def share_proof():
    if not _share:
        raise HTTPException(503, "starting")
    return _share.proof()


@app.get("/api/backend")
def backend_links():
    """'Prove it in Databricks' — deep-links to the real surfaces (per Bart: every screen gets this)."""
    if not _settings:
        raise HTTPException(503, "starting")
    host = os.environ.get("DATABRICKS_HOST", "").rstrip("/")
    return {
        "host": host,
        "links": {
            "approval_table": f"{host}/explore/data/{_settings.explore('approval_steps')}",
            "sar_filing": f"{host}/explore/data/{_settings.explore('sar_filing')}",
            "model_card": f"{host}/explore/data/{_settings.explore('model_card')}",
            "decision_trace": f"{host}/explore/data/{_settings.explore_inv('demo_inv_otel_spans')}",
            "share": f"{host}/explore/sharing/shares",
            "schema": f"{host}/explore/data/{_settings.explore()}",
        },
    }
