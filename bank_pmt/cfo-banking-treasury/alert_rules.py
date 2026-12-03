"""
Alert rules derived from Treasury MVP Dashboard.xlsx → KPI Catalog tab.
Only KPIs with Alertable? = Yes and their Default Threshold / Band are used.
"""
from typing import Any, Callable, Dict, List, Optional, Tuple

# Rule: (metric_key, check_fn(value) -> (severity, message) or None)
# Metrics dict keys match values we pass from backend_real (e.g. fed_balance_m, lcr_pct).


def _rule_fed_balance(value: float) -> Optional[Tuple[str, str]]:
    """Fed EOD Balance: Critical if < $50M (KPI Catalog). value = fed_balance_m (millions)."""
    if value is None:
        return None
    # value is in millions (backend passes fed_balance_b * 1000)
    if value < 50:
        return ("critical", f"Fed account balance ${value:.0f}M below $50M threshold")
    return None


def _rule_lcr_pct(value: float) -> Optional[Tuple[str, str]]:
    """LCR %: Green ≥115%, Amber 100–115%, Red <100% (KPI Catalog).
    Limits: Treasury internal 115%, ALCO 110%, Regulatory 100%.
    """
    if value is None:
        return None
    if value < 100:
        return ("critical",
                f"LCR at {value:.0f}% – breached regulatory minimum (100%). "
                "Recommended action: raise short-term funding via overnight repo market; "
                "if insufficient, consider selling unencumbered securities or slowing near-term loan fundings.")
    if value < 110:
        return ("critical",
                f"LCR at {value:.0f}% – breached ALCO limit (110%). "
                "Recommended action: source funding in repo market to restore buffer; "
                "evaluate securities portfolio for potential liquidation; review pipeline loan commitments.")
    if value < 115:
        return ("warning",
                f"LCR at {value:.0f}% – breached Treasury internal limit (115%). "
                "Recommended action: secure overnight repo funding to rebuild headroom; "
                "defer non-critical loan fundings pending ratio recovery.")
    return None


def _rule_nsfr_pct(value: float) -> Optional[Tuple[str, str]]:
    """NSFR %: Green ≥110%, Amber 100–110%, Red <100% (KPI Catalog)."""
    if value is None:
        return None
    if value < 100:
        return ("critical", f"NSFR at {value:.0f}% (red band <100%)")
    if value < 110:
        return ("warning", f"NSFR at {value:.0f}% (amber band 100–110%)")
    return None


def _rule_lcr_headroom(value: float) -> Optional[Tuple[str, str]]:
    """LCR Headroom ($): Critical if < 0 (KPI Catalog)."""
    if value is None:
        return None
    if value < 0:
        return ("critical", f"LCR headroom ${value * 1e9 / 1e9:.2f}B (below zero)")
    return None


def _rule_uninsured(value: float) -> Optional[Tuple[str, str]]:
    """% Uninsured: Critical if +$500M WoW (KPI Catalog). Use % as proxy: warning/critical above policy."""
    if value is None:
        return None
    if value >= 35:  # policy limit proxy
        return ("critical", f"Uninsured deposits at {value:.1f}% (exceeds policy threshold)")
    if value >= 32:
        return ("warning", f"Uninsured deposits at {value:.1f}% (approaching 35% policy limit)")
    return None


def _rule_cost_of_funds(value: float) -> Optional[Tuple[str, str]]:
    """Cost of Funds (WAC): Warning if +25 bps MoM (KPI Catalog). Use level as proxy."""
    if value is None:
        return None
    if value >= 4.1:  # e.g. +25 bps from 3.85
        return ("warning", f"Cost of funds {value:.2f}% (warning if +25 bps MoM)")
    return None


def _rule_consolidated_cash(value: float) -> Optional[Tuple[str, str]]:
    """Total Consolidated Cash: Warning if 7D drop > $X (KPI Catalog). Value = current in B."""
    if value is None:
        return None
    # Placeholder: no 7D change in gold; could add when available
    return None


# Map metric key -> list of (check_fn, kpi_name) from KPI Catalog (Alertable=Yes only)
ALERT_RULES: List[Tuple[str, Callable[[Any], Optional[Tuple[str, str]]], str]] = [
    ("fed_balance_m", _rule_fed_balance, "Fed EOD Balance"),
    ("lcr_pct", _rule_lcr_pct, "LCR %"),
    ("nsfr_pct", _rule_nsfr_pct, "NSFR %"),
    ("lcr_headroom_b", _rule_lcr_headroom, "LCR Headroom ($)"),
    ("uninsured_pct", _rule_uninsured, "% Uninsured Deposits"),
    ("cost_of_funds_pct", _rule_cost_of_funds, "Cost of Funds (WAC)"),
    ("total_cash_b", _rule_consolidated_cash, "Total Consolidated Cash (USD)"),
]


def build_metrics_from_gold(
    fed_balance_b: float,
    cash_total_b: float,
    lcr_pct: float,
    nsfr_pct: float,
    lcr_headroom_b: float,
    uninsured_pct: float,
    cost_of_funds_pct: float,
) -> Dict[str, Any]:
    """Build metrics dict for evaluate_rules from gold KPI values."""
    return {
        "fed_balance_m": fed_balance_b * 1000,  # B -> millions
        "total_cash_b": cash_total_b,
        "lcr_pct": lcr_pct,
        "nsfr_pct": nsfr_pct,
        "lcr_headroom_b": lcr_headroom_b,
        "uninsured_pct": uninsured_pct,
        "cost_of_funds_pct": cost_of_funds_pct,
    }


def evaluate_rules(metrics: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Evaluate KPI Catalog alert rules against current metrics.
    Returns list of {"severity": "critical"|"warning"|"info", "message": "..."}.
    """
    alerts: List[Dict[str, str]] = []
    for key, check_fn, _kpi_name in ALERT_RULES:
        value = metrics.get(key)
        result = check_fn(value)
        if result:
            severity, message = result
            alerts.append({"severity": severity, "message": message})
    return alerts
