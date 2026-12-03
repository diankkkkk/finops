"""Spend / Interchange / Fee forecast model.

Targets: purchase_volume_usd, interchange_usd, other_fee_income_usd
Features: active_accounts, gdp_growth_pct, dpi_growth_pct, interchange_bps, fee_yield_bps, balances_usd

Run:  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run python scripts/train_spend_model.py
"""

from __future__ import annotations

from _panel import generate_panel
from _train_helper import train_and_deploy


FEATURES = [
    "active_accounts",
    "gdp_growth_pct",
    "dpi_growth_pct",
    "interchange_bps",
    "fee_yield_bps",
    "balances_usd",
]
TARGETS = ["purchase_volume_usd", "interchange_usd", "other_fee_income_usd"]


if __name__ == "__main__":
    panel = generate_panel()
    train_and_deploy(
        panel=panel,
        features=FEATURES,
        targets=TARGETS,
        model_name="spend_forecast",
        endpoint_name="fpa-bank-spend-forecast",
    )
