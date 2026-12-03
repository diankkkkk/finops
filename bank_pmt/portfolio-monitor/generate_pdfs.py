#!/usr/bin/env python3
"""
Ironshore Capital Partners - Synthetic PDF Document Generator
========================================================
Generates ~202 PDFs consistent with the structured Parquet data.
Uses Jinja2 templates + WeasyPrint for HTML-to-PDF rendering.

Output directories under generated_docs/:
  financial_statements/   (56 PDFs)
  compliance_certificates/ (56 PDFs)
  management_letters/      (56 PDFs)
  credit_agreements/       (14 PDFs)
  investment_memos/        (~20 PDFs)
"""

import os
import random
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker
from jinja2 import Template
from weasyprint import HTML

fake = Faker()
Faker.seed(42)
random.seed(42)
np.random.seed(42)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "generated_data")
DOCS_DIR = os.path.join(BASE_DIR, "generated_docs")

# Load structured data (bronze-level extracted data from generate_data.py)
KPIS = pd.read_parquet(os.path.join(DATA_DIR, "09_extracted_financials.parquet"))
COVENANTS = pd.read_parquet(os.path.join(DATA_DIR, "10_extracted_covenants.parquet"))
THEMES = pd.read_parquet(os.path.join(DATA_DIR, "11_extracted_commentary.parquet"))

# Build COMPANIES DataFrame from generate_data.py's COMPANIES list
from generate_data import COMPANIES as _COMPANIES_LIST, FUND_MAP
COMPANIES = pd.DataFrame(_COMPANIES_LIST)
COMPANIES["fund_name"] = COMPANIES["fund_id"].map(lambda fid: FUND_MAP[fid]["fund_name"])

RECENT_QUARTERS = ["Q2 2025", "Q3 2025", "Q4 2025", "Q1 2026"]

# CFO names per company (consistent across docs)
CFO_NAMES = {
    "PC-001": "Jennifer Walsh",
    "PC-002": "Richard Townsend",
    "PC-003": "David Nakamura",
    "PC-004": "Christina Reeves",
    "PC-005": "Mark Holloway",
    "PC-006": "Susan Chen",
    "PC-007": "Brian Kowalski",
    "PC-008": "Laura Simmons",
    "PC-009": "James Fitzgerald",
    "PC-010": "Patricia Morales",
    "PC-011": "Andrew Kim",
    "PC-012": "Karen Phillips",
    "PC-013": "Daniel Okafor",
    "PC-014": "Michelle Brennan",
}

CEO_NAMES = {
    "PC-001": "Thomas Becker",
    "PC-002": "Margaret Sullivan",
    "PC-003": "Ryan Patel",
    "PC-004": "Elizabeth Herrera",
    "PC-005": "William Garrett",
    "PC-006": "Catherine Liu",
    "PC-007": "Steven Novak",
    "PC-008": "Angela Morris",
    "PC-009": "Paul Donovan",
    "PC-010": "Teresa Garcia",
    "PC-011": "Kevin Hwang",
    "PC-012": "Diane Olsen",
    "PC-013": "Samuel Adeyemi",
    "PC-014": "Heather Connolly",
}


def fmt_money(val, decimals=1):
    """Format as $X.XM"""
    if pd.isna(val):
        return "N/A"
    return f"${val:,.{decimals}f}M"


def fmt_pct(val, decimals=1):
    """Format as X.X%"""
    if pd.isna(val):
        return "N/A"
    return f"{val * 100:,.{decimals}f}%"


def fmt_multiple(val):
    """Format as X.Xx"""
    if pd.isna(val):
        return "N/A"
    return f"{val:.2f}x"


def quarter_end(q: str) -> date:
    parts = q.split()
    year = int(parts[1])
    qn = int(parts[0][1])
    month = qn * 3
    day = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[month]
    return date(year, month, day)


def render_pdf(html_content: str, output_path: str):
    """Render HTML to PDF via WeasyPrint."""
    HTML(string=html_content).write_pdf(output_path)


# =============================================================================
# SHARED CSS
# =============================================================================
SHARED_CSS = """
    @page {
        size: letter;
        margin: 1in 0.85in;
        @bottom-center {
            content: "CONFIDENTIAL — Ironshore Capital Partners";
            font-size: 8pt;
            color: #999;
        }
        @bottom-right {
            content: "Page " counter(page) " of " counter(pages);
            font-size: 8pt;
            color: #999;
        }
    }
    body {
        font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
        font-size: 10pt;
        line-height: 1.5;
        color: #1a1a1a;
    }
    h1 {
        font-size: 16pt;
        color: #1a3a5c;
        border-bottom: 2px solid #1a3a5c;
        padding-bottom: 6px;
        margin-top: 0;
    }
    h2 {
        font-size: 13pt;
        color: #1a3a5c;
        margin-top: 18pt;
        margin-bottom: 6pt;
    }
    h3 {
        font-size: 11pt;
        color: #333;
        margin-top: 12pt;
        margin-bottom: 4pt;
    }
    table {
        width: 100%;
        border-collapse: collapse;
        margin: 8pt 0;
        font-size: 9pt;
    }
    th {
        background-color: #1a3a5c;
        color: white;
        padding: 5pt 8pt;
        text-align: left;
        font-weight: 600;
    }
    td {
        padding: 4pt 8pt;
        border-bottom: 1px solid #ddd;
    }
    tr:nth-child(even) { background-color: #f8f9fa; }
    .right { text-align: right; }
    .center { text-align: center; }
    .highlight { background-color: #fff3cd !important; }
    .breach { color: #dc3545; font-weight: bold; }
    .pass { color: #28a745; }
    .header-block {
        background-color: #f0f4f8;
        border: 1px solid #d0d8e0;
        padding: 12pt 16pt;
        margin-bottom: 16pt;
        border-radius: 4pt;
    }
    .header-block p { margin: 2pt 0; }
    .signature-line {
        margin-top: 30pt;
        border-top: 1px solid #333;
        width: 250pt;
        padding-top: 4pt;
    }
    .logo-text {
        font-size: 8pt;
        color: #666;
        text-transform: uppercase;
        letter-spacing: 2pt;
        margin-bottom: 4pt;
    }
"""


# =============================================================================
# 1. FINANCIAL STATEMENTS
# =============================================================================
FINANCIAL_STATEMENT_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head><style>{{ css }}</style></head>
<body>
<div class="logo-text">{{ company_name }}</div>
<h1>Quarterly Financial Statements</h1>
<div class="header-block">
    <p><strong>Company:</strong> {{ company_name }}</p>
    <p><strong>Period:</strong> {{ quarter }} (Quarter Ended {{ quarter_end_date }})</p>
    <p><strong>Prepared by:</strong> {{ cfo_name }}, Chief Financial Officer</p>
    <p><strong>Date:</strong> {{ report_date }}</p>
    <p><strong>Classification:</strong> CONFIDENTIAL</p>
</div>

<h2>Condensed Income Statement (Unaudited)</h2>
<table>
    <thead>
        <tr>
            <th style="width:45%">($M)</th>
            <th class="right">Quarter</th>
            <th class="right">LTM</th>
            <th class="right">Prior Quarter</th>
            <th class="right">QoQ Change</th>
        </tr>
    </thead>
    <tbody>
        <tr>
            <td><strong>Revenue</strong></td>
            <td class="right">{{ revenue_qtr }}</td>
            <td class="right">{{ revenue_ltm }}</td>
            <td class="right">{{ prev_revenue_qtr }}</td>
            <td class="right">{{ revenue_qoq_chg }}</td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;Cost of Goods Sold</td>
            <td class="right">({{ cogs_qtr }})</td>
            <td class="right">({{ cogs_ltm }})</td>
            <td class="right">({{ prev_cogs_qtr }})</td>
            <td class="right">—</td>
        </tr>
        <tr>
            <td><strong>Gross Profit</strong></td>
            <td class="right">{{ gross_profit_qtr }}</td>
            <td class="right">{{ gross_profit_ltm }}</td>
            <td class="right">{{ prev_gross_profit_qtr }}</td>
            <td class="right">—</td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;SG&A Expense</td>
            <td class="right">({{ sga_qtr }})</td>
            <td class="right">({{ sga_ltm }})</td>
            <td class="right">({{ prev_sga_qtr }})</td>
            <td class="right">—</td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;Depreciation & Amortization</td>
            <td class="right">({{ da_qtr }})</td>
            <td class="right">({{ da_ltm }})</td>
            <td class="right">({{ prev_da_qtr }})</td>
            <td class="right">—</td>
        </tr>
        <tr style="border-top: 2px solid #1a3a5c;">
            <td><strong>Adjusted EBITDA</strong></td>
            <td class="right"><strong>{{ ebitda_qtr }}</strong></td>
            <td class="right"><strong>{{ ebitda_ltm }}</strong></td>
            <td class="right"><strong>{{ prev_ebitda_qtr }}</strong></td>
            <td class="right"><strong>{{ ebitda_margin_chg_bps }}bps</strong></td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;<em>EBITDA Margin</em></td>
            <td class="right"><em>{{ ebitda_margin_pct }}</em></td>
            <td class="right"><em>{{ ebitda_margin_pct }}</em></td>
            <td class="right"><em>{{ prev_ebitda_margin_pct }}</em></td>
            <td class="right">—</td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;Interest Expense</td>
            <td class="right">({{ interest_qtr }})</td>
            <td class="right">({{ interest_ltm }})</td>
            <td class="right">({{ prev_interest_qtr }})</td>
            <td class="right">—</td>
        </tr>
        <tr>
            <td>&nbsp;&nbsp;Provision for Income Taxes</td>
            <td class="right">({{ tax_qtr }})</td>
            <td class="right">({{ tax_ltm }})</td>
            <td class="right">({{ prev_tax_qtr }})</td>
            <td class="right">—</td>
        </tr>
        <tr style="border-top: 2px solid #1a3a5c;">
            <td><strong>Net Income</strong></td>
            <td class="right"><strong>{{ net_income_qtr }}</strong></td>
            <td class="right"><strong>{{ net_income_ltm }}</strong></td>
            <td class="right"><strong>{{ prev_net_income_qtr }}</strong></td>
            <td class="right">—</td>
        </tr>
    </tbody>
</table>

<h2>Condensed Balance Sheet (Unaudited)</h2>
<table>
    <thead>
        <tr>
            <th style="width:55%">($M)</th>
            <th class="right">{{ quarter_end_date }}</th>
            <th class="right">Prior Quarter</th>
        </tr>
    </thead>
    <tbody>
        <tr><td colspan="3"><strong>Assets</strong></td></tr>
        <tr><td>&nbsp;&nbsp;Cash & Cash Equivalents</td><td class="right">{{ cash }}</td><td class="right">{{ prev_cash }}</td></tr>
        <tr><td>&nbsp;&nbsp;Accounts Receivable</td><td class="right">{{ ar }}</td><td class="right">{{ prev_ar }}</td></tr>
        <tr><td>&nbsp;&nbsp;Inventory</td><td class="right">{{ inventory }}</td><td class="right">{{ prev_inventory }}</td></tr>
        <tr><td>&nbsp;&nbsp;Property, Plant & Equipment</td><td class="right">{{ ppe }}</td><td class="right">{{ prev_ppe }}</td></tr>
        <tr><td>&nbsp;&nbsp;Intangible Assets & Goodwill</td><td class="right">{{ goodwill }}</td><td class="right">{{ prev_goodwill }}</td></tr>
        <tr style="border-top: 1px solid #999;"><td><strong>Total Assets</strong></td><td class="right"><strong>{{ total_assets }}</strong></td><td class="right"><strong>{{ prev_total_assets }}</strong></td></tr>
        <tr><td colspan="3">&nbsp;</td></tr>
        <tr><td colspan="3"><strong>Liabilities & Equity</strong></td></tr>
        <tr><td>&nbsp;&nbsp;Revolving Credit Facility</td><td class="right">{{ revolver }}</td><td class="right">{{ prev_revolver }}</td></tr>
        <tr><td>&nbsp;&nbsp;Term Loan</td><td class="right">{{ term_loan }}</td><td class="right">{{ prev_term_loan }}</td></tr>
        <tr><td>&nbsp;&nbsp;Other Liabilities</td><td class="right">{{ other_liabilities }}</td><td class="right">{{ prev_other_liabilities }}</td></tr>
        <tr style="border-top: 1px solid #999;"><td><strong>Total Debt</strong></td><td class="right"><strong>{{ total_debt }}</strong></td><td class="right"><strong>{{ prev_total_debt }}</strong></td></tr>
        <tr><td>&nbsp;&nbsp;Total Equity</td><td class="right">{{ total_equity }}</td><td class="right">{{ prev_total_equity }}</td></tr>
        <tr style="border-top: 1px solid #999;"><td><strong>Total Liabilities & Equity</strong></td><td class="right"><strong>{{ total_assets }}</strong></td><td class="right"><strong>{{ prev_total_assets }}</strong></td></tr>
    </tbody>
