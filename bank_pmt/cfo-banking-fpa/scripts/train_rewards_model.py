"""Rewards expense forecast model.

Targets: rewards_expense_usd
Features: purchase_volume_usd, points_accrual_cpp, partner_trueup_rate

Run:  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run python scripts/train_rewards_model.py
"""

from __future__ import annotations

from _panel import generate_panel
from _train_helper import train_and_deploy


FEATURES = ["purchase_volume_usd", "points_accrual_cpp", "partner_trueup_rate"]
TARGETS = ["rewards_expense_usd"]


if __name__ == "__main__":
    panel = generate_panel()
    train_and_deploy(
        panel=panel,
        features=FEATURES,
        targets=TARGETS,
        model_name="rewards_forecast",
        endpoint_name="fpa-bank-rewards-forecast",
    )
