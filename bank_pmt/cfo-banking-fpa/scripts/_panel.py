"""Shared synthetic credit-card panel for the 5 forecast models.

One generator produces one coherent monthly panel; each train script slices its
own feature + target columns. This keeps the models consistent with each other
(e.g., the purchase_volume that `spend_forecast` predicts matches the input
`rewards_forecast` expects to see).

Columns include:

  Macro drivers
    unemployment_pct, gdp_growth_pct, fed_funds_pct, cof_pct, roll_rate_pct,
    dpi_growth_pct

  Marketing / acquisition drivers
    marketing_spend_usd, blended_cpa_usd, conversion_rate_pct, attrition_rate_pct

  Portfolio state
    balances_usd, active_accounts

  Rates / spread drivers
    asset_yield_pct, ftp_pool_pct, deposit_beta_pct

  Spend drivers
    purchase_volume_usd, interchange_bps, fee_yield_bps

  Rewards drivers
    points_accrual_cpp, partner_trueup_rate

  Income / expense targets
    interest_income_usd, interchange_usd, other_fee_income_usd,
    rewards_expense_usd, cof_usd, nim_pct,
    nco_usd, provision_usd, net_income_usd
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PANEL_MONTHS = 36
PANEL_SEED = 42


def generate_panel(n_months: int = PANEL_MONTHS, seed: int = PANEL_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    months = pd.date_range("2024-01-01", periods=n_months, freq="MS")

    # --- macro ---
    unemp = np.linspace(3.7, 4.3, n_months) + rng.normal(0, 0.05, n_months)
    gdp = 2.2 + 0.3 * np.sin(np.linspace(0, 4 * np.pi, n_months)) + rng.normal(0, 0.1, n_months)
    fed_funds = np.linspace(4.75, 5.5, n_months) + rng.normal(0, 0.02, n_months)
    cof = fed_funds + 0.5 + rng.normal(0, 0.05, n_months)
    roll_rate = 1.2 + 0.05 * np.roll(unemp, 3) + rng.normal(0, 0.04, n_months)
    dpi_growth = 2.4 + 0.4 * np.sin(np.linspace(0, 3 * np.pi, n_months)) + rng.normal(0, 0.15, n_months)

    # --- portfolio state ---
    balances = np.linspace(86_000_000_000, 93_500_000_000, n_months) + rng.normal(0, 200_000_000, n_months)
    actives = np.linspace(36_500_000, 38_500_000, n_months) + rng.normal(0, 50_000, n_months)

    # --- marketing / acquisition drivers ---
    marketing_spend = np.linspace(165_000_000, 185_000_000, n_months) + rng.normal(0, 3_000_000, n_months)
    blended_cpa = 220 + 30 * np.sin(np.linspace(0, 2 * np.pi, n_months)) + rng.normal(0, 8, n_months)
    conversion_rate = 6.8 + 0.4 * np.sin(np.linspace(0, 3 * np.pi, n_months)) + rng.normal(0, 0.1, n_months)
    attrition_rate = 0.45 + 0.05 * (unemp - 3.8) + rng.normal(0, 0.03, n_months)

    # --- rate / spread drivers ---
    asset_yield = 8.4 + 0.4 * (fed_funds - 4.75) + rng.normal(0, 0.05, n_months)
    ftp_pool = 4.6 + 0.5 * (fed_funds - 4.75) + rng.normal(0, 0.03, n_months)
    deposit_beta = 45 + 8 * (fed_funds - 4.75) + rng.normal(0, 1.5, n_months)  # %, 0-100

    # --- spend drivers ---
    seasonality = 1.0 + 0.08 * np.sin(np.linspace(0, 2 * np.pi, n_months))  # mild seasonal
    purchase_volume = (
        actives * 110.0  # monthly spend per active
        * seasonality
        * (1.0 + 0.005 * (dpi_growth - 2.4) + 0.003 * (gdp - 2.2))
        + rng.normal(0, 30_000_000, n_months)
    )
    interchange_bps = 178 + rng.normal(0, 3, n_months)  # ~1.78% effective
    fee_yield_bps = 26 + rng.normal(0, 1, n_months)

    # --- rewards drivers ---
    points_accrual_cpp = 1.05 + 0.02 * np.sin(np.linspace(0, 2 * np.pi, n_months)) + rng.normal(0, 0.01, n_months)
    partner_trueup_rate = 1.0 + 0.15 * (seasonality - 1.0)  # higher in holiday

    # --- targets ---
    # NIM / interest income / COF
    interest_income = (asset_yield / 100.0) * balances / 12.0
    cof_dollars = (cof / 100.0) * balances / 12.0 * (deposit_beta / 100.0 + 0.55)
    nim_pct = ((interest_income - cof_dollars) * 12.0 / balances) * 100.0

    # Spend → interchange + other fee income
    interchange = purchase_volume * (interchange_bps / 10_000.0)
    other_fee_income = balances * (fee_yield_bps / 10_000.0) / 12.0

    # Rewards expense
    rewards_expense = -purchase_volume * (points_accrual_cpp / 100.0) * partner_trueup_rate

    # Credit-loss cascade (matches existing nco_forecast targets exactly)
    nco_pct = 0.13 + 0.012 * (unemp - 3.8) + 0.05 * (roll_rate - 1.2) + rng.normal(0, 0.005, n_months)
    nco_dollars = (nco_pct / 100.0) * balances / 12.0
    provision = nco_dollars * 0.62 + rng.normal(0, 1_500_000, n_months)
    net_income = (
        110_000_000
        + 8_000_000 * gdp
        - 6_000_000 * unemp
        - (nco_dollars - 135_000_000) * 0.6
        + rng.normal(0, 2_000_000, n_months)
    )

    return pd.DataFrame({
        "month": months,
        # macro
        "unemployment_pct": unemp.round(3),
        "gdp_growth_pct": gdp.round(3),
        "fed_funds_pct": fed_funds.round(3),
        "cof_pct": cof.round(3),
        "roll_rate_pct": roll_rate.round(3),
        "dpi_growth_pct": dpi_growth.round(3),
        # portfolio
        "balances_usd": balances.round(0),
        "active_accounts": actives.round(0),
        # marketing
        "marketing_spend_usd": marketing_spend.round(0),
        "blended_cpa_usd": blended_cpa.round(2),
        "conversion_rate_pct": conversion_rate.round(3),
        "attrition_rate_pct": attrition_rate.round(3),
        # rates
        "asset_yield_pct": asset_yield.round(3),
        "ftp_pool_pct": ftp_pool.round(3),
        "deposit_beta_pct": deposit_beta.round(2),
        # spend
        "purchase_volume_usd": purchase_volume.round(0),
        "interchange_bps": interchange_bps.round(2),
        "fee_yield_bps": fee_yield_bps.round(2),
        # rewards
        "points_accrual_cpp": points_accrual_cpp.round(3),
        "partner_trueup_rate": partner_trueup_rate.round(3),
        # income / expense targets
        "interest_income_usd": interest_income.round(0),
        "cof_usd": cof_dollars.round(0),
        "nim_pct": nim_pct.round(3),
        "interchange_usd": interchange.round(0),
        "other_fee_income_usd": other_fee_income.round(0),
        "rewards_expense_usd": rewards_expense.round(0),
        "nco_usd": nco_dollars.round(0),
        "provision_usd": provision.round(0),
        "net_income_usd": net_income.round(0),
    })
