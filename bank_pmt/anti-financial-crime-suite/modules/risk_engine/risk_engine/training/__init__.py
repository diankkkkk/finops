"""The learning pipeline — the machine that turns realized AML outcomes into a challenger model.

This is deliberately built and rehearsed BEFORE real outcomes exist. On synthetic data it has no
genuine labels to learn from (the cases/SAR tables are empty after seed), so the rehearsal trains on
a small throwaway synthetic frame purely to prove the plumbing end-to-end (build features → train →
evaluate → register as challenger → shadow-score) and to shake out the evaluation harness. The
resulting model is NOT promoted. The day the deploying institution has run the suite long enough for
real cases to close, the SAME pipeline runs against `v_risk_training_labels` — no code changes, just
real answers.

- ``dataset``  — build the training frame (from the real labels view, or a throwaway rehearsal frame)
- ``train``    — fit a learned scorer (interpretable logistic regression: learned weights, scorecard
                 shape) behind the same RiskScorer interface as the champion
- ``evaluate`` — temporal split, discrimination/calibration metrics, head-to-head vs the champion,
                 and a promote/reject recommendation (never auto-promotes)
"""
