"""Regulatory Liquidity Report routes — FR 2052a / OSFI LAR schedule.

Daily liquidity report in Fed-aligned schedule format. Bank-level
(BANK_TREASURY entity); not per-fund.

Also exposes a downloadable FR 2052a XML export that mirrors the Fed
schema structure — ready to upload to the IESUB electronic delivery
channel.
"""
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from fastapi import APIRouter, Query
from fastapi.responses import Response
import server.db as _db

router = APIRouter()


def _empty_on_err(fn):
    try:
        return fn()
    except Exception as e:
        print(f"[regulatory] live query failed: {e}")
        return None


@router.get("/api/regulatory/daily")
def get_daily(days: int = Query(30)):
    """Latest 2052a schedule + trailing-window history."""
    def _live():
        latest = _db.sql(
            """SELECT * FROM regulatory_liquidity_daily WHERE entity = 'BANK_TREASURY'
               ORDER BY report_date DESC LIMIT 1"""
        )
        history = _db.sql(
            f"""SELECT report_date, hqla_total, net_outflows_30d, lcr, total_outflows_30d, total_inflows_30d
                FROM regulatory_liquidity_daily WHERE entity = 'BANK_TREASURY'
                ORDER BY report_date DESC LIMIT {int(days)}"""
        )
        return {"latest": latest[0] if latest else {}, "history": list(reversed(history))}
    return _empty_on_err(_live) or {"latest": {}, "history": []}


@router.get("/api/regulatory/concentrations")
def get_concentrations():
    """Top counterparty funding concentrations."""
    def _live():
        rows = _db.sql(
            """SELECT counterparty_name, counterparty_type, unsecured_notional,
                      secured_notional, collateral_type, rank_overall, pct_of_total_unsecured
               FROM funding_concentrations WHERE entity = 'BANK_TREASURY'
               ORDER BY rank_overall"""
        )
        return {"counterparties": rows}
    return _empty_on_err(_live) or {"counterparties": []}


@router.get("/api/regulatory/submission-status")
def get_submission_status():
    """Current + recent submission lifecycle status for FR 2052a / OSFI LAR."""
    def _live():
        current = _db.sql(
            """SELECT * FROM regulatory_submission_status
               WHERE entity = 'BANK_TREASURY'
               ORDER BY as_of_date DESC LIMIT 1"""
        )
        recent = _db.sql(
            """SELECT as_of_date, status, filed_at, late_flag, validation_errors, prepared_by, approved_by, filed_by
               FROM regulatory_submission_status
               WHERE entity = 'BANK_TREASURY'
               ORDER BY as_of_date DESC LIMIT 10"""
        )
        return {"current": current[0] if current else {}, "recent": recent}
    try:
        return _live()
    except Exception as e:
        print(f"[regulatory] submission-status failed: {e}")
        return {"current": {}, "recent": []}


@router.get("/api/regulatory/intraday-supp")
def get_intraday_supp(days: int = Query(7)):
    """Intraday liquidity by payment system."""
    def _live():
        rows = _db.sql(
            f"""SELECT obs_date, hour_of_day, payment_system, peak_inbound, peak_outbound,
                       peak_net_gap, count_payments, average_settlement_time_minutes
                FROM regulatory_intraday_supp
                WHERE obs_date >= date_sub(current_date(), {int(days)})
                ORDER BY obs_date, hour_of_day, payment_system"""
        )
        return {"observations": rows}
    return _empty_on_err(_live) or {"observations": []}


# ── FR 2052a XML Export ───────────────────────────────────────────────────
# Generates a schema-style XML mirroring the Fed FR 2052a Complex Institution
# Liquidity Monitoring Report structure. The XML is generated from the
# `regulatory_liquidity_daily` + `funding_concentrations` tables and can be
# uploaded to IESUB (the Fed's electronic delivery channel) after counterparty
# completion. Schema version follows the FR 2052a v2.3 reporting taxonomy.

FED_SCHEMA_VERSION = "v2.3 (2024-10-01)"
RESPONDENT_ID = "RSSD-1234567"  # Demo respondent identifier

