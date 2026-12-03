"""Real backend: reads the CFO Treasury Command Center sections from Unity Catalog.

Data lives in `<catalog>.<schema>.dashboard_sections` (one JSON row per tab
section) and is read at runtime through the shared SQL warehouse. In a Databricks App
the WorkspaceClient authenticates as the app service principal; locally it uses the
DATABRICKS_CONFIG_PROFILE / default profile.
"""
import json
import logging
import os
from datetime import datetime
from typing import Optional

from databricks.sdk import WorkspaceClient

import config
from backend import Backend

log = logging.getLogger("werkzeug")

SCHEMA = os.getenv("DATABRICKS_SCHEMA_CC", "cfo_banking_treasury")
_SECTION_KEYS = ["institution", "alerts", "command", "alm", "liquidity", "capital", "alco", "fednow"]


class RealBackend(Backend):
    """Reads governed section data from Unity Catalog via the SQL warehouse."""

    def __init__(self) -> None:
        self._w = WorkspaceClient()
        self._warehouse = config.DATABRICKS_WAREHOUSE_ID
        self._catalog = config.DATABRICKS_CATALOG
        self._table = f"{self._catalog}.{SCHEMA}.dashboard_sections"

    def _query(self, statement: str) -> list:
        r = self._w.statement_execution.execute_statement(
            warehouse_id=self._warehouse,
            statement=statement,
            catalog=self._catalog,
            wait_timeout="50s",
        )
        state = r.status.state.value if (r.status and r.status.state) else "UNKNOWN"
        if state != "SUCCEEDED":
            err = r.status.error if r.status else None
            raise RuntimeError(f"SQL statement {state}: {err}")
        return r.result.data_array if (r.result and r.result.data_array) else []

    def _load_sections(self) -> dict:
        rows = self._query(f"SELECT section, payload FROM {self._table}")
        out = {}
        for section, payload in rows:
            try:
                out[section] = json.loads(payload)
            except (TypeError, json.JSONDecodeError):
                log.warning("Bad JSON for section %s", section)
        return out

    def get_dashboard_data(self, access_token: Optional[str] = None) -> dict:
        sections = self._load_sections()
        now = datetime.utcnow()
        payload = {
            "timestamp": now.strftime("%B %d, %Y | %I:%M %p ET").replace(" 0", " ").lstrip(),
            "as_of_iso": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "unity_catalog",
        }
        for key in _SECTION_KEYS:
            if key in sections:
                payload[key] = sections[key]
        return payload

    # ---- secondary endpoints: derive from the governed sections ----------
    def get_lcr_data(self, access_token: Optional[str] = None) -> dict:
        liq = self._load_sections().get("liquidity", {})
        stress = liq.get("stress_scenarios", {})
        return {
            "as_of": datetime.utcnow().strftime("%b %d, %Y %I:%M %p"),
            "lcr": {
                "current_pct": 130.9,
                "forecast_30d": stress.get("adverse", []),
                "limit_board_pct": 105, "limit_alco_pct": 110, "limit_treasury_pct": 115,
            },
        }

    def get_intraday_data(self, access_token: Optional[str] = None) -> dict:
        return {
            "as_of": datetime.utcnow().strftime("%b %d, %Y %I:%M %p"),
            "fednow": self._load_sections().get("fednow", {}),
        }

    def generate_alco_pack(self, access_token: Optional[str] = None) -> dict:
        pre = self._load_sections().get("alco", {}).get("pre_read", {})
        return {
            "status": "generated",
            "pack_id": f"ALCO-{datetime.utcnow().strftime('%Y%m%d-%H%M')}",
            "generated_at": datetime.utcnow().strftime("%b %d, %Y %I:%M %p"),
            "sections": pre.get("sections", []),
            "narrative": pre.get("narrative", ""),
            "message": "ALCO pre-read generated from the governed treasury tables. Ready for export to PDF.",
        }

    def simulate_scenarios(
        self,
        deposit_outflow_pct: float = 0.0,
        rate_shock_bps: int = 0,
        top_depositor_withdrawal_m: float = 0.0,
        access_token: Optional[str] = None,
    ) -> dict:
        base_lcr, base_nsfr, base_fed_m = 130.9, 114.5, 3200.0
        outflow_b = 62.5 * (deposit_outflow_pct / 100.0)
        lcr = max(0, base_lcr - deposit_outflow_pct * 1.7 - (top_depositor_withdrawal_m / 1000.0) * 3.2 + rate_shock_bps * 0.02)
        nsfr = max(0, base_nsfr - deposit_outflow_pct * 0.8)
        fed = max(0, base_fed_m - outflow_b * 400 - top_depositor_withdrawal_m * 0.6)
        return {
            "lcr_pct": round(lcr, 1),
            "lcr_status": "green" if lcr >= 115 else ("yellow" if lcr >= 100 else "red"),
            "nsfr_pct": round(nsfr, 1),
            "fed_balance_m": round(fed, 0),
            "outflow_amount_b": round(outflow_b, 2),
            "breaches": {"lcr_alco": lcr < 110, "lcr_treasury": lcr < 115, "fed_minimum": fed < 800},
        }
