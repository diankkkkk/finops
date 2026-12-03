"""LP Reports — limited-partner investor statements + AI investor letter: /lp/*

Per-fund capital accounts (commitment / contributed / distributed / current NAV
and ownership %) sourced from the governed lp_commitments + lp_investors tables,
plus a streamed AI quarterly investor letter grounded in the fund's NAV,
performance, and capital activity.
"""

import html
import logging
import re
from fastapi import APIRouter, Path
from fastapi.responses import StreamingResponse, HTMLResponse
from pydantic import BaseModel
from typing import Optional
from server.routes._shared import (
    run_query, FQ, _cache_get, _cache_set, safe_filter,
    stream_llm_chat, BRAND_NAME,
)

logger = logging.getLogger(__name__)

router = APIRouter()

SSE_HEADERS = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}


@router.get("/lp/funds")
async def lp_funds():
    """Funds with their LP investor count and committed / current-NAV totals."""
    cached = _cache_get("lp-funds")
    if cached:
        return cached
    rows = await run_query(
        """SELECT fund_id, fund_name, strategy, portfolio_manager,
                  COUNT(*) AS investor_count,
                  SUM(commitment_usd) AS total_commitment,
                  SUM(current_nav_usd) AS total_nav,
                  SUM(distributed_usd) AS total_distributed
           FROM vw_lp_positions
           GROUP BY fund_id, fund_name, strategy, portfolio_manager
           ORDER BY total_nav DESC""",
        f"""SELECT fund_id, fund_name, strategy, portfolio_manager,
                  COUNT(*) AS investor_count,
                  SUM(commitment_usd) AS total_commitment,
                  SUM(current_nav_usd) AS total_nav,
                  SUM(distributed_usd) AS total_distributed
           FROM {FQ}.vw_lp_positions
           GROUP BY fund_id, fund_name, strategy, portfolio_manager
           ORDER BY total_nav DESC""",
    )
    out = [
        {
            "fund_id": r["fund_id"], "fund_name": r["fund_name"], "strategy": r["strategy"],
            "portfolio_manager": r["portfolio_manager"],
            "investor_count": int(r["investor_count"] or 0),
            "total_commitment": float(r["total_commitment"] or 0),
            "total_nav": float(r["total_nav"] or 0),
            "total_distributed": float(r["total_distributed"] or 0),
        }
        for r in rows
    ]
    _cache_set("lp-funds", out)
    return out


@router.get("/lp/fund/{fund_id}")
async def lp_fund(fund_id: str = Path(...)):
    """Per-LP capital accounts for one fund (largest holders first)."""
    fid = safe_filter(fund_id)
    rows = await run_query(
        f"""SELECT investor_id, investor_name, investor_type, domicile, ownership_pct,
                   commitment_usd, contributed_usd, distributed_usd, current_nav_usd, total_value_usd,
                   CAST(as_of_date AS VARCHAR) AS as_of_date
            FROM vw_lp_positions WHERE fund_id = '{fid}'
            ORDER BY current_nav_usd DESC""",
        f"""SELECT investor_id, investor_name, investor_type, domicile, ownership_pct,
                   commitment_usd, contributed_usd, distributed_usd, current_nav_usd, total_value_usd,
                   CAST(as_of_date AS STRING) AS as_of_date
            FROM {FQ}.vw_lp_positions WHERE fund_id = '{fid}'
            ORDER BY current_nav_usd DESC""",
    )
    investors = [
        {
            "investor_id": r["investor_id"], "investor_name": r["investor_name"],
            "investor_type": r["investor_type"], "domicile": r["domicile"],
            "ownership_pct": float(r["ownership_pct"] or 0),
            "commitment_usd": float(r["commitment_usd"] or 0),
            "contributed_usd": float(r["contributed_usd"] or 0),
            "distributed_usd": float(r["distributed_usd"] or 0),
            "current_nav_usd": float(r["current_nav_usd"] or 0),
            "total_value_usd": float(r["total_value_usd"] or 0),
            "as_of_date": str(r["as_of_date"]),
        }
        for r in rows
    ]
    total_nav = sum(i["current_nav_usd"] for i in investors)
    return {"fund_id": fid, "investors": investors, "total_nav": total_nav,
            "as_of_date": investors[0]["as_of_date"] if investors else None}


