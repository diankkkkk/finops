"""Mock backend for the CFO Treasury Command Center demo.

Reference institution: a ~$70B US super-regional bank ("Databank"), USD only,
grounded in a FIBO-aligned data model. All figures are illustrative.

The tab sections (institution, alerts, command, alm, liquidity, capital, alco,
fednow) are served from `dashboard_sections_snapshot.json`, a checked-in export
of the governed Unity Catalog table `<catalog>.<schema>.dashboard_sections`.
That table is the single source of truth for every number the app shows; the
snapshot keeps mock mode, the seed scripts and the live app telling the same
story. Refresh it with `scripts/pull_dashboard_sections.py` after editing the
table, and re-seed the table from it with `scripts/seed_dashboard_sections.py`.
"""
import json
import os
from datetime import datetime
from typing import Optional

from backend import Backend

# --------------------------------------------------------------------------
# Anchor figures — the ~$70B balance sheet, kept in step with the snapshot.
# Used only by the specialised legacy endpoints below; the tab sections come
# from the snapshot itself.
# --------------------------------------------------------------------------
TOTAL_ASSETS_B = 69.5
DEPOSITS_B = 62.5
DEP_INSURED_B = 37.1          # 59.4%
DEP_UNINSURED_B = 25.4        # 40.6%
CASH_TOTAL_B = 6.5
FED_BALANCE_B = 3.20
LOANS_B = 49.2
HQLA_B = 13.8
CET1_RATIO = 13.9            # %
CET1_FLOOR = 7.0             # % regulatory minimum incl. buffers
CET1_CAPITAL_B = 6.9
RWA_B = 49.3
LCR_PCT = 130.9
NSFR_PCT = 114.5
NII_12M_B = 2.06
NIM_PCT = 3.27

FED_FUNDS_UPPER = 4.50      # mid-2026 rate environment

_SNAPSHOT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "dashboard_sections_snapshot.json")


def _as_of_display() -> str:
    return datetime.utcnow().strftime("%b %d, %Y %I:%M %p")


def _as_of_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_snapshot() -> dict:
    try:
        with open(_SNAPSHOT_PATH) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(
            "dashboard_sections_snapshot.json is missing or invalid — "
            "regenerate it with scripts/pull_dashboard_sections.py"
        ) from e


class MockBackend(Backend):
    """Serves the governed section snapshot; no warehouse required."""

    # ==================================================================
    # Full dashboard payload
    # ==================================================================
    def get_dashboard_data(self, access_token: Optional[str] = None) -> dict:
        now = datetime.utcnow()
        ts = now.strftime("%B %d, %Y | %I:%M %p ET").replace(" 0", " ").lstrip()
        payload = {
            "timestamp": ts,
            "as_of_iso": _as_of_iso(),
            "source": "mock_snapshot",
        }
        payload.update(_load_snapshot())
        # legacy section retained for the Genie drawer / market tile
        payload["executive_metrics"] = self._legacy_exec(_as_of_display())
        return payload

    def _legacy_exec(self, as_of: str) -> dict:
        return {
            "regulatory": {
                "as_of": as_of, "lcr_pct": LCR_PCT, "nsfr_pct": NSFR_PCT,
                "total_hqla_b": HQLA_B, "limit_board_pct": 105,
            },
            "deposits": {
                "as_of": as_of, "total_b": DEPOSITS_B,
                "insured_b": DEP_INSURED_B, "uninsured_b": DEP_UNINSURED_B,
            },
        }

    # ==================================================================
    # Specialised endpoints (recalibrated to the $70B book)
    # ==================================================================
    def get_lcr_data(self, access_token: Optional[str] = None) -> dict:
        stress = _load_snapshot().get("liquidity", {}).get("stress_scenarios", {})
        return {
            "as_of": _as_of_display(),
            "lcr": {
                "current_pct": LCR_PCT, "prior_day_pct": 131.5, "change_pct": -0.6,
                "total_hqla_b": HQLA_B, "net_cash_outflow_b": 10.54,
                "forecast_30d": stress.get("adverse", []),
                "limit_board_pct": 105, "limit_alco_pct": 110, "limit_treasury_pct": 115,
            },
            "nsfr": {"current_pct": NSFR_PCT, "asf_b": 55.2, "rsf_b": 48.2, "surplus_b": 7.0},
        }

    def get_intraday_data(self, access_token: Optional[str] = None) -> dict:
        return {"as_of": _as_of_display(), "fednow": _load_snapshot().get("fednow", {})}

    def simulate_scenarios(
        self,
        deposit_outflow_pct: float = 0.0,
        rate_shock_bps: int = 0,
        top_depositor_withdrawal_m: float = 0.0,
        access_token: Optional[str] = None,
    ) -> dict:
        base_lcr, base_nsfr, base_fed_m, base_nii_m = LCR_PCT, NSFR_PCT, FED_BALANCE_B * 1000, NII_12M_B * 1000
        outflow_b = DEPOSITS_B * (deposit_outflow_pct / 100.0)
        result_lcr = max(0, base_lcr - deposit_outflow_pct * 1.7 - (top_depositor_withdrawal_m / 1000.0) * 3.2 + rate_shock_bps * 0.02)
        result_nsfr = max(0, base_nsfr - deposit_outflow_pct * 0.8)
        result_fed = max(0, base_fed_m - outflow_b * 400 - top_depositor_withdrawal_m * 0.6)
        result_nii = base_nii_m + rate_shock_bps * -0.46
        deposit_beta = min(0.85, 0.35 + rate_shock_bps * 0.0025)
        return {
            "lcr_pct": round(result_lcr, 1),
            "lcr_status": "green" if result_lcr >= 115 else ("yellow" if result_lcr >= 100 else "red"),
            "nsfr_pct": round(result_nsfr, 1),
            "nsfr_status": "green" if result_nsfr >= 110 else ("yellow" if result_nsfr >= 100 else "red"),
            "fed_balance_m": round(result_fed, 0),
            "fed_status": "green" if result_fed >= 1500 else ("yellow" if result_fed >= 800 else "red"),
            "nii_impact_m": round(result_nii - base_nii_m, 1),
            "nii_total_m": round(result_nii, 1),
            "deposit_beta": round(deposit_beta, 2),
            "outflow_amount_b": round(outflow_b, 2),
            "breaches": {
                "lcr_board": result_lcr < 105, "lcr_alco": result_lcr < 110,
                "lcr_treasury": result_lcr < 115, "nsfr_board": result_nsfr < 105,
                "fed_minimum": result_fed < 800,
            },
        }

    def generate_alco_pack(self, access_token: Optional[str] = None) -> dict:
        pre = _load_snapshot().get("alco", {}).get("pre_read", {})
        return {
            "status": "generated",
            "pack_id": f"ALCO-{datetime.utcnow().strftime('%Y%m%d-%H%M')}",
            "generated_at": _as_of_display(),
            "sections": pre.get("sections", []),
            "narrative": pre.get("narrative", ""),
            "message": "ALCO pre-read generated from the governed treasury tables. Ready for export to PDF.",
        }