</table>

<h2>Cash Flow Summary (Unaudited)</h2>
<table>
    <thead>
        <tr>
            <th style="width:55%">($M)</th>
            <th class="right">Quarter</th>
            <th class="right">LTM</th>
        </tr>
    </thead>
    <tbody>
        <tr><td>Adjusted EBITDA</td><td class="right">{{ ebitda_qtr }}</td><td class="right">{{ ebitda_ltm }}</td></tr>
        <tr><td>&nbsp;&nbsp;Less: Cash Interest</td><td class="right">({{ interest_qtr }})</td><td class="right">({{ interest_ltm }})</td></tr>
        <tr><td>&nbsp;&nbsp;Less: Cash Taxes</td><td class="right">({{ tax_qtr }})</td><td class="right">({{ tax_ltm }})</td></tr>
        <tr><td>&nbsp;&nbsp;Less: Capital Expenditures</td><td class="right">({{ capex_qtr }})</td><td class="right">({{ capex_ltm }})</td></tr>
        <tr><td>&nbsp;&nbsp;Working Capital Changes</td><td class="right">{{ wc_change }}</td><td class="right">{{ wc_change_ltm }}</td></tr>
        <tr style="border-top: 2px solid #1a3a5c;"><td><strong>Free Cash Flow</strong></td><td class="right"><strong>{{ fcf_qtr }}</strong></td><td class="right"><strong>{{ fcf_ltm }}</strong></td></tr>
    </tbody>
</table>

<h2>Key Credit Metrics</h2>
<table>
    <thead>
        <tr>
            <th>Metric</th>
            <th class="right">Current</th>
            <th class="right">Prior Quarter</th>
            <th class="right">Change</th>
        </tr>
    </thead>
    <tbody>
        <tr><td>Total Debt / EBITDA</td><td class="right">{{ leverage }}</td><td class="right">{{ prev_leverage }}</td><td class="right">{{ leverage_chg }}</td></tr>
        <tr><td>Net Debt / EBITDA</td><td class="right">{{ net_leverage }}</td><td class="right">{{ prev_net_leverage }}</td><td class="right">—</td></tr>
        <tr><td>Interest Coverage (EBITDA / Interest)</td><td class="right">{{ int_coverage }}</td><td class="right">{{ prev_int_coverage }}</td><td class="right">—</td></tr>
        <tr><td>DSCR</td><td class="right">{{ dscr }}</td><td class="right">{{ prev_dscr }}</td><td class="right">—</td></tr>
        <tr><td>Revolver Availability</td><td class="right">{{ revolver_avail }}</td><td class="right">—</td><td class="right">—</td></tr>
        <tr><td>Headcount (FTEs)</td><td class="right">{{ headcount }}</td><td class="right">{{ prev_headcount }}</td><td class="right">—</td></tr>
    </tbody>
</table>

<p style="font-size: 8pt; color: #666; margin-top: 20pt;">
<em>This financial summary has been prepared by management of {{ company_name }} for the use of Ironshore Capital Partners and its affiliates.
These condensed financial statements are unaudited and should be read in conjunction with the audited annual financial statements.
All figures in USD millions unless otherwise noted.</em>
</p>

