#!/usr/bin/env python3
"""
generate_data.py -- build the LP-reporting data layer.

Deterministic + idempotent (CREATE OR REPLACE, seeded RNG). Reconciles to the
fund-ops snapshot to the cent; see plans/01_data_generation.md.

  python scripts/generate_data.py
  python scripts/generate_data.py --check
"""
from __future__ import annotations

import argparse, json, os, subprocess, sys
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED = REPO / "data" / "seed"
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG                      # noqa: E402
from lib.generate import LPTarget, build_ledger, SNAPSHOT, PERIOD_END, r2, _rng  # noqa: E402
from lib.metrics import net_irr, dpi, rvpi, tvpi, period_window                  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")
BATCH = 150


def sql(stmt: str):
    payload = json.dumps({"warehouse_id": CONFIG.warehouse_id, "statement": stmt, "wait_timeout": "50s"})
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=300).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error',''))[:300]}")
    return d.get("result", {}).get("data_array") or []


def q(v) -> str:
    if v is None: return "NULL"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return repr(v)
    s = str(v)
    if len(s) == 10 and s[4] == "-" and s[7] == "-": return f"DATE'{s}'"
    return "'" + s.replace("\\", "\\\\").replace("'", "''") + "'"


def write(table: str, coldefs: str, rows: list[dict], comment: str):
    fq = CONFIG.table(table)
    safe = comment.replace("'", "''")          # SQL-escape apostrophes in prose
    sql(f"CREATE OR REPLACE TABLE {fq} ({coldefs}) COMMENT '{safe}'")
    if not rows: return 0
    cols = list(rows[0].keys())
    names = ", ".join(f"`{c}`" for c in cols)
    for i in range(0, len(rows), BATCH):
        vals = ",\n".join("(" + ", ".join(q(r.get(c)) for c in cols) + ")" for r in rows[i:i+BATCH])
        sql(f"INSERT INTO {fq} ({names}) VALUES\n{vals}")
    return len(rows)


# ------------------------------------------------------------------ inputs
def load_targets() -> tuple[list[LPTarget], dict, dict]:
    lc = json.loads((SEED / "lp_commitments.json").read_text())
    c = [x["name"] for x in lc["columns"]]
    fn = json.loads((SEED / "funds.json").read_text())
    fc = [x["name"] for x in fn["columns"]]
    funds = {r[fc.index("fund_id")]: dict(zip(fc, r)) for r in fn["rows"]}
    inv = json.loads((SEED / "lp_investors.json").read_text())
    ic = [x["name"] for x in inv["columns"]]
    investors = {r[ic.index("investor_id")]: dict(zip(ic, r)) for r in inv["rows"]}

    def mk(r):
        g = lambda n: r[c.index(n)]
        fid = g("fund_id")
        y, m, d = (int(x) for x in str(funds[fid]["inception_date"])[:10].split("-"))
        return LPTarget(g("account_id"), fid, g("investor_id"), float(g("ownership_pct")),
                        float(g("commitment_usd")), float(g("contributed_usd")),
                        float(g("distributed_usd")), float(g("current_nav_usd")), date(y, m, d))
    return [mk(r) for r in lc["rows"]], funds, investors


def fund_nav_at(fund_id: str, on: date) -> float:
    nd = json.loads((SEED / "nav_daily.json").read_text())
    c = [x["name"] for x in nd["columns"]]
    best = None
    for r in nd["rows"]:
        if r[c.index("fund_id")] != fund_id: continue
        d = str(r[c.index("as_of_date")])[:10]
        if d <= on.isoformat() and (best is None or d > best[0]):
            best = (d, float(r[c.index("nav_usd")]))
    return best[1] if best else 0.0


# ------------------------------------------------------------------ side letters / fee terms
FEE_BASES = ["committed_capital", "invested_capital", "net_asset_value"]
TEMPLATES = ["ILPA_v2.0", "custom_excel", "pdf_bespoke"]
FREQ = ["quarterly", "quarterly", "monthly", "semi_annual"]
CHANNELS = ["lp_portal", "data_room", "delta_share", "secure_email"]

# The hero (LP02 in the hero fund) carries the PLANTED FEE ANOMALY: its side
# letter grants an MFN rate match, but the fee actually charged uses the original
# rate. The escalation case (ambiguous fee basis) is planted on LP06.
ANOMALY_ACCOUNT = f"{os.environ.get('LPR_HERO_FUND','F08')}-LP02"
ESCALATION_ACCOUNT = f"{os.environ.get('LPR_HERO_FUND','F08')}-LP06"


