"""FastAPI surface for the relationship-level transaction-monitoring scene."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .fixture import DETECTION, disposition

STATIC = Path(__file__).parent / "ui"
INVESTIGATION_URL = os.environ.get("DEMO_INVESTIGATION_URL", "/investigations")

app = FastAPI(title="AFC Demo — Transaction Monitoring")


class DispositionRequest(BaseModel):
    decision: str = Field(pattern="^(false_positive|escalate)$")
    rationale: str = Field(min_length=10, max_length=2000)


@app.post("/api/rescore", status_code=202)
def rescore() -> dict:
    from .repository import score_and_persist_detection
    try:
        return {**score_and_persist_detection(), "status": "scored"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "source": "lakebase" if os.environ.get("CATALOG") else "fixture"}


@app.get("/api/detection")
def detection() -> dict:
    if os.environ.get("CATALOG", "").strip():
        from .repository import read_detection_projection
        return read_detection_projection(DETECTION)
    return DETECTION


@app.post("/api/alerts/{alert_id}/dispositions")
def decide(alert_id: str, request: DispositionRequest) -> dict:
    if os.environ.get("CATALOG", "").strip():
        from .repository import read_detection_projection, write_disposition
        if alert_id != read_detection_projection(DETECTION)["alert"]["alert_id"]:
            raise HTTPException(status_code=404, detail="alert not found")
        try:
            result = write_disposition(alert_id=alert_id, decision=request.decision,
                                       rationale=request.rationale)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    else:
        if alert_id != DETECTION["alert"]["alert_id"]:
            raise HTTPException(status_code=404, detail="alert not found")
        result = disposition(request.decision, request.rationale)
    if request.decision == "escalate":
        result["investigation_url"] = f"{INVESTIGATION_URL}/?alert_id={alert_id}"
    return result


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/{asset:path}")
def asset(asset: str) -> FileResponse:
    path = (STATIC / asset).resolve()
    if STATIC.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)