</body>
</html>
""")


def gen_financial_statements():
    """Generate 56 quarterly financial statement PDFs."""
    out_dir = os.path.join(DOCS_DIR, "financial_statements")
    os.makedirs(out_dir, exist_ok=True)
    count = 0

    for _, co in COMPANIES.iterrows():
        cid = co["company_id"]
        cname = co["company_name"]

        for qi, q in enumerate(RECENT_QUARTERS):
            kpi = KPIS[(KPIS["company_id"] == cid) & (KPIS["quarter"] == q)]
            if kpi.empty:
                continue
            k = kpi.iloc[0]

            # Get previous quarter
            prev_q_idx = RECENT_QUARTERS.index(q) - 1
            all_q = ["Q2 2024", "Q3 2024", "Q4 2024", "Q1 2025"] + RECENT_QUARTERS
            q_idx_all = all_q.index(q)
            prev_q = all_q[q_idx_all - 1] if q_idx_all > 0 else q
            prev_kpi = KPIS[(KPIS["company_id"] == cid) & (KPIS["quarter"] == prev_q)]
            if prev_kpi.empty:
                prev_kpi = kpi  # fallback
            pk = prev_kpi.iloc[0]

            # Derive income statement breakdown from EBITDA
            revenue_ltm = k["revenue_ltm"]
            ebitda_ltm = k["ebitda_ltm"]
            revenue_qtr = k["revenue_qtr"]
            ebitda_qtr = k["ebitda_qtr"]

            gross_margin = round(random.uniform(0.38, 0.55), 3)
            cogs_ltm = round(revenue_ltm * (1 - gross_margin), 2)
            cogs_qtr = round(revenue_qtr * (1 - gross_margin), 2)
            gross_profit_ltm = round(revenue_ltm - cogs_ltm, 2)
            gross_profit_qtr = round(revenue_qtr - cogs_qtr, 2)

            sga_ltm = round((revenue_ltm - ebitda_ltm) * 0.6, 2)
            sga_qtr = round(sga_ltm / 4, 2)
            da_ltm = round(revenue_ltm * random.uniform(0.03, 0.07), 2)
            da_qtr = round(da_ltm / 4, 2)

            interest_ltm = k["interest_expense_ltm"]
            interest_qtr = round(interest_ltm / 4, 2)
            tax_rate = 0.24
            tax_ltm = round(ebitda_ltm * tax_rate, 2)
            tax_qtr = round(tax_ltm / 4, 2)
            net_income_ltm = round(ebitda_ltm - interest_ltm - tax_ltm - da_ltm, 2)
            net_income_qtr = round(net_income_ltm / 4, 2)

            # Previous quarter derived
            prev_rev_qtr = round(pk["revenue_qtr"], 2)
            prev_ebitda_qtr = round(pk["ebitda_qtr"], 2)
            prev_cogs_qtr = round(prev_rev_qtr * (1 - gross_margin), 2)
            prev_gross_qtr = round(prev_rev_qtr - prev_cogs_qtr, 2)
            prev_sga_qtr = round(sga_ltm / 4 * 0.98, 2)
            prev_da_qtr = round(da_ltm / 4 * 0.98, 2)
            prev_interest_qtr = round(pk["interest_expense_ltm"] / 4, 2)
            prev_tax_qtr = round(prev_ebitda_qtr * tax_rate, 2)
            prev_ni_qtr = round(prev_ebitda_qtr - prev_interest_qtr - prev_tax_qtr - prev_da_qtr, 2)

            # Balance sheet
            cash = k["cash"]
            total_debt = k["total_debt"]
            revolver = k["revolver_drawn"]
            term_loan = round(total_debt - revolver, 2)
            ar = round(revenue_qtr * random.uniform(0.18, 0.25), 2)
            inventory = round(revenue_qtr * random.uniform(0.08, 0.15), 2)
            ppe = round(revenue_ltm * random.uniform(0.25, 0.45), 2)
            goodwill = round(co["entry_ev"] * random.uniform(0.35, 0.50), 2)
            total_assets = round(cash + ar + inventory + ppe + goodwill + revenue_qtr * 0.05, 2)
            other_liabilities = round(total_assets * random.uniform(0.05, 0.12), 2)
            total_equity = round(total_assets - total_debt - other_liabilities, 2)

            prev_cash = round(pk["cash"], 2)
            prev_debt = round(pk["total_debt"], 2)
            prev_revolver = round(pk["revolver_drawn"], 2)
            prev_term = round(prev_debt - prev_revolver, 2)
            prev_ar = round(ar * random.uniform(0.93, 1.05), 2)
            prev_inv = round(inventory * random.uniform(0.93, 1.05), 2)
            prev_ppe = round(ppe * 0.98, 2)
            prev_gw = goodwill
            prev_total_assets = round(prev_cash + prev_ar + prev_inv + prev_ppe + prev_gw + prev_rev_qtr * 0.05, 2)
            prev_other = round(other_liabilities * 0.97, 2)
            prev_equity = round(prev_total_assets - prev_debt - prev_other, 2)

            # Cash flow
            capex_qtr = round(k["capex"] / 4, 2)
            wc_chg = round(revenue_qtr * random.uniform(-0.02, 0.02), 2)
            fcf_qtr = round(k["free_cash_flow"] / 4, 2)

            qed = quarter_end(q)
            report_date = (qed + timedelta(days=random.randint(15, 30))).strftime("%B %d, %Y")

            ctx = {
                "css": SHARED_CSS,
                "company_name": cname,
                "quarter": q,
                "quarter_end_date": qed.strftime("%B %d, %Y"),
                "cfo_name": CFO_NAMES[cid],
                "report_date": report_date,
                # Income statement
                "revenue_qtr": fmt_money(revenue_qtr), "revenue_ltm": fmt_money(revenue_ltm),
                "prev_revenue_qtr": fmt_money(prev_rev_qtr),
                "revenue_qoq_chg": fmt_pct(k["revenue_growth_qoq"]),
                "cogs_qtr": fmt_money(cogs_qtr), "cogs_ltm": fmt_money(cogs_ltm),
                "prev_cogs_qtr": fmt_money(prev_cogs_qtr),
                "gross_profit_qtr": fmt_money(gross_profit_qtr), "gross_profit_ltm": fmt_money(gross_profit_ltm),
                "prev_gross_profit_qtr": fmt_money(prev_gross_qtr),
                "sga_qtr": fmt_money(sga_qtr), "sga_ltm": fmt_money(sga_ltm),
                "prev_sga_qtr": fmt_money(prev_sga_qtr),
                "da_qtr": fmt_money(da_qtr), "da_ltm": fmt_money(da_ltm),
                "prev_da_qtr": fmt_money(prev_da_qtr),
                "ebitda_qtr": fmt_money(ebitda_qtr), "ebitda_ltm": fmt_money(ebitda_ltm),
                "prev_ebitda_qtr": fmt_money(prev_ebitda_qtr),
                "ebitda_margin_pct": fmt_pct(k["ebitda_margin"]),
                "prev_ebitda_margin_pct": fmt_pct(pk["ebitda_margin"]),
                "ebitda_margin_chg_bps": k["ebitda_margin_change_qoq_bps"],
                "interest_qtr": fmt_money(interest_qtr), "interest_ltm": fmt_money(interest_ltm),
                "prev_interest_qtr": fmt_money(prev_interest_qtr),
                "tax_qtr": fmt_money(tax_qtr), "tax_ltm": fmt_money(tax_ltm),
                "prev_tax_qtr": fmt_money(prev_tax_qtr),
                "net_income_qtr": fmt_money(net_income_qtr), "net_income_ltm": fmt_money(net_income_ltm),
                "prev_net_income_qtr": fmt_money(prev_ni_qtr),
                # Balance sheet
                "cash": fmt_money(cash), "prev_cash": fmt_money(prev_cash),
                "ar": fmt_money(ar), "prev_ar": fmt_money(prev_ar),
                "inventory": fmt_money(inventory), "prev_inventory": fmt_money(prev_inv),
                "ppe": fmt_money(ppe), "prev_ppe": fmt_money(prev_ppe),
                "goodwill": fmt_money(goodwill), "prev_goodwill": fmt_money(prev_gw),
                "total_assets": fmt_money(total_assets), "prev_total_assets": fmt_money(prev_total_assets),
                "revolver": fmt_money(revolver), "prev_revolver": fmt_money(prev_revolver),
                "term_loan": fmt_money(term_loan), "prev_term_loan": fmt_money(prev_term),
                "other_liabilities": fmt_money(other_liabilities), "prev_other_liabilities": fmt_money(prev_other),
                "total_debt": fmt_money(total_debt), "prev_total_debt": fmt_money(prev_debt),
                "total_equity": fmt_money(total_equity), "prev_total_equity": fmt_money(prev_equity),
                # Cash flow
                "capex_qtr": fmt_money(capex_qtr), "capex_ltm": fmt_money(k["capex"]),
                "wc_change": fmt_money(wc_chg), "wc_change_ltm": fmt_money(wc_chg * 4),
                "fcf_qtr": fmt_money(fcf_qtr), "fcf_ltm": fmt_money(k["free_cash_flow"]),
                # Credit metrics
                "leverage": fmt_multiple(k["total_debt_ebitda"]),
                "prev_leverage": fmt_multiple(pk["total_debt_ebitda"]),
                "leverage_chg": f"{k['total_debt_ebitda'] - pk['total_debt_ebitda']:+.2f}x",
                "net_leverage": fmt_multiple(k["net_debt_ebitda"]),
                "prev_net_leverage": fmt_multiple(pk["net_debt_ebitda"]),
                "int_coverage": fmt_multiple(k["interest_coverage"]),
                "prev_int_coverage": fmt_multiple(pk["interest_coverage"]),
                "dscr": fmt_multiple(k["dscr"]),
                "prev_dscr": fmt_multiple(pk["dscr"]),
                "revolver_avail": fmt_money(k["revolver_capacity"] - k["revolver_drawn"]),
                "headcount": f"{k['headcount']:,}",
                "prev_headcount": f"{pk['headcount']:,}",
            }

            html = FINANCIAL_STATEMENT_TEMPLATE.render(**ctx)
            fn = f"{cname.replace(' ', '_')}_financial_statement_{q.replace(' ', '_')}.pdf"
            render_pdf(html, os.path.join(out_dir, fn))
            count += 1

    print(f"  -> Financial Statements: {count} PDFs generated")
    return count


# =============================================================================
# 2. COMPLIANCE CERTIFICATES
# =============================================================================
COMPLIANCE_CERT_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head><style>{{ css }}</style></head>
<body>
<div class="logo-text">{{ company_name }}</div>
<h1>Compliance Certificate</h1>
<div class="header-block">
    <p><strong>Borrower:</strong> {{ company_name }}</p>
    <p><strong>Credit Agreement Dated:</strong> {{ credit_agreement_date }}</p>
    <p><strong>Administrative Agent:</strong> Ironshore Capital Partners Fund Management LLC</p>
    <p><strong>Test Period:</strong> {{ quarter }} (Quarter Ended {{ quarter_end_date }})</p>
    <p><strong>Delivery Date:</strong> {{ delivery_date }}</p>
</div>

<p>The undersigned, {{ cfo_name }}, Chief Financial Officer of {{ company_name }} (the "Borrower"),
hereby certifies, pursuant to Section 6.2 of the Credit Agreement, that as of {{ quarter_end_date }}:</p>

<p><strong>1.</strong> The financial statements delivered herewith fairly present in all material respects the
financial condition of the Borrower as of such date.</p>

<p><strong>2.</strong> The financial covenant calculations set forth below are true and correct as of the last
day of the fiscal quarter ended {{ quarter_end_date }}.</p>

<h2>EBITDA Reconciliation</h2>
<table>
    <thead>
        <tr><th style="width:60%">($M)</th><th class="right">Amount</th></tr>
    </thead>
    <tbody>
        <tr><td>Net Income (LTM)</td><td class="right">{{ net_income }}</td></tr>
        <tr><td>&nbsp;&nbsp;Add: Interest Expense</td><td class="right">{{ interest }}</td></tr>
        <tr><td>&nbsp;&nbsp;Add: Income Tax Provision</td><td class="right">{{ taxes }}</td></tr>
        <tr><td>&nbsp;&nbsp;Add: Depreciation & Amortization</td><td class="right">{{ da }}</td></tr>
        {% for adj in adjustments %}
        <tr><td>&nbsp;&nbsp;Add: {{ adj.name }}</td><td class="right">{{ adj.amount }}</td></tr>
        {% endfor %}
        <tr style="border-top: 2px solid #1a3a5c;">
            <td><strong>Adjusted EBITDA (LTM)</strong></td>
            <td class="right"><strong>{{ ebitda_ltm }}</strong></td>
        </tr>
    </tbody>
</table>

<h2>Debt Summary</h2>
<table>
    <thead>
        <tr><th style="width:60%">($M)</th><th class="right">Amount</th></tr>
    </thead>
    <tbody>
        <tr><td>Term Loan Outstanding</td><td class="right">{{ term_loan }}</td></tr>
        <tr><td>Revolving Credit Facility Drawn</td><td class="right">{{ revolver_drawn }}</td></tr>
        <tr><td>Other Indebtedness</td><td class="right">{{ other_debt }}</td></tr>
        <tr style="border-top: 2px solid #1a3a5c;">
            <td><strong>Total Funded Debt</strong></td>
            <td class="right"><strong>{{ total_debt }}</strong></td>
        </tr>
        <tr><td>Less: Unrestricted Cash</td><td class="right">({{ cash }})</td></tr>
        <tr style="border-top: 1px solid #999;">
            <td><strong>Net Debt</strong></td>
            <td class="right"><strong>{{ net_debt }}</strong></td>
        </tr>
    </tbody>
</table>

<h2>Financial Covenant Compliance</h2>
<table>
    <thead>
        <tr>
            <th>Covenant</th>
            <th class="center">Type</th>
            <th class="right">Required</th>
            <th class="right">Actual</th>
            <th class="right">Headroom</th>
            <th class="center">Status</th>
        </tr>
    </thead>
    <tbody>
        {% for cov in covenants %}
        <tr class="{{ 'highlight' if cov.status == 'Breach' else '' }}">
            <td>{{ cov.name }}</td>
            <td class="center">{{ cov.direction }}</td>
            <td class="right">{{ cov.threshold }}</td>
            <td class="right">{{ cov.tested }}</td>
            <td class="right">{{ cov.headroom }}</td>
            <td class="center {{ 'breach' if cov.status == 'Breach' else 'pass' }}">{{ cov.status }}</td>
        </tr>
        {% endfor %}
    </tbody>
</table>

{% if has_breach %}
<h2>Covenant Breach Notice</h2>
<p>As shown above, the Borrower is not in compliance with the following financial covenant(s) as of the
test date. The Borrower acknowledges such non-compliance and provides the following context:</p>
{% for note in breach_notes %}
<p><strong>{{ note.covenant }}:</strong> {{ note.text }}</p>
{% endfor %}
{% if cure_available %}
<p><strong>Equity Cure Right:</strong> Pursuant to {{ cure_reference }} of the Credit Agreement,
the Borrower (or the Sponsor on behalf of the Borrower) may exercise its equity cure right within
ten (10) business days of the delivery of this certificate. {{ cure_detail }}</p>
{% endif %}
{% endif %}

<h2>Step-Down Schedule</h2>
<table>
    <thead>
        <tr><th>Covenant</th><th class="right">Current</th><th class="right">Next Step</th><th>Effective Date</th></tr>
    </thead>
    <tbody>
        {% for sd in step_downs %}
        <tr>
            <td>{{ sd.name }}</td>
            <td class="right">{{ sd.current }}</td>
            <td class="right">{{ sd.next_level }}</td>
            <td>{{ sd.effective }}</td>
        </tr>
        {% endfor %}
    </tbody>
</table>

<p><strong>3.</strong> {% if not has_breach %}No Event of Default or Default has occurred and is continuing as of the
date hereof.{% else %}Except as described above, no other Event of Default or Default has occurred and is
continuing as of the date hereof.{% endif %}</p>

<div style="margin-top: 40pt;">
    <p>IN WITNESS WHEREOF, the undersigned has executed this Certificate as of the date first written above.</p>
    <div style="margin-top: 30pt;">
        <div class="signature-line">
            <strong>{{ cfo_name }}</strong><br/>
            Chief Financial Officer<br/>
            {{ company_name }}
        </div>
    </div>
</div>

</body>
</html>
""")


