"""Regenerate extracted_commentary with curated PE-specific themes.

Replaces random faker themes with company-specific commentary that reflects
each portfolio company's actual financial storyline and covenant situation.

Usage: python regenerate_commentary.py
Then run upload_to_volumes.py to push to UC, then refresh pipelines.
"""

import os
import random
from datetime import date, datetime, timedelta
import pandas as pd

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "generated_data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

QUARTERS = ["Q2 2025", "Q3 2025", "Q4 2025", "Q1 2026"]

def quarter_end_date(q: str) -> date:
    parts = q.split()
    year = int(parts[1])
    qn = int(parts[0][1])
    month = qn * 3
    if month in (1, 3, 5, 7, 8, 10, 12):
        day = 31
    elif month in (4, 6, 9, 11):
        day = 30
    else:
        day = 28
    return date(year, month, day)

# ── Curated themes per company ──────────────────────────────────────────────
# Each entry: (theme, sentiment, excerpt_for_Q1_2026)
# Earlier quarters get progressively less severe versions via ai_gen

COMPANY_THEMES: dict[str, list[tuple[str, str, str]]] = {
    # ── Titan Aerospace (PC-001): Action Required, Int Coverage breach, 80 risk ──
    "PC-001": [
        ("Interest Coverage Deterioration", "Negative",
         "Interest coverage fell to 2.39x, breaching the 2.50x covenant minimum. Elevated raw material costs and deferred OEM contract renewals compressed EBITDA by $3.2M sequentially."),
        ("Customer Concentration Risk", "Concerning",
         "Top two customers (GE Aerospace and Pratt & Whitney) represent 62% of revenue. Loss of either sole-source contract would be material."),
        ("Remediation Plan: Facility Rationalization", "Neutral",
         "Management is pursuing $8.5M in annualized cost savings through consolidation of the Fort Lauderdale coating facility into the Palm Beach Gardens campus. Expected completion Q3 2026."),
        ("Aftermarket Demand Softening", "Concerning",
         "Commercial narrow-body MRO deferrals increased 15% QoQ as airlines extended time-on-wing intervals. Defense aftermarket stable at $12M/quarter."),
        ("EBITDA Add-Back Reconciliation", "Neutral",
         "Management reported $4.1M in non-recurring add-backs including severance ($1.8M), ERP implementation ($1.5M), and facility relocation ($0.8M). Add-backs represent 9.4% of adjusted EBITDA."),
    ],
    # ── Trident Industrial (PC-002): Watch, 2 covenant breaches, 80 risk ──
    "PC-002": [
        ("Leverage Covenant Breach", "Negative",
         "Total leverage reached 5.55x, breaching the 5.25x maximum. EBITDA margin compressed to 6.4% from 7.1% prior quarter due to labor inflation and project mix shift."),
        ("Interest Coverage Breach", "Negative",
         "Interest coverage fell to 1.82x against a 2.00x minimum. The $2.1M one-time infrastructure maintenance event in Q1 combined with rising base rates drove the breach."),
        ("ABL Amendment in Progress", "Neutral",
         "Counsel has engaged with the agent bank to negotiate a covenant holiday through Q3 2026. Management expects to cure via combination of working capital release ($8M) and non-core asset sale ($5M)."),
        ("Customer Concentration Stress", "Concerning",
         "Top customer (Marathon Petroleum) represents 28% of revenue. Turnaround schedule delays at Galveston Bay refinery pushed $4.2M of Q1 revenue into Q2."),
        ("Labor Cost Inflation", "Concerning",
         "Skilled craft labor rates increased 8.2% YoY. Backlog margins are compressing as legacy fixed-price contracts roll off. New contracts include 60% cost-plus structure."),
    ],
    # ── Crestline Fiber Networks (PC-003): Watch, 2 covenant breaches, 75 risk, highest ML PD ──
    "PC-003": [
        ("Fiber Securitization Impact on DSCR", "Concerning",
         "The $45M fiber securitization closed in January 2026 added $3.8M in annual debt service, temporarily compressing DSCR to 0.80x. Leverage increased to 6.0x from 4.17x."),
        ("Cure Right Exercise — Maximum Leverage", "Neutral",
         "Management exercised the equity cure right under Section 8.4 of the credit agreement, contributing $5M to reduce net leverage. Cure right has been used 1 of 3 permitted times."),
        ("Capex Acceleration vs Budget", "Neutral",
         "Fiber FTTH capex running 12% above plan at $8.8M/quarter due to accelerated passings in Roanoke and Charlottesville. Management projects breakeven on new passings within 18 months."),
        ("EBITDA Growth Momentum", "Positive",
         "EBITDA grew 8% QoQ to $40.9M on strong subscriber additions (+4,200 net adds) and ARPU expansion to $82/month. Margin expanded 100bps to 35.7%."),
        ("Segra Separation Update", "Neutral",
         "TSA with Segra expires June 2026. Migration of enterprise billing and OSS/BSS systems is 85% complete. Remaining $1.2M in transition costs expected in Q2."),
    ],
    # ── Solaris Energy Components (PC-004): On Track, star performer, 3.4% PD ──
    "PC-004": [
        ("EBITDA Margin Expansion", "Positive",
         "EBITDA margin expanded to 38.0% from 35.2% prior quarter driven by manufacturing automation and favorable copper pricing. Gross margin reached 42.3%."),
        ("Utility-Scale Contract Wins", "Positive",
         "Secured $47M in new EBOS contracts across three utility-scale solar projects in Texas and Arizona. Backlog reached $210M, representing 14 months of revenue coverage."),
        ("IPO Readiness Progress", "Positive",
         "S-1 registration statement updated with Q1 2026 financials. Underwriter syndicate (Goldman, Morgan Stanley) confirmed. Target pricing window: Q3 2026."),
        ("Revenue Growth Acceleration", "Positive",
         "Revenue grew 18.2% YoY to $176M LTM. Recurring revenue from long-term service agreements now represents 22% of total, up from 15% at entry."),
    ],
    # ── Spectrum Control (PC-005): On Track, defense electronics ──
    "PC-005": [
        ("Defense Budget Tailwind", "Positive",
         "FY2026 defense authorization increased spectrum management budget by 11%. Spectrum Control secured $8.2M in new EW/SIGINT filter orders from L3Harris."),
        ("Onshoring Mandate Benefit", "Positive",
         "CHIPS Act domestic sourcing requirements drove $3.5M in redirected orders from Asian suppliers. Capacity utilization at Marlborough facility reached 88%."),
        ("Management Succession Planning", "Neutral",
         "CFO retirement planned for Q4 2026. Internal candidate identified from Raytheon with 15 years of defense P&L management. Transition plan in progress."),
    ],
    # ── Riggs Distler (PC-006): On Track, utility infrastructure ──
    "PC-006": [
        ("Grid Hardening Backlog Growth", "Positive",
         "Backlog reached $380M (+22% YoY) driven by Con Edison and PSEG grid hardening programs. Average project duration extended to 18 months from 12."),
        ("Storm Response Revenue", "Positive",
         "Q1 storm response revenue of $12M (Winter Storm Kingsley) at 45% gross margin. Emergency mobilization capability remains a competitive moat."),
        ("Union Labor Availability", "Concerning",
         "IBEW apprentice pipeline down 8% in Northeast. Riggs mitigating through expanded Helmets to Hardhats veteran program and internal training academy."),
    ],
    # ── Qualus Power Services (PC-007): On Track ──
    "PC-007": [
        ("Data Center Demand Surge", "Positive",
         "Data center protection & control engineering revenue grew 34% QoQ. Three new hyperscaler contracts signed representing $6M annual run rate."),
        ("Smart Grid Engineering Pipeline", "Positive",
         "Qualified pipeline reached $45M across 12 utility clients. Win rate improved to 38% from 31% as relay testing automation platform gains traction."),
        ("Integration of Bolt-On Acquisition", "Neutral",
         "PowerGEM acquisition (closed Q4 2025, $4.2M EV) integration on track. Combined engineering headcount now 320. Revenue synergies expected Q3 2026."),
    ],
    # ── Summit Interconnect (PC-008): On Track, PCB manufacturing ──
    "PC-008": [
        ("Defense PCB Demand Strength", "Positive",
         "Defense/aerospace PCB revenue grew 15% QoQ driven by F-35 production ramp and classified radar programs. Backlog at $28M (7 months coverage)."),
        ("Capex: New HDI Line Installation", "Neutral",
         "$3.2M HDI production line installation at Anaheim facility on schedule for Q3 2026 commissioning. Expected to add $8M in annual capacity for rigid-flex boards."),
        ("Customer Diversification Progress", "Positive",
         "Top 5 customer concentration decreased from 58% to 51% as commercial 5G infrastructure orders diversified the revenue base."),
        ("Margin Pressure from Copper Costs", "Concerning",
         "Copper laminate costs increased 6% QoQ. Pass-through pricing in effect on new contracts but legacy orders have 90-day pricing lag exposure of ~$0.4M."),
    ],
    # ── Ntiva (PC-009): On Track, managed IT ──
    "PC-009": [
        ("Recurring Revenue Growth", "Positive",
         "Monthly recurring revenue reached $6.8M (+12% YoY). Net revenue retention rate of 108% driven by cybersecurity upsell and managed SOC adoption."),
        ("Cybersecurity Practice Expansion", "Positive",
         "Launched managed XDR service in Q1 with 14 enterprise clients onboarded. Average contract value 2.3x higher than standard MSP agreements."),
        ("M&A Pipeline Active", "Neutral",
         "Evaluating two tuck-in MSP acquisitions in Mid-Atlantic ($3-5M revenue each). Platform integration playbook refined after four prior acquisitions."),
    ],
    # ── Signal Energy (PC-010): On Track, solar EPC ──
    "PC-010": [
        ("Utility-Scale Solar Pipeline", "Positive",
         "Qualified pipeline reached $120M across 8 projects. IRA incentives continue to accelerate utility-scale solar demand in Southeast markets."),
        ("Project Margin Stabilization", "Neutral",
         "EPC margins stabilized at 12.5% after panel pricing normalization. Labor productivity improved 6% through modular racking pre-assembly."),
        ("Battery Storage Diversification", "Positive",
         "First standalone battery storage EPC project ($8M) awarded in Q1. Positions Signal for the emerging 4-hour duration storage market."),
    ],
    # ── Arcadia (PC-011): On Track, healthcare data ──
    "PC-011": [
        ("EHR Integration Expansion", "Positive",
         "Connected 4 new EHR systems in Q1 (total: 44). Data coverage now reaches 62M patient records across 1,200 provider organizations."),
        ("Value-Based Care Analytics Growth", "Positive",
         "Analytics platform ARR grew 28% YoY to $42M. Enterprise contract wins include two top-20 health systems and a national payer."),
        ("Regulatory Tailwind: CMS Interoperability", "Positive",
         "CMS interoperability mandates (effective Jan 2026) driving 35% increase in inbound RFPs. Arcadia is one of three certified TEFCA QHINs."),
    ],
    # ── Inframark (PC-012): On Track, water utility O&M ──
    "PC-012": [
        ("Municipal Contract Renewals", "Positive",
         "Renewed 18 of 20 expiring O&M contracts (90% retention). Average contract term extended to 7.2 years from 5.5 years with built-in CPI escalators."),
        ("PFAS Remediation Opportunity", "Positive",
         "EPA PFAS regulation driving $4.5M in new remediation advisory revenue. Inframark positioned as one of few operators with certified PFAS treatment capability."),
        ("Labor Market Tightening", "Concerning",
         "Water treatment operator vacancy rate at 12%. Wage inflation of 5.8% partially offset by 3.2% CPI escalators in existing contracts."),
    ],
    # ── Bluepeak (PC-013): On Track, fiber FTTH ──
    "PC-013": [
        ("Subscriber Growth Acceleration", "Positive",
         "Net subscriber additions of 6,200 in Q1 (vs 4,800 in Q4). Homes passed reached 310K across Sioux Falls, Rapid City, and four new markets."),
        ("ARPU Expansion", "Positive",
         "ARPU increased to $78/month from $72/month driven by 2 Gbps tier adoption (18% of new subs). Blended take rate at 32% of homes passed."),
        ("Capex Intensity Elevated", "Neutral",
         "Capex/revenue ratio at 45% as new market builds proceed. Management projects ratio declining to 30% by Q1 2027 as subscriber base matures."),
    ],
    # ── OnPoint Industrial (PC-014): On Track, turnaround services ──
    "PC-014": [
        ("Turnaround Season Revenue Beat", "Positive",
         "Spring turnaround season revenue exceeded plan by 8% ($14.2M vs $13.1M) driven by scope expansion at two Gulf Coast refineries."),
        ("Safety Record Improvement", "Positive",
         "TRIR improved to 0.42 from 0.61 YoY. Zero lost-time incidents in Q1. Safety performance increasingly a competitive differentiator in bid processes."),
        ("Competitive Pricing Pressure", "Concerning",
         "Two competitors (Brand Industrial, APi Group) aggressively pricing Q2 turnaround bids. OnPoint maintaining discipline but win rate dipped to 45% from 52%."),
    ],
}