def fee_terms(targets, investors) -> list[dict]:
    out = []
    for t in targets:
        rng = _rng("fee", t.account_id)
        basis = FEE_BASES[hash(t.investor_id) % 3] if t.investor_id else "committed_capital"
        base_rate = round(rng.uniform(1.25, 2.00), 4)
        mfn = t.commitment_usd >= 1.5e9          # big tickets negotiate MFN
        mfn_rate = round(base_rate - rng.uniform(0.10, 0.35), 4) if mfn else None
        anomaly = t.account_id == ANOMALY_ACCOUNT
        ambiguous = t.account_id == ESCALATION_ACCOUNT
        out.append({
            "account_id": t.account_id, "fund_id": t.fund_id, "investor_id": t.investor_id,
            "mgmt_fee_basis": "see_side_letter" if ambiguous else basis,
            "mgmt_fee_rate_pct": base_rate,
            "mfn_clause": bool(mfn),
            "mfn_matched_rate_pct": mfn_rate,
            # what SHOULD be charged vs what IS charged -- the anomaly is the gap
            "entitled_rate_pct": (mfn_rate if mfn and mfn_rate else base_rate),
            "charged_rate_pct": (base_rate if anomaly else (mfn_rate if mfn and mfn_rate else base_rate)),
            "carried_interest_pct": 20.0,
            "hurdle_rate_pct": 8.0,
            "catch_up_pct": 100.0 if rng.random() > 0.4 else 80.0,
            "co_invest_rights": bool(t.commitment_usd >= 1.0e9),
            "terms_ambiguous": bool(ambiguous),
            "review_required": bool(ambiguous),
        })
    return out


def side_letter_doc(t: LPTarget, ft: dict, inv_name: str, fund_name: str) -> str:
    """A letter a lawyer would plausibly have drafted: defined terms, numbered clauses."""
    mfn = ("3.2  Most Favoured Nation. If the General Partner grants to any other limited "
           f"partner a management fee rate lower than {ft['mgmt_fee_rate_pct']:.2f}% per annum, the "
           f"Investor shall be entitled to the benefit of such lower rate, being {ft['mfn_matched_rate_pct']:.2f}% "
           "per annum, effective from the date such lower rate was granted."
           if ft["mfn_clause"] and ft["mfn_matched_rate_pct"] else
           "3.2  Most Favoured Nation. Not applicable to this Investor.")
    basis_clause = ("3.1  Management Fee. The management fee shall be calculated by reference to the "
                    "Investor's capital as determined in accordance with the Partnership Agreement, "
                    "as the General Partner may reasonably determine from time to time."
                    if ft["terms_ambiguous"] else
                    f"3.1  Management Fee. The management fee shall be {ft['mgmt_fee_rate_pct']:.2f}% per annum "
                    f"of the Investor's {ft['mgmt_fee_basis'].replace('_',' ')}.")
    return f"""SIDE LETTER

This Side Letter is entered into as of {t.inception.isoformat()} between {fund_name}
(the "Partnership"), Meridian Wealth Partners (the "General Partner"), and
{inv_name} (the "Investor").

1.  DEFINITIONS
1.1  "Commitment" means the Investor's capital commitment of USD {t.commitment_usd:,.2f}.
1.2  "Partnership Agreement" means the Limited Partnership Agreement of the Partnership.
1.3  Capitalised terms not defined herein have the meanings given in the Partnership Agreement.

2.  COMMITMENT
2.1  The Investor's Commitment is USD {t.commitment_usd:,.2f}, representing {t.ownership_pct:.4f}%
     of aggregate Commitments as at the date hereof.

3.  ECONOMIC TERMS
{basis_clause}
{mfn}
3.3  Carried Interest. {ft['carried_interest_pct']:.1f}% of Partnership profits, subject to a
     preferred return of {ft['hurdle_rate_pct']:.1f}% per annum and a {ft['catch_up_pct']:.0f}% catch-up.

4.  CO-INVESTMENT
4.1  {"The Investor shall be offered co-investment opportunities alongside the Partnership on a pro rata basis." if ft['co_invest_rights'] else "No co-investment rights are granted under this Side Letter."}

5.  REPORTING
5.1  The General Partner shall deliver to the Investor quarterly reports prepared in
     accordance with the ILPA Reporting Template (version 2.0), within 45 days of each
     quarter end.

6.  GOVERNING LAW
6.1  This Side Letter shall be governed by the laws of the State of Delaware.

EXECUTED as of the date first written above.

For and on behalf of                    For and on behalf of
MERIDIAN WEALTH PARTNERS                {inv_name.upper()}

_____________________                   _____________________
Authorised Signatory                    Authorised Signatory
"""


