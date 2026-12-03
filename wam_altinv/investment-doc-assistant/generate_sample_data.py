"""
Generate the synthetic sample documents for the Loan Document Knowledge Assistant.

Regenerates the two fictional incorporation documents used in the demo from
scratch, so the demo does not rely on committed binary PDF files:

    data/Acme_Certificate_of_Incorporation_Original.pdf
    data/Acme_Corporation_Amended_Restated_Certificate_of_Incorporation.pdf

The documents describe a fictional company (Acme Corporation) and contain no
real customer data, company names, or PII. The Amended and Restated certificate
introduces a Series B Preferred with a liquidation preference senior to the
Series A, which is what lets the demo show cross-document temporal reasoning
(the assistant must recognize that the amendment supersedes the original).

Legal section markers (ARTICLE, Section N.N, (a), (i)) are preserved in the
text so the section-based chunker in notebooks/ingestion.py splits them well.

Usage:
    python generate_sample_data.py [--output-dir data]

Dependencies:
    pip install reportlab
"""

import argparse
import os

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer


ORIGINAL_FILENAME = "Acme_Certificate_of_Incorporation_Original.pdf"
AMENDED_FILENAME = "Acme_Corporation_Amended_Restated_Certificate_of_Incorporation.pdf"


def _styles():
    """Build the paragraph styles used across both documents."""
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle(
            "DocTitle", parent=base["Title"], fontSize=14, spaceAfter=18
        ),
        "article": ParagraphStyle(
            "Article", parent=base["Heading2"], fontSize=11, spaceBefore=14, spaceAfter=6
        ),
        "section": ParagraphStyle(
            "Section", parent=base["Heading3"], fontSize=10, spaceBefore=10, spaceAfter=4
        ),
        "body": ParagraphStyle(
            "Body", parent=base["BodyText"], fontSize=10, leading=14, spaceAfter=6
        ),
    }
    return styles


def _build(path, blocks):
    """Render a list of (style_key, text) blocks to a PDF at path."""
    styles = _styles()
    doc = SimpleDocTemplate(
        path,
        pagesize=letter,
        leftMargin=1 * inch,
        rightMargin=1 * inch,
        topMargin=1 * inch,
        bottomMargin=1 * inch,
    )
    flow = []
    for style_key, text in blocks:
        if style_key == "spacer":
            flow.append(Spacer(1, 0.15 * inch))
            continue
        flow.append(Paragraph(text, styles[style_key]))
    doc.build(flow)


def original_blocks():
    """Content for the original Certificate of Incorporation (Series A only)."""
    return [
        ("title", "CERTIFICATE OF INCORPORATION OF ACME CORPORATION"),
        ("body",
         "Acme Corporation, a corporation organized and existing under the "
         "General Corporation Law of the State of Delaware, does hereby certify "
         "as follows. This Certificate of Incorporation was adopted as of "
         "January 15, 2019."),

        ("article", "ARTICLE I - NAME"),
        ("body", "The name of the corporation is Acme Corporation (the \"Corporation\")."),

        ("article", "ARTICLE II - REGISTERED OFFICE"),
        ("body",
         "The registered office of the Corporation in the State of Delaware is "
         "located at 1209 Orange Street, Wilmington, New Castle County, Delaware."),

        ("article", "ARTICLE III - PURPOSE"),
        ("body",
         "The purpose of the Corporation is to engage in any lawful act or "
         "activity for which corporations may be organized under the General "
         "Corporation Law of the State of Delaware."),

        ("article", "ARTICLE IV - CAPITAL STOCK"),
        ("body",
         "The total number of shares of all classes of stock which the "
         "Corporation shall have authority to issue is 15,000,000 shares, "
         "consisting of 10,000,000 shares of Common Stock, par value $0.0001 "
         "per share, and 5,000,000 shares of Preferred Stock, par value $0.0001 "
         "per share, all of which are designated Series A Preferred Stock."),

        ("section", "Section 4.1 Series A Original Issue Price"),
        ("body",
         "The Series A Preferred Stock shall have an Original Issue Price of "
         "$2.00 per share, subject to appropriate adjustment for stock splits, "
         "stock dividends, combinations, and similar recapitalizations."),

        ("section", "Section 4.2 Liquidation Preference"),
        ("body",
         "In the event of any liquidation, dissolution, or winding up of the "
         "Corporation, whether voluntary or involuntary, the holders of Series A "
         "Preferred Stock shall be entitled to the following distributions before "
         "any distribution is made to holders of Common Stock:"),
        ("body",
         "(a) Series A Preference. Each holder of Series A Preferred Stock shall "
         "be entitled to receive, prior and in preference to any distribution to "
         "holders of Common Stock, an amount equal to one times (1.0x) the "
         "Original Issue Price per share, plus any declared but unpaid dividends."),
        ("body",
         "(b) Remaining Assets. After payment of the full Series A liquidation "
         "preference, the remaining assets of the Corporation available for "
         "distribution shall be distributed to the holders of Common Stock on a "
         "pro rata basis."),

        ("section", "Section 4.3 Dividends"),
        ("body",
         "The holders of Series A Preferred Stock shall be entitled to receive "
         "noncumulative dividends at the rate of six percent (6%) of the Original "
         "Issue Price per annum, payable when, as, and if declared by the Board "
         "of Directors."),

        ("section", "Section 4.4 Voting Rights"),
        ("body",
         "Each holder of Series A Preferred Stock shall be entitled to the number "
         "of votes equal to the number of shares of Common Stock into which such "
         "shares of Series A Preferred Stock are convertible."),

        ("article", "ARTICLE V - BOARD OF DIRECTORS"),
        ("body",
         "The business and affairs of the Corporation shall be managed by or "
         "under the direction of a Board of Directors consisting of five (5) "
         "members. The holders of Series A Preferred Stock, voting as a separate "
         "class, shall be entitled to elect two (2) directors."),
    ]