def gen_compliance_certificates():
    """Generate 56 compliance certificate PDFs."""
    out_dir = os.path.join(DOCS_DIR, "compliance_certificates")
    os.makedirs(out_dir, exist_ok=True)
    count = 0

    for _, co in COMPANIES.iterrows():
        cid = co["company_id"]
        cname = co["company_name"]

        for q in RECENT_QUARTERS:
            kpi = KPIS[(KPIS["company_id"] == cid) & (KPIS["quarter"] == q)]
            cov_rows = COVENANTS[(COVENANTS["company_id"] == cid) & (COVENANTS["quarter"] == q)]
            if kpi.empty:
                continue
            k = kpi.iloc[0]

            # EBITDA reconciliation adjustments
            adjustments = []
            adj_total = 0
            if cid == "PC-002" and q == "Q1 2026":
                adjustments.append({"name": "One-Time Infrastructure Maintenance", "amount": "$2.1M"})
                adj_total = 2.1
            if random.random() < 0.3:
                amt = round(random.uniform(0.3, 1.5), 1)
                adjustments.append({"name": "Non-Recurring Professional Fees", "amount": f"${amt}M"})
                adj_total += amt
            if random.random() < 0.2:
                amt = round(random.uniform(0.2, 0.8), 1)
                adjustments.append({"name": "Acquisition-Related Costs", "amount": f"${amt}M"})
                adj_total += amt

            da = round(k["revenue_ltm"] * random.uniform(0.03, 0.07), 2)
            tax = round(k["ebitda_ltm"] * 0.24, 2)
            net_income = round(k["ebitda_ltm"] - k["interest_expense_ltm"] - tax - da, 2)

            # Build covenant table
            covenants = []
            has_breach = False
            breach_notes = []
            cure_available = False
            cure_reference = ""
            cure_detail = ""

            for _, cv in cov_rows.iterrows():
                status = cv["compliance_status"]
                if status == "Breach":
                    has_breach = True
                    breach_notes.append({
                        "covenant": cv["covenant_name"],
                        "text": cv["notes"] if cv["notes"] else f"Tested value of {fmt_multiple(cv['tested_value'])} {'exceeds' if cv['covenant_direction'] == 'max' else 'is below'} the required threshold of {fmt_multiple(cv['threshold'])}."
                    })
                    if cv["cure_right_available"]:
                        cure_available = True
                        cure_reference = cv["cure_right_reference"]
                        if cid == "PC-002":
                            cure_detail = "When adjusted for the one-time maintenance event, normalized Interest Coverage would be approximately 2.80x, providing headroom of 1.10x above the threshold."
                        else:
                            cure_detail = "The Sponsor intends to evaluate exercise of this right within the permitted cure period."

                covenants.append({
                    "name": cv["covenant_name"],
                    "direction": "Maximum" if cv["covenant_direction"] == "max" else "Minimum",
                    "threshold": fmt_multiple(cv["threshold"]),
                    "tested": fmt_multiple(cv["tested_value"]),
                    "headroom": fmt_multiple(abs(cv["headroom"])),
                    "status": status,
                })

            # Step-downs
            lev_threshold = cov_rows[cov_rows["covenant_name"] == "Maximum Total Leverage"]
            step_downs = []
            if not lev_threshold.empty:
                curr_thresh = lev_threshold.iloc[0]["threshold"]
                step_downs.append({
                    "name": "Maximum Total Leverage",
                    "current": fmt_multiple(curr_thresh),
                    "next_level": fmt_multiple(curr_thresh - 0.25),
                    "effective": "Q4 2026",
                })

            revolver = k["revolver_drawn"]
            term_loan = round(k["total_debt"] - revolver, 2)
            other_debt = round(k["total_debt"] * random.uniform(0.01, 0.04), 2)
            qed = quarter_end(q)

            ctx = {
                "css": SHARED_CSS,
                "company_name": cname,
                "quarter": q,
                "quarter_end_date": qed.strftime("%B %d, %Y"),
                "credit_agreement_date": co["entry_date"].strftime("%B %d, %Y") if hasattr(co["entry_date"], "strftime") else str(co["entry_date"]),
                "delivery_date": (qed + timedelta(days=random.randint(20, 35))).strftime("%B %d, %Y"),
                "cfo_name": CFO_NAMES[cid],
                "net_income": fmt_money(net_income),
                "interest": fmt_money(k["interest_expense_ltm"]),
                "taxes": fmt_money(tax),
                "da": fmt_money(da),
                "adjustments": adjustments,
                "ebitda_ltm": fmt_money(k["ebitda_ltm"]),
                "term_loan": fmt_money(term_loan),
                "revolver_drawn": fmt_money(revolver),
                "other_debt": fmt_money(other_debt),
                "total_debt": fmt_money(k["total_debt"]),
                "cash": fmt_money(k["cash"]),
                "net_debt": fmt_money(k["net_debt"]),
                "covenants": covenants,
                "has_breach": has_breach,
                "breach_notes": breach_notes,
                "cure_available": cure_available,
                "cure_reference": cure_reference,
                "cure_detail": cure_detail,
                "step_downs": step_downs,
            }

            html = COMPLIANCE_CERT_TEMPLATE.render(**ctx)
            fn = f"{cname.replace(' ', '_')}_compliance_cert_{q.replace(' ', '_')}.pdf"
            render_pdf(html, os.path.join(out_dir, fn))
            count += 1

    print(f"  -> Compliance Certificates: {count} PDFs generated")
    return count


# =============================================================================
# 3. MANAGEMENT LETTERS
# =============================================================================
MGMT_LETTER_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head><style>{{ css }}
    .narrative { text-align: justify; }
</style></head>
<body>
<div class="logo-text">{{ company_name }}</div>
<h1>Quarterly Management Letter</h1>
<div class="header-block">
    <p><strong>To:</strong> Ironshore Capital Partners — Board of Directors</p>
    <p><strong>From:</strong> {{ ceo_name }}, Chief Executive Officer</p>
    <p><strong>CC:</strong> {{ cfo_name }}, Chief Financial Officer</p>
    <p><strong>Date:</strong> {{ report_date }}</p>
    <p><strong>Re:</strong> {{ quarter }} Operating Update — {{ company_name }}</p>
</div>

<h2>Executive Summary</h2>
<div class="narrative">
{{ executive_summary }}
</div>

<h2>Financial Performance</h2>
<div class="narrative">
{{ financial_commentary }}
</div>

<table>
    <thead>
        <tr><th>Key Metric</th><th class="right">{{ quarter }}</th><th class="right">Prior Quarter</th><th class="right">YoY Growth</th></tr>
    </thead>
    <tbody>
        <tr><td>Revenue (LTM)</td><td class="right">{{ revenue_ltm }}</td><td class="right">{{ prev_revenue_ltm }}</td><td class="right">{{ rev_growth_yoy }}</td></tr>
        <tr><td>Adjusted EBITDA (LTM)</td><td class="right">{{ ebitda_ltm }}</td><td class="right">{{ prev_ebitda_ltm }}</td><td class="right">—</td></tr>
        <tr><td>EBITDA Margin</td><td class="right">{{ ebitda_margin }}</td><td class="right">{{ prev_ebitda_margin }}</td><td class="right">{{ margin_chg_bps }}bps</td></tr>
        <tr><td>Total Leverage</td><td class="right">{{ leverage }}</td><td class="right">{{ prev_leverage }}</td><td class="right">—</td></tr>
        <tr><td>Free Cash Flow (LTM)</td><td class="right">{{ fcf }}</td><td class="right">{{ prev_fcf }}</td><td class="right">—</td></tr>
    </tbody>
</table>

<h2>Operational Highlights</h2>
<div class="narrative">
{{ operational_highlights }}
</div>

<h2>Risks & Challenges</h2>
<div class="narrative">
{{ risks_challenges }}
</div>

<h2>Forward Outlook</h2>
<div class="narrative">
{{ forward_outlook }}
</div>

{% if special_items %}
<h2>Special Items & One-Time Events</h2>
<div class="narrative">
{{ special_items }}
</div>
{% endif %}

<div style="margin-top: 40pt;">
    <p>We remain committed to executing on our strategic plan and welcome any questions from the Board.</p>
    <div style="margin-top: 20pt;">
        <p>Respectfully submitted,</p>
        <div class="signature-line">
            <strong>{{ ceo_name }}</strong><br/>
            Chief Executive Officer<br/>
            {{ company_name }}
        </div>
    </div>
</div>