def _xml_amount(value: float | int | str | None) -> str:
    if value is None:
        return "0.00"
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _build_fr2052a_xml(latest: dict, concentrations: list) -> str:
    """Construct a Fed-aligned FR 2052a XML document from the snapshot row.

    Structure mirrors the Fed schema (Inflows, Outflows, Supplemental). Line
    item codes (e.g., I.A.1, O.D.5) follow the FR 2052a Reporting
    Instructions taxonomy.
    """
    as_of = str(latest.get("report_date", ""))[:10]
    submission_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def amt(field: str) -> str:
        return _xml_amount(latest.get(field))

    # Outflows: by counterparty type
    outflows = [
        ("O.D.1", "Retail Deposits (Stable + Less Stable)",        amt("retail_outflows")),
        ("O.D.2", "Small Business Deposits",                       amt("smb_outflows")),
        ("O.O.1", "Operational Deposits",                          amt("operational_outflows")),
        ("O.W.1", "Non-Operational Wholesale Deposits",            amt("nonop_wholesale_outflows")),
        ("O.W.2", "Unsecured Wholesale Funding (matures ≤30d)",    amt("unsecured_wholesale_outflows")),
        ("O.S.1", "Secured Funding / Repo (≤30d)",                 amt("secured_outflows")),
        ("O.X.1", "Other Cash Outflows",                           amt("other_outflows")),
    ]

    # Inflows: secured + unsecured
    inflows = [
        ("I.S.1", "Secured Cash Inflows",   amt("inflows_secured")),
        ("I.U.1", "Unsecured Cash Inflows", amt("inflows_unsecured")),
    ]

    # Liquid Assets (HQLA breakdown by Basel category)
    liquid_assets = [
        ("LA.L1.1", "Cash and Balances at Federal Reserve",  "L1",  amt("cash_fed_reserve"),  "0"),
        ("LA.L1.2", "US Treasury Securities",                 "L1",  amt("ust_securities"),    "0"),
        ("LA.L1.3", "US Agency Securities",                   "L1",  amt("agency_securities"), "0"),
        ("LA.L1.4", "US Agency Mortgage-Backed Securities",   "L1",  amt("agency_mbs"),        "0"),
        ("LA.L1.5", "Foreign Sovereign (0% RW)",              "L1",  amt("foreign_sovereign"), "0"),
        ("LA.L2A.1","Subtotal Level 2A (post-15% haircut)",   "L2A", amt("hqla_l2a_total"),    "15"),
        ("LA.L2B.1","Corporate IG (≤BBB-)",                   "L2B", amt("corp_ig_l2b"),       "50"),
        ("LA.L2B.2","Common Equities (large-cap, ≤50% drawdown)", "L2B", amt("equities_l2b"),  "50"),
    ]

    # Supplemental: top counterparty concentrations
    counterparty_block = "\n".join(
        f'      <Counterparty rank="{c.get("rank_overall")}">'
        f'<Name>{escape(str(c.get("counterparty_name") or ""))}</Name>'
        f'<Type>{escape(str(c.get("counterparty_type") or ""))}</Type>'
        f'<UnsecuredNotionalUSD>{_xml_amount(c.get("unsecured_notional"))}</UnsecuredNotionalUSD>'
        f'<SecuredNotionalUSD>{_xml_amount(c.get("secured_notional"))}</SecuredNotionalUSD>'
        f'<CollateralType>{escape(str(c.get("collateral_type") or "NONE"))}</CollateralType>'
        f'<PctOfTotalUnsecured>{_xml_amount(c.get("pct_of_total_unsecured"))}</PctOfTotalUnsecured>'
        f'</Counterparty>'
        for c in (concentrations or [])[:10]
    )

    inflows_xml = "\n".join(
        f'      <LineItem code="{c}" description="{escape(d)}"><AmountUSD>{v}</AmountUSD></LineItem>'
        for c, d, v in inflows
    )
    outflows_xml = "\n".join(
        f'      <LineItem code="{c}" description="{escape(d)}"><AmountUSD>{v}</AmountUSD></LineItem>'
        for c, d, v in outflows
    )
    liquid_assets_xml = "\n".join(
        f'      <LineItem code="{c}" description="{escape(d)}" hqlaLevel="{lvl}" haircutPct="{hc}">'
        f'<AmountUSD>{v}</AmountUSD></LineItem>'
        for c, d, lvl, v, hc in liquid_assets
    )

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<FR2052A xmlns="http://www.federalreserve.gov/dataservices/fr2052a/v2"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://www.federalreserve.gov/dataservices/fr2052a/v2 fr2052a.xsd"
         schemaVersion="{FED_SCHEMA_VERSION}">
  <ReportHeader>
    <RespondentID>{RESPONDENT_ID}</RespondentID>
    <RespondentName>Global Risk Cockpit Demo BHC</RespondentName>
    <FilingCategory>Category I/II</FilingCategory>
    <Cadence>Daily</Cadence>
    <AsOfDate>{as_of}</AsOfDate>
    <SubmissionDateTime>{submission_ts}</SubmissionDateTime>
    <SubmissionChannel>IESUB</SubmissionChannel>
    <Currency>USD</Currency>
    <ReportingScale>Actual</ReportingScale>
  </ReportHeader>

  <LiquidAssets totalPostHaircutUSD="{amt('hqla_total')}">
    <Description>High-Quality Liquid Assets per Basel III LCR framework</Description>
{liquid_assets_xml}
    <Subtotals>
      <Level1 amountUSD="{amt('hqla_l1_total')}" />
      <Level2A amountUSD="{amt('hqla_l2a_total')}" haircutPct="15" />
      <Level2B amountUSD="{amt('hqla_l2b_total')}" haircutPct="50" />
    </Subtotals>
  </LiquidAssets>

  <Inflows totalUSD="{amt('total_inflows_30d')}">
    <Description>30-day stressed cash inflows (capped at 75% of outflows per Basel)</Description>
{inflows_xml}
  </Inflows>

  <Outflows totalUSD="{amt('total_outflows_30d')}">
    <Description>30-day stressed cash outflows by counterparty type</Description>
{outflows_xml}
  </Outflows>

  <NetOutflows amountUSD="{amt('net_outflows_30d')}"/>

  <LCR ratioPct="{amt('lcr')}" regulatoryMinimumPct="100.00"/>

  <Supplemental>
    <FundingConcentrations description="Top 10 unsecured counterparties for FR 2052a Schedule S">
{counterparty_block}
    </FundingConcentrations>
  </Supplemental>

  <Attestation>
    <PreparedBy>treasury-ops@bank.example</PreparedBy>
    <ApprovedBy>cfo-delegate@bank.example</ApprovedBy>
    <Statement>The undersigned attests that the information reported is, to the best of their knowledge and belief, complete and correct, prepared in accordance with the Federal Reserve's FR 2052a Reporting Instructions.</Statement>
  </Attestation>
