from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..config import fq
from ..db import query

router = APIRouter()


@router.get("/briefing/{persona}")
def get_briefing(persona: str):
    persona = persona.lower()
    rows = query(
        f"""
        SELECT id, persona, briefing_date, headline, body, generated_at
        FROM {fq('briefings')}
        WHERE persona = %(persona)s
        ORDER BY briefing_date DESC, generated_at DESC
        LIMIT 1
        """,
        {"persona": persona},
    )
    if not rows:
        raise HTTPException(404, f"no briefing for persona {persona}")
    return rows[0]