# ------------------------------------------------------------------ remaining tables
SECTORS = ["Software","Industrials","Healthcare","Business Services","Consumer","Financial Services"]
GEOS = ["North America","North America","Europe","North America","Europe","Asia-Pacific"]

def build_rest(targets, funds, investors, ledgers, ftmap, hero_fund) -> int:
    # ---- 1.5 portfolio companies (ILPA section 4) ----
    fund_nav_mar = fund_nav_at(hero_fund, PERIOD_END)
    rng = _rng("portco", hero_fund)
    names = ["Arden Systems","Balfour Industrial","Caldwell Health","Dunmore Services",
             "Ellsworth Consumer","Fairhaven Capital","Grantham Software","Hollis Manufacturing",
             "Ironside Logistics","Kelmscott Analytics"]
    companies, positions = [], []
    # Fair value must RECONCILE to fund NAV: the portfolio is ~88% of NAV with the
    # rest in cash/receivables. So we set FAIR VALUE from the NAV budget and derive
    # cost backwards from the multiple -- not the other way round. (Deriving fv from
    # cost let the portfolio exceed fund NAV, which is impossible.)
    FV_SHARE_OF_NAV = 0.88
    weights = [rng.uniform(0.5, 2.0) for _ in names]
    tw = sum(weights)
    fv_budget = fund_nav_mar * FV_SHARE_OF_NAV
    for i, nm in enumerate(names):
        entry = date(2021, 11, 1) + timedelta(days=int(150 * i))
        fv = r2(fv_budget * weights[i] / tw)
        multiple = rng.uniform(0.85, 2.4)
        cost = r2(fv / multiple)
        realized = r2(cost * rng.uniform(0.15, 0.5)) if i < 3 else 0.0
        status = "partially_realized" if realized else "held"
        companies.append({"company_id": f"PC{i+1:02d}", "fund_id": hero_fund, "company_name": nm,
                          "sector": SECTORS[i % len(SECTORS)], "geography": GEOS[i % len(GEOS)],
                          "entry_date": entry.isoformat(), "security_type": "Common Equity" if i % 3 else "Preferred Equity",
                          "status": status})
        positions.append({"company_id": f"PC{i+1:02d}", "fund_id": hero_fund, "period": CONFIG.reporting_period,
                          "as_of_date": PERIOD_END.isoformat(), "cost_usd": cost, "fair_value_usd": fv,
                          "realized_proceeds_usd": realized, "ownership_pct": r2(rng.uniform(18, 85)),
                          "moic": r2((fv + realized) / cost)})
    n = write("portfolio_companies",
        "company_id STRING, fund_id STRING, company_name STRING, sector STRING, geography STRING, "
        "entry_date DATE, security_type STRING, status STRING", companies,
        "Portfolio companies for the hero fund. Required by ILPA section 4 Schedule of Investments.")
    print(f"  portfolio_companies         {n:>6} rows")
    n = write("investment_positions",
        "company_id STRING, fund_id STRING, period STRING, as_of_date DATE, cost_usd DOUBLE, "
        "fair_value_usd DOUBLE, realized_proceeds_usd DOUBLE, ownership_pct DOUBLE, moic DOUBLE",
        positions, "Period-end Schedule of Investments (ILPA section 4).")
    print(f"  investment_positions        {n:>6} rows")

    # ---- 1.4 capital accounts + 1.7 performance (QTD/YTD/ITD x LP/fund/GP) ----
    accounts, perf, unfunded, expenses = [], [], [], []
    for t in targets:
        led = ledgers[t.account_id]; ft = ftmap[t.account_id]
        cf_c = [(c["call_date"], c["amount_usd"]) for c in led.calls]
        cf_d = [(d["distribution_date"], d["amount_usd"]) for d in led.distributions]
        fnav = fund_nav_at(t.fund_id, PERIOD_END)
        nav_end = r2(fnav * t.ownership_pct / 100.0)
        for basis in ("QTD", "YTD", "ITD"):
            start, end = period_window(basis, PERIOD_END, t.inception)
            sc = [(d, a) for d, a in cf_c if d <= end.isoformat() and (start is None or d >= start.isoformat())]
            sd = [(d, a) for d, a in cf_d if d <= end.isoformat() and (start is None or d >= start.isoformat())]
            itd_c = [(d, a) for d, a in cf_c if d <= end.isoformat()]
            itd_d = [(d, a) for d, a in cf_d if d <= end.isoformat()]
            contrib_itd = r2(sum(a for _, a in itd_c)); dist_itd = r2(sum(a for _, a in itd_d))
            # IRR is reported for ITD only. An annualised rate over a 90-day
            # window is an artefact, not a return -- ILPA shows ITD IRR alongside
            # QTD/YTD value movements. See lib/metrics.net_irr docstring.
            irr = net_irr(itd_c, itd_d, nav_end, end) if basis == "ITD" else None
            for alloc, mult in (("LP", 1.0), ("fund", 100.0 / max(t.ownership_pct, 1e-9)), ("GP", 0.02)):
                perf.append({
                    "account_id": t.account_id, "fund_id": t.fund_id, "investor_id": t.investor_id,
                    "period": CONFIG.reporting_period, "period_end": end.isoformat(),
                    "basis": basis, "allocation": alloc,
                    "contributed_usd": r2(sum(a for _, a in sc) * mult) if basis != "ITD" else r2(contrib_itd * mult),
                    "distributed_usd": r2(sum(a for _, a in sd) * mult) if basis != "ITD" else r2(dist_itd * mult),
                    "nav_usd": r2(nav_end * mult),
                    # DPI/TVPI/RVPI are CUMULATIVE since-inception ratios -- there is
                    # no such thing as a "QTD DPI". Like IRR, they are ITD-only.
                    # QTD/YTD rows carry the period's cash-flow amounts and the
                    # ending NAV, which is what ILPA's capital account statement
                    # shows in its QTD/YTD columns.
                    "net_irr_pct": None if irr is None else r2(irr * 100),
                    "dpi":  (None if basis != "ITD" or not contrib_itd else r2(dist_itd / contrib_itd)),
                    "rvpi": (None if basis != "ITD" or not contrib_itd else r2(nav_end / contrib_itd)),
                    "tvpi": (None if basis != "ITD" or not contrib_itd else r2((dist_itd + nav_end) / contrib_itd)),
                })
        # ILPA section 3 NAV roll (ITD-to-date view at period end)
        qs, qe = period_window("QTD", PERIOD_END, t.inception)
        q_calls = r2(sum(a for d, a in cf_c if qs.isoformat() <= d <= qe.isoformat()))
        q_dists = r2(sum(a for d, a in cf_d if qs.isoformat() <= d <= qe.isoformat()))
        mgmt_fee = r2(t.commitment_usd * ft["charged_rate_pct"] / 100.0 / 4)
        entitled_fee = r2(t.commitment_usd * ft["entitled_rate_pct"] / 100.0 / 4)
        int_exp = r2(mgmt_fee * 0.06); ext_exp = r2(mgmt_fee * 0.11)
        begin_nav = r2(nav_end - q_calls + q_dists + mgmt_fee + int_exp + ext_exp)
        accounts.append({
            "account_id": t.account_id, "fund_id": t.fund_id, "investor_id": t.investor_id,
            "period": CONFIG.reporting_period, "period_end": PERIOD_END.isoformat(),
            "beginning_nav_usd": begin_nav, "contributions_usd": q_calls,
            "distributions_usd": q_dists, "mgmt_fee_usd": mgmt_fee,
            "mgmt_fee_entitled_usd": entitled_fee,
            "fee_variance_usd": r2(mgmt_fee - entitled_fee),
            "partnership_expenses_internal_usd": int_exp,
            "partnership_expenses_external_usd": ext_exp,
            "offsets_rebates_usd": 0.0,
            "investment_income_usd": r2(nav_end * 0.004),
            "realized_gain_usd": r2(q_dists * 0.55),
            "unrealized_gain_usd": r2(nav_end * 0.021),
            "carried_interest_accrued_usd": r2(max(nav_end - t.contributed_usd, 0) * 0.20),
            "carried_interest_paid_usd": 0.0,
            "ending_nav_usd": nav_end,
        })
        called = r2(sum(a for _, a in cf_c if _ <= PERIOD_END.isoformat()) if False else sum(a for d, a in cf_c if d <= PERIOD_END.isoformat()))
        unfunded.append({"account_id": t.account_id, "fund_id": t.fund_id, "period": CONFIG.reporting_period,
                         "period_end": PERIOD_END.isoformat(), "commitment_usd": r2(t.commitment_usd),
                         "beginning_unfunded_usd": r2(t.commitment_usd - called + q_calls),
                         "called_in_period_usd": q_calls,
                         "ending_unfunded_usd": r2(t.commitment_usd - called)})
        for cat, amt, internal in [("audit", ext_exp*0.3, False), ("legal", ext_exp*0.4, False),
                                   ("administration", int_exp*0.6, True), ("portfolio_monitoring", int_exp*0.4, True),
                                   ("due_diligence", ext_exp*0.3, False)]:
            expenses.append({"account_id": t.account_id, "fund_id": t.fund_id,
                             "period": CONFIG.reporting_period, "expense_category": cat,
                             "amount_usd": r2(amt), "internal_chargeback": internal})
    for tbl, coldefs, rows, cmt in [
      ("lp_capital_accounts",
       "account_id STRING, fund_id STRING, investor_id STRING, period STRING, period_end DATE, "
       "beginning_nav_usd DOUBLE, contributions_usd DOUBLE, distributions_usd DOUBLE, mgmt_fee_usd DOUBLE, "
       "mgmt_fee_entitled_usd DOUBLE, fee_variance_usd DOUBLE, partnership_expenses_internal_usd DOUBLE, "
       "partnership_expenses_external_usd DOUBLE, offsets_rebates_usd DOUBLE, investment_income_usd DOUBLE, "
       "realized_gain_usd DOUBLE, unrealized_gain_usd DOUBLE, carried_interest_accrued_usd DOUBLE, "
       "carried_interest_paid_usd DOUBLE, ending_nav_usd DOUBLE", accounts,
       "ILPA section 3 Partners Capital Account Statement. fee_variance_usd exposes the MFN anomaly."),
      ("lp_performance",
       "account_id STRING, fund_id STRING, investor_id STRING, period STRING, period_end DATE, "
       "basis STRING, allocation STRING, contributed_usd DOUBLE, distributed_usd DOUBLE, nav_usd DOUBLE, "
       "net_irr_pct DOUBLE, dpi DOUBLE, rvpi DOUBLE, tvpi DOUBLE", perf,
       "ILPA section 9 metrics at QTD/YTD/ITD x LP/fund/GP. Computed by lib/metrics.py only."),
      ("lp_unfunded_commitments",
       "account_id STRING, fund_id STRING, period STRING, period_end DATE, commitment_usd DOUBLE, "
       "beginning_unfunded_usd DOUBLE, called_in_period_usd DOUBLE, ending_unfunded_usd DOUBLE", unfunded,
       "ILPA section 8 commitment reconciliation."),
      ("lp_expenses",
       "account_id STRING, fund_id STRING, period STRING, expense_category STRING, amount_usd DOUBLE, "
       "internal_chargeback BOOLEAN", expenses,
       "ILPA section 7 expense detail with internal-chargeback vs external split."),
    ]:
        n = write(tbl, coldefs, rows, cmt); print(f"  {tbl:28}{n:>6} rows")
    # ILPA section 5 -- Schedule of Fees & Reimbursements received by the GP and
    # Related Persons from portfolio companies, with the LP's allocated share.
    gp_fees = []
    hero_lps = [t for t in targets if t.fund_id == hero_fund]
    for cat, rate in [("monitoring_fee", 0.0022), ("transaction_fee", 0.0035),
                      ("director_fee", 0.0006), ("advisory_fee", 0.0011)]:
        gross = r2(fund_nav_mar * rate)
        offset_pct = 100.0 if cat in ("monitoring_fee", "transaction_fee") else 80.0
        for t in hero_lps:
            gp_fees.append({
                "fund_id": hero_fund, "period": CONFIG.reporting_period,
                "account_id": t.account_id, "investor_id": t.investor_id,
                "fee_category": cat, "gross_amount_usd": gross,
                "lp_allocation_pct": r2(t.ownership_pct),
                "lp_allocated_usd": r2(gross * t.ownership_pct / 100.0),
                "offset_to_mgmt_fee_pct": offset_pct,
            })
    n = write("gp_fees_received",
        "fund_id STRING, period STRING, account_id STRING, investor_id STRING, "
        "fee_category STRING, gross_amount_usd DOUBLE, lp_allocation_pct DOUBLE, "
        "lp_allocated_usd DOUBLE, offset_to_mgmt_fee_pct DOUBLE", gp_fees,
        "ILPA section 5 Schedule B: fees the GP and related persons received from portfolio "
        "companies, with each LP allocated share and the management-fee offset.")
    print(f"  gp_fees_received            {n:>6} rows")
    return build_admin(targets, investors, ftmap, hero_fund)