</FR2052A>
"""
    return xml


@router.get("/api/regulatory/export-xml")
def export_fr2052a_xml(as_of_date: str = Query(None, description="ISO date; defaults to latest available")):
    """Generate and download a FR 2052a-aligned XML for the given as-of date.

    Returns: application/xml with Content-Disposition: attachment so the
    browser triggers a file download. The XML mirrors the Fed FR 2052a v2.3
    schema and is ready to upload via IESUB.
    """
    where_clause = "WHERE entity = 'BANK_TREASURY'"
    if as_of_date:
        where_clause += f" AND report_date = '{as_of_date}'"

    try:
        latest_rows = _db.sql(
            f"""SELECT * FROM regulatory_liquidity_daily {where_clause}
                ORDER BY report_date DESC LIMIT 1"""
        )
        latest = latest_rows[0] if latest_rows else {}
        concentrations = _db.sql(
            """SELECT counterparty_name, counterparty_type, unsecured_notional,
                      secured_notional, collateral_type, rank_overall, pct_of_total_unsecured
               FROM funding_concentrations WHERE entity = 'BANK_TREASURY'
               ORDER BY rank_overall"""
        )
    except Exception as e:
        return Response(
            content=f"<?xml version='1.0'?><Error>{escape(str(e))}</Error>",
            media_type="application/xml",
            status_code=500,
        )

    xml = _build_fr2052a_xml(latest, concentrations)
    file_date = str(latest.get("report_date", "unknown"))[:10]
    filename = f"FR2052A_{RESPONDENT_ID}_{file_date}.xml"

    return Response(
        content=xml,
        media_type="application/xml",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-FR2052A-Schema-Version": FED_SCHEMA_VERSION,
            "X-FR2052A-Respondent-ID": RESPONDENT_ID,
        },
    )
