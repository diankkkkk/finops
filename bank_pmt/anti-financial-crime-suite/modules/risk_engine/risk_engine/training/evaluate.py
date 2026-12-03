"""Evaluate a challenger and compare it head-to-head against the champion — the "effective challenge"
a model-risk-management review expects, and the gate that decides whether a challenger is promoted.

Design choices that keep it honest on rare-event AML data:
- **Temporal split, not random.** Train on the earlier period, test on the later one — the only split
  that mimics reality (you predict the future, never shuffle it away). A random split leaks.
- **Rank metrics, not accuracy.** Adverse outcomes are rare, so "accuracy" is a trap (predict
  everyone clean = 99% accurate, 0% useful). We report ROC-AUC and average precision (PR-AUC) plus
  the base rate, so a reader can see lift over chance.
- **Head-to-head on the SAME test rows.** Champion and challenger score the identical held-out set;
  we compare their ranking of who actually went bad. A challenger is recommended for promotion ONLY
  if it beats the champion by a margin on the held-out period — otherwise reject and keep the
  incumbent. Never auto-promotes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .dataset import TrainingFrame

PROMOTION_MARGIN = 0.02   # challenger must beat champion's AUC by at least this to be recommended


@dataclass
class EvalResult:
    n_train: int
    n_test: int
    base_rate: float                       # fraction positive in the test period
    challenger_auc: float
    champion_auc: float
    challenger_ap: float                   # average precision (PR-AUC)
    champion_ap: float
    recommend_promote: bool
    reason: str
    warnings: list[str] = field(default_factory=list)


def _temporal_split(frame: TrainingFrame, holdout_fraction: float = 0.3):
    order = sorted(range(frame.n), key=lambda i: frame.scored_at[i])
    cut = int(frame.n * (1 - holdout_fraction))
    return order[:cut], order[cut:]


def _auc(scores: list[float], labels: list[int]) -> float:
    """ROC-AUC via the rank formula (no sklearn dependency needed for the metric itself)."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return float("nan")
    # probability a random positive outranks a random negative (ties count half)
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else (0.5 if p == n else 0.0)
    return wins / (len(pos) * len(neg))


def _average_precision(scores: list[float], labels: list[int]) -> float:
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    tp = 0
    fp = 0
    total_pos = sum(labels)
    if total_pos == 0:
        return float("nan")
    ap = 0.0
    for rank, i in enumerate(order, start=1):
        if labels[i] == 1:
            tp += 1
            ap += tp / rank      # precision at this recall step
        else:
            fp += 1
    return ap / total_pos


def evaluate(frame: TrainingFrame, champion_score_fn, challenger_score_fn) -> EvalResult:
    """Compare challenger vs champion on a temporal holdout.

    `champion_score_fn` / `challenger_score_fn` each take a feature-row (list[float], aligned to
    frame.feature_names) and return a scalar risk score (higher = riskier). We only need their
    RANKING of the test rows, so any monotonic risk output works.
    """
    train_idx, test_idx = _temporal_split(frame)
    warnings: list[str] = []
    if len(test_idx) < 20:
        warnings.append(f"tiny holdout ({len(test_idx)} rows) — metrics are indicative only")

    test_labels = [frame.y[i] for i in test_idx]
    base_rate = (sum(test_labels) / len(test_labels)) if test_idx else float("nan")
    if sum(test_labels) == 0:
        warnings.append("no positive outcomes in the holdout period — AUC/AP undefined; cannot judge")

    champ = [champion_score_fn(frame.X[i]) for i in test_idx]
    chal = [challenger_score_fn(frame.X[i]) for i in test_idx]

    champ_auc = _auc(champ, test_labels)
    chal_auc = _auc(chal, test_labels)
    champ_ap = _average_precision(champ, test_labels)
    chal_ap = _average_precision(chal, test_labels)

    # promotion gate: challenger must beat champion AUC by the margin AND not be worse on precision.
    promote = False
    reason = ""
    if chal_auc != chal_auc or champ_auc != champ_auc:   # NaN check
        reason = "cannot compare — no positives in holdout or a degenerate score; keep champion"
    elif chal_auc >= champ_auc + PROMOTION_MARGIN and chal_ap >= champ_ap:
        promote = True
        reason = (f"challenger AUC {chal_auc:.3f} beats champion {champ_auc:.3f} by >= "
                  f"{PROMOTION_MARGIN} and does not lose on precision — recommend promotion (subject "
                  f"to independent validation sign-off)")
    else:
        reason = (f"challenger AUC {chal_auc:.3f} does not beat champion {champ_auc:.3f} by the "
                  f"{PROMOTION_MARGIN} margin (or loses on precision) — keep champion")

    return EvalResult(
        n_train=len(train_idx), n_test=len(test_idx), base_rate=base_rate,
        challenger_auc=chal_auc, champion_auc=champ_auc,
        challenger_ap=chal_ap, champion_ap=champ_ap,
        recommend_promote=promote, reason=reason, warnings=warnings,
    )