# ------------------------------------------------------------------ main build
def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    targets, funds, investors = load_targets()
    hero_fund = CONFIG.hero_fund_id
    print(f"generate_data.py  target={CONFIG.fq_schema}  accounts={len(targets)}\n")

    if args.check:
        for t in ["lp_capital_calls","lp_distributions","lp_capital_accounts","lp_fee_terms",
                  "lp_side_letters","lp_side_letter_terms","lp_performance","portfolio_companies",
                  "investment_positions","lp_unfunded_commitments","lp_regulatory_obligations",
                  "lp_report_templates","report_artifacts","report_approvals","distribution_log",
                  "audit_chain_of_custody","agent_answer_cache","lp_expenses"]:
            try: print(f"  {t:28} {sql(f'SELECT COUNT(*) FROM {CONFIG.table(t)}')[0][0]:>6} rows")
            except Exception: print(f"  {t:28} MISSING")
        return 0

    # ---- 1.3 ledger -------------------------------------------------------
    calls, dists = [], []
    ledgers = {}
    for t in targets:
        led = build_ledger(t); ledgers[t.account_id] = led
        calls += led.calls; dists += led.distributions
    n = write("lp_capital_calls",
        "call_id STRING, account_id STRING, fund_id STRING, investor_id STRING, call_number INT, "
        "notice_date DATE, due_date DATE, call_date DATE, call_type STRING, amount_usd DOUBLE",
        calls, "Dated capital calls per LP. Sum at 2026-07-29 ties to lp_commitments.contributed_usd (I2).")
    print(f"  lp_capital_calls            {n:>6} rows")
    n = write("lp_distributions",
        "distribution_id STRING, account_id STRING, fund_id STRING, investor_id STRING, "
        "distribution_number INT, record_date DATE, payment_date DATE, distribution_date DATE, "
        "distribution_type STRING, recallable BOOLEAN, amount_usd DOUBLE",
        dists, "Dated distributions per LP. Sum at 2026-07-29 ties to lp_commitments.distributed_usd (I3).")
    print(f"  lp_distributions            {n:>6} rows")

    # ---- 1.6 fee terms + side letters ------------------------------------
    fts = fee_terms(targets, investors)
    ftmap = {f["account_id"]: f for f in fts}
    n = write("lp_fee_terms",
        "account_id STRING, fund_id STRING, investor_id STRING, mgmt_fee_basis STRING, "
        "mgmt_fee_rate_pct DOUBLE, mfn_clause BOOLEAN, mfn_matched_rate_pct DOUBLE, "
        "entitled_rate_pct DOUBLE, charged_rate_pct DOUBLE, carried_interest_pct DOUBLE, "
        "hurdle_rate_pct DOUBLE, catch_up_pct DOUBLE, co_invest_rights BOOLEAN, "
        "terms_ambiguous BOOLEAN, review_required BOOLEAN",
        fts, "Per-LP economic terms extracted from side letters. entitled vs charged rate = the anomaly.")
    print(f"  lp_fee_terms                {n:>6} rows")

    letters, terms = [], []
    for t in targets:
        ft = ftmap[t.account_id]
        inv = investors[t.investor_id]["investor_name"]
        fname = funds[t.fund_id]["fund_name"]
        letters.append({
            "side_letter_id": f"SL-{t.account_id}", "account_id": t.account_id,
            "fund_id": t.fund_id, "investor_id": t.investor_id,
            "document_name": f"side_letter_{t.account_id}.pdf",
            "execution_date": t.inception.isoformat(),
            "page_count": 4, "document_text": side_letter_doc(t, ft, inv, fname),
        })
        for key, val, clause in [
            ("mgmt_fee_basis", ft["mgmt_fee_basis"], "3.1"),
            ("mgmt_fee_rate_pct", str(ft["mgmt_fee_rate_pct"]), "3.1"),
            ("mfn_clause", str(ft["mfn_clause"]), "3.2"),
            ("carried_interest_pct", str(ft["carried_interest_pct"]), "3.3"),
            ("hurdle_rate_pct", str(ft["hurdle_rate_pct"]), "3.3"),
            ("co_invest_rights", str(ft["co_invest_rights"]), "4.1"),
            ("reporting_template", "ILPA_v2.0", "5.1"),
        ]:
            terms.append({"account_id": t.account_id, "term_key": key, "term_value": val,
                          "source_clause": clause, "extraction_confidence":
                          0.62 if ft["terms_ambiguous"] and key.startswith("mgmt_fee") else 0.97})
    n = write("lp_side_letters",
        "side_letter_id STRING, account_id STRING, fund_id STRING, investor_id STRING, "
        "document_name STRING, execution_date DATE, page_count INT, document_text STRING",
        letters, "Side letter documents (the BEFORE in the before/after beat). Source for Vector Search.")
    print(f"  lp_side_letters             {n:>6} rows")
    n = write("lp_side_letter_terms",
        "account_id STRING, term_key STRING, term_value STRING, source_clause STRING, "
        "extraction_confidence DOUBLE",
        terms, "Structured terms extracted from side letters (the AFTER). Low confidence = escalate.")
    print(f"  lp_side_letter_terms        {n:>6} rows")
    return build_rest(targets, funds, investors, ledgers, ftmap, hero_fund)


