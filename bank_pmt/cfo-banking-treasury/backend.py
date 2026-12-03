"""Backend interface for Treasury dashboard data."""
from abc import ABC, abstractmethod
from typing import Optional


class Backend(ABC):
    """Abstract backend: mock (sample data) or real (Databricks SQL)."""

    @abstractmethod
    def get_dashboard_data(self, access_token: Optional[str] = None) -> dict:
        """Return full dashboard payload.
        If access_token is set, use it to run as the user (Unity Catalog).
        """
        pass

    def get_lcr_data(self, access_token: Optional[str] = None) -> dict:
        """Return LCR dashboard data (gauges, ILST, deposit concentration, NII, runoff)."""
        return {}

    def get_intraday_data(self, access_token: Optional[str] = None) -> dict:
        """Return intraday liquidity data (Fed account, payment rails, forecasts)."""
        return {}

    def simulate_scenarios(
        self,
        deposit_outflow_pct: float = 0.0,
        rate_shock_bps: int = 0,
        top_depositor_withdrawal_m: float = 0.0,
        access_token: Optional[str] = None,
    ) -> dict:
        """Simulate scenario impacts on LCR, NSFR, Fed balance, NII."""
        return {}

    def generate_alco_pack(self, access_token: Optional[str] = None) -> dict:
        """Generate an ALCO pack (mock)."""
        return {}
