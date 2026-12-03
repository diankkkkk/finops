"""T4 knob (Spencer 2026-10-20): fraud.hero_fraud_mult adds cross-border cash-out incidents on
5y+ premium cards, uniform over all days, while overall prevalence stays inside AC-4."""
import copy
from pathlib import Path

import numpy as np
import yaml

from src.data.generator import authorizations, cardholders
from src.data.generator import chunk as C

CONFIG = Path(__file__).resolve().parents[2] / "src" / "data" / "config" / "generator.yml"
CHUNKS = range(8)
SAMPLE_TOL = 0.0001


def fraud_counts(cfg):
    hero = total = 0
    days = []
    for k in CHUNKS:
        hidden, _, _, _ = cardholders.generate(cfg, k, C.rng_for(cfg, k, "cardholders"))
        f = authorizations.fraud(cfg, hidden, k, np.random.default_rng([cfg["seed"], k, 99]))
        prem = hidden["is_t3_premium"].to_numpy()[f["ch"].to_numpy()]
        # Hero cohort as T4 defines it: 5y+ premium card, cross-border, travel MCC (Genie review 10/20).
        in_hero = prem & f["is_cross_border"].to_numpy() & (f["mcc_group"].to_numpy() == "TRV")
        hero += int(in_hero.sum())
        total += len(f)
        days.append(((f["ts"].to_numpy() - np.datetime64(cfg["start_date"], "s")) // np.timedelta64(1, "D")))
    return hero, total, np.concatenate(days)


def test_knob_raises_hero_fraud_and_keeps_prevalence_in_band():
    cfg = yaml.safe_load(CONFIG.read_text())
    assert cfg["fraud"]["hero_fraud_mult"] == 2.7
    off = copy.deepcopy(cfg)
    off["fraud"]["hero_fraud_mult"] = 1.0  # plant: knob off must not move hero fraud
    hero_on, total_on, days_on = fraud_counts(cfg)
    hero_off, _, _ = fraud_counts(off)
    # Expected 2.7x; over 8 chunks incident sizes move it about +/-0.5 (2.4 on seed 20261019, 3.2 on 20261020).
    assert 2.2 <= hero_on / hero_off <= 3.3, (hero_on, hero_off)
    genuine = cfg["target_authorizations"] / cfg["n_chunks"] * len(CHUNKS)
    prevalence = total_on / (genuine + total_on)
    # AC-4 is 0.12%-0.18% on the full history: 0.174% on seed 20261020, 0.178% on 20261022 (all 64 chunks). This
    # draws its own fraud stream over 8 chunks, which moves it about +/-0.01 points (0.187% on 20261022).
    assert 0.0012 - SAMPLE_TOL <= prevalence <= 0.0018 + SAMPLE_TOL, prevalence
    # Spread over all days: the last 30 days hold close to a third of the fraud.
    late = (days_on >= cfg["days"] - 30).mean()
    assert 0.25 <= late <= 0.42, late
