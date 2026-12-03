"""Data service for querying Ironshore gold + ML tables via SQL warehouse.

Key tables:
  gold.portfolio_health_scorecard: company_id, company_name, quarter, risk_score, overall_status
  gold.portfolio_kpis_quarterly: company_id, quarter, revenue, ebitda, leverage, dscr, interest_coverage, ebitda_margin
  gold.covenant_compliance: company_id, quarter, covenant_type, threshold, actual_value, headroom, status
  gold.fund_performance: fund_id, quarter, nav, irr, moic, dpi, called_capital, distributions
  gold.portfolio_companies: company_id, company_name, sector, fund, investment_date, ...
  gold.mgmt_commentary_themes: company_id, quarter, theme, sentiment, summary
  ml.credit_risk_predictions: company_id, quarter, risk_probability, risk_band, prediction_date
  ml.quant_analytics_summary: company_id, quarter, summary metrics
  ironshore_capital_catalog.legacy_dw.historical_fund_performance: fund_id (SEI-*), fund_name, ...
  ironshore_capital_catalog.legacy_dw.client_accounts: client_id, client_name, ssn, tax_id, ...
  gold.client_accounts: managed table with declarative SET MASK on ssn/tax_id
"""

import os
import json
import subprocess
import logging
import re
from pathlib import PurePosixPath
from contextlib import contextmanager
from typing import Any

from databricks import sql as dbsql

logger = logging.getLogger(__name__)

CATALOG = os.getenv("DATABRICKS_CATALOG", "ironshore_capital_catalog")
CLI_PROFILE = os.getenv("DATABRICKS_CLI_PROFILE", "ironshore-capital")


def _host() -> str:
    raw = os.getenv("DATABRICKS_HOST", "")
    return raw.replace("https://", "").replace("http://", "").rstrip("/")


