from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..config import fq
from ..db import query

router = APIRouter()


@router.get("/citations/{citation_id}")
def get_citation(citation_id: int):
    rows = query(
        f"SELECT id, source, ref_id, snippet, venue FROM {fq('citations')} WHERE id = %(id)s",
        {"id": int(citation_id)},
    )
    if not rows:
        raise HTTPException(404, "citation not found")
    return rows[0]


@router.get("/citations")
def list_citations():
    rows = query(
        f"SELECT id, source, ref_id, snippet, venue FROM {fq('citations')} ORDER BY id"
    )
    return {"citations": rows}