# ------------------------------------------------------------------ admin / artifacts
def build_admin(targets, investors, ftmap, hero_fund) -> int:
    hero_acct = f"{hero_fund}-LP02"
    regs, tmpls, artifacts, approvals, dist_log, audit = [], [], [], [], [], []
    for t in targets:
        rng = _rng("reg", t.account_id)
        dom = investors[t.investor_id]["domicile"]
        oblig = ["FATCA/CRS"]
        if dom in ("Ireland", "United Kingdom", "Switzerland"):
            oblig.append("SFDR Article 8" if rng.random() > 0.4 else "SFDR Article 9")
            oblig.append("AIFMD Annex IV")
        if dom == "United States":
            oblig.append("Form PF")
        for o in oblig:
            regs.append({"account_id": t.account_id, "investor_id": t.investor_id,
                         "obligation": o, "jurisdiction": dom, "status": "satisfied",
                         "period": CONFIG.reporting_period})
        tmpls.append({"account_id": t.account_id, "investor_id": t.investor_id,
                      "template": TEMPLATES[hash(t.investor_id + t.fund_id) % 3],
                      "frequency": FREQ[hash(t.account_id) % 4],
                      "delivery_channel": CHANNELS[hash(t.investor_id) % 4]})

    # artifacts: every hero-fund account gets v1; the hero account also gets a
    # RESTATEMENT (v2) so "has it been restated?" is answerable with a real diff.
    for t in [x for x in targets if x.fund_id == hero_fund]:
        versions = [1, 2] if t.account_id == hero_acct else [1]
        for v in versions:
            aid = f"RPT-{t.account_id}-{CONFIG.reporting_period.replace(' ','')}-v{v}"
            artifacts.append({
                "artifact_id": aid, "account_id": t.account_id, "fund_id": t.fund_id,
                "investor_id": t.investor_id, "period": CONFIG.reporting_period,
                "version": v, "status": "superseded" if (v == 1 and len(versions) > 1) else "final",
                "generated_at": ("2026-04-14T09:12:00" if v == 1 else "2026-04-29T15:40:00"),
                "restatement_reason": (None if v == 1 else
                    "Management fee recalculated to apply the MFN matched rate per side letter clause 3.2."),
                "template": "ILPA_v2.0", "page_count": 12,
            })
            for role, who, st, when in [
                ("Fund Controller", "R. Okafor", "approved", "2026-04-15T11:02:00" if v == 1 else "2026-04-29T16:05:00"),
                ("CFO", "M. Halvorsen", "approved", "2026-04-16T08:31:00" if v == 1 else "2026-04-30T09:14:00"),
            ]:
                approvals.append({"approval_id": f"AP-{aid}-{role.split()[0]}", "artifact_id": aid,
                                  "account_id": t.account_id, "period": CONFIG.reporting_period,
                                  "approver_role": role, "approver_name": who, "status": st,
                                  "decision_at": when,
                                  "comment": ("Four-eyes review complete." if role == "CFO" else "Figures agree to source.")})
            dist_log.append({"artifact_id": aid, "account_id": t.account_id,
                             "channel": CHANNELS[hash(t.investor_id) % 4],
                             "delivered_at": ("2026-04-16T09:00:00" if v == 1 else "2026-04-30T10:00:00"),
                             "status": "delivered", "recipient": investors[t.investor_id]["investor_name"]})
        # chain of custody for the hero account's assembly
        if t.account_id == hero_acct:
            for i, (actor, action, obj) in enumerate([
                ("supervisor", "workflow_started", "quarterly_report_assembly"),
                ("side_letter_agent", "vector_search_query", "lp_side_letters"),
                ("side_letter_agent", "term_extracted", "mfn_matched_rate_pct"),
                ("capital_account_agent", "uc_function_called", "lp_performance"),
                ("capital_account_agent", "table_read", "lp_capital_calls"),
                ("capital_account_agent", "table_read", "lp_distributions"),
                ("format_agent", "template_applied", "ILPA_v2.0"),
                ("regulatory_agent", "disclosure_appended", "FATCA/CRS"),
                ("supervisor", "draft_consolidated", "RPT-v2"),
                ("human", "approval_recorded", "four_eyes"),
            ]):
                audit.append({"event_id": f"EV-{hero_acct}-{i+1:03d}", "artifact_id": f"RPT-{hero_acct}-{CONFIG.reporting_period.replace(' ','')}-v2",
                              "account_id": t.account_id, "actor": actor, "action": action,
                              "object_ref": obj, "occurred_at": f"2026-04-29T14:{20+i:02d}:00",
                              "model_version": ("agent-bricks/mas-v1" if actor.endswith("agent") or actor == "supervisor" else None)})

    for tbl, coldefs, rows, cmt in [
      ("lp_regulatory_obligations",
       "account_id STRING, investor_id STRING, obligation STRING, jurisdiction STRING, status STRING, period STRING",
       regs, "Per-LP regulatory disclosure obligations (Form PF, AIFMD Annex IV, SFDR 8/9, FATCA/CRS)."),
      ("lp_report_templates",
       "account_id STRING, investor_id STRING, template STRING, frequency STRING, delivery_channel STRING",
       tmpls, "Per-LP reporting preferences -- the bespoke-does-not-scale evidence."),
      ("report_artifacts",
       "artifact_id STRING, account_id STRING, fund_id STRING, investor_id STRING, period STRING, "
       "version INT, status STRING, generated_at TIMESTAMP, restatement_reason STRING, template STRING, page_count INT",
       artifacts, "Versioned investor letters. v2 on the hero account is the restatement case."),
      ("report_approvals",
       "approval_id STRING, artifact_id STRING, account_id STRING, period STRING, approver_role STRING, "
       "approver_name STRING, status STRING, decision_at TIMESTAMP, comment STRING",
       approvals, "Four-eyes approvals -- one row per approver role, mirroring nav_pack_approvals."),
      ("distribution_log",
       "artifact_id STRING, account_id STRING, channel STRING, delivered_at TIMESTAMP, status STRING, recipient STRING",
       dist_log, "Straight-through distribution record."),
      ("audit_chain_of_custody",
       "event_id STRING, artifact_id STRING, account_id STRING, actor STRING, action STRING, "
       "object_ref STRING, occurred_at TIMESTAMP, model_version STRING",
       audit, "Every source read, inference and approval. The differentiated claim."),
      ("agent_answer_cache",
       "source STRING, question STRING, answer STRING, columns_json STRING, rows_json STRING, created_at TIMESTAMP",
       [], "App-layer answer cache (mirrors awm-advisor's shape)."),
    ]:
        n = write(tbl, coldefs, rows, cmt); print(f"  {tbl:28}{n:>6} rows")

    print(f"\n  done. hero account {hero_acct}, period {CONFIG.reporting_period}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