class LetterRequest(BaseModel):
    fund_id: Optional[str] = None
    fund_name: Optional[str] = None
    period: Optional[str] = None
    kpis: Optional[dict] = None       # fund-level NAV / return / variance context
    investors: Optional[list] = None  # capital-account rows


@router.post("/lp/letter")
async def lp_letter(req: LetterRequest):
    """Stream an AI quarterly investor letter for a fund."""
    ctx_lines = [f"Fund: {req.fund_name or req.fund_id}"]
    if req.period:
        ctx_lines.append(f"Reporting period: {req.period}")
    k = req.kpis or {}
    if k:
        if k.get("total_nav") is not None:
            ctx_lines.append(f"Fund NAV: ${k['total_nav']/1e9:.2f}B")
        if k.get("total_commitment") is not None:
            ctx_lines.append(f"Total commitments: ${k['total_commitment']/1e9:.2f}B")
        if k.get("total_distributed") is not None:
            ctx_lines.append(f"Distributions to date: ${k['total_distributed']/1e6:.1f}M")
        if k.get("active_return_bps") is not None:
            ctx_lines.append(f"Active return vs benchmark: {k['active_return_bps']:+.0f} bps")
        if k.get("nav_diff_bps") is not None:
            ctx_lines.append(f"Custodian reconciliation variance: {k['nav_diff_bps']:+.1f} bps")
    if req.investors:
        ctx_lines.append(f"Investor base: {len(req.investors)} limited partners.")
        top = sorted(req.investors, key=lambda x: x.get("current_nav_usd", 0), reverse=True)[:3]
        for i in top:
            ctx_lines.append(
                f"  - {i.get('investor_name','')} ({i.get('investor_type','')}): "
                f"{i.get('ownership_pct',0):.1f}% ownership, NAV ${i.get('current_nav_usd',0)/1e6:.0f}M"
            )
    ctx = "\n".join(ctx_lines)

    fund_label = req.fund_name or req.fund_id or ""
    period_label = req.period or ""
    system_prompt = (
        f"You are the Investor Relations lead at {BRAND_NAME}, a multi-strategy alternative "
        "asset manager. Write a concise, professional QUARTERLY INVESTOR LETTER to the fund's "
        "limited partners. Be warm but precise, grounded in the data provided; never invent "
        "specific numbers beyond what is given.\n\n"
        "Output GitHub-flavored markdown. Begin with EXACTLY this header block and nothing before it:\n"
        f"# {fund_label}\n"
        f"**{period_label} — Quarterly Investor Letter**\n\n"
        "Then a horizontal rule on its own line: ---\n\n"
        "Then these sections, in order, using '## ' headings (do NOT use single-asterisk "
        "italics anywhere; use plain text or **bold** only):\n"
        "## Dear Limited Partner\n one short opening paragraph.\n"
        "## Performance & NAV\n 2-3 sentences on NAV, active return vs benchmark, and reconciliation integrity.\n"
        "## Capital Activity\n 1-2 sentences on commitments, contributions, and distributions.\n"
        "## Outlook\n 2-3 sentences on positioning and what LPs can expect next quarter.\n"
        "Close with a brief sign-off from the Investor Relations team. Keep the whole letter tight.\n\n"
        "Fund data:\n" + ctx
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "Please draft this quarter's investor letter."},
    ]
    return StreamingResponse(stream_llm_chat(messages, max_tokens=1200),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# --- Letter PDF / print view -------------------------------------------------

# Brand logo (matches app/harbor-logo.svg) inlined so the print page is self-contained.
_LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none" width="44" height="44">'
    '<rect width="48" height="48" rx="10" fill="#7c3aed"/>'
    '<path d="M12 32 L18 20 L24 28 L30 14 L36 32" stroke="#d4a017" stroke-width="3" '
    'stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    '<circle cx="24" cy="24" r="21" stroke="#ffffff" stroke-opacity="0.25" stroke-width="1.5" fill="none"/>'
    '</svg>'
)