</body>
</html>
""")

# Narrative generation helpers per scenario
def _team_industrial_narrative(q, k, pk):
    if q == "Q1 2026":
        exec_summary = "<p>Trident Industrial Services delivered another quarter of top-line growth, with LTM revenue increasing to {} driven by strong demand across refinery turnaround and inspection services. However, EBITDA margins continued their compressing trend, declining {} basis points quarter-over-quarter as labor costs in the Gulf Coast market and pricing pressure from integrated service competitors weighed on profitability.</p><p>Customer concentration remains a focus area for the management team. Our top two refinery customers currently represent approximately 62% of total revenue, and we are actively working to diversify the revenue base through international expansion and new industrial verticals.</p>".format(fmt_money(k["revenue_ltm"]), abs(int(k["ebitda_margin_change_qoq_bps"])))
        fin_commentary = "<p>Revenue growth of {:.1f}% year-over-year reflects continued strength in our IHT (Inspection and Heat Treating) segment and steady MS (Mechanical Services) volumes. Quarterly revenue reached {}, representing the eighth consecutive quarter of growth.</p><p>EBITDA margins compressed to {}, reflecting higher field labor costs and unfavorable turnaround project mix. The ABL facility was amended in Q4 2025 with Eclipse Business Capital and J.F. Lehman to extend maturity and provide additional flexibility.</p><p>Leverage increased by approximately 0.5x this quarter to {} as we drew on the revolver to fund working capital build ahead of spring turnaround season.</p>".format(k["revenue_growth_yoy"]*100, fmt_money(k["revenue_qtr"]), fmt_pct(k["ebitda_margin"]), fmt_multiple(k["total_debt_ebitda"]))
        ops = "<p>Headcount stands at {:,} FTEs across 15+ countries. We completed 47 turnaround projects during the quarter. Safety metrics improved with a TRIR of 0.42, well below industry average. Our Cincinnati lab inspection and testing facility achieved record utilization.</p><p>We successfully onboarded three new refinery customers in the Permian Basin, representing an estimated $12M in annual revenue once fully ramped.</p>".format(k["headcount"])
        risks = "<p><strong>Customer Concentration:</strong> Our top two refinery customers represent 62% of revenue. Loss or significant reduction of either relationship would materially impact financial performance. Mitigation: Active pipeline of Gulf Coast, Mid-Continent, and international prospects.</p><p><strong>Margin Compression:</strong> EBITDA margin of 6.4% remains well below historical levels. Field labor cost inflation of 8-10% has not been fully passed through to customers on existing MSAs.</p>"
        outlook = "<p>We expect revenue growth to moderate to 3-5% in the coming quarters as we lap tougher comparisons. Margin recovery to the 8-9% range is the primary management focus — pricing actions and the Cincinnati lab ramp should drive improvement in H2 2026. Leverage should trend back toward 3.5x by Q4 2026 as spring turnaround receivables convert to cash.</p>"
        special = ""
    else:
        exec_summary = "<p>Trident Industrial Services continued to execute on its turnaround strategy with revenue increasing to {}. Demand from refinery and petrochemical customers remains robust, supported by aging infrastructure and deferred maintenance backlogs.</p>".format(fmt_money(k["revenue_ltm"]))
        fin_commentary = "<p>LTM revenue of {} represents {:.1f}% year-over-year growth. EBITDA of {} produced margins of {}, which management is working to improve through pricing actions and operational efficiency. Leverage of {} reflects the ongoing ABL facility.</p>".format(fmt_money(k["revenue_ltm"]), k["revenue_growth_yoy"]*100, fmt_money(k["ebitda_ltm"]), fmt_pct(k["ebitda_margin"]), fmt_multiple(k["total_debt_ebitda"]))
        ops = "<p>Operations continue across 15+ countries with {:,} FTEs. We continue to invest in our inspection technology capabilities and lab services, which carry higher margins than field services.</p>".format(k["headcount"])
        risks = "<p>Key risks include customer concentration (top 2 at ~60% of revenue), field labor cost inflation, and the cyclicality of refinery turnaround schedules. We are actively mitigating each through diversification, pricing actions, and multi-year MSA structures.</p>"
        outlook = "<p>Outlook remains constructive. Aging refinery infrastructure and regulatory inspection mandates provide a durable demand backdrop. Management is focused on margin recovery and disciplined capital allocation.</p>"
        special = ""
    return exec_summary, fin_commentary, ops, risks, outlook, special

def _titan_aerospace_narrative(q, k, pk):
    if q == "Q1 2026":
        exec_summary = "<p>Titan Aerospace Systems experienced a challenging quarter due to the lingering impact of deferred commercial aviation MRO volumes and an $8.5M non-recurring maintenance and facility remediation charge at our Palm Beach Gardens turbine airfoil repair facility. The one-time expenditure reduced LTM Adjusted EBITDA coverage below the 2.5x minimum Interest Coverage covenant threshold.</p><p>Management believes this is a non-recurring event analogous to our experience during the COVID-driven MRO collapse. Excluding the one-time charge, normalized Interest Coverage would be approximately 2.80x, well above the covenant threshold. The asset sale cure provision under Section 7.4 of the Credit Agreement is available if needed.</p>"
        fin_commentary = "<p>Revenue of {} grew {:.1f}% year-over-year, driven by recovery in commercial engine shop visits and strong military turbine repair demand. However, the one-time $8.5M facility charge depressed EBITDA to {} and compressed margins to {}.</p><p>The interest coverage ratio declined to {} against the 2.5x covenant minimum. This mirrors the dynamics we navigated in 2020 when Moody's downgraded the parent company to Caa3 during the COVID aviation crisis. We expect normalization in Q2 2026 as the charge does not recur. The asset sale cure provision (Section 7.4) provides an additional backstop.</p>".format(fmt_money(k["revenue_ltm"]), k["revenue_growth_yoy"]*100, fmt_money(k["ebitda_ltm"]), fmt_pct(k["ebitda_margin"]), fmt_multiple(k["interest_coverage"]))
        ops = "<p>Despite the facility charge, operational throughput across our global MRO network remains strong. Backlog stands at approximately $180M in turbine airfoil repair orders. Our proprietary LifeX repair technology continues to gain adoption with major engine OEMs, extending component life by 30-50% versus traditional methods.</p><p>Headcount of {:,} FTEs across global facilities. We completed 2,400 turbine airfoil repairs during the quarter. Military program volumes remain at record levels driven by F135 sustainment contracts.</p>".format(k["headcount"])
        risks = "<p><strong>Covenant Compliance:</strong> Interest Coverage of {} is below the 2.5x minimum. The one-time facility remediation charge ($8.5M) is the primary driver. Excluding this charge, normalized coverage would be ~2.80x. The asset sale cure right under Section 7.4 permits a partial divestiture to restore compliance — similar to the parent company's $1.3B Precoat Metals divestiture in 2022 that reduced consolidated debt by ~$1B.</p><p><strong>Commercial Aviation Cyclicality:</strong> While engine shop visit volumes have recovered to 85% of 2019 levels, a macroeconomic slowdown could defer airline maintenance spending.</p>"
        outlook = "<p>We expect Q2 2026 EBITDA to normalize to the $76-80M LTM range, restoring Interest Coverage above 2.7x. The aerospace MRO market is forecast to grow 4-6% annually through 2030. Our installed base of proprietary LifeX repairs creates a recurring revenue stream as components come back for scheduled maintenance.</p>"
        special = "<p>The one-time facility remediation charge of $8.5M at our Palm Beach Gardens facility included: environmental containment system upgrade ($4.2M), thermal spray booth replacement ($2.8M), and production downtime costs ($1.5M). The remediation was triggered by a regulatory inspection finding that identified containment deficiencies in our HVOF (High Velocity Oxy-Fuel) coating line. All remediation work was completed in Q1 and the line has been restored to full production.</p>"
    else:
        exec_summary = "<p>Titan Aerospace Systems delivered solid results for {}, with revenue of {} and EBITDA of {}. The aerospace MRO sector continues to recover as commercial engine shop visit volumes increase.</p>".format(q, fmt_money(k["revenue_ltm"]), fmt_money(k["ebitda_ltm"]))
        fin_commentary = "<p>Revenue growth of {:.1f}% year-over-year reflects recovery in commercial aviation MRO and strong military turbine repair demand. EBITDA margins of {} are in line with our target range. Interest Coverage of {} provides adequate cushion above the 2.5x covenant threshold.</p>".format(k["revenue_growth_yoy"]*100, fmt_pct(k["ebitda_margin"]), fmt_multiple(k["interest_coverage"]))
        ops = "<p>Turbine airfoil repair throughput remains healthy. LifeX technology adoption continues to expand. Crew utilization averaged 88% during the quarter across global facilities.</p>"
        risks = "<p>Key risks include commercial aviation cyclicality, OEM pricing pressure on aftermarket repairs, and supply chain constraints for specialty coating materials. We actively manage these through long-term contracts and strategic inventory positioning.</p>"
        outlook = "<p>We remain confident in our growth trajectory, supported by the structural tailwinds in aerospace MRO: aging engine fleets, deferred maintenance from the COVID era, and growing military sustainment budgets.</p>"
        special = ""
    return exec_summary, fin_commentary, ops, risks, outlook, special

def _lumos_narrative(q, k, pk):
    if q == "Q1 2026":
        exec_summary = "<p>Crestline Fiber Networks delivered strong revenue and EBITDA growth in Q1 2026, with LTM revenue of {} representing {:.1f}% year-over-year growth. EBITDA margins expanded to {} as our fiber-to-the-premise subscriber base continues to scale efficiently across the Mid-Atlantic region.</p><p>In January 2026, we closed a new $45M securitization tranche backed by our fiber network assets to fund accelerated FTTH buildout in underserved Virginia and North Carolina communities. While we are confident in the long-term subscriber economics, the additional debt service has temporarily compressed our Debt Service Coverage Ratio to {}, below the 1.10x DSCR minimum. EBITDA growth of approximately 8% was more than offset by the step-up in scheduled principal and interest payments on the securitized debt.</p>".format(fmt_money(k["revenue_ltm"]), k["revenue_growth_yoy"]*100, fmt_pct(k["ebitda_margin"]), fmt_multiple(k["dscr"]))
        fin_commentary = "<p>Revenue continues to benefit from strong fiber broadband demand, with FTTH subscriber penetration reaching 38% of homes passed (up from 32% a year ago). Business segment revenue comprises 66% of total, with IT Services & Hardware at 36% of net operating revenue.</p><p>The new securitization tranche increased total debt to {} and total leverage to {}. While elevated, we expect leverage to begin declining in Q3 2026 as newly passed homes reach target penetration rates (40%+ at 12-month maturity).</p><p>The DSCR decline from ~1.45x to {} is driven entirely by the step-up in ABS debt service. Operating cash flow of {} actually increased quarter-over-quarter.</p>".format(fmt_money(k["total_debt"]), fmt_multiple(k["total_debt_ebitda"]), fmt_multiple(k["dscr"]), fmt_money(k["operating_cash_flow"]))
        ops = "<p>Fiber network now spans 5,200+ route miles across Virginia and North Carolina. We passed 12,000 additional homes in Q1, bringing total homes passed to approximately 210,000. Take rates on cohorts >12 months old average 42%.</p><p>Headcount of {:,} FTEs includes 85 new fiber construction and installation technicians hired in Q1 to support accelerated buildout following the Segra separation and EQT's dedicated growth capital commitment.</p>".format(k["headcount"])
        risks = "<p><strong>Debt Service Coverage:</strong> The DSCR of {} is below our 1.10x covenant minimum. We expect this to be temporary as newly passed homes ramp to stabilized take rates. The equity cure right under Section 7.4 is available as a backstop.</p><p><strong>Construction Execution:</strong> Accelerated fiber buildout in rural markets carries permitting and construction execution risk. Delays could extend the period of compressed debt service coverage.</p>".format(fmt_multiple(k["dscr"]))
        outlook = "<p>We expect to return to DSCR compliance by Q3 2026 as Q1/Q2 2025 build cohorts reach stabilized penetration. The fiber broadband market is supported by BEAD program funding and strong consumer demand for gigabit connectivity. EQT Infrastructure remains committed to the long-term buildout thesis.</p>"
        special = "<p>The $45M incremental securitization was structured as an add-on to our existing fiber ABS facility. Weighted average coupon of 5.93% across the combined notes. Proceeds are dedicated to FTTH construction: outside plant build ($28M), CPE and electronics ($9M), and construction working capital ($8M). The notes are secured by fiber network assets in our Virginia and North Carolina service territories.</p>"
    else:
        exec_summary = "<p>Crestline Fiber Networks continued its strong growth trajectory in {}, with revenue of {} and EBITDA of {}. Our fiber-to-the-premise broadband platform continues to gain subscribers across the Mid-Atlantic region.</p>".format(q, fmt_money(k["revenue_ltm"]), fmt_money(k["ebitda_ltm"]))
        fin_commentary = "<p>Revenue growth of {:.1f}% year-over-year reflects strong fiber subscriber additions and improving take rates on maturing build cohorts. EBITDA margins of {} continue to expand as we achieve operating leverage on the fiber network. DSCR of {} provides comfortable coverage of debt service obligations.</p>".format(k["revenue_growth_yoy"]*100, fmt_pct(k["ebitda_margin"]), fmt_multiple(k["dscr"]))
        ops = "<p>Subscriber growth remains on plan. We passed {} additional homes during the quarter. Take rates on mature cohorts exceed 40%. Network reliability at 99.97% uptime.</p>".format(random.randint(8000, 15000))
        risks = "<p>Key risks include construction cost inflation, competitive overbuild from cable incumbents, and permitting delays in rural markets. We actively manage these through multi-year vendor contracts and strong municipal relationships.</p>"
        outlook = "<p>Demand visibility remains strong. EQT Infrastructure's backing provides committed capital for our multi-year fiber buildout plan. We continue to target 15-20% annual homes-passed growth through 2028.</p>"
        special = ""
    return exec_summary, fin_commentary, ops, risks, outlook, special

def _shoals_narrative(q, k, pk):
    exec_summary = "<p>Solaris Energy Components delivered another outstanding quarter, with LTM revenue of {} representing {:.1f}% year-over-year growth. EBITDA of {} produced margins of {}, reflecting strong operating leverage in our proprietary electrical balance of systems (EBOS) manufacturing platform.</p><p>The company continues to track ahead of its original underwriting case, with current EBITDA at {:.0f}% of entry. Leverage has declined to {} as strong free cash flow generation drives organic deleveraging. Our proprietary Big Lead Assembly (BLA) system continues to gain market share in utility-scale solar and battery storage projects. We remain on track for the targeted 2027 exit.</p>".format(fmt_money(k["revenue_ltm"]), k["revenue_growth_yoy"]*100, fmt_money(k["ebitda_ltm"]), fmt_pct(k["ebitda_margin"]), k["ebitda_vs_underwriting_pct"]*100, fmt_multiple(k["total_debt_ebitda"]))
    fin_commentary = "<p>Revenue growth was driven by (i) continued adoption of our proprietary BLA (combine-as-you-go) system solutions, (ii) expansion into battery energy storage EBOS components, and (iii) early traction in EV charging infrastructure interconnection.</p><p>Free cash flow of {} was used primarily for organic deleveraging. Interest coverage of {} and DSCR of {} remain well above covenant thresholds, providing ample financial flexibility. EBITDA margins of ~35% reflect the shift from commodity components to proprietary system solutions.</p>".format(fmt_money(k["free_cash_flow"]), fmt_multiple(k["interest_coverage"]), fmt_multiple(k["dscr"]))
    ops = "<p>Key operational highlights for {}:</p><ul><li>BLA system backlog of $120M (2.5x+ book-to-bill)</li><li>Manufacturing capacity expanded at Portland, TN and Muscle Solaris, TN facilities</li><li>Headcount of {:,} FTEs; key engineering and manufacturing positions filled</li><li>Patent portfolio expanded to 15+ patents covering BLA and inline fuse technologies</li></ul>".format(q, k["headcount"])
    risks = "<p>Risks are well-managed: (i) copper and aluminum supply secured through 2027 via long-term vendor agreements, (ii) customer concentration is low at {:.0f}% for top customer across diversified EPC and utility base, and (iii) IRA manufacturing credits provide additional margin support for domestic production.</p>".format(k["top_customer_concentration_pct"]*100)
    outlook = "<p>We expect continued strong performance through 2026 with revenue growth of 10-15% and margin expansion of 50-100bps. The IPO exit path remains on track, with Oaktree evaluating timing for a potential public offering. Current trajectory suggests an exit valuation of 15-20x EBITDA.</p>"
    special = ""
    return exec_summary, fin_commentary, ops, risks, outlook, special

def _generic_narrative(q, k, pk, co):
    cname = co["company_name"]
    sector = co["sector"]
    exec_summary = "<p>{} delivered solid results for {}, with LTM revenue of {} and Adjusted EBITDA of {}. The company continues to benefit from favorable demand trends in the {} sector. EBITDA margins of {} are in line with management expectations, and leverage of {} reflects ongoing debt reduction from free cash flow generation.</p>".format(cname, q, fmt_money(k["revenue_ltm"]), fmt_money(k["ebitda_ltm"]), sector.lower(), fmt_pct(k["ebitda_margin"]), fmt_multiple(k["total_debt_ebitda"]))
    fin_commentary = "<p>Revenue growth of {:.1f}% year-over-year was driven by a combination of organic volume growth and modest pricing gains. EBITDA margins of {} reflect {} basis points of change versus the prior quarter, driven by mix effects and operating leverage. Free cash flow of {} supported continued deleveraging.</p>".format(k["revenue_growth_yoy"]*100, fmt_pct(k["ebitda_margin"]), k["ebitda_margin_change_qoq_bps"], fmt_money(k["free_cash_flow"]))
    ops = "<p>Operations performed well during the quarter. Headcount stands at {:,} FTEs. Key initiatives include ongoing investments in operational efficiency, customer diversification, and talent development. Capacity utilization averaged {}% across all facilities.</p>".format(k["headcount"], random.randint(78, 93))
    risks = "<p>Key risks include macroeconomic uncertainty, labor market tightness, and competitive dynamics in our core markets. Management continues to monitor these factors closely and has mitigation strategies in place for each major risk category.</p>"
    outlook = "<p>Outlook for the next 12 months remains constructive. We expect revenue growth to continue in the mid-single digit range, supported by favorable secular trends in {} and our strong competitive positioning. Management is focused on margin improvement and working capital optimization to drive continued free cash flow generation.</p>".format(sector.lower())
    special = ""
    return exec_summary, fin_commentary, ops, risks, outlook, special


def gen_management_letters():
    """Generate 56 management letter PDFs."""
    out_dir = os.path.join(DOCS_DIR, "management_letters")
    os.makedirs(out_dir, exist_ok=True)
    count = 0

    for _, co in COMPANIES.iterrows():
        cid = co["company_id"]
        cname = co["company_name"]

        for q in RECENT_QUARTERS:
            kpi = KPIS[(KPIS["company_id"] == cid) & (KPIS["quarter"] == q)]
            if kpi.empty:
                continue
            k = kpi.iloc[0]

            # Previous quarter
            all_q = ["Q2 2024", "Q3 2024", "Q4 2024", "Q1 2025"] + RECENT_QUARTERS
            q_idx = all_q.index(q)
            prev_q = all_q[q_idx - 1] if q_idx > 0 else q
            prev_kpi = KPIS[(KPIS["company_id"] == cid) & (KPIS["quarter"] == prev_q)]
            pk = prev_kpi.iloc[0] if not prev_kpi.empty else k

            # Scenario-specific narratives
            if cid == "PC-001":
                es, fc, ops, risks, outlook, special = _titan_aerospace_narrative(q, k, pk)
            elif cid == "PC-002":
                es, fc, ops, risks, outlook, special = _team_industrial_narrative(q, k, pk)
            elif cid == "PC-003":
                es, fc, ops, risks, outlook, special = _lumos_narrative(q, k, pk)
            elif cid == "PC-004":
                es, fc, ops, risks, outlook, special = _shoals_narrative(q, k, pk)
            else:
                es, fc, ops, risks, outlook, special = _generic_narrative(q, k, pk, co)

            qed = quarter_end(q)
            ctx = {
                "css": SHARED_CSS,
                "company_name": cname,
                "quarter": q,
                "ceo_name": CEO_NAMES[cid],
                "cfo_name": CFO_NAMES[cid],
                "report_date": (qed + timedelta(days=random.randint(18, 35))).strftime("%B %d, %Y"),
                "executive_summary": es,
                "financial_commentary": fc,
                "revenue_ltm": fmt_money(k["revenue_ltm"]),
                "prev_revenue_ltm": fmt_money(pk["revenue_ltm"]),
                "rev_growth_yoy": fmt_pct(k["revenue_growth_yoy"]),
                "ebitda_ltm": fmt_money(k["ebitda_ltm"]),
                "prev_ebitda_ltm": fmt_money(pk["ebitda_ltm"]),
                "ebitda_margin": fmt_pct(k["ebitda_margin"]),
                "prev_ebitda_margin": fmt_pct(pk["ebitda_margin"]),
                "margin_chg_bps": k["ebitda_margin_change_qoq_bps"],
                "leverage": fmt_multiple(k["total_debt_ebitda"]),
                "prev_leverage": fmt_multiple(pk["total_debt_ebitda"]),
                "fcf": fmt_money(k["free_cash_flow"]),
                "prev_fcf": fmt_money(pk["free_cash_flow"]),
                "operational_highlights": ops,
                "risks_challenges": risks,
                "forward_outlook": outlook,
                "special_items": special if special else None,
            }

            html = MGMT_LETTER_TEMPLATE.render(**ctx)
            fn = f"{cname.replace(' ', '_')}_mgmt_letter_{q.replace(' ', '_')}.pdf"
            render_pdf(html, os.path.join(out_dir, fn))
            count += 1

    print(f"  -> Management Letters: {count} PDFs generated")
    return count


# =============================================================================
# 4. CREDIT AGREEMENTS (14 PDFs)
# =============================================================================
CREDIT_AGREEMENT_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head><style>{{ css }}
    .legal { font-size: 9.5pt; text-align: justify; line-height: 1.6; }
    .section-num { font-weight: bold; margin-right: 6pt; }
    .definition { margin-left: 24pt; margin-bottom: 6pt; }
    .sub-item { margin-left: 36pt; }
</style></head>
<body>
<h1 style="font-size: 14pt; text-align: center; border-bottom: none;">CREDIT AGREEMENT</h1>
<p style="text-align: center; font-size: 10pt; margin-bottom: 24pt;">
    Dated as of {{ agreement_date }}<br/>
    among<br/>
    <strong>{{ company_name }}</strong>, as Borrower<br/>
    <strong>Ironshore Capital Partners Fund Management LLC</strong>, as Administrative Agent<br/>
    and<br/>
    The Lenders party hereto
</p>

<div class="header-block">
    <p><strong>Facility:</strong> {{ facility_description }}</p>
    <p><strong>Term Loan:</strong> {{ term_loan_amount }} ({{ term_loan_maturity }})</p>
    <p><strong>Revolving Credit Facility:</strong> {{ revolver_amount }} ({{ revolver_maturity }})</p>
    <p><strong>Interest Rate:</strong> {{ interest_rate }}</p>
</div>

<p style="font-size: 9pt; color: #666;"><em>EXCERPT — The following sections are excerpted from the full Credit Agreement for reference purposes. This is not a complete document.</em></p>

<h2>ARTICLE I — DEFINITIONS</h2>
<div class="legal">

<p><span class="section-num">Section 1.1</span> Defined Terms.</p>

<div class="definition">
<p><strong>"Adjusted EBITDA"</strong> means, for any period, an amount equal to Consolidated Net Income for such period
<em>plus</em>, without duplication and to the extent deducted in calculating Consolidated Net Income for such period:</p>
<div class="sub-item">
<p>(a) Consolidated Interest Expense;</p>
<p>(b) provision for income taxes;</p>
<p>(c) depreciation and amortization expense;</p>
<p>(d) non-cash stock-based compensation expense;</p>
<p>(e) fees, costs and expenses incurred in connection with the Transactions, in an aggregate amount not to exceed ${{ transaction_costs }}M;</p>
<p>(f) restructuring charges and business optimization expenses in an aggregate amount not to exceed {{ restructuring_cap }}% of Consolidated Revenue for any four-quarter period;</p>
{% for addback in permitted_addbacks %}
<p>({{ addback.letter }}) {{ addback.description }};</p>
{% endfor %}
</div>
<p><em>minus</em>, without duplication, non-cash gains increasing Consolidated Net Income for such period.</p>
</div>

<div class="definition">
<p><strong>"Consolidated Net Income"</strong> means, for any period, the net income (or loss) of the Borrower and its
Restricted Subsidiaries on a consolidated basis for such period, determined in accordance with GAAP.</p>
</div>

<div class="definition">
<p><strong>"Total Leverage Ratio"</strong> means, as of any date of determination, the ratio of (a) Total Funded Debt
as of such date <em>to</em> (b) Adjusted EBITDA for the most recently ended Test Period.</p>
</div>

<div class="definition">
<p><strong>"Interest Coverage Ratio"</strong> means, as of any date of determination, the ratio of (a) Adjusted EBITDA
for the most recently ended Test Period <em>to</em> (b) Consolidated Interest Expense for such Test Period.</p>
</div>

<div class="definition">
<p><strong>"Fixed Charge Coverage Ratio"</strong> means, as of any date of determination, the ratio of (a) Operating
Cash Flow (defined as Adjusted EBITDA minus Cash Taxes minus Working Capital Changes) for the most recently ended Test Period
<em>to</em> (b) Total Debt Service (defined as Scheduled Principal Payments plus Consolidated Interest Expense) for such Test Period.</p>
</div>

</div>

<h2>ARTICLE VII — FINANCIAL COVENANTS</h2>
<div class="legal">

<p><span class="section-num">Section 7.1</span> Maximum Total Leverage Ratio. The Borrower shall not permit the Total Leverage
Ratio, as of the last day of any fiscal quarter, to exceed the applicable ratio set forth below:</p>

<table style="width: 60%; margin: 12pt auto;">
    <thead><tr><th>Test Period Ending</th><th class="right">Maximum Ratio</th></tr></thead>
    <tbody>
        {% for sd in leverage_schedule %}
        <tr><td>{{ sd.period }}</td><td class="right">{{ sd.ratio }}</td></tr>
        {% endfor %}
    </tbody>
</table>

<p><span class="section-num">Section 7.2</span> Minimum Interest Coverage Ratio. The Borrower shall not permit the Interest
Coverage Ratio, as of the last day of any fiscal quarter, to be less than <strong>{{ min_ic }}x</strong>.</p>

<p><span class="section-num">Section 7.3</span> Minimum Fixed Charge Coverage Ratio. The Borrower shall not permit the Fixed
Charge Coverage Ratio, as of the last day of any fiscal quarter, to be less than <strong>{{ min_fccr }}x</strong>.</p>

<p><span class="section-num">Section 7.4</span> Equity Cure Right.</p>

<div class="definition">
<p>(a) If, as of the last day of any fiscal quarter (a "Non-Compliance Quarter"), the Borrower fails to comply with any
financial covenant set forth in Sections 7.1, 7.2, or 7.3, the Sponsor (or any direct or indirect parent of the Borrower)
shall have the right (the "Equity Cure Right") to make a cash equity contribution to the Borrower (an "Equity Cure
Contribution") within <strong>ten (10) business days</strong> after the date on which the compliance certificate for such
fiscal quarter is required to be delivered pursuant to Section 6.2.</p>

<p>(b) Upon receipt of an Equity Cure Contribution, the amount of such contribution shall be deemed to increase Adjusted
EBITDA for the applicable Test Period solely for purposes of determining compliance with the financial covenants in
Sections 7.1, 7.2, and 7.3 for such Non-Compliance Quarter.</p>

<p>(c) The Equity Cure Right shall be subject to the following limitations:</p>
<div class="sub-item">
<p>(i) The Equity Cure Right may not be exercised more than <strong>{{ max_cures_total }}</strong> times during the term of this Agreement;</p>
<p>(ii) The Equity Cure Right may not be exercised in more than <strong>{{ max_cures_consecutive }}</strong> consecutive fiscal quarters;</p>
<p>(iii) The minimum Equity Cure Contribution shall be the amount necessary to cause the Borrower to be in compliance
with the applicable financial covenant(s) as of the last day of the Non-Compliance Quarter;</p>
<p>(iv) The proceeds of any Equity Cure Contribution shall be used to prepay the Term Loan or reduce Revolving
Credit Facility borrowings (without a permanent reduction in the Revolving Credit Facility commitment).</p>
</div>
</p>
</div>

</div>

<h2>ARTICLE VIII — EVENTS OF DEFAULT</h2>
<div class="legal">

<p><span class="section-num">Section 8.1</span> Events of Default. Each of the following shall constitute an "Event of Default":</p>

<div class="definition">
<p>(a) <strong>Payment Default.</strong> The Borrower shall fail to pay any principal, interest, or fee when due.</p>
<p>(b) <strong>Covenant Default.</strong> The Borrower shall fail to comply with any financial covenant set forth in Article VII,
and such failure shall continue for a period of ten (10) business days after the earlier of (x) the date on which a
Responsible Officer becomes aware of such failure and (y) the date on which written notice thereof is given by the
Administrative Agent (subject to the Equity Cure Right in Section 7.4).</p>
<p>(c) <strong>Cross-Default.</strong> The Borrower shall default under any other Indebtedness in excess of ${{ cross_default_threshold }}M.</p>
<p>(d) <strong>Material Adverse Change.</strong> A Material Adverse Change shall have occurred.</p>
<p>(e) <strong>Insolvency.</strong> The Borrower shall commence any proceeding under any bankruptcy or insolvency law.</p>
</div>

<p><span class="section-num">Section 8.2</span> Remedies. Upon the occurrence of an Event of Default, the Administrative Agent may,
at the direction of the Required Lenders:</p>
<div class="definition">
<p>(a) declare the outstanding principal, accrued interest, and all other obligations immediately due and payable;</p>
<p>(b) terminate the Revolving Credit Facility commitments; and</p>
<p>(c) exercise any and all remedies available under the Loan Documents or applicable law.</p>
</div>

</div>

<h2>ARTICLE IX — REPORTING REQUIREMENTS</h2>
<div class="legal">

<p><span class="section-num">Section 9.1</span> Financial Reporting. The Borrower shall deliver to the Administrative Agent:</p>
<div class="definition">
<p>(a) within <strong>45 days</strong> after the end of each fiscal quarter, unaudited quarterly financial statements and a compliance certificate;</p>
<p>(b) within <strong>90 days</strong> after the end of each fiscal year, audited annual financial statements; and</p>
<p>(c) within <strong>30 days</strong> after the occurrence of any Event of Default, written notice thereof.</p>
</div>

</div>

<p style="text-align: center; margin-top: 30pt; font-size: 9pt; color: #666;">[Remainder of Credit Agreement omitted]</p>

</body>
</html>
""")