def amended_blocks():
    """Content for the Amended and Restated certificate (adds senior Series B)."""
    return [
        ("title",
         "AMENDED AND RESTATED CERTIFICATE OF INCORPORATION OF ACME CORPORATION"),
        ("body",
         "Acme Corporation, a corporation organized and existing under the "
         "General Corporation Law of the State of Delaware, does hereby certify "
         "that this Amended and Restated Certificate of Incorporation was duly "
         "adopted as of March 22, 2023, and amends, restates, and supersedes the "
         "Corporation's original Certificate of Incorporation dated January 15, "
         "2019. This amendment authorizes a new Series B Preferred Stock and "
         "modifies the liquidation waterfall accordingly."),

        ("article", "ARTICLE I - NAME"),
        ("body", "The name of the corporation is Acme Corporation (the \"Corporation\")."),

        ("article", "ARTICLE IV - CAPITAL STOCK"),
        ("body",
         "The total number of shares of all classes of stock which the "
         "Corporation shall have authority to issue is 23,000,000 shares, "
         "consisting of 10,000,000 shares of Common Stock, par value $0.0001 per "
         "share, and 13,000,000 shares of Preferred Stock, par value $0.0001 per "
         "share, of which 5,000,000 shares are designated Series A Preferred "
         "Stock and 8,000,000 shares are designated Series B Preferred Stock."),

        ("section", "Section 4.1 Original Issue Prices"),
        ("body",
         "The Series A Preferred Stock shall have an Original Issue Price of "
         "$2.00 per share. The Series B Preferred Stock shall have an Original "
         "Issue Price of $3.50 per share, in each case subject to appropriate "
         "adjustment for stock splits, stock dividends, combinations, and "
         "similar recapitalizations."),

        ("section", "Section 4.2 Liquidation Preference"),
        ("body",
         "In the event of any liquidation, dissolution, or winding up of the "
         "Corporation, whether voluntary or involuntary, the assets of the "
         "Corporation available for distribution shall be distributed in the "
         "following order of priority:"),
        ("body",
         "(a) Series B Senior Preference. First, each holder of Series B "
         "Preferred Stock shall be entitled to receive, prior and in preference "
         "to any distribution to the holders of Series A Preferred Stock or "
         "Common Stock, an amount equal to one and one-half times (1.5x) the "
         "Series B Original Issue Price per share, plus any declared but unpaid "
         "dividends. The Series B Preferred Stock ranks senior to the Series A "
         "Preferred Stock with respect to liquidation."),
        ("body",
         "(b) Series A Preference. Second, after payment in full of the Series B "
         "liquidation preference, each holder of Series A Preferred Stock shall "
         "be entitled to receive an amount equal to one times (1.0x) the Series A "
         "Original Issue Price per share, plus any declared but unpaid dividends, "
         "prior and in preference to any distribution to holders of Common Stock."),
        ("body",
         "(c) Remaining Assets. Third, after payment in full of the Series B and "
         "Series A liquidation preferences, the remaining assets available for "
         "distribution shall be distributed to the holders of Common Stock on a "
         "pro rata basis."),

        ("section", "Section 4.3 Dividends"),
        ("body",
         "The holders of Series B Preferred Stock shall be entitled to receive "
         "cumulative dividends at the rate of eight percent (8%) of the Series B "
         "Original Issue Price per annum. The holders of Series A Preferred Stock "
         "shall continue to be entitled to noncumulative dividends at the rate of "
         "six percent (6%) of the Series A Original Issue Price per annum."),

        ("section", "Section 4.4 Voting Rights"),
        ("body",
         "Each holder of Series A Preferred Stock and Series B Preferred Stock "
         "shall be entitled to the number of votes equal to the number of shares "
         "of Common Stock into which such shares are convertible."),

        ("article", "ARTICLE V - BOARD OF DIRECTORS"),
        ("body",
         "The business and affairs of the Corporation shall be managed by or "
         "under the direction of a Board of Directors consisting of seven (7) "
         "members. The holders of Series A Preferred Stock, voting as a separate "
         "class, shall be entitled to elect two (2) directors, and the holders of "
         "Series B Preferred Stock, voting as a separate class, shall be entitled "
         "to elect two (2) directors."),
    ]


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic sample incorporation PDFs for the demo"
    )
    parser.add_argument(
        "--output-dir",
        default="data",
        help="Directory to write the sample PDFs into (default: data)",
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    original_path = os.path.join(args.output_dir, ORIGINAL_FILENAME)
    amended_path = os.path.join(args.output_dir, AMENDED_FILENAME)

    _build(original_path, original_blocks())
    print(f"Wrote {original_path}")

    _build(amended_path, amended_blocks())
    print(f"Wrote {amended_path}")

    print("\nSample data generated. Upload both PDFs through the app UI:")
    print("  1. Original first  (Issuer: Acme Corporation, Type: Certificate of Incorporation)")
    print("  2. Amended second  (Issuer: Acme Corporation, Type: Amended and Restated Certificate of Incorporation)")


if __name__ == "__main__":
    main()
