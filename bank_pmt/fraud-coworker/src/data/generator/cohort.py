"""Hero cohort counts per split, computed from the generator config alone (D1, AC-7 floor).

T4 measures the three-segment hero cohort (segments.is_hero) on the test window. A seed or a
cardholder count that leaves too few hero goods or hero fraud there makes T4 noise, so the floor
is checked before the regenerate runs. Test labels are ground truth in both label modes
(src/features/labels.py), so the counts read idm_ext.auth_ground_truth.

    uv run python -m src.data.generator.cohort            # all chunks, the numbers the job will write
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.common import segments
from src.data.generator import chunk as C

CONFIG = Path(__file__).resolve().parents[1] / "config" / "generator.yml"
# AC-7 floor (Spencer 2026-10-22): test window, three-segment cohort.
MIN_TEST_HERO_GOODS = 20_000
MIN_TEST_HERO_FRAUD = 300


def chunk_counts(cfg, k):
    """{split: (n_good, n_fraud)} for the hero cohort in one chunk."""
    out = C.generate_chunk(cfg, k)
    a = (out["authorization"][["authorization_id", "payment_txn_id", "cardholder_account_id", "payment_channel",
                               "merchant_category_code", "request_timestamp"]]
         .merge(out["cardholder_account"][["cardholder_account_id", "account_tier", "open_date"]], on="cardholder_account_id")
         .merge(out["payment_txn"][["payment_txn_id", "is_cross_border"]], on="payment_txn_id")
         .merge(out["auth_ground_truth"][["authorization_id", "is_fraud"]], on="authorization_id"))
    req_day = pd.to_datetime(a["request_timestamp"]).to_numpy().astype("datetime64[D]")
    day = (req_day - np.datetime64(cfg["start_date"], "D")).astype(np.int64) + 1
    tenure = (req_day - pd.to_datetime(a["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    hero = np.array([segments.is_hero(segments.segment_code(t, c, x, m), tier) for t, c, x, m, tier in zip(
        tenure, a["payment_channel"], a["is_cross_border"], a["merchant_category_code"], a["account_tier"])], dtype=bool)
    fraud = a["is_fraud"].to_numpy().astype(bool)
    counts = {}
    for name, (lo, hi) in cfg["splits"].items():
        m = hero & (day >= lo) & (day <= hi)
        counts[name] = (int((m & ~fraud).sum()), int((m & fraud).sum()))
    return counts


def expected_counts(cfg, chunks=None):
    """Hero (n_good, n_fraud) per split over `chunks`, scaled to all n_chunks. chunks=None counts every chunk."""
    chunks = list(range(cfg["n_chunks"])) if chunks is None else list(chunks)
    total = {name: np.zeros(2) for name in cfg["splits"]}
    for k in chunks:
        for name, c in chunk_counts(cfg, k).items():
            total[name] += c
    scale = cfg["n_chunks"] / len(chunks)
    return {name: (float(v[0] * scale), float(v[1] * scale)) for name, v in total.items()}


def main():
    cfg = yaml.safe_load(Path(sys.argv[1] if len(sys.argv) > 1 else CONFIG).read_text())
    good, fraud = expected_counts(cfg)["test"]
    ok = good >= MIN_TEST_HERO_GOODS and fraud >= MIN_TEST_HERO_FRAUD
    print(f"COHORT seed {cfg['seed']}: test hero goods {good:.0f} (floor {MIN_TEST_HERO_GOODS}), "
          f"hero fraud {fraud:.0f} (floor {MIN_TEST_HERO_FRAUD}) -> {'OK' if ok else 'BELOW FLOOR'}")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
