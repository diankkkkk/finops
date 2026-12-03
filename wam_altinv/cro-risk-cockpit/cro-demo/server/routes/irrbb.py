"""IRRBB routes — Basel-prescribed rate shock scenarios, EVE/NII sensitivity.

Bank-level (BANK_TREASURY entity). EVE = Economic Value of Equity;
NII = Net Interest Income. Outlier test: ΔEVE >15% of Tier 1 capital
triggers Basel supervisory review.
"""
from fastapi import APIRouter
import server.db as _db

router = APIRouter()


def _empty_on_err(fn):
    try:
        return fn()
    except Exception as e:
        print(f"[irrbb] live query failed: {e}")
        return None


@router.get("/api/irrbb/scenarios")
def get_scenarios():
    """List the 6 Basel-prescribed scenarios."""
    def _live():
        rows = _db.sql(
            """SELECT scenario_id, scenario_name, scenario_type, shock_description,
                      parallel_bp, short_end_bp, long_end_bp, basel_prescribed
               FROM irrbb_scenarios ORDER BY scenario_id"""
        )
        return {"scenarios": rows}
    return _empty_on_err(_live) or {"scenarios": []}


@router.get("/api/irrbb/eve")
def get_eve_sensitivity():
    """Latest ΔEVE per scenario, joined with scenario metadata."""
    def _live():
        rows = _db.sql(
            """SELECT s.scenario_id, s.scenario_name, s.scenario_type,
                      s.shock_description, e.delta_eve_usd,
                      e.delta_eve_pct_cet1, e.breach_15pct, e.calc_date
               FROM irrbb_eve_sensitivity e
               JOIN irrbb_scenarios s ON s.scenario_id = e.scenario_id
               WHERE e.entity = 'BANK_TREASURY'
                 AND e.calc_date = (SELECT MAX(calc_date) FROM irrbb_eve_sensitivity)
               ORDER BY ABS(e.delta_eve_usd) DESC"""
        )
        return {"sensitivities": rows}
    return _empty_on_err(_live) or {"sensitivities": []}


@router.get("/api/irrbb/nii")
def get_nii_projection():
    """12-month forward NII projection per scenario."""
    def _live():
        rows = _db.sql(
            """SELECT n.scenario_id, s.scenario_name, n.projection_month,
                      n.nii_usd, n.delta_nii_usd
               FROM irrbb_nii_projection n
               JOIN irrbb_scenarios s ON s.scenario_id = n.scenario_id
               WHERE n.entity = 'BANK_TREASURY'
                 AND n.calc_date = (SELECT MAX(calc_date) FROM irrbb_nii_projection)
               ORDER BY n.scenario_id, n.projection_month"""
        )
        return {"projections": rows}
    return _empty_on_err(_live) or {"projections": []}


@router.get("/api/irrbb/repricing")
def get_repricing_gap():
    """Asset-liability repricing gap by bucket."""
    def _live():
        rows = _db.sql(
            """SELECT repricing_bucket, bucket_order, assets_usd, liabilities_usd,
                      gap_usd, cumulative_gap_usd
               FROM repricing_gap WHERE entity = 'BANK_TREASURY'
                 AND calc_date = (SELECT MAX(calc_date) FROM repricing_gap)
               ORDER BY bucket_order"""
        )
        return {"buckets": rows}
    return _empty_on_err(_live) or {"buckets": []}


@router.get("/api/irrbb/nmd")
def get_nmd_assumptions():
    """Non-maturity deposit behavioral assumptions."""
    def _live():
        rows = _db.sql(
            """SELECT product_name, beta_pct, decay_rate_annual,
                      core_stable_share, effective_duration, rationale
               FROM nmd_assumptions ORDER BY effective_duration DESC"""
        )
        return {"assumptions": rows}
    return _empty_on_err(_live) or {"assumptions": []}
