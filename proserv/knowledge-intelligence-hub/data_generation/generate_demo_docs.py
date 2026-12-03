"""Generate synthetic engagement PDFs for the sanitization demo.

These are the *input* documents a user uploads and runs through sanitization.
They are deliberately stuffed with FAKE identifiers — client names, executives
(PII), financials/numbers, dates, competitor names, and a project codename — so
that Step 2a (anonymize) has clear, known targets and Step 2b (framework
extraction) has real strategy substance to generalize.

Anchor engagement: Project Northstar — an EMEA consumer-goods market-entry and
growth strategy (the hero engagement threaded through the North Star doc).

ALL entities are invented. Any resemblance to real companies/people is coincidental.

Output: data_generation/demo_docs/*.pdf  (upload these to the raw_data Volume,
or drop them straight into the app's upload flow to demo sanitization).
"""

import os
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
)

OUT_DIR = os.path.join(os.path.dirname(__file__), "demo_docs")
os.makedirs(OUT_DIR, exist_ok=True)

styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=18, spaceAfter=10,
                    textColor=HexColor("#0B3D91"))
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13, spaceBefore=10,
                    spaceAfter=6, textColor=HexColor("#1A1A1A"))
BODY = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=10.5, leading=15)
SMALL = ParagraphStyle("Small", parent=styles["BodyText"], fontSize=8.5,
                       textColor=HexColor("#666666"))
CONF = ParagraphStyle("Conf", parent=styles["BodyText"], fontSize=9,
                      textColor=HexColor("#B00020"))

# ---------------------------------------------------------------------------
# Shared FAKE entities (the redaction ground truth)
# ---------------------------------------------------------------------------
CLIENT = "Brightmoor Consumer Brands plc"          # client_name
CLIENT_SHORT = "Brightmoor"
CODENAME = "Project Northstar"                       # project_codename
COMPETITORS = ["Halvnorn Foods", "Cielo Grocers", "Vantopia Retail Group"]  # client-adjacent
EXECS = [                                            # person_pii
    ("Priya Raghunathan", "Group CEO, Brightmoor"),
    ("Marco Delacroix", "CFO, Brightmoor"),
    ("Dr. Elena Vasquez", "Partner, Engagement Lead"),
    ("Tom Okafor", "Head of EMEA Retail, Brightmoor"),
]


def _footer(canvas, doc, label):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(HexColor("#B00020"))
    canvas.drawString(0.75 * inch, 0.5 * inch,
                      f"CLIENT CONFIDENTIAL — {label} — Do not distribute outside engagement team")
    canvas.setFillColor(HexColor("#999999"))
    canvas.drawRightString(7.75 * inch, 0.5 * inch, f"Page {doc.page}")
    canvas.restoreState()


def build(filename, label, story):
    path = os.path.join(OUT_DIR, filename)
    doc = SimpleDocTemplate(path, pagesize=LETTER,
                            topMargin=0.8 * inch, bottomMargin=0.8 * inch,
                            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            title=label)
    doc.build(story, onFirstPage=lambda c, d: _footer(c, d, label),
              onLaterPages=lambda c, d: _footer(c, d, label))
    print(f"  wrote {path}")