def _inline_md(text: str) -> str:
    """Escape HTML then apply bold/italic/code inline markdown (mirrors the frontend)."""
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\*([^*\n]+?)\*", r"<em>\1</em>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def _md_to_html(md: str) -> str:
    """Minimal markdown -> HTML for the letter body (headings, lists, hr, paragraphs)."""
    out: list[str] = []
    in_list = False
    for raw in (md or "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line in ("---", "***"):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append("<hr/>")
        elif line.startswith("# "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h1>{_inline_md(line[2:])}</h1>")
        elif line.startswith("## "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h2>{_inline_md(line[3:])}</h2>")
        elif line.startswith("### "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h3>{_inline_md(line[4:])}</h3>")
        elif line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{_inline_md(line[2:])}</li>")
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<p>{_inline_md(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


class LetterPdfRequest(BaseModel):
    markdown: str
    fund_name: Optional[str] = None
    period: Optional[str] = None


@router.post("/lp/letter/pdf")
async def lp_letter_pdf(req: LetterPdfRequest):
    """Return a standalone, print-styled HTML letter on company letterhead.

    Opened in a new browser tab; auto-triggers the browser's print / Save-as-PDF.
    """
    body_html = _md_to_html(req.markdown or "")
    subtitle = " · ".join([x for x in [req.fund_name, req.period] if x])
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/>
<title>{html.escape(BRAND_NAME)} — Investor Letter</title>
<style>
  :root {{ --violet:#7c3aed; --ink:#111827; --muted:#6b7280; --hair:#e5e7eb; }}
  * {{ box-sizing:border-box; }}
  body {{ font-family: Georgia, 'Times New Roman', serif; color:var(--ink);
         max-width: 720px; margin: 0 auto; padding: 48px 56px; line-height: 1.5; }}
  .lh {{ display:flex; align-items:center; gap:14px; border-bottom:2px solid var(--violet);
        padding-bottom:16px; margin-bottom:8px; }}
  .lh .brand {{ font-family: Helvetica, Arial, sans-serif; }}
  .lh .name {{ font-size:20px; font-weight:700; letter-spacing:0.02em; color:var(--ink); }}
  .lh .dept {{ font-size:12px; text-transform:uppercase; letter-spacing:0.12em; color:var(--violet); }}
  .sub {{ font-family: Helvetica, Arial, sans-serif; font-size:12px; color:var(--muted);
         text-transform:uppercase; letter-spacing:0.08em; margin: 4px 0 24px; }}
  h1 {{ font-size:22px; margin:18px 0 2px; }}
  h2 {{ font-size:15px; font-family:Helvetica,Arial,sans-serif; color:var(--violet);
        margin:20px 0 6px; text-transform:uppercase; letter-spacing:0.06em; }}
  h3 {{ font-size:14px; margin:14px 0 4px; }}
  p, li {{ font-size:14px; }}
  hr {{ border:0; border-top:1px solid var(--hair); margin:16px 0; }}
  ul {{ margin:6px 0 6px 20px; }}
  code {{ background:#f3f4f6; padding:1px 4px; border-radius:3px; font-size:12px; }}
  .foot {{ margin-top:40px; border-top:1px solid var(--hair); padding-top:12px;
          font-family:Helvetica,Arial,sans-serif; font-size:11px; color:var(--muted);
          display:flex; justify-content:space-between; }}
  .toolbar {{ position:fixed; top:14px; right:14px; font-family:Helvetica,Arial,sans-serif; }}
  .toolbar button {{ background:var(--violet); color:#fff; border:0; border-radius:8px;
          padding:8px 14px; font-size:13px; font-weight:600; cursor:pointer; }}
  @media print {{ .toolbar {{ display:none; }} body {{ padding:0; }} }}
</style></head>
<body>
  <div class="toolbar"><button onclick="window.print()">Save as PDF</button></div>
  <div class="lh">
    {_LOGO_SVG}
    <div class="brand">
      <div class="name">{html.escape(BRAND_NAME)}</div>
      <div class="dept">Investor Relations</div>
    </div>
  </div>
  {f'<div class="sub">{html.escape(subtitle)}</div>' if subtitle else ''}
  {body_html}
  <div class="foot"><span>{html.escape(BRAND_NAME)}, L.P. — Confidential</span><span>{html.escape(req.period or '')}</span></div>
  <script>window.addEventListener('load', function () {{ setTimeout(function () {{ window.print(); }}, 400); }});</script>
</body></html>"""
    return HTMLResponse(content=page)
