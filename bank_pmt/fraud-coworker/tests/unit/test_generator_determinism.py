"""AC-8 (NFR-2): the same seed gives the same history. Runs the pure per-chunk generator twice
on a 1% sample in memory (no workspace writes) and compares per-table counts and a checksum
over (authorization_id, auth_status, network_di score).
"""
import copy
import hashlib
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.common import ids
from src.data.generator import chunk, routing

CONFIG = Path(__file__).resolve().parents[2] / "src" / "data" / "config" / "generator.yml"


def sample_config(seed=None):
    cfg = copy.deepcopy(yaml.safe_load(CONFIG.read_text()))
    cfg["n_cardholders"] //= 100
    cfg["target_authorizations"] //= 100
    cfg["n_chunks"] = 4
    if seed is not None:
        cfg["seed"] = seed
    return cfg


def run(cfg):
    tables = {}
    for c in range(cfg["n_chunks"]):
        for name, df in chunk.generate_chunk(cfg, c).items():
            tables.setdefault(name, []).append(df)
    out = {name: pd.concat(dfs, ignore_index=True) for name, dfs in tables.items()}
    out.update(routing.tables(cfg))
    return out


def fingerprint(out):
    counts = {name: len(df) for name, df in out.items()}
    se = out["score_event"].merge(out["score_event_ext"], on="score_event_id")
    nd = se[se["score_source"] == "network_di"][["authorization_id", "fraud_score"]]
    a = out["authorization"][["authorization_id", "auth_status"]].merge(nd, on="authorization_id", how="left")
    a = a.sort_values("authorization_id")
    h = hashlib.sha256()
    for r in a.itertuples(index=False):
        h.update(f"{r.authorization_id}|{r.auth_status}|{r.fraud_score:.2f}\n".encode())
    return counts, h.hexdigest()


@pytest.mark.timeout(120)
def test_same_seed_same_output():
    first, second = fingerprint(run(sample_config())), fingerprint(run(sample_config()))
    counts, checksum = first
    assert counts["authorization"] > 40_000, counts
    assert counts["cardholder_account"] == 500
    assert counts["segment"] == 72
    assert first == second

    # The checksum is sensitive: a different seed changes it.
    assert fingerprint(run(sample_config(seed=1)))[1] != checksum


@pytest.mark.timeout(120)
def test_sample_ids_and_tokens_are_not_pan_shaped():
    out = run(sample_config())
    for name, df in out.items():
        for col in df.columns:
            if col.endswith("_id") and pd.api.types.is_integer_dtype(df[col]):
                assert df[col].max() < ids.MAX_ID, f"{name}.{col}"
    assert not out["pan_record"]["pan_token"].str.fullmatch(r"[0-9]+").any()