def gen_credit_agreements():
    """Generate 14 credit agreement excerpt PDFs."""
    out_dir = os.path.join(DOCS_DIR, "credit_agreements")
    os.makedirs(out_dir, exist_ok=True)
    count = 0

    for _, co in COMPANIES.iterrows():
        cid = co["company_id"]
        cname = co["company_name"]
        entry_ev = co["entry_ev"]
        entry_lev = co["entry_leverage"]
        entry_ebitda = co["entry_ebitda"]

        total_debt = round(entry_ebitda * entry_lev, 1)
        term_loan = round(total_debt * 0.85, 1)
        revolver = round(total_debt * 0.15, 1)

        # Leverage step-down schedule
        base_lev = round(entry_lev + 0.75, 2)
        schedule = []
        for yr_offset in range(5):
            step = round(base_lev - 0.25 * yr_offset, 2)
            if step < entry_lev - 0.5:
                step = round(entry_lev - 0.5, 2)
            year = co["entry_date"].year + yr_offset if hasattr(co["entry_date"], "year") else 2021 + yr_offset
            for qn in [1, 2, 3, 4]:
                if len(schedule) == 0 or schedule[-1]["ratio"] != f"{step:.2f}x":
                    schedule.append({"period": f"Q{qn} {year} through Q{min(qn+3,4)} {year + (1 if qn > 1 else 0)}", "ratio": f"{step:.2f}x"})
                    break

        # Permitted addbacks
        addbacks = [
            {"letter": "g", "description": "non-recurring costs and expenses related to Permitted Acquisitions, not to exceed $2.0M in any four-quarter period"},
            {"letter": "h", "description": "management fees paid to the Sponsor pursuant to the Management Agreement, not to exceed $1.0M per annum"},
        ]
        if cid in ("PC-002", "PC-007", "PC-010", "PC-012"):
            addbacks.append({"letter": "i", "description": "extraordinary, unusual or non-recurring losses, charges and expenses (including equipment failures, natural disasters, and force majeure events), not to exceed $3.0M in any Test Period"})

        entry_dt = co["entry_date"]
        if hasattr(entry_dt, "strftime"):
            agreement_date = entry_dt.strftime("%B %d, %Y")
        else:
            agreement_date = str(entry_dt)

        ctx = {
            "css": SHARED_CSS,
            "company_name": cname,
            "agreement_date": agreement_date,
            "facility_description": f"Senior Secured Credit Facilities in an aggregate principal amount of ${total_debt:.1f}M",
            "term_loan_amount": f"${term_loan:.1f}M",
            "term_loan_maturity": f"{co['entry_date'].year + 6 if hasattr(co['entry_date'], 'year') else 2027}" if True else "2027",
            "revolver_amount": f"${revolver:.1f}M",
            "revolver_maturity": f"{co['entry_date'].year + 5 if hasattr(co['entry_date'], 'year') else 2026}" if True else "2026",
            "interest_rate": f"SOFR + {random.randint(350, 475)}bps",
            "transaction_costs": round(entry_ev * 0.03, 1),
            "restructuring_cap": random.choice([5, 7.5, 10]),
            "permitted_addbacks": addbacks,
            "leverage_schedule": schedule,
            "min_ic": "2.50",
            "min_fccr": "1.10",
            "max_cures_total": random.choice([3, 4, 5]),
            "max_cures_consecutive": 2,
            "cross_default_threshold": round(total_debt * 0.05, 1),
        }

        html = CREDIT_AGREEMENT_TEMPLATE.render(**ctx)
        fn = f"{cname.replace(' ', '_')}_credit_agreement.pdf"
        render_pdf(html, os.path.join(out_dir, fn))
        count += 1

    print(f"  -> Credit Agreements: {count} PDFs generated")
    return count


