"""Acquisition / Portfolio forecast model.

Targets: active_accounts, balances_usd
Features: marketing_spend_usd, blended_cpa_usd, conversion_rate_pct, attrition_rate_pct, unemployment_pct

Run:  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run python scripts/train_acquisition_model.py
"""

from __future__ import annotations

from _panel import generate_panel
from _train_helper import train_and_deploy


FEATURES = [
    "marketing_spend_usd",
    "blended_cpa_usd",
    "conversion_rate_pct",
    "attrition_rate_pct",
    "unemployment_pct",
]
TARGETS = ["active_accounts", "balances_usd"]


if __name__ == "__main__":
    panel = generate_panel()
    train_and_deploy(
        panel=panel,
        features=FEATURES,
        targets=TARGETS,
        model_name="acquisition_forecast",
        endpoint_name="fpa-bank-acquisition-forecast",
    )