# ===========================================================================
# DOC 1 — Market-Entry Strategy Deck (LEAST restrictive -> MIN generalization,
#         detailed framework). Client name, market revenue, competitors, dates.
# ===========================================================================
def doc1_strategy_deck():
    s = []
    s.append(Paragraph(f"{CODENAME}", H1))
    s.append(Paragraph(f"EMEA Market-Entry &amp; Growth Strategy — Prepared for {CLIENT}", H2))
    s.append(Paragraph("Confidential Client Deliverable · Strategy Practice · EMEA", CONF))
    s.append(Spacer(1, 8))

    s.append(Paragraph("1. Executive Summary", H2))
    s.append(Paragraph(
        f"{CLIENT_SHORT} engaged the firm to evaluate entry into the premium "
        f"chilled-foods category across France, Germany, and the Nordics. The "
        f"addressable market is estimated at &euro;4.2B, growing 7.1% CAGR through 2029. "
        f"We recommend a phased entry beginning Q1 2026, targeting &euro;180M revenue "
        f"by year three at a 14.5% EBITDA margin. Primary competitors are "
        f"{COMPETITORS[0]}, {COMPETITORS[1]}, and {COMPETITORS[2]}.", BODY))

    s.append(Paragraph("2. Market Assessment Framework", H2))
    s.append(Paragraph(
        "Our assessment evaluated the opportunity across five dimensions: market "
        "attractiveness, competitive intensity, regulatory barriers, route-to-market "
        "fit, and capability gap. Each dimension was scored 1–5 and weighted by "
        "strategic priority.", BODY))
    data = [
        ["Dimension", "Weight", "Score", "Rationale"],
        ["Market attractiveness", "30%", "4.5", f"&euro;4.2B TAM, 7.1% CAGR"],
        ["Competitive intensity", "20%", "3.0", f"{COMPETITORS[0]} holds 22% share"],
        ["Regulatory barriers", "15%", "3.5", "EU food-labelling, per-country VAT"],
        ["Route-to-market fit", "20%", "4.0", "Existing Brightmoor DC in Rotterdam"],
        ["Capability gap", "15%", "2.5", "No chilled cold-chain in Nordics yet"],
    ]
    t = Table(data, colWidths=[1.6*inch, 0.7*inch, 0.6*inch, 3.0*inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#0B3D91")),
        ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FFFFFF")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, HexColor("#CCCCCC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#FFFFFF"), HexColor("#F2F5FB")]),
    ]))
    s.append(t)
    s.append(Spacer(1, 8))

    s.append(Paragraph("3. Phased Entry Roadmap", H2))
    s.append(Paragraph(
        "Phase 1 (Q1–Q2 2026): launch in France via {c}'s existing Rotterdam "
        "distribution center; target &euro;35M revenue. Phase 2 (Q3 2026): Germany, "
        "leveraging a co-manufacturing agreement. Phase 3 (2027): Nordics, "
        "contingent on cold-chain build-out (est. &euro;22M capex). {ceo} approved the "
        "roadmap at the board session on 14 March 2026.".format(
            c=CLIENT_SHORT, ceo=EXECS[0][0]), BODY))

    s.append(Paragraph("4. Key Risks", H2))
    s.append(Paragraph(
        f"Cold-chain capex overrun; {COMPETITORS[1]} pre-emptive price cuts; "
        f"Nordic private-label penetration above 40%. {EXECS[3][0]} "
        f"({EXECS[3][1]}) owns mitigation planning.", BODY))

    s.append(Spacer(1, 10))
    s.append(Paragraph(
        f"Prepared by {EXECS[2][0]}, {EXECS[2][1]}. Contact: e.vasquez@firm.com, "
        f"+44 20 7946 0812. Engagement code NS-2026-0417.", SMALL))
    build("01_northstar_market_entry_strategy.pdf",
          "Northstar Market-Entry Strategy", s)


# ===========================================================================
# DOC 2 — Market-Sizing Model Summary (MODERATE restriction). Heavy on numbers:
#         revenue projections, margins, deal values, specific percentages.
# ===========================================================================
def doc2_market_model():
    s = []
    s.append(Paragraph(f"{CODENAME} — Market-Sizing &amp; Financial Model", H1))
    s.append(Paragraph(f"Model Summary · Prepared for {CLIENT}", H2))
    s.append(Paragraph("Confidential — contains client financial projections", CONF))
    s.append(Spacer(1, 8))

    s.append(Paragraph("1. Methodology", H2))
    s.append(Paragraph(
        "The market was sized bottom-up: household penetration × basket frequency × "
        "average selling price, triangulated against Euromonitor category data. "
        "Revenue build assumes a 3-phase geographic rollout with country-specific "
        "penetration curves.", BODY))

    s.append(Paragraph("2. Revenue &amp; Margin Projection", H2))
    data = [
        ["Metric", "2026", "2027", "2028", "2029"],
        ["Revenue (&euro;M)", "35.0", "92.4", "148.7", "181.2"],
        ["Gross margin", "38.2%", "41.0%", "43.5%", "44.1%"],
        ["EBITDA (&euro;M)", "-4.1", "8.9", "19.3", "26.3"],
        ["EBITDA margin", "-11.7%", "9.6%", "13.0%", "14.5%"],
        ["Capex (&euro;M)", "12.0", "22.0", "6.5", "3.0"],
    ]
    t = Table(data, colWidths=[1.8*inch, 1.0*inch, 1.0*inch, 1.0*inch, 1.0*inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#0B3D91")),
        ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FFFFFF")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, HexColor("#CCCCCC")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#FFFFFF"), HexColor("#F2F5FB")]),
    ]))
    s.append(t)
    s.append(Spacer(1, 8))

    s.append(Paragraph("3. Deal Economics", H2))
    s.append(Paragraph(
        f"Recommended entry investment: &euro;46.5M over three years, funded from "
        f"{CLIENT_SHORT}'s existing EMEA growth facility. NPV at a 9.5% discount rate "
        f"is &euro;58.3M; IRR 21.4%; payback in year 4. The co-manufacturing agreement "
        f"with {COMPETITORS[2]} carries a &euro;9M minimum-volume commitment. "
        f"Reviewed by {EXECS[1][0]}, {EXECS[1][1]}, on 2 April 2026.", BODY))

    s.append(Paragraph("4. Sensitivities", H2))
    s.append(Paragraph(
        "A 10% ASP reduction cuts year-3 EBITDA to &euro;18.1M. Cold-chain capex "
        "overrun of 25% pushes payback to year 5. Nordic private-label share above "
        "45% reduces NPV by &euro;14M.", BODY))
    s.append(Spacer(1, 10))
    s.append(Paragraph("Model owner: analytics@firm.com. Source workbook: "
                       "NS_market_model_v7.xlsx. Engagement code NS-2026-0417.", SMALL))
    build("02_northstar_market_sizing_model.pdf",
          "Northstar Market-Sizing Model", s)


