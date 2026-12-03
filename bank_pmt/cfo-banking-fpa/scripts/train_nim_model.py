"""NIM / Interest Income / COF forecast model.

Targets: interest_income_usd, cof_usd, nim_pct
Features: balances_usd, fed_funds_pct, cof_pct, asset_yield_pct, ftp_pool_pct, deposit_beta_pct

Run:  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run python scripts/train_nim_model.py
"""

from __future__ import annotations

from _panel import generate_panel
from _train_helper import train_and_deploy


FEATURES = [
    "balances_usd",
    "fed_funds_pct",
    "cof_pct",
    "asset_yield_pct",
    "ftp_pool_pct",
    "deposit_beta_pct",
]
TARGETS = ["interest_income_usd", "cof_usd", "nim_pct"]


if __name__ == "__main__":
    panel = generate_panel()
    train_and_deploy(
        panel=panel,
        features=FEATURES,
        targets=TARGETS,
        model_name="nim_forecast",
        endpoint_name="fpa-bank-nim-forecast",
    )
