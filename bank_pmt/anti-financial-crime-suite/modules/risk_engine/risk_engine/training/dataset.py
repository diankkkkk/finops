"""Build the training frame — the (features seen at score time, realized outcome) pairs.

In PRODUCTION this reads ``v_risk_training_labels`` (each champion score's feature snapshot joined
to the adverse outcome that followed it in a bounded forward window — leakage-safe by construction).

For the REHEARSAL on synthetic data, ``v_risk_training_labels`` is empty (no real cases have closed),
so `synthetic_rehearsal_frame` fabricates a small labelled frame from the same feature schema —
purely to exercise the pipeline. It is NOT a real signal and the model trained on it is discarded.
"""
from __future__ import annotations

from agent_framework.schema import fq

from dataclasses import dataclass

# The features the learned model reads, per category. These are the normalized-feature names the
# scorer's FACTOR_FEATURE_MAP derives (kept in step with the shipped factor library).
FEATURE_COLUMNS = [
    ("customer", "pep_status"), ("customer", "adverse_media"),
    ("customer", "ownership_nominees"), ("customer", "ownership_indirect_control"),
    ("customer", "ownership_breadth"), ("customer", "sanctions_proximity"),
    ("product", "product_risk"), ("product", "cash_intensity"), ("product", "trade_finance"),
    ("channel", "non_face_to_face"), ("channel", "third_party_introduced"),
    ("channel", "correspondent_banking"),
    ("geography", "country_of_residence"), ("geography", "transaction_geography"),
]


@dataclass
class TrainingFrame:
    """A minimal, engine-agnostic training frame so the trainer needs no Spark to unit-test."""
    feature_names: list[str]                 # ordered, "category.factor"
    categories: list[str]                    # category per feature column (aligned to feature_names)
    X: list[list[float]]                     # rows of normalized 0..1 feature values
    y: list[int]                             # label_adverse (0/1)
    scored_at: list[str]                     # ISO timestamps, for the temporal split

    @property
    def n(self) -> int:
        return len(self.y)

    @property
    def positives(self) -> int:
        return sum(self.y)


def frame_from_labels_view(spark, catalog: str) -> TrainingFrame:
    """PRODUCTION path: build the frame from v_risk_training_labels + the feature extraction.

    The labels view carries the OUTCOME per past score; we re-derive the normalized FEATURES for each
    of those scored customers (the same extraction the scorer uses), aligning each feature row to its
    label by risk_profile_id. Raises loud if the view is empty (no real outcomes yet — expected on
    synthetic; a signal to run the rehearsal path instead).
    """
    rows = spark.sql(
        f"SELECT risk_profile_id, customer_id, label_adverse, scored_at "
        f"FROM {fq(catalog, 'gold', 'v_risk_training_labels')}"
    ).collect()
    if not rows:
        raise RuntimeError(
            f"{fq(catalog, 'gold', 'v_risk_training_labels')} is empty — no realized outcomes to learn from yet. "
            f"On synthetic data this is expected; use the rehearsal frame. In production this means the "
            f"investigations/reporting modules have not produced closed outcomes yet."
        )
    # (Feature re-derivation from the pinned snapshots is done in the notebook, which has the Spark
    # session + the extract layer; this function is the seam the notebook fills. Kept thin so the
    # unit tests exercise the trainer on in-memory frames, not Spark.)
    raise NotImplementedError(
        "frame_from_labels_view is assembled in notebooks/train_challenger.py where the Spark session "
        "and feature extraction are available; this stub documents the production seam."
    )


def synthetic_rehearsal_frame(n: int = 400, seed_shift: int = 0) -> TrainingFrame:
    """REHEARSAL ONLY: a throwaway labelled frame with the real feature schema.

    Deterministic (no RNG — CI-safe): it lays down a simple, KNOWN relationship (higher geography +
    sanctions + pep => more likely adverse) so the pipeline has a learnable signal to prove training,
    evaluation, and the head-to-head all work. This is NOT a claim about real laundering; the model
    trained here is discarded. The point is exercising the machine, not the model.
    """
    names = [f"{cat}.{f}" for cat, f in FEATURE_COLUMNS]
    cats = [cat for cat, _ in FEATURE_COLUMNS]
    idx = {n_: i for i, n_ in enumerate(names)}
    X: list[list[float]] = []
    y: list[int] = []
    ts: list[str] = []
    for i in range(n):
        row = [0.0] * len(names)
        # spread deterministic feature values across the population
        geo = (i % 4) / 3.0                       # 0, .33, .66, 1.0
        pep = 1.0 if i % 5 == 0 else 0.0
        sanc = 1.0 if i % 7 == 0 else 0.0
        media = (i % 3) / 2.0
        row[idx["geography.country_of_residence"]] = geo
        row[idx["customer.pep_status"]] = pep
        row[idx["customer.sanctions_proximity"]] = sanc
        row[idx["customer.adverse_media"]] = media
        row[idx["product.product_risk"]] = (i % 4) / 3.0
        # KNOWN generating rule (the "truth" the rehearsal model should recover)
        risk = 0.55 * geo + 0.30 * pep + 0.45 * sanc + 0.10 * media
        label = 1 if risk >= 0.55 else 0
        # a little deterministic label flipping so it isn't perfectly separable
        if (i % 11) == 0:
            label = 1 - label
        X.append(row)
        y.append(label)
        # spread scored_at across two years so the temporal split has both sides
        month = (i % 24) + 1
        ts.append(f"20{24 + (month - 1) // 12:02d}-{((month - 1) % 12) + 1:02d}-01T00:00:00")
    return TrainingFrame(feature_names=names, categories=cats, X=X, y=y, scored_at=ts)