def generate():
    rows = []
    for company_id, themes in COMPANY_THEMES.items():
        # Map company_id to name
        COMPANY_NAMES = {
            "PC-001": "Titan Aerospace Systems", "PC-002": "Trident Industrial Services",
            "PC-003": "Crestline Fiber Networks", "PC-004": "Solaris Energy Components",
            "PC-005": "Spectrum Control", "PC-006": "Riggs Distler",
            "PC-007": "Qualus Power Services", "PC-008": "Summit Interconnect",
            "PC-009": "Ntiva", "PC-010": "Signal Energy",
            "PC-011": "Arcadia", "PC-012": "Inframark",
            "PC-013": "Bluepeak", "PC-014": "OnPoint Industrial Services",
        }
        company_name = COMPANY_NAMES[company_id]

        for q in QUARTERS:
            qed = quarter_end_date(q)
            # For Q1 2026, use all curated themes. For earlier quarters, use a subset
            if q == "Q1 2026":
                quarter_themes = themes
            else:
                # Use 2-3 themes for earlier quarters, cycling through the list
                n = random.randint(2, min(3, len(themes)))
                quarter_themes = random.sample(themes, n)

            for theme_name, sentiment, excerpt in quarter_themes:
                # For earlier quarters, the excerpt will be regenerated by ai_gen anyway
                # but we still provide a reasonable base
                if q != "Q1 2026":
                    excerpt = f"[Prior quarter context for {theme_name}]"

                doc_name = f"{company_name.replace(' ', '_')}_management_letter_{q.replace(' ', '_')}.pdf"

                rows.append({
                    "company_id": company_id,
                    "company_name": company_name,
                    "quarter": q,
                    "quarter_end_date": qed,
                    "theme": theme_name,
                    "sentiment": sentiment,
                    "confidence_score": round(random.uniform(0.88, 0.97), 2),
                    "source_text_excerpt": excerpt,
                    "source_document": doc_name,
                    "source_page": random.randint(1, 4),
                    "extracted_at": datetime.combine(
                        qed + timedelta(days=random.randint(5, 15)),
                        datetime.min.time()
                    ) + timedelta(hours=random.randint(8, 17)),
                })

    df = pd.DataFrame(rows)
    # Convert timestamps to UTC
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = pd.to_datetime(df[col], utc=True)

    path = os.path.join(OUTPUT_DIR, "11_extracted_commentary.parquet")
    df.to_parquet(path, engine="pyarrow", index=False,
                  coerce_timestamps="us", allow_truncated_timestamps=True)
    print(f"Generated {len(df)} commentary rows -> {path}")
    print(f"  Companies: {df['company_id'].nunique()}")
    print(f"  Q1 2026 rows: {len(df[df['quarter'] == 'Q1 2026'])}")
    print(f"  Themes per company (Q1 2026):")
    q1 = df[df['quarter'] == 'Q1 2026']
    for cid, grp in q1.groupby('company_id'):
        print(f"    {grp.iloc[0]['company_name']:30s} {len(grp)} themes")

    return df


if __name__ == "__main__":
    generate()