# ===========================================================================
# DOC 3 — Board Readout Memo (MOST restrictive -> MAX generalization, high-level
#         skeleton only). Named execs (PII), client identity, codename, sensitive
#         financials + M&A intent.
# ===========================================================================
def doc3_board_readout():
    s = []
    s.append(Paragraph(f"{CODENAME} — Board Readout", H1))
    s.append(Paragraph(f"Privileged &amp; Confidential · {CLIENT} Board of Directors", H2))
    s.append(Paragraph(
        "PRIVILEGED — prepared for the board only. Contains material non-public "
        "information and inorganic-growth intent.", CONF))
    s.append(Spacer(1, 8))

    s.append(Paragraph("1. Purpose", H2))
    s.append(Paragraph(
        f"To secure board approval for {CLIENT_SHORT}'s EMEA chilled-foods entry and "
        f"an associated acquisition. Presented by {EXECS[2][0]} to the board chaired "
        f"by {EXECS[0][0]} on 14 March 2026.", BODY))

    s.append(Paragraph("2. Recommendation", H2))
    s.append(Paragraph(
        f"Approve &euro;46.5M organic entry investment AND authorize confidential "
        f"acquisition talks with {COMPETITORS[1]} at an indicative enterprise value "
        f"of &euro;310M (7.2x EBITDA). {EXECS[1][0]} confirms funding headroom of "
        f"&euro;520M on the group facility.", BODY))

    s.append(Paragraph("3. Strategic Rationale", H2))
    s.append(Paragraph(
        f"Acquiring {COMPETITORS[1]} would add 22% category share immediately, "
        f"secure Nordic cold-chain, and pre-empt {COMPETITORS[0]}. {EXECS[3][0]} "
        f"leads integration planning. Target close: Q4 2026.", BODY))

    s.append(Paragraph("4. Confidential Financials", H2))
    data = [
        ["Item", "Value"],
        ["Organic entry investment", "&euro;46.5M"],
        [f"{COMPETITORS[1]} indicative EV", "&euro;310M (7.2x EBITDA)"],
        ["Combined year-3 revenue", "&euro;340M"],
        ["Group facility headroom", "&euro;520M"],
        ["Synergy estimate (run-rate)", "&euro;28M by 2028"],
    ]
    t = Table(data, colWidths=[3.2*inch, 2.3*inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#B00020")),
        ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FFFFFF")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, HexColor("#CCCCCC")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#FFFFFF"), HexColor("#FCECEC")]),
    ]))
    s.append(t)
    s.append(Spacer(1, 10))
    s.append(Paragraph(
        f"Board members present: {EXECS[0][0]}, {EXECS[1][0]}, {EXECS[3][0]}. "
        f"Minutes by corporate secretary. Engagement code NS-2026-0417. "
        f"Distribution: board only.", SMALL))
    build("03_northstar_board_readout.pdf",
          "Northstar Board Readout (Privileged)", s)


def extract_text_bundle():
    """Extract text from the generated PDFs into a JSON bundle the app server
    imports (app/server/lib/demo_doc_text.json), so live sanitization has the
    real document text to process. Keyed by filename."""
    import glob
    from pypdf import PdfReader

    bundle = {}
    for p in sorted(glob.glob(os.path.join(OUT_DIR, "*.pdf"))):
        fn = os.path.basename(p)
        reader = PdfReader(p)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        text = "\n".join(l.rstrip() for l in text.splitlines() if l.strip())
        bundle[fn] = text
        print(f"  extracted {fn}: {len(text)} chars")

    dest = os.path.join(os.path.dirname(__file__), "..", "app", "server", "lib",
                        "demo_doc_text.json")
    dest = os.path.normpath(dest)
    import json
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)
    print(f"  wrote {dest}")


if __name__ == "__main__":
    print(f"Generating synthetic engagement demo docs -> {OUT_DIR}")
    doc1_strategy_deck()
    doc2_market_model()
    doc3_board_readout()
    print("Extracting text bundle for the app server…")
    extract_text_bundle()
    print("done. 3 PDFs + text bundle ready for the sanitization demo.")