# =============================================================================
# 5. INVESTMENT MEMOS (~20 PDFs)
# =============================================================================
INVESTMENT_MEMO_TEMPLATE = Template("""
<!DOCTYPE html>
<html>
<head><style>{{ css }}
    .memo-header { text-align: center; margin-bottom: 24pt; }
    .stamp { display: inline-block; border: 3px solid {{ stamp_color }}; color: {{ stamp_color }}; padding: 4pt 12pt; font-size: 14pt; font-weight: bold; transform: rotate(-5deg); margin-top: 12pt; }
</style></head>
<body>
<div class="memo-header">
    <div class="logo-text">Ironshore Capital Partners</div>
    <h1 style="border-bottom: none;">Investment Committee Memorandum</h1>
    <p><strong>{{ company_name }}</strong></p>
    <p>{{ deal_type }} — {{ sector }}</p>
    <p>Presented: {{ ic_date }}</p>
    <div class="stamp">{{ ic_decision }}</div>
</div>

<div class="header-block">
    <p><strong>Deal Team:</strong> {{ deal_team }}</p>
    <p><strong>Fund:</strong> {{ fund_name }}</p>
    <p><strong>Enterprise Value:</strong> {{ entry_ev }} ({{ ev_ebitda_multiple }} Entry EV/EBITDA)</p>
    <p><strong>Equity Check:</strong> {{ equity_check }}</p>
    <p><strong>Target Hold Period:</strong> {{ hold_period }}</p>
    <p><strong>Target Exit Multiple:</strong> {{ exit_multiple }}</p>
    <p><strong>Target Gross IRR:</strong> {{ target_irr }}</p>
    <p><strong>Target Gross MOIC:</strong> {{ target_moic }}</p>
</div>

<h2>1. Investment Thesis</h2>
{{ investment_thesis }}

<h2>2. Company Overview</h2>
{{ company_overview }}

<h2>3. Market Opportunity</h2>
{{ market_opportunity }}

<h2>4. Financial Summary</h2>
<table>
    <thead>
        <tr><th>Metric</th><th class="right">Entry (Actual)</th><th class="right">Year 3 (Plan)</th><th class="right">Exit (Year 5)</th></tr>
    </thead>
    <tbody>
        <tr><td>Revenue ($M)</td><td class="right">{{ rev_entry }}</td><td class="right">{{ rev_y3 }}</td><td class="right">{{ rev_exit }}</td></tr>
        <tr><td>EBITDA ($M)</td><td class="right">{{ ebitda_entry }}</td><td class="right">{{ ebitda_y3 }}</td><td class="right">{{ ebitda_exit }}</td></tr>
        <tr><td>EBITDA Margin</td><td class="right">{{ margin_entry }}</td><td class="right">{{ margin_y3 }}</td><td class="right">{{ margin_exit }}</td></tr>
        <tr><td>Leverage (Total Debt / EBITDA)</td><td class="right">{{ lev_entry }}</td><td class="right">{{ lev_y3 }}</td><td class="right">{{ lev_exit }}</td></tr>
        <tr><td>Revenue Growth YoY</td><td class="right">—</td><td class="right">{{ growth_y3 }}</td><td class="right">{{ growth_exit }}</td></tr>
    </tbody>
</table>

<h2>5. Value Creation Plan</h2>
{{ value_creation }}

<h2>6. Key Risks & Mitigants</h2>
{{ risks }}

<h2>7. Due Diligence Summary</h2>
{{ due_diligence }}

<h2>8. Investment Committee Recommendation</h2>
{{ ic_recommendation }}

<div style="margin-top: 30pt; border-top: 1px solid #ccc; padding-top: 12pt;">
<p style="font-size: 9pt; color: #666;"><strong>IC Vote:</strong> {{ ic_vote }}<br/>
<strong>Conditions:</strong> {{ ic_conditions }}</p>
</div>

</body>
</html>
""")


