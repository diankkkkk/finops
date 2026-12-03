"""CCAR Projection Model — pure-Python pyfunc.

Encapsulates the 9-quarter Fed CCAR / OSFI ICAAP forward-projection logic
in a single, MLflow-registerable model. Given:

  - 3 scenarios (BASELINE / ADVERSE / SEVERELY_ADVERSE) with quarterly lift
    factors per (PPNR, credit_loss, market_loss, op_loss, RWA)
  - 6 business lines with baseline PPNR and RWA share
  - Initial capital stack (CET1, total RWA)

It returns a 162-cell projection (3 scenarios × 9 quarters × 6 business
lines) ready to land in `ccar_projections`, plus a per-scenario trough
CET1 summary suitable for the CCAR submission.

The model itself is deterministic — given the same inputs you get the
same projection. The MLflow value-add is **provenance**: every
invocation logged with its inputs, outputs, the code git SHA, the model
version. Validators replay any past run from a notebook in seconds.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
import pandas as pd

try:
    import mlflow.pyfunc
    BASE = mlflow.pyfunc.PythonModel
except Exception:
    class _Stub: ...
    BASE = _Stub  # type: ignore


# ── Default scenario library — the BCBS / Fed-style CCAR lifts ───────────────

BUSINESS_LINES = ['Capital Markets', 'Retail Banking', 'Corporate Banking',
                  'Asset Management', 'Wealth Mgmt', 'Treasury']

BL_PPNR_QTR_MUSD = {
    'Capital Markets':   220,
    'Retail Banking':    280,
    'Corporate Banking': 180,
    'Asset Management':   80,
    'Wealth Mgmt':        65,
    'Treasury':           45,
}

BL_RWA_SHARE = {
    'Capital Markets':   0.35,
    'Retail Banking':    0.41,
    'Corporate Banking': 0.21,
    'Asset Management':  0.03,
    'Wealth Mgmt':       0.02,
    'Treasury':          0.025,
}

# Per-scenario quarterly lift factors (PPNR multiplier, credit/market/op loss
# $M per quarter, total RWA multiplier). Calibrated against the 2026 Fed cycle.
SCENARIO_LIFTS: dict[str, dict[str, list]] = {
    'BASELINE': {
        'ppnr':   [1.00, 1.01, 1.02, 1.03, 1.04, 1.05, 1.05, 1.06, 1.06],
        'credit': [35,   38,   38,   40,   42,   42,   45,   45,   45  ],
        'market': [20]*9,
        'op':     [15]*9,
        'rwa':    [1.00, 1.01, 1.01, 1.02, 1.02, 1.03, 1.03, 1.04, 1.04],
    },
    'ADVERSE': {
        'ppnr':   [0.92, 0.85, 0.78, 0.74, 0.78, 0.84, 0.90, 0.96, 1.00],
        'credit': [80,   140,  220,  280,  260,  200,  140,  100,  80  ],
        'market': [60,   90,   100,  110,  90,   70,   55,   40,   30  ],
        'op':     [25,   35,   40,   42,   38,   32,   28,   22,   18  ],
        'rwa':    [1.04, 1.10, 1.14, 1.16, 1.15, 1.12, 1.08, 1.05, 1.02],
    },
    'SEVERELY_ADVERSE': {
        'ppnr':   [0.78, 0.62, 0.50, 0.45, 0.52, 0.62, 0.74, 0.86, 0.94],
        'credit': [180,  380,  580,  720,  680,  480,  300,  200,  140 ],
        'market': [160,  280,  320,  340,  280,  200,  140,  90,   60  ],
        'op':     [55,   85,   100,  110,  95,   75,   55,   38,   28  ],
        'rwa':    [1.08, 1.20, 1.28, 1.32, 1.30, 1.24, 1.16, 1.10, 1.05],
    },
}


@dataclass
class CCARInputs:
    initial_cet1_usd:    float
    total_rwa_usd:       float
    cycle_year:          int   = 2026
    tax_rate_pos:        float = 0.25
    tax_rate_neg:        float = 0.05
    capital_distribution_qtr: float = 650_000_000.0
    severely_adverse_suspend_threshold_pct: float = 9.0  # below this CET1 ratio, halt distributions


# ── The model ────────────────────────────────────────────────────────────────

class CCARProjectionModel(BASE):
    """9-quarter forward CCAR projection across 3 scenarios × 6 business lines."""

    def predict(self, context, model_input):
        """model_input: dict OR pandas DataFrame with single row.
        Required cols: initial_cet1_usd, total_rwa_usd, cycle_year."""
        if isinstance(model_input, pd.DataFrame):
            row = model_input.iloc[0].to_dict()
        elif isinstance(model_input, dict):
            row = model_input
        else:
            row = dict(model_input)

        inputs = CCARInputs(
            initial_cet1_usd = float(row["initial_cet1_usd"]),
            total_rwa_usd    = float(row["total_rwa_usd"]),
            cycle_year       = int(row.get("cycle_year", 2026)),
        )

        out_rows = []
        for sid, lifts in SCENARIO_LIFTS.items():
            cet1 = inputs.initial_cet1_usd
            for q in range(9):
                ppnr_mult = lifts['ppnr'][q]
                cl_q = lifts['credit'][q] * 1e6
                ml_q = lifts['market'][q] * 1e6
                ol_q = lifts['op'][q] * 1e6
                rwa_q = inputs.total_rwa_usd * lifts['rwa'][q]

                # Per-BL slice
                for bl in BUSINESS_LINES:
                    ppnr_bl = BL_PPNR_QTR_MUSD[bl] * 1e6 * ppnr_mult
                    share   = BL_RWA_SHARE[bl]
                    cl_bl   = cl_q * share
                    ml_bl   = ml_q * (
                        0.60 if bl == 'Capital Markets'
                        else 0.15 if bl in ('Treasury', 'Corporate Banking')
                        else 0.10 if bl == 'Asset Management'
                        else 0
                    )
                    op_bl   = ol_q * share
                    ptni    = ppnr_bl - cl_bl - ml_bl - op_bl
                    ratio   = (cet1 / rwa_q) * 100
                    headroom = ratio - 7.0
                    out_rows.append({
                        'scenario_id':            sid,
                        'cycle_year':             inputs.cycle_year,
                        'business_line':          bl,
                        'q_index':                q + 1,
                        'q_label':                f'Q{q+1}',
                        'ppnr_usd':               round(ppnr_bl, 0),
                        'credit_losses_usd':      round(cl_bl,  0),
                        'market_losses_usd':      round(ml_bl,  0),
                        'op_losses_usd':          round(op_bl,  0),
                        'pre_tax_net_income_usd': round(ptni,   0),
                        'rwa_usd':                round(rwa_q * share, 0),
                        'cet1_usd':               round(cet1, 0),
                        'cet1_ratio':             round(ratio, 4),
                        'cet1_min_requirement':   4.5,
                        'buffer_headroom_pct':    round(headroom, 4),
                        'breach_min':             bool(ratio < 4.5),
                    })

                # Walk forward CET1 by net income - tax - capital distribution
                bank_ptni = sum(
                    BL_PPNR_QTR_MUSD[bl] * 1e6 * ppnr_mult for bl in BUSINESS_LINES
                ) - cl_q - ml_q - ol_q
                tax = bank_ptni * inputs.tax_rate_pos if bank_ptni > 0 else bank_ptni * inputs.tax_rate_neg
                distribution = (
                    0 if sid == 'SEVERELY_ADVERSE' and ratio < inputs.severely_adverse_suspend_threshold_pct
                    else inputs.capital_distribution_qtr
                )
                cet1 += (bank_ptni - tax - distribution)

        return pd.DataFrame(out_rows)


# ── Summary helpers (used by the API route + MLflow metrics) ─────────────────

def summarize_run(projections: pd.DataFrame) -> dict:
    """Compact per-scenario summary for MLflow metrics + UI display."""
    summary = {}
    for sid, group in projections.groupby('scenario_id'):
        trough_idx = group['cet1_ratio'].idxmin()
        trough_row = group.loc[trough_idx]
        summary[sid] = {
            'trough_cet1_ratio':   float(trough_row['cet1_ratio']),
            'trough_quarter':      str(trough_row['q_label']),
            'breach_any':          bool(group['breach_min'].any()),
            'total_credit_losses': float(group['credit_losses_usd'].sum()),
            'total_market_losses': float(group['market_losses_usd'].sum()),
            'total_op_losses':     float(group['op_losses_usd'].sum()),
            'total_ppnr':          float(group['ppnr_usd'].sum()),
        }
    return summary