def _token() -> str:
    """Get auth token. Deployed apps use SDK default auth (SP OAuth); local dev uses CLI."""
    # 1. Explicit PAT from env (only for local dev if set)
    static = os.getenv("DATABRICKS_TOKEN", "")
    if static:
        return static

    # 2. Databricks SDK default auth (works for deployed apps with SP OAuth)
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        config = w.config
        header = config.authenticate()
        auth_value = header.get("Authorization", "")
        if auth_value.startswith("Bearer "):
            return auth_value[7:]
    except Exception as e:
        logger.debug(f"SDK default auth failed: {e}")

    # 3. Local dev fallback: fresh token from CLI (auto-refreshes OAuth)
    try:
        result = subprocess.run(
            ["databricks", "auth", "token", "--profile", CLI_PROFILE],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            token = json.loads(result.stdout).get("access_token", "")
            if token:
                return token
    except Exception as e:
        logger.debug(f"CLI token refresh failed: {e}")

    return ""


def _warehouse_id() -> str:
    return os.getenv("SQL_WAREHOUSE_ID", "")


def _ingestion_name_to_volume_name(file_name: str) -> str:
    """Map ingestion log file_name to actual filename on disk in UC Volumes.

    Ingestion log uses longer names (compliance_certificate, management_letter)
    while generate_pdfs.py wrote shorter names (compliance_cert, mgmt_letter).
    Credit agreements in the volume have no quarter suffix.
    """
    import re
    name = (file_name
            .replace("compliance_certificate", "compliance_cert")
            .replace("management_letter", "mgmt_letter"))
    # Some generated PDFs use the singular form on disk.
    name = name.replace("financial_statements", "financial_statement")

    # Credit agreements on disk have no quarter suffix: Company_credit_agreement.pdf
    if "credit_agreement" in name.lower():
        name = re.sub(r"_credit_agreement_Q\d+_\d{4}\.pdf$", "_credit_agreement.pdf", name)
    return name


def _sanitize_doc_id(doc_id: str | None) -> str | None:
    if not doc_id:
        return None
    safe = PurePosixPath(doc_id).name
    return safe.replace("'", "''")


def _document_file_candidates(file_name: str) -> list[str]:
    safe_name = PurePosixPath(file_name).name
    candidates = [safe_name]

    translated = _ingestion_name_to_volume_name(safe_name)
    if translated not in candidates:
        candidates.append(translated)

    if "credit_agreement" in safe_name.lower():
        credit_base = re.sub(r"_Q\d+_\d{4}\.pdf$", ".pdf", translated)
        if credit_base not in candidates:
            candidates.append(credit_base)

    return candidates


def _document_volume_dir(file_name: str) -> str:
    lower = file_name.lower()
    if "compliance_certificate" in lower or "compliance_cert" in lower:
        return "compliance_certificates"
    if "management_letter" in lower or "mgmt_letter" in lower:
        return "management_letters"
    if "credit_agreement" in lower:
        return "credit_agreements"
    if "investment_memo" in lower:
        return "investment_memos"
    return "financial_statements"


def get_document_volume_paths(file_name: str, quarter: str | None = None) -> list[str]:
    safe_doc = _sanitize_doc_id(file_name)
    if not safe_doc:
        return []

    candidates = _document_file_candidates(safe_doc)
    conditions = " OR ".join([f"file_name = '{name}'" for name in candidates])

    rows = query(f"""
        SELECT volume_path, file_name, quarter, document_type
        FROM {CATALOG}.bronze.quarterly_documents
        WHERE {conditions}
        ORDER BY CASE
            WHEN file_name = '{safe_doc}' THEN 0
            WHEN file_name = '{candidates[1] if len(candidates) > 1 else safe_doc}' THEN 1
            ELSE 2
        END
    """, schema="bronze")

    paths: list[str] = []
    for row in rows:
        path = row.get("volume_path")
        if not isinstance(path, str):
            continue

        normalized_candidates = [path]
        if path.startswith("/Volumes/ironshore_capital/"):
            normalized_candidates.insert(0, path.replace(
                "/Volumes/ironshore_capital/",
                f"/Volumes/{CATALOG}/",
                1,
            ))

        for candidate in normalized_candidates:
            if candidate not in paths:
                paths.append(candidate)

    # Metadata table paths are stale in this workspace; prefer known document-intelligence volume layout.
    doc_dir = _document_volume_dir(safe_doc)
    for name in candidates:
        candidate = f"/Volumes/{CATALOG}/document_intelligence/quarterly_packages/{doc_dir}/{name}"
        if candidate not in paths:
            paths.insert(0, candidate)
    return paths


def get_document_volume_path(file_name: str, quarter: str) -> str:
    paths = get_document_volume_paths(file_name, quarter)
    if not paths:
        raise FileNotFoundError(f"No volume path found for document: {file_name}")
    return paths[0]


@contextmanager
def _connection(schema: str = "gold"):
    connect_args = dict(
        server_hostname=_host(),
        http_path=f"/sql/1.0/warehouses/{_warehouse_id()}",
        catalog=CATALOG,
        schema=schema,
    )
    token = _token()
    if token:
        connect_args["access_token"] = token
    conn = dbsql.connect(**connect_args)
    try:
        yield conn
    finally:
        conn.close()


def _sanitize_value(v: Any) -> Any:
    """Convert Decimal, date, datetime etc. to JSON-safe primitives."""
    if v is None:
        return None
    import decimal, datetime
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return v.decode("utf-8", errors="replace")
    return v


def query(sql: str, schema: str = "gold") -> list[dict]:
    logger.debug(f"Executing SQL: {sql[:120]}...")
    with _connection(schema) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql)
            if cursor.description is None:
                return []
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            return [
                {col: _sanitize_value(val) for col, val in zip(columns, row)}
                for row in rows
            ]
        finally:
            cursor.close()


def _latest_quarter_subquery(table: str, date_column: str) -> str:
    return f"(SELECT quarter FROM {table} ORDER BY {date_column} DESC, quarter DESC LIMIT 1)"


def _latest_quarter(table: str, date_column: str, schema: str = "gold") -> str | None:
    rows = query(
        f"SELECT quarter FROM {table} ORDER BY {date_column} DESC, quarter DESC LIMIT 1",
        schema=schema,
    )
    return rows[0]["quarter"] if rows else None


# ── Portfolio Health ─────────────────────────────────────────────────

def _sanitize_quarter(q: str | None) -> str | None:
    """Validate quarter format to prevent SQL injection."""
    import re
    if q and re.match(r'^Q[1-4] \d{4}$', q):
        return q
    return None


