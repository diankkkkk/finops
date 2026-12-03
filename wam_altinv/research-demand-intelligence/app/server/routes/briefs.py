"""Brief Studio — persistent, governed market & demand briefs.

Promotes the one-off demand brief into a managed library. Each brief is:
  1. generated live by the SELECTED Model Serving endpoint, grounded on the same
     demand picture used by /api/brief/generate (demand by asset class + forward
     ai_forecast direction over the UDP star schema), plus the user's free-text
     additional context / scope;
  2. written as markdown to the Unity Catalog volume
     <catalog>.<schema>.briefs (governed artifact);
  3. recorded as a row in <catalog>.<schema>.brief_library.

The model routing + temperature-fallback are reused from routes.models.
"""
import io
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import UDP, get_workspace_client
from ..sql import run_query
from .models import _ALLOWED_NAMES, DEFAULT_MODEL, _build_brief_prompt, _query_model

router = APIRouter()

BRIEFS_VOLUME = f"/Volumes/{UDP.replace('.', '/')}/briefs"
BRIEF_LIBRARY = f"{UDP}.brief_library"


# ---------------------------------------------------------------------------
# Listing + reading
# ---------------------------------------------------------------------------
@router.get("/briefs")
def list_briefs() -> list[dict[str, Any]]:
    """List saved briefs (most recent first) — library view metadata only."""
    rows = run_query(
        f"""
        SELECT brief_id, title, model, scope, created_ts, created_by
        FROM {BRIEF_LIBRARY}
        ORDER BY created_ts DESC
        """
    )
    return [
        {
            "brief_id": r["brief_id"],
            "title": r["title"],
            "model": r["model"],
            "scope": r["scope"],
            "created_ts": str(r["created_ts"]) if r["created_ts"] is not None else None,
            "created_by": r["created_by"],
        }
        for r in rows
    ]


@router.get("/briefs/{brief_id}")
def get_brief(brief_id: str) -> dict[str, Any]:
    """Return a full saved brief including the markdown body + UC volume path."""
    rows = run_query(
        f"""
        SELECT brief_id, title, model, context, scope, body, volume_path,
               created_ts, created_by
        FROM {BRIEF_LIBRARY}
        WHERE brief_id = :bid
        LIMIT 1
        """,
        parameters=[{"name": "bid", "value": brief_id, "type": "STRING"}],
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Unknown brief {brief_id}")
    r = rows[0]
    return {
        "brief_id": r["brief_id"],
        "title": r["title"],
        "model": r["model"],
        "context": r["context"],
        "scope": r["scope"],
        "body": r["body"],
        "volume_path": r["volume_path"],
        "created_ts": str(r["created_ts"]) if r["created_ts"] is not None else None,
        "created_by": r["created_by"],
    }


# ---------------------------------------------------------------------------
# Generate + persist
# ---------------------------------------------------------------------------
class GenerateBriefRequest(BaseModel):
    model: str | None = None
    context: str | None = None
    scope: str | None = None


def _current_user() -> str:
    """Best-effort identity for the created_by stamp."""
    try:
        w = get_workspace_client()
        me = w.current_user.me()
        return getattr(me, "user_name", None) or getattr(me, "display_name", None) or "Research Workspace"
    except Exception:  # noqa: BLE001
        return "Research Workspace"


_SECTION_HEADINGS = {"where demand is", "flow concentration", "forward outlook", "what to act on"}


def _derive_title(context: str | None, scope: str | None, body: str) -> str:
    """Title from the brief's first non-section markdown heading; otherwise a
    concise label built from the scope and the first clause of the context."""
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("#"):
            t = s.lstrip("#").strip()
            if t and t.lower() not in _SECTION_HEADINGS:
                return t[:140]

    # No usable heading — build a short label. Prefer scope as the subject; pull
    # the first clause of the context (up to the first sentence/semicolon break).
    if context and context.strip():
        clause = context.strip().replace("\n", " ")
        for sep in (";", ".", " — ", " - "):
            if sep in clause:
                clause = clause.split(sep, 1)[0].strip()
                break
        clause = clause[:80].strip().rstrip(",")
        if scope and scope.strip():
            return f"Demand brief · {scope.strip()} — {clause}"[:140]
        return f"Demand brief — {clause}"[:140]
    if scope and scope.strip():
        return f"Demand brief · {scope.strip()}"
    return "Market & Demand Intelligence — Brief"


def _augment_prompt(base: str, context: str | None, scope: str | None) -> str:
    """Append the user's additional context / scope onto the grounded prompt."""
    extra = []
    if scope and scope.strip():
        extra.append(f"SCOPE / FOCUS (asset classes or theme to emphasize): {scope.strip()}")
    if context and context.strip():
        extra.append(f"ADDITIONAL CONTEXT FROM THE ANALYST: {context.strip()}")
    if not extra:
        return base
    return (
        base
        + "\n\nIncorporate the following analyst direction while staying grounded ONLY in the "
        "governed figures above:\n"
        + "\n".join(extra)
        + "\n"
    )


@router.post("/briefs/generate")
def generate_and_save_brief(req: GenerateBriefRequest) -> dict[str, Any]:
    """Generate a demand brief live, persist it to the UC volume + library."""
    model = req.model or DEFAULT_MODEL
    if model not in _ALLOWED_NAMES:
        raise HTTPException(status_code=400, detail=f"Model {model} is not allowlisted")

    prompt = _augment_prompt(_build_brief_prompt(), req.context, req.scope)
    try:
        body = _query_model(model, prompt, max_tokens=1600)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Brief generation failed: {e}")
    if not body:
        raise HTTPException(status_code=502, detail="Model returned an empty response")

    brief_id = uuid.uuid4().hex[:12]
    title = _derive_title(req.context, req.scope, body)
    created_by = _current_user()
    volume_path = f"{BRIEFS_VOLUME}/{brief_id}.md"

    # 1. Write the markdown to the Unity Catalog volume (governed artifact).
    front = (
        f"# {title}\n\n"
        f"- Model: {model}\n"
        + (f"- Scope: {req.scope.strip()}\n" if req.scope and req.scope.strip() else "")
        + (f"- Context: {req.context.strip()}\n" if req.context and req.context.strip() else "")
        + "\n---\n\n"
    )
    md = front + body
    try:
        w = get_workspace_client()
        w.files.upload(volume_path, io.BytesIO(md.encode("utf-8")), overwrite=True)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Saving brief to volume failed: {e}")

    # 2. Record the row in brief_library.
    try:
        run_query(
            f"""
            INSERT INTO {BRIEF_LIBRARY}
                (brief_id, title, model, context, scope, body, volume_path, created_ts, created_by)
            VALUES (:bid, :title, :model, :ctx, :scope, :body, :vpath, current_timestamp(), :by)
            """,
            parameters=[
                {"name": "bid", "value": brief_id, "type": "STRING"},
                {"name": "title", "value": title, "type": "STRING"},
                {"name": "model", "value": model, "type": "STRING"},
                {"name": "ctx", "value": req.context or "", "type": "STRING"},
                {"name": "scope", "value": req.scope or "", "type": "STRING"},
                {"name": "body", "value": body, "type": "STRING"},
                {"name": "vpath", "value": volume_path, "type": "STRING"},
                {"name": "by", "value": created_by, "type": "STRING"},
            ],
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Recording brief in library failed: {e}")

    return {
        "brief_id": brief_id,
        "title": title,
        "model": model,
        "context": req.context or "",
        "scope": req.scope or "",
        "body": body,
        "volume_path": volume_path,
        "created_by": created_by,
        "live": True,
    }
