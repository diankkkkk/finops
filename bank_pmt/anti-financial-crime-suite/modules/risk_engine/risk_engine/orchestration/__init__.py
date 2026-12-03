"""Orchestration entrypoints — wire config + features + scorer + persist into the three flows the
Risk Engine serves: score-at-onboarding, re-score-on-trigger, and batch-score.

These own the scoring loop but NOT the scoring logic (that is the pluggable scorer) — so they are
unchanged when the deterministic champion is swapped for an ML challenger.
"""
