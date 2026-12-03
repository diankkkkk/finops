"""Training label (Spencer 2026-10-21): fraud chargebacks label the approved rows, as an issuer learns them.

Two clocks, no regenerate. Train rows that were approved are fraud if a chargeback was filed by the training
cutoff (end of validation + label_observation_lag_days); a later chargeback is not visible yet, so the row trains
as good, as in production. Validation rows set the decline threshold, and an issuer sets thresholds on a matured
window (Spencer 2026-10-22: T4 failed when validation read day-75 labels, before most of its fraud was charged
back), so validation and test read labels as of history end + the 120-day filing window, which at capture 1.0
equals ground truth. Declined and referred rows never settle and keep ground truth (the fraud case or cardholder
confirmation). label_mode ground_truth keeps gate 1's labels.
"""
MODES = ("chargeback", "ground_truth")
# fraud_ml.auth_features holds the label for either mode here, so a trainer reads one column.
COLUMN = "is_fraud"


def mode(cfg):
    m = cfg.get("label_mode", "ground_truth")
    if m not in MODES:
        raise ValueError(f"label_mode {m!r} not in {MODES}")
    return m


def cutoff_day(cfg):
    """Training cutoff as a day number (day 1 = start_date)."""
    return int(cfg["splits"]["validation"][1]) + int(cfg.get("chargebacks", {}).get("label_observation_lag_days", 0))


def label_sql(cfg, split="split", status="auth_status", filed_day="cb_filed_day", truth="is_fraud"):
    """SQL for the training label over one authorization row; filed_day is the first chargeback filing day or NULL."""
    if mode(cfg) == "ground_truth":
        return truth
    return (f"CASE WHEN {split} = 'train' AND {status} = 'approved' "
            f"THEN coalesce({filed_day} <= {cutoff_day(cfg)}, false) ELSE {truth} END")


def gate_config(cfg):
    """What fraud_ops.gate_run records about the labels."""
    m = mode(cfg)
    out = {"label_mode": m}
    if m == "chargeback":
        out |= {"label_train_cutoff_day": cutoff_day(cfg),
                "label_t4_as_of_days_after_history_end": int(cfg["chargebacks"]["max_filing_window_days"])}
    return out
