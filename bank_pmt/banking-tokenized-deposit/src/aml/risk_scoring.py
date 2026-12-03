"""Risk scoring: composite AML + sanctions scoring."""

import logging
from typing import Tuple

log = logging.getLogger(__name__)


def compute_composite_risk(aml_score: int, sanctions_score: int) -> Tuple[str, int]:
    """Compute composite risk band.

    Logic: aml_score dominates; sanctions_score can escalate but doesn't downgrade.
    Return: (risk_band, composite_score)
    """
    composite_score = max(aml_score, sanctions_score)

    if composite_score >= 80:
        return "CRITICAL", composite_score
    elif composite_score >= 60:
        return "HIGH", composite_score
    elif composite_score >= 30:
        return "MEDIUM", composite_score
    else:
        return "LOW", composite_score