def gen_investment_memos():
    """Generate ~20 investment memo PDFs."""
    out_dir = os.path.join(DOCS_DIR, "investment_memos")
    os.makedirs(out_dir, exist_ok=True)
    count = 0

    # Generate memos for scenario companies + select others
    memo_companies = ["PC-001", "PC-002", "PC-003", "PC-004",  # scenarios
                      "PC-005", "PC-006", "PC-007", "PC-008",
                      "PC-009", "PC-010", "PC-011", "PC-012",
                      "PC-013", "PC-014"]
    # Some companies get 2 memos (initial + add-on)
    extra_memo = ["PC-001", "PC-004", "PC-006", "PC-009", "PC-010", "PC-014"]

    for cid in memo_companies:
        co_row = COMPANIES[COMPANIES["company_id"] == cid].iloc[0]
        cname = co_row["company_name"]
        sector = co_row["sector"]
        entry_ev = co_row["entry_ev"]
        entry_ebitda = co_row["entry_ebitda"]
        equity = co_row["equity_invested"]
        fund = co_row["fund_name"]
        entry_lev = co_row["entry_leverage"]
        desc = co_row["description"]

        rev_entry = round(entry_ev * 0.65, 1)
        margin_entry = round(entry_ebitda / rev_entry, 3)
        rev_y3 = round(rev_entry * 1.35, 1)
        ebitda_y3 = round(rev_y3 * (margin_entry + 0.03), 1)
        rev_exit = round(rev_entry * 1.65, 1)
        ebitda_exit = round(rev_exit * (margin_entry + 0.05), 1)
        ev_mult = round(entry_ev / entry_ebitda, 1)
        exit_mult = round(ev_mult + random.uniform(0.5, 2.0), 1)
        target_irr = f"{random.randint(18, 28)}%"
        target_moic = f"{random.uniform(2.2, 3.5):.1f}x"

        # Sector-specific thesis
        if sector == "Electrification":
            thesis = f"<p>{cname} is a leading provider of {desc.lower()}. The investment thesis is centered on three pillars:</p><ol><li><strong>Secular Tailwind:</strong> The U.S. is undergoing a once-in-a-generation electrification cycle driven by the IRA ($369B in clean energy incentives), the IIJA ($65B in grid modernization), and accelerating EV adoption.</li><li><strong>Organic Growth + M&A:</strong> The fragmented market presents significant roll-up opportunity. We have identified 8 actionable add-on targets at 5-7x EBITDA.</li><li><strong>Margin Expansion:</strong> Operational improvements including fleet optimization, procurement consolidation, and technology adoption should drive 200-400bps of margin improvement.</li></ol>"
            market = f"<p>The U.S. electrical infrastructure market is estimated at $180B annually and growing at 7-9% per year. Key demand drivers include grid modernization, renewable energy interconnection, data center power delivery, and EV charging infrastructure.</p>"
        elif sector == "Digital Infrastructure":
            thesis = f"<p>{cname} operates in the critical digital infrastructure space, providing {desc.lower()}. Our thesis centers on:</p><ol><li><strong>Mission-Critical Services:</strong> Enterprise IT infrastructure and cybersecurity are non-discretionary spend categories with high switching costs and 95%+ client retention rates.</li><li><strong>Recurring Revenue:</strong> Managed services represent a growing share of revenue, providing visibility and reducing cyclicality.</li><li><strong>Scale Advantages:</strong> Larger MSPs/MSSPs can leverage shared SOC infrastructure and tooling across a broader client base.</li></ol>"
            market = f"<p>The managed IT services and cybersecurity market is growing at 10-14% annually, driven by increasing cyber threats, regulatory requirements, and the shift to cloud infrastructure. The market remains highly fragmented with significant consolidation opportunity.</p>"
        else:  # Onshoring
            thesis = f"<p>{cname} is positioned to benefit from the structural reshoring of manufacturing to the U.S. The company provides {desc.lower()}. Key investment drivers:</p><ol><li><strong>Reshoring Tailwind:</strong> CHIPS Act, defense spending increases, and supply chain security concerns are driving unprecedented demand for domestic manufacturing capacity.</li><li><strong>High Barriers to Entry:</strong> Specialized certifications (AS9100, ITAR, NADCAP) create significant moats. New entrants face 2-3 year qualification timelines.</li><li><strong>Customer Stickiness:</strong> Qualification into a customer's supply chain creates multi-year revenue visibility with 90%+ retention.</li></ol>"
            market = f"<p>U.S. manufacturing investment has reached record levels, with over $200B in announced reshoring projects since 2021. Defense spending on domestic supply chain capacity is growing at 8-12% annually.</p>"

        value_creation = "<p>The value creation plan focuses on four key levers:</p><ul><li><strong>Revenue Growth (40% of value):</strong> Organic growth of 8-12% annually plus 2-3 tuck-in acquisitions</li><li><strong>Margin Expansion (25% of value):</strong> Operational improvements, procurement savings, and technology investment</li><li><strong>Multiple Expansion (20% of value):</strong> Platform-building and recurring revenue growth to support premium exit valuation</li><li><strong>Debt Paydown (15% of value):</strong> Strong FCF generation supports organic deleveraging of 0.5-1.0x over the hold period</li></ul>"

        risks = "<p><strong>Key risks and mitigants:</strong></p><table><thead><tr><th>Risk</th><th>Severity</th><th>Mitigant</th></tr></thead><tbody><tr><td>Customer concentration</td><td>Medium</td><td>Active diversification strategy; pipeline of 10+ qualified prospects</td></tr><tr><td>Key person risk</td><td>Medium</td><td>Retention packages in place; deep bench of senior leaders</td></tr><tr><td>Integration risk (M&A)</td><td>Medium</td><td>Proven playbook from 3 prior integrations; dedicated integration PMO</td></tr><tr><td>Economic cyclicality</td><td>Low-Medium</td><td>Mission-critical services with contractual floors; diversified end markets</td></tr><tr><td>Labor market tightness</td><td>Medium</td><td>Apprenticeship programs, competitive compensation, strong culture/retention</td></tr></tbody></table>"

        dd = "<p>Due diligence was conducted over a 60-day period with the following key workstreams:</p><ul><li><strong>Financial:</strong> Deloitte quality of earnings confirmed Adjusted EBITDA within 3% of management presentation. No material adjustments identified.</li><li><strong>Commercial:</strong> L.E.K. Consulting market study confirmed TAM estimates and competitive positioning. Customer reference calls (15 completed) uniformly positive.</li><li><strong>Legal:</strong> Kirkland & Ellis review identified no material litigation or regulatory issues. IP portfolio is clean.</li><li><strong>Environmental:</strong> Phase I ESA completed with no findings. No material environmental liabilities identified.</li><li><strong>Insurance:</strong> Aon reviewed coverage and confirmed adequate protection for identified risks.</li></ul>"

        ic_rec = f"<p>The deal team unanimously recommends that the Investment Committee approve the acquisition of {cname} for an enterprise value of {fmt_money(entry_ev)} ({ev_mult}x LTM EBITDA). The equity check of {fmt_money(equity)} represents {round(equity/entry_ev*100)}% of enterprise value, with {fmt_multiple(entry_lev)} of initial leverage.</p><p>The investment offers an attractive risk-adjusted return profile with a base case gross IRR of {target_irr} and MOIC of {target_moic}, supported by strong secular tailwinds, a defensible market position, and multiple levers for value creation.</p>"

        entry_dt = co_row["entry_date"]
        if hasattr(entry_dt, "strftime"):
            ic_date = (entry_dt - timedelta(days=random.randint(14, 45))).strftime("%B %d, %Y")
        else:
            ic_date = str(entry_dt)

        lead_idx = list(COMPANIES["company_id"]).index(cid) % len(["Michael Chen", "Sarah Williams", "James O'Brien", "Emily Rodriguez", "David Park", "Jennifer Morrison"])
        deal_team_names = ["Michael Chen", "Sarah Williams", "James O'Brien", "Emily Rodriguez", "David Park", "Jennifer Morrison"]

        ctx = {
            "css": SHARED_CSS,
            "company_name": cname,
            "deal_type": "Platform Acquisition",
            "sector": sector,
            "ic_date": ic_date,
            "ic_decision": "APPROVED",
            "stamp_color": "#28a745",
            "deal_team": f"{deal_team_names[lead_idx]} (Lead), {deal_team_names[(lead_idx+1)%6]}, {deal_team_names[(lead_idx+2)%6]}",
            "fund_name": fund,
            "entry_ev": fmt_money(entry_ev),
            "ev_ebitda_multiple": f"{ev_mult}x",
            "equity_check": fmt_money(equity),
            "hold_period": f"{co_row['target_exit_year'] - entry_dt.year if hasattr(entry_dt, 'year') else 5} years",
            "exit_multiple": f"{exit_mult}x EV/EBITDA",
            "target_irr": target_irr,
            "target_moic": target_moic,
            "investment_thesis": thesis,
            "company_overview": f"<p>{cname}, headquartered in {co_row['hq_city']}, {co_row['hq_state']}, is a leading provider of {desc.lower()}. The company employs approximately {co_row['employee_count']:,} people and generates LTM revenue of {fmt_money(rev_entry)} with EBITDA margins of {fmt_pct(margin_entry)}.</p>",
            "market_opportunity": market,
            "rev_entry": fmt_money(rev_entry), "rev_y3": fmt_money(rev_y3), "rev_exit": fmt_money(rev_exit),
            "ebitda_entry": fmt_money(entry_ebitda), "ebitda_y3": fmt_money(ebitda_y3), "ebitda_exit": fmt_money(ebitda_exit),
            "margin_entry": fmt_pct(margin_entry), "margin_y3": fmt_pct(margin_entry + 0.03), "margin_exit": fmt_pct(margin_entry + 0.05),
            "lev_entry": fmt_multiple(entry_lev), "lev_y3": fmt_multiple(entry_lev - 0.8), "lev_exit": fmt_multiple(entry_lev - 1.5),
            "growth_y3": f"{random.randint(8, 12)}%", "growth_exit": f"{random.randint(6, 10)}%",
            "value_creation": value_creation,
            "risks": risks,
            "due_diligence": dd,
            "ic_recommendation": ic_rec,
            "ic_vote": f"Unanimous ({random.randint(4,6)}-0)",
            "ic_conditions": "Standard closing conditions; completion of Phase II environmental assessment; finalization of management equity plan.",
        }

        html = INVESTMENT_MEMO_TEMPLATE.render(**ctx)
        fn = f"{cname.replace(' ', '_')}_investment_memo.pdf"
        render_pdf(html, os.path.join(out_dir, fn))
        count += 1

        # Add-on memo for select companies
        if cid in extra_memo:
            addon_name = f"{cname} - {random.choice(['Bolt-On', 'Tuck-In', 'Add-On'])} Acquisition"
            addon_target = f"{fake.company()}"
            addon_ev = round(entry_ev * random.uniform(0.08, 0.20), 1)
            addon_ebitda = round(addon_ev / random.uniform(6, 9), 1)

            addon_ctx = dict(ctx)
            addon_ctx.update({
                "company_name": f"{cname} / {addon_target}",
                "deal_type": "Add-On Acquisition",
                "entry_ev": fmt_money(addon_ev),
                "ev_ebitda_multiple": f"{round(addon_ev/addon_ebitda, 1)}x",
                "equity_check": fmt_money(round(addon_ev * 0.45, 1)),
                "investment_thesis": f"<p>We recommend the acquisition of {addon_target} as a strategic add-on to the existing {cname} platform. The target adds complementary capabilities in adjacent market segments and brings approximately {fmt_money(addon_ebitda)} of EBITDA at an attractive {round(addon_ev/addon_ebitda, 1)}x entry multiple.</p><p>Key synergies include: (i) cross-selling to {cname}'s existing customer base ($1-2M revenue uplift), (ii) procurement savings through consolidated purchasing (~$0.5M), and (iii) overhead reduction through shared back-office functions (~$0.3M).</p>",
                "ic_decision": "APPROVED",
                "ic_vote": f"Unanimous ({random.randint(4,6)}-0)",
            })

            html = INVESTMENT_MEMO_TEMPLATE.render(**addon_ctx)
            fn = f"{cname.replace(' ', '_')}_addon_memo_{addon_target.replace(' ', '_').replace(',','')}.pdf"
            render_pdf(html, os.path.join(out_dir, fn))
            count += 1

    print(f"  -> Investment Memos: {count} PDFs generated")
    return count


# =============================================================================
# MAIN
# =============================================================================
def main():
    print("=" * 60)
    print("Ironshore Capital Partners - Synthetic PDF Document Generation")
    print(f"Output: {DOCS_DIR}")
    print("=" * 60)

    total = 0
    total += gen_financial_statements()
    total += gen_compliance_certificates()
    total += gen_management_letters()
    total += gen_credit_agreements()
    total += gen_investment_memos()

    print(f"\n{'=' * 60}")
    print(f"ALL PDFs GENERATED: {total} documents")
    print(f"{'=' * 60}")

    # List output
    for subdir in ["financial_statements", "compliance_certificates", "management_letters", "credit_agreements", "investment_memos"]:
        path = os.path.join(DOCS_DIR, subdir)
        if os.path.exists(path):
            files = [f for f in os.listdir(path) if f.endswith(".pdf")]
            print(f"  {subdir}/: {len(files)} PDFs")


if __name__ == "__main__":
    main()
