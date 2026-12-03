from __future__ import annotations

from typing import Literal
from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..config import fq, trader_filter
from ..db import query
from ..llm import chat_messages

router = APIRouter()

Persona = Literal["head_of_credit", "credit_trader", "credit_sales"]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


ChatModel = Literal["genie", "claude", "openai"]


class ChatRequest(BaseModel):
    message: str
    persona: Persona = "head_of_credit"
    history: list[ChatMessage] = Field(default_factory=list)
    model: ChatModel = "genie"


class ChatResponse(BaseModel):
    answer: str


def _briefing_context(persona: str) -> str:
    rows = query(
        f"""
        SELECT briefing_date::text AS d, headline, body
        FROM {fq('briefings')}
        WHERE persona = %(p)s
        ORDER BY briefing_date DESC, generated_at DESC
        LIMIT 1
        """,
        {"p": persona},
    )
    if not rows:
        return ""
    r = rows[0]
    return (
        f"# Today's briefing ({r['d']})\n"
        f"**{r['headline']}**\n\n{r['body']}"
    )


def _desk_snapshot(persona: str | None = None) -> str:
    """A compact, deterministic stats blob the LLM can ground answers in."""
    tf, p = trader_filter(persona)
    tf_r, p_r = trader_filter(persona, "r")
    where = f"WHERE 1=1 {tf}"
    rows = query(
        f"""
        SELECT
          COUNT(*)                                                         AS rfq_count,
          SUM(CASE WHEN status='won' THEN 1 ELSE 0 END)                    AS won,
          SUM(CASE WHEN status='lost' THEN 1 ELSE 0 END)                   AS lost,
          SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END)                AS pending,
          ROUND(AVG(quoted_spread_bps)::numeric, 1)                        AS avg_spread,
          ROUND((SUM(notional)/1e6)::numeric, 1)                           AS total_notional_mm,
          ROUND((SUM(CASE WHEN status='won' THEN notional ELSE 0 END)/1e6)::numeric, 1) AS won_notional_mm
        FROM {fq('rfqs')}
        {where}
        """,
        p,
    )
    by_sector = query(
        f"""
        SELECT sector, COUNT(*) AS n,
               SUM(CASE WHEN status='won' THEN 1 ELSE 0 END) AS won
        FROM {fq('rfqs')}
        {where}
        GROUP BY sector
        ORDER BY n DESC
        LIMIT 5
        """,
        p,
    )
    by_venue = query(
        f"""
        SELECT venue, COUNT(*) AS n,
               ROUND(AVG(quoted_spread_bps)::numeric, 1) AS avg_spread
        FROM {fq('rfqs')}
        {where}
        GROUP BY venue ORDER BY n DESC
        """,
        p,
    )
    top_clients = query(
        f"""
        SELECT c.name AS client, COUNT(*) AS rfqs,
               ROUND((SUM(r.notional)/1e6)::numeric, 1) AS notional_mm
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        WHERE 1=1 {tf_r}
        GROUP BY c.name
        ORDER BY notional_mm DESC NULLS LAST
        LIMIT 5
        """,
        p_r,
    )
    m = rows[0] if rows else {}
    lines: list[str] = []
    lines.append("# Desk snapshot")
    lines.append(
        f"- RFQs: {m.get('rfq_count')}  won={m.get('won')}  lost={m.get('lost')}  pending={m.get('pending')}"
    )
    lines.append(
        f"- Avg quoted spread: {m.get('avg_spread')} bps  |  Total notional: ${m.get('total_notional_mm')}MM  |  Won notional: ${m.get('won_notional_mm')}MM"
    )
    lines.append("\n# By sector (top 5)")
    for r in by_sector:
        lines.append(f"- {r['sector']}: n={r['n']} won={r['won']}")
    lines.append("\n# By venue")
    for r in by_venue:
        lines.append(f"- {r['venue']}: n={r['n']} avg_spread={r['avg_spread']} bps")
    lines.append("\n# Top clients by notional")
    for r in top_clients:
        lines.append(f"- {r['client']}: {r['rfqs']} RFQs, ${r['notional_mm']}MM")
    return "\n".join(lines)


SYSTEM_PROMPT = """You are the Credit Trader desk assistant. The user is a {persona_label}.

You have two pieces of context: today's pre-market briefing and a desk-snapshot of \
RFQ activity. Prefer answering with the briefing when the user is clearly asking \
about it ("what does the briefing say…", "explain the…", "why are we…"); fall back \
to the desk snapshot for performance/data questions.

Be concise (under 120 words unless asked for detail). Format numbers with units (bps, \
$MM, $K). Use markdown sparingly — bold key numbers, short bullets when listing. \
If neither context contains the answer, say so and suggest a follow-up.

{briefing}

{snapshot}"""

PERSONA_LABELS = {
    "head_of_credit": "Head of Credit",
    "credit_trader": "Credit Trader",
    "credit_sales": "Credit Sales coverage",
}


# Map UI model selector → Foundation Model serving endpoint.
# Genie space integration is a placeholder for now: it routes to the same
# Claude endpoint with a "(via Genie Space)" annotation in the system prompt.
MODEL_ENDPOINT: dict[str, str] = {
    "claude": "databricks-claude-sonnet-4-5",
    "openai": "databricks-gpt-oss-120b",
    "genie": "databricks-claude-sonnet-4-5",
}


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    briefing = _briefing_context(req.persona) or "# Today's briefing\n(no briefing available)"
    snapshot = _desk_snapshot(req.persona)
    system = SYSTEM_PROMPT.format(
        persona_label=PERSONA_LABELS.get(req.persona, req.persona),
        briefing=briefing,
        snapshot=snapshot,
    )
    if req.model == "genie":
        system = (
            "You are answering as a Genie Space agent against the Lakebase "
            "RFQ data. Keep answers grounded in the snapshot below.\n\n" + system
        )
    msgs = [m.model_dump() for m in req.history[-8:]]
    msgs.append({"role": "user", "content": req.message})
    endpoint = MODEL_ENDPOINT.get(req.model, MODEL_ENDPOINT["claude"])
    answer = chat_messages(msgs, system=system, max_tokens=600, endpoint=endpoint)
    return ChatResponse(answer=answer)
