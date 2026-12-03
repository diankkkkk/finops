#!/usr/bin/env python3
"""Render synthetic markdown source documents into PDFs.

Input : data/source_docs/_filing_src/*.md       (SEC filing sources)
        data/source_docs/trust_estate/*.md       (trust/estate document sources)
Output: data/source_docs/filings/*.pdf           (rendered SEC filings)
        data/source_docs/trust_estate_pdf/*.pdf  (rendered trust/estate docs)

Transcripts are authored directly as final .txt in data/source_docs/transcripts/
and need no rendering — this script only handles the PDF sets.

The markdown the authors produce is intentionally simple: `#`/`##` headings,
`**bold**` inline, `-`/`*` bullet lists, and pipe tables. This renderer supports
exactly that subset (no external markdown lib needed).

Dependencies (verified versions): reportlab==4.5.1. Install: pip install reportlab
Run: python3 scripts/gen_docs.py
Idempotent: overwrites output dirs on each run.
"""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.lib import colors

REPO = Path(__file__).resolve().parent.parent
# Each (source markdown dir, output PDF dir) pair rendered on every run.
DOC_SETS = [
    (REPO / "data" / "source_docs" / "_filing_src", REPO / "data" / "source_docs" / "filings"),
    (REPO / "data" / "source_docs" / "trust_estate", REPO / "data" / "source_docs" / "trust_estate_pdf"),
    (REPO / "data" / "source_docs" / "advisor_notes", REPO / "data" / "source_docs" / "advisor_notes_pdf"),
]


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=base["Title"], fontSize=16, spaceAfter=14, alignment=TA_LEFT),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=6),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontSize=9.5, leading=13, spaceAfter=6),
        "cell": ParagraphStyle("cell", parent=base["BodyText"], fontSize=9, leading=12),
    }


def _inline(text: str) -> str:
    """Convert `**bold**` to reportlab <b> markup; escape stray ampersands."""
    text = text.replace("&", "&amp;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return text.strip()


def _flush_table(rows: list[list[str]], styles) -> Table:
    data = [[Paragraph(_inline(c), styles["cell"]) for c in row] for row in rows]
    tbl = Table(data, hAlign="LEFT")
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


def _flush_list(items: list[str], styles) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph(_inline(i), styles["body"]), leftIndent=12) for i in items],
        bulletType="bullet",
        start="•",
    )


def render_markdown(md: str, styles) -> list:
    """Parse the simple markdown subset into reportlab flowables."""
    flow: list = []
    table_rows: list[list[str]] = []
    list_items: list[str] = []

    def flush():
        nonlocal table_rows, list_items
        if table_rows:
            flow.append(_flush_table(table_rows, styles))
            flow.append(Spacer(1, 6))
            table_rows = []
        if list_items:
            flow.append(_flush_list(list_items, styles))
            flow.append(Spacer(1, 4))
            list_items = []

    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        # Table row (pipe-delimited); skip markdown separator rows like |---|---|
        if line.lstrip().startswith("|") and line.rstrip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= {"-", ":", " "} for c in cells):
                continue  # separator
            table_rows.append(cells)
            continue
        flush()
        if line.startswith("## "):
            flow.append(Paragraph(_inline(line[3:]), styles["h2"]))
        elif line.startswith("# "):
            flow.append(Paragraph(_inline(line[2:]), styles["h1"]))
        elif line.lstrip().startswith(("- ", "* ")):
            list_items.append(line.lstrip()[2:])
        else:
            flow.append(Paragraph(_inline(line), styles["body"]))
    flush()
    return flow


def main() -> None:
    styles = _styles()
    total = 0
    for src_dir, out_dir in DOC_SETS:
        if not src_dir.is_dir():
            print(f"  (skip: {src_dir.relative_to(REPO)} not found)")
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        sources = sorted(src_dir.glob("*.md"))
        for src in sources:
            out = out_dir / (src.stem + ".pdf")
            flow = render_markdown(src.read_text(encoding="utf-8"), styles)
            doc = SimpleDocTemplate(
                str(out), pagesize=LETTER,
                leftMargin=0.9 * inch, rightMargin=0.9 * inch,
                topMargin=0.9 * inch, bottomMargin=0.9 * inch, title=src.stem,
            )
            doc.build(flow)
            print(f"  wrote {out.relative_to(REPO)}")
            total += 1
    print(f"Rendered {total} docs.")


if __name__ == "__main__":
    main()