def _sanitize_company_id(cid: str | None) -> str | None:
    """Validate company_id format to prevent SQL injection."""
    import re
    if cid and re.match(r'^PC-\d{3}$', cid):
        return cid
    return None


def get_scorecard(quarter: str | None = None) -> list[dict]:
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("portfolio_kpis_quarterly", "quarter_end_date")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        SELECT company_id, company_name, sector, fund_name, quarter,
               composite_risk_score AS risk_score, status AS overall_status,
               covenant_status, revenue_ltm, ebitda_ltm, ebitda_margin,
               total_debt_ebitda AS leverage, interest_coverage, dscr,
               min_covenant_headroom, mgmt_sentiment, confidence_tier
        FROM portfolio_health_scorecard
        {where}
        ORDER BY composite_risk_score DESC
    """)


def get_kpis(quarter: str | None = None) -> list[dict]:
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("portfolio_kpis_quarterly", "quarter_end_date")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        SELECT company_id, company_name, quarter, revenue_ltm AS revenue,
               ebitda_ltm AS ebitda, leverage, dscr, interest_coverage,
               ebitda_margin, status, free_cash_flow,
               top_customer_concentration_pct, ebitda_vs_underwriting_pct
        FROM portfolio_kpis_quarterly
        {where}
        ORDER BY company_id
    """)


def get_kpi_trends(company_id: str | None = None) -> list[dict]:
    cid = _sanitize_company_id(company_id)
    where = f"WHERE company_id = '{cid}'" if cid else ""
    return query(f"""
        SELECT company_id, quarter, revenue_ltm AS revenue, ebitda_ltm AS ebitda,
               leverage, dscr, interest_coverage, ebitda_margin
        FROM portfolio_kpis_quarterly
        {where}
        ORDER BY company_id,
               CAST(SUBSTRING(quarter, 4) AS INT),
               CAST(SUBSTRING(quarter, 2, 1) AS INT)
    """)


# ── Covenants ────────────────────────────────────────────────────────

def get_covenants(quarter: str | None = None) -> list[dict]:
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("covenant_compliance", "quarter_end_date")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        WITH cur AS (
            SELECT company_id, company_name, quarter, covenant_name,
                   covenant_type, covenant_direction, threshold, tested_value AS actual_value,
                   headroom, headroom_pct, compliance_status AS status,
                   severity, headroom_category, cure_right_available,
                   source_document, extraction_confidence, cure_right_reference, notes,
                   LAG(headroom) OVER (
                       PARTITION BY company_id, covenant_name ORDER BY quarter_end_date
                   ) AS prior_headroom
            FROM covenant_compliance
        )
        SELECT company_id, company_name, quarter, covenant_name,
               covenant_type, covenant_direction, threshold, actual_value,
               headroom, headroom_pct, status,
               severity, headroom_category, cure_right_available,
               source_document, extraction_confidence, cure_right_reference, notes,
               ROUND(headroom - prior_headroom, 4) AS headroom_qoq
        FROM cur
        {where}
        ORDER BY status DESC, headroom ASC
    """)


def get_covenant_history(company_id: str) -> list[dict]:
    cid = _sanitize_company_id(company_id)
    if not cid:
        return []
    return query(f"""
        SELECT company_id, quarter, covenant_name, covenant_type, threshold,
               tested_value AS actual_value, headroom, compliance_status AS status
        FROM covenant_compliance
        WHERE company_id = '{cid}'
        ORDER BY CAST(SUBSTRING(quarter, 4) AS INT),
               CAST(SUBSTRING(quarter, 2, 1) AS INT),
               covenant_name
    """)


# ── Fund Performance ─────────────────────────────────────────────────

def get_fund_performance() -> list[dict]:
    return query("""
        SELECT ACCOUNT_ID AS fund_id, fund_name, AS_OF_DATE AS quarter,
               total_nav AS nav, pe_moic AS moic,
               num_positions, total_market_value, pe_allocation_pct
        FROM fund_performance
        ORDER BY ACCOUNT_ID, AS_OF_DATE
    """)


# ── Commentary Themes ────────────────────────────────────────────────

def get_commentary(quarter: str | None = None) -> list[dict]:
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("mgmt_commentary_themes", "quarter_end_date")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    # Prefer AI-enriched table (ai_gen summaries); fall back to base table
    try:
        rows = query(f"""
            SELECT company_id, company_name, quarter, theme, sentiment,
                   source_text_excerpt AS summary, theme_category, sentiment_score
            FROM mgmt_commentary_ai_enriched
            {where}
            ORDER BY company_id
        """)
        if rows:
            return rows
    except Exception:
        pass
    return query(f"""
        SELECT company_id, company_name, quarter, theme, sentiment,
               source_text_excerpt AS summary, theme_category, sentiment_score
        FROM mgmt_commentary_themes
        {where}
        ORDER BY company_id
    """)


# ── Credit Risk Predictions ─────────────────────────────────────────

def get_predictions(quarter: str | None = None) -> list[dict]:
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("ml.credit_risk_predictions", "scored_at", schema="ml")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        SELECT company_id, company_name, quarter, risk_score AS risk_probability,
               risk_band, risk_rank, scored_at AS prediction_date, sector, fund_name
        FROM ml.credit_risk_predictions
        {where}
        ORDER BY risk_score DESC
    """, schema="ml")


