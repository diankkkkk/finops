#!/usr/bin/env python3
"""D4 · Generate synthetic FORWARD Boeing filings the real EDGAR record can't
have yet: the 2025-Q3 fallen-angel credit deterioration 8-K and the 2026-06-03
fresh-escalation downgrade 8-K. Both carry explicit [PAGE n] anchors and exact
covenant ratios so D10 citations resolve to a real passage at a real page.

Files -> data/out/edgar/BA/ (upload with the rest); rows -> data/out/synth_meta.csv.
"""
import csv, hashlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

OUT = "data/out/edgar/BA"
META = "data/out/synth_meta.csv"
UC_BASE = f"{config.VOL}/filings/edgar/BA"

FALLEN_ANGEL = """[PAGE 1]
THE BOEING COMPANY
Current Report on Form 8-K (SYNTHETIC - DEMO)
Date of Report: September 5, 2025

Item 2.02 / Item 7.01 - Credit and Liquidity Update.
The Boeing Company ("Boeing" or the "Company") is providing an update on its credit profile, liquidity position, and covenant compliance following continued operational and free-cash-flow pressure across its Commercial Airplanes segment.

[PAGE 2]
Management Discussion and Tone.
Management acknowledges that the pace of recovery has been slower than previously communicated. Production stabilization for the 737 program remains incomplete, delivery timing continues to slip, and working-capital consumption has exceeded prior guidance. The Company's tone regarding near-term cash generation has turned materially more cautious relative to the prior two quarterly calls. The Company no longer expects to reach sustained positive free cash flow within the originally communicated timeframe.

[PAGE 3]
Covenant and Leverage Position.
As of the most recent measurement date, the Company reported a net debt-to-EBITDA ratio of 5.8x, against a maximum permitted leverage covenant of 6.0x under its principal revolving credit facility. Headroom has compressed to approximately 0.2x, down from 0.9x in the prior-year period. Interest coverage declined to 3.4x. The Company has been placed on CreditWatch with negative implications by its principal rating agency, which cited eroding covenant headroom and sustained negative free cash flow. The Company's senior unsecured rating remains BBB- (investment grade) but is under review for possible downgrade.

[PAGE 4]
Liquidity.
The Company maintains cash and marketable securities sufficient to meet near-term obligations but acknowledges reduced financial flexibility. A breach of the leverage covenant, if not waived or cured, could constitute an event of default under the facility.
"""

FRESH_ESCALATION = """[PAGE 1]
THE BOEING COMPANY
Current Report on Form 8-K (SYNTHETIC - DEMO)
Date of Report: June 3, 2026

Item 3.01 / Item 2.04 - Rating Action and Covenant Trip.
The Boeing Company announces that its principal rating agency has DOWNGRADED the Company's senior unsecured rating from BBB- to BB+, removing the Company from investment-grade status (a "fallen angel"). The downgrade reflects sustained negative free cash flow, further covenant-headroom erosion, and weakened liquidity.

[PAGE 2]
Covenant Trip.
As of the measurement date immediately preceding this report, the Company's net debt-to-EBITDA ratio reached 6.1x, exceeding the maximum permitted leverage covenant of 6.0x under its principal revolving credit facility. This constitutes a covenant breach. The Company is in discussions with its lenders regarding a waiver.

[PAGE 3]
Consequences and Tone.
Management's tone is now decidedly negative. The downgrade to high yield is expected to increase the Company's cost of capital and may trigger forced selling by investment-grade-only mandates holding Boeing debt. The Company recognizes the heightened scrutiny this action will draw from index-tracking and mandate-constrained holders.
"""

DOCS = [
    ("8-K", "2025-09-05", "Boeing Credit & Liquidity Update (CreditWatch negative)",
     "8K_2025-09-05_SYNTH_fallen_angel.txt", FALLEN_ANGEL),
    ("8-K", config.DEMO_AS_OF, "Boeing IG->HY Downgrade & Covenant Trip",
     f"8K_{config.DEMO_AS_OF}_SYNTH_fresh_escalation.txt", FRESH_ESCALATION),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for form, fdate, title, fname, text in DOCS:
        with open(f"{OUT}/{fname}", "w") as f:
            f.write(text)
        h = hashlib.sha256(text.encode()).hexdigest()
        pages = text.count("[PAGE ")
        rows.append(["BA", form, fdate, title, f"{UC_BASE}/{fname}", "synthetic",
                     len(text), pages, h, "true"])
        print(f"  {fname}  {len(text)} chars, {pages} pages")
    with open(META, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker","doc_type","filed_date","title","uc_path","source_url",
                    "char_count","page_count","sha256","is_synthetic"])
        w.writerows(rows)
    print(f"wrote {len(rows)} synthetic BA docs -> {META}")


if __name__ == "__main__":
    main()
