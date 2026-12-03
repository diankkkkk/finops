"""Liquidity routes — bank-level LCR, NSFR, HQLA, funding mix, intraday.

All endpoints operate on the consolidated bank entity (BANK_TREASURY), NOT
per-fund. Liquidity is a bank-wide regulatory metric.
"""
from fastapi import APIRouter, Query
from typing import Optional
import server.db as _db

router = APIRouter()


def _empty_on_err(fn):
    """Wrap a live query; return [] / {} on failure rather than 500."""
    try:
        return fn()
    except Exception as e:
        print(f"[liquidity] live query failed: {e}")
        return None


@router.get("/api/liquidity/snapshot")
def get_snapshot(days: int = Query(90)):
    """Latest LCR/NSFR/HQLA + N-day history for trend chart."""
    def _live():
        latest = _db.sql(
            """SELECT calc_date, hqla_level1, hqla_level2a, hqla_level2b, total_hqla,
                      net_outflows_30d, lcr, asf, rsf, nsfr, total_assets, funding_gap_1y
               FROM liquidity_daily WHERE entity = 'BANK_TREASURY'
               ORDER BY calc_date DESC LIMIT 1"""
        )
        history = _db.sql(
            f"""SELECT calc_date, total_hqla, net_outflows_30d, lcr, nsfr
                FROM liquidity_daily WHERE entity = 'BANK_TREASURY'
                ORDER BY calc_date DESC LIMIT {int(days)}"""
        )
        return {
            "latest":  latest[0] if latest else {},
            "history": list(reversed(history)),
        }
    result = _empty_on_err(_live)
    return result or {"latest": {}, "history": []}


@router.get("/api/liquidity/funding")
def get_funding():
    """Funding mix by category + cost + stable share."""
    def _live():
        rows = _db.sql(
            """SELECT source_id, source_name, source_category, notional_usd,
                      maturity_bucket, cost_bps, stable_share_pct
               FROM funding_sources WHERE entity = 'BANK_TREASURY'
               ORDER BY notional_usd DESC"""
        )
        return {"sources": rows}
    return _empty_on_err(_live) or {"sources": []}


@router.get("/api/liquidity/ladder")
def get_ladder():
    """Cash flow ladder by maturity bucket — drives the LCR view."""
    def _live():
        rows = _db.sql(
            """SELECT maturity_bucket, bucket_order, inflows_usd, outflows_usd,
                      net_usd, cumulative_net_usd
               FROM cashflow_ladder WHERE entity = 'BANK_TREASURY'
               ORDER BY bucket_order"""
        )
        return {"buckets": rows}
    return _empty_on_err(_live) or {"buckets": []}


@router.get("/api/liquidity/intraday")
def get_intraday(days: int = Query(7)):
    """Intraday liquidity observations — last N days, hourly."""
    def _live():
        rows = _db.sql(
            f"""SELECT obs_date, hour_of_day, peak_gap_usd,
                       payments_in_usd, payments_out_usd, net_settled_usd
                FROM intraday_liquidity_obs
                WHERE obs_date >= date_sub(current_date(), {int(days)})
                ORDER BY obs_date, hour_of_day"""
        )
        return {"observations": rows}
    return _empty_on_err(_live) or {"observations": []}


# ── Lakeflow Declarative Pipeline view ────────────────────────────────────
# These endpoints surface the LIVE pipeline output (gold_liquidity_daily +
# gold_intraday_peaks_daily) that's computed by the `grc-liquidity-pipeline`
# Lakeflow job, vs the static `liquidity_daily` table (which is the seed).

@router.get("/api/liquidity/pipeline-snapshot")
def get_pipeline_snapshot():
    """Live LCR + NSFR + HQLA from the Lakeflow `gold_liquidity_daily` table
    (produced by the bronze → silver → gold SDP pipeline), plus the latest
    pipeline-run timestamp for the "live freshness" badge."""
    def _live():
        latest = _db.sql(
            """SELECT as_of_date, hqla_l1_usd, hqla_l2a_usd, hqla_l2b_usd,
                      total_hqla_usd, est_30d_outflows_usd, lcr_pct,
                      est_stable_funding_usd, total_funding_usd, nsfr_pct,
                      _pipeline_ts
               FROM gold_liquidity_daily WHERE entity = 'BANK_TREASURY'
               ORDER BY as_of_date DESC LIMIT 1"""
        )
        history = _db.sql(
            """SELECT as_of_date, total_hqla_usd, est_30d_outflows_usd,
                      lcr_pct, nsfr_pct
               FROM gold_liquidity_daily WHERE entity = 'BANK_TREASURY'
               ORDER BY as_of_date DESC LIMIT 14"""
        )
        # Source-system layer stats (bronze/silver row counts) for the pipeline DAG panel
        layers = _db.sql(
            """SELECT 'bronze_treasury_holdings'  AS layer, 'bronze' AS tier, COUNT(*) AS rows FROM bronze_treasury_holdings
               UNION ALL SELECT 'silver_treasury_holdings', 'silver', COUNT(*) FROM silver_treasury_holdings
               UNION ALL SELECT 'bronze_funding_sources',   'bronze', COUNT(*) FROM bronze_funding_sources
               UNION ALL SELECT 'silver_funding_sources',   'silver', COUNT(*) FROM silver_funding_sources
               UNION ALL SELECT 'bronze_intraday_obs',      'bronze', COUNT(*) FROM bronze_intraday_obs
               UNION ALL SELECT 'silver_intraday_obs',      'silver', COUNT(*) FROM silver_intraday_obs
               UNION ALL SELECT 'gold_liquidity_daily',     'gold',   COUNT(*) FROM gold_liquidity_daily
               UNION ALL SELECT 'gold_intraday_peaks_daily','gold',   COUNT(*) FROM gold_intraday_peaks_daily"""
        )
        return {
            "latest":   latest[0] if latest else {},
            "history":  list(reversed(history)),
            "layers":   layers,
            "pipeline_name": "grc-liquidity-pipeline",
            "pipeline_id":   "7fa61167-4f83-4375-8cbd-d9ff80ff3394",
        }
    return _empty_on_err(_live) or {"latest": {}, "history": [], "layers": []}