# ── Quant Analytics Summary ────────────────────────────────────────────

def get_quant_summary(quarter: str | None = None) -> list[dict]:
    """Join predictions + KPIs + covenants for quant analytics view.

    Computes stress-test metrics (EBITDA -10% shock) and concentration
    data client-side from existing gold tables, avoiding dependency on
    the quant_analytics_summary table which may not have been refreshed.
    """
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("ml.credit_risk_predictions", "scored_at", schema="ml")
    where = f"AND p.quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        SELECT
            p.company_id, p.company_name, p.quarter,
            p.risk_score AS risk_probability, p.risk_band,
            k.revenue_ltm, k.ebitda_ltm, k.ebitda_margin,
            k.leverage, k.dscr, k.interest_coverage,
            k.top_customer_concentration_pct,
            -- Stress test: EBITDA -10%
            k.ebitda_ltm * 0.9 AS stress_ebitda,
            CASE WHEN k.ebitda_ltm * 0.9 > 0
                 THEN (k.leverage * k.ebitda_ltm) / (k.ebitda_ltm * 0.9)
                 ELSE NULL END AS stress_leverage,
            CASE WHEN k.ebitda_ltm * 0.9 > 0
                 THEN k.dscr * 0.9
                 ELSE NULL END AS stress_dscr
        FROM ml.credit_risk_predictions p
        JOIN gold.portfolio_kpis_quarterly k
            ON p.company_id = k.company_id AND p.quarter = k.quarter
        WHERE 1=1 {where}
        ORDER BY p.risk_score DESC
    """, schema="ml")


# ── Quant Executive Summary (from notebook output) ────────────────────

def get_quant_executive_summary(quarter: str | None = None) -> list[dict]:
    """Return the executive summary written by the quant analytics notebook."""
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("ml.quant_analytics_summary", "analysis_date", schema="ml")
    where = f"WHERE quarter = '{latest_quarter}'" if latest_quarter else ""
    return query(f"""
        SELECT quarter, analysis_date, total_companies,
               red_count, yellow_count, green_count,
               avg_risk_score, highest_risk_company, highest_risk_score,
               hhi_index, portfolio_median_leverage,
               stress_scenario, stress_new_breaches, stress_breach_companies,
               prev_quarter, qoq_band_changes
        FROM ml.quant_analytics_summary
        {where}
        ORDER BY analysis_date DESC
        LIMIT 1
    """, schema="ml")


# ── Data Freshness ─────────────────────────────────────────────────────

def get_data_freshness() -> dict:
    """Return latest quarter and approximate refresh timestamp from gold tables."""
    try:
        latest_quarter = _latest_quarter("portfolio_kpis_quarterly", "quarter_end_date")
        if not latest_quarter:
            return {"latest_quarter": None, "company_count": 0}
        count_rows = query(f"""
            SELECT COUNT(DISTINCT company_id) AS company_count
            FROM portfolio_health_scorecard
            WHERE quarter = '{latest_quarter}'
        """)
        company_count = count_rows[0]["company_count"] if count_rows else 0
        return {"latest_quarter": latest_quarter, "company_count": company_count}
    except Exception as e:
        logger.error(f"Data freshness query failed: {e}")
        return {"latest_quarter": None, "company_count": 0}


# ── Document Intelligence ─────────────────────────────────────────────

def get_documents(quarter: str | None = None) -> list[dict]:
    """Return quarterly documents from ingestion log.

    Credit agreements are excluded from the quarterly browser, but documents are not filtered out
    just because a file path cannot currently be resolved.
    """
    q = _sanitize_quarter(quarter)
    latest_quarter = q or _latest_quarter("document_ingestion_log", "ingestion_timestamp")
    where = ["UPPER(COALESCE(doc_type, '')) <> 'CREDIT AGREEMENT'"]
    if latest_quarter:
        where.append(f"quarter = '{latest_quarter}'")
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    return query(f"""
        SELECT company_id, company_name, sector, fund_name,
               quarter, doc_type, file_name, file_size_bytes,
               ingestion_timestamp, classification_result,
               extraction_status, extraction_confidence,
               confidence_tier, processing_stage
        FROM document_ingestion_log
        {where_sql}
        ORDER BY company_name, file_name
    """)


def _infer_extraction_doc_name(file_name: str) -> tuple[str, str]:
    """Map ingestion log file_name to extraction table source_document and doc category.

    Ingestion log uses: ``{Company}_financial_statement_{Q}.pdf``
    Extraction tables use: ``{Company}_financial_statement_{Q}.pdf`` (financials),
                           ``{Company}_compliance_cert_{Q}.pdf``  (covenants),
                           ``{Company}_mgmt_letter_{Q}.pdf``      (commentary).
    """
    lower = file_name.lower()
    if "compliance_certificate" in lower:
        return file_name.replace("compliance_certificate", "compliance_cert"), "covenant"
    if "management_letter" in lower:
        return file_name.replace("management_letter", "mgmt_letter"), "commentary"
    if "financial_statement" in lower:
        return file_name, "financial"
    if "credit_agreement" in lower:
        return file_name, "credit_agreement"
    return file_name, "financial"


def get_document_extractions(doc_id: str | None = None) -> list[dict]:
    """Return extracted fields for a document from available tables.

    Supports mismatched naming conventions by trying both ingestion and translated filenames.
    """
    if not doc_id:
        return []

    safe_ingestion_name = _sanitize_doc_id(doc_id)
    if not safe_ingestion_name:
        return []

    source_doc, doc_category = _infer_extraction_doc_name(safe_ingestion_name)
    candidates = []
    for name in [safe_ingestion_name, source_doc]:
        if name and name not in candidates:
            candidates.append(name)
    doc_filter = " OR ".join([f"source_document = '{name}'" for name in candidates])

    if doc_category == "financial":
        return query(f"""
            SELECT company_id, quarter, source_page as page,
                   extraction_confidence as confidence,
                   CASE WHEN extraction_confidence >= 0.95 THEN 'High'
                        WHEN extraction_confidence >= 0.85 THEN 'Medium'
                        ELSE 'Low - Review Required' END as confidence_tier,
                   'financial' as extraction_type,
                   revenue_ltm, revenue_qtr, revenue_growth_qoq,
                   ebitda_ltm, ebitda_qtr as ebitda_qtr, ebitda_margin,
                   total_debt, net_debt, cash,
                   total_debt_ebitda, net_debt_ebitda,
                   interest_coverage, dscr,
                   operating_cash_flow, free_cash_flow, capex,
                   top_customer_concentration_pct,
                   CASE WHEN total_debt_ebitda > 4.5 THEN true ELSE false END as high_leverage_flag,
                   CASE WHEN interest_coverage < 2.5 THEN true ELSE false END as low_coverage_flag,
                   CASE WHEN dscr < 1.25 THEN true ELSE false END as low_dscr_flag,
                   CASE WHEN top_customer_concentration_pct > 0.30 THEN true ELSE false END as concentration_risk_flag,
                   CASE WHEN ebitda_margin_change_qoq_bps < -200 THEN true ELSE false END as margin_decline_flag
            FROM {CATALOG}.bronze.extracted_financials
            WHERE {doc_filter}
        """, schema="bronze")

    if doc_category == "covenant":
        return query(f"""
            SELECT company_id, quarter, source_page as page,
                   extraction_confidence as confidence,
                   'covenant' as extraction_type,
                   covenant_name, covenant_type, covenant_direction,
                   threshold, tested_value, headroom, headroom_pct,
                   compliance_status, step_down_schedule,
                   cure_right_available, cure_right_reference, notes,
                   CASE WHEN compliance_status = 'Breach' AND NOT cure_right_available THEN 'CRITICAL'
                        WHEN compliance_status = 'Breach' AND cure_right_available THEN 'WARNING'
                        WHEN headroom_pct < 0.10 THEN 'WATCH'
                        ELSE 'OK' END as severity,
                   CASE WHEN headroom_pct < 0.10 THEN 'Tight'
                        WHEN headroom_pct < 0.25 THEN 'Adequate'
                        ELSE 'Comfortable' END as headroom_category
            FROM {CATALOG}.bronze.extracted_covenants
            WHERE {doc_filter}
        """, schema="bronze")

    if doc_category == "commentary":
        return query(f"""
            SELECT company_id, quarter, source_page as page,
                   confidence_score as confidence,
                   'commentary' as extraction_type,
                   theme, sentiment, source_text_excerpt,
                   CASE WHEN theme IN ('Revenue Growth', 'New Contract Win', 'Margin Expansion', 'Market Share Gain') THEN 'Growth'
                        WHEN theme IN ('Operational Efficiency', 'Margin Expansion') THEN 'Profitability'
                        WHEN theme IN ('Customer Concentration', 'Supply Chain Risk', 'One-Time Charges', 'Competitive Pressure') THEN 'Risk'
                        WHEN theme IN ('Capex Acceleration') THEN 'Investment'
                        WHEN theme IN ('Management Transition', 'Regulatory Update') THEN 'Governance'
                        ELSE 'Other' END as theme_category,
                   CASE WHEN sentiment = 'Positive' THEN 1
                        WHEN sentiment = 'Neutral' THEN 0
                        WHEN sentiment = 'Concerning' THEN -1
                        WHEN sentiment = 'Negative' THEN -2
                        ELSE 0 END as sentiment_score
            FROM {CATALOG}.bronze.extracted_commentary
            WHERE {doc_filter}
        """, schema="bronze")

    return []


# ── Position Intelligence (Cross-Source) ──────────────────────────────

def get_position_intelligence() -> list[dict]:
    return query("""
        SELECT ACCOUNT_CODE, ACCOUNT_NAME, SECURITY_ID, CUSIP, TICKER,
               SECURITY_DESC, ASSET_CLASS, INSTRUMENT_TYPE, POSITION_DATE,
               market_value, cost_basis, unrealized_pnl,
               cr_price, cr_price_source, pct_of_nav,
               SECTOR_CLASSIFICATION, cr_credit_rating,
               GS_SECURITY_ID, gs_security_name, gs_issuer_name,
               gs_industry_sector, gs_credit_rating, GOLDEN_COPY_FLAG,
               bb_last_price, bb_bid, bb_ask, bb_pricing_date,
               price_variance_pct, bbg_price_quality, bbg_rating_sp,
               compliance_total_checks, compliance_passed, compliance_failed,
               compliance_warnings, compliance_overrides, compliance_has_escalation,
               addepar_portfolio_name, addepar_strategy, addepar_aum,
               enrichment_status, source_coverage,
               has_goldensource, has_bloomberg, has_compliance, has_addepar,
               data_quality_score
        FROM position_intelligence
        ORDER BY data_quality_score DESC, market_value DESC
    """)


def get_position_intelligence_summary() -> dict:
    rows = query("""
        SELECT
            COUNT(*) AS total_positions,
            SUM(market_value) AS total_market_value,
            ROUND(AVG(data_quality_score), 1) AS avg_data_quality,
            SUM(has_goldensource) AS goldensource_count,
            SUM(has_bloomberg) AS bloomberg_count,
            SUM(has_compliance) AS compliance_count,
            SUM(has_addepar) AS addepar_count,
            SUM(CASE WHEN source_coverage = 'FULL' THEN 1 ELSE 0 END) AS full_coverage_count,
            SUM(CASE WHEN source_coverage = 'PARTIAL' THEN 1 ELSE 0 END) AS partial_coverage_count,
            SUM(CASE WHEN source_coverage = 'MASTER_ONLY' THEN 1 ELSE 0 END) AS master_only_count,
            SUM(CASE WHEN source_coverage = 'CR_ONLY' THEN 1 ELSE 0 END) AS cr_only_count,
            SUM(CASE WHEN enrichment_status = 'PRICE_MISMATCH' THEN 1 ELSE 0 END) AS price_mismatch_count,
            SUM(CASE WHEN enrichment_status = 'NO_MASTER_MATCH' THEN 1 ELSE 0 END) AS no_master_match_count,
            SUM(CASE WHEN compliance_failed > 0 THEN 1 ELSE 0 END) AS compliance_failures_count,
            SUM(CASE WHEN bbg_price_quality = 'STALE' THEN 1 ELSE 0 END) AS stale_price_count,
            COUNT(DISTINCT ACCOUNT_CODE) AS unique_accounts,
            COUNT(DISTINCT ASSET_CLASS) AS unique_asset_classes
        FROM position_intelligence
    """)
    return rows[0] if rows else {}


# ── Federation (Legacy DW) ───────────────────────────────────────────

def get_legacy_fund_performance() -> list[dict]:
    return query("""
        SELECT fund_id, fund_name, vintage_year, reporting_date,
               total_nav, net_irr, moic, dpi, called_capital, distributions
        FROM ironshore_capital_catalog.legacy_dw.historical_fund_performance
        ORDER BY fund_id, reporting_date
    """)


def get_legacy_client_accounts() -> list[dict]:
    """Query managed client_accounts table (declarative SET MASK on ssn/tax_id)."""
    return query(f"""
        SELECT client_id, client_name, client_type, fund_id,
               commitment_amount, funded_amount, distributions_received,
               aum, strategy, advisor_name, status, ssn, tax_id
        FROM {CATALOG}.gold.client_accounts
        WHERE UPPER(COALESCE(TRIM(status), '')) = 'ACTIVE'
        ORDER BY aum DESC
    """)


def toggle_column_masking(action: str) -> dict:
    """Set or unset declarative column masks on gold.client_accounts.

    action: 'set' applies masks, 'unset' removes them.
    Requires the caller to have ALTER permission on the table.
    """
    table = f"{CATALOG}.gold.client_accounts"
    if action == "set":
        query(f"ALTER TABLE {table} ALTER COLUMN ssn SET MASK {CATALOG}.default.mask_ssn")
        query(f"ALTER TABLE {table} ALTER COLUMN tax_id SET MASK {CATALOG}.default.mask_tax_id")
        return {"status": "masks_applied", "columns": ["ssn", "tax_id"]}
    elif action == "unset":
        query(f"ALTER TABLE {table} ALTER COLUMN ssn DROP MASK")
        query(f"ALTER TABLE {table} ALTER COLUMN tax_id DROP MASK")
        return {"status": "masks_removed", "columns": ["ssn", "tax_id"]}
    else:
        raise ValueError(f"Invalid action: {action}. Must be 'set' or 'unset'.")


def get_federation_cross_join() -> list[dict]:
    """Cross-catalog JOIN: gold fund_performance + legacy DW historical_fund_performance.

    Demonstrates querying across Lakehouse and federated external DB in a single SQL statement.
    """
    return query("""
        SELECT
            g.ACCOUNT_ID                       AS fund_id,
            g.fund_name,
            g.AS_OF_DATE                       AS quarter,
            g.total_nav                        AS lakehouse_nav,
            l.total_nav                        AS legacy_nav,
            ROUND(g.total_nav - l.total_nav, 2) AS nav_delta,
            g.pe_moic                          AS lakehouse_moic,
            l.moic                             AS legacy_moic,
            g.num_positions,
            l.called_capital,
            l.distributions
        FROM ironshore_capital_catalog.gold.fund_performance g
        JOIN ironshore_capital_catalog.legacy_dw.historical_fund_performance l
          ON UPPER(TRIM(g.fund_name)) = UPPER(TRIM(l.fund_name))
         AND CAST(g.AS_OF_DATE AS DATE) = CAST(l.reporting_date AS DATE)
        ORDER BY g.ACCOUNT_ID, g.AS_OF_DATE
    """)
