"""Local generator statistics (AC-4, AC-7 preview) over all chunks, in memory, no workspace.
Usage: uv run python scripts/generator_stats.py [n_chunks_to_run]
"""
import sys
import time

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, ".")
from src.common import segments  # noqa: E402
from src.data.generator import chunk  # noqa: E402

cfg = yaml.safe_load(open("src/data/config/generator.yml"))
n_run = int(sys.argv[1]) if len(sys.argv) > 1 else cfg["n_chunks"]
start = np.datetime64(cfg["start_date"], "D")
parts, n_acct, n_cases = [], 0, 0
t0 = time.time()
for c in range(n_run):
    out = chunk.generate_chunk(cfg, c)
    a, acct, gt, pt = out["authorization"], out["cardholder_account"], out["auth_ground_truth"], out["payment_txn"]
    df = a[["authorization_id", "cardholder_account_id", "request_timestamp", "auth_status", "payment_channel",
            "merchant_category_code", "fraud_score"]].merge(gt[["authorization_id", "is_fraud"]], on="authorization_id")
    df["is_cross_border"] = pt["is_cross_border"].to_numpy()
    df = df.merge(acct[["cardholder_account_id", "account_tier", "open_date"]], on="cardholder_account_id")
    df["tenure_days"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]")
                         - pd.to_datetime(df["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    df["segment_code"] = [segments.segment_code(t, ch, x, m) for t, ch, x, m in zip(
        df["tenure_days"], df["payment_channel"], df["is_cross_border"], df["merchant_category_code"])]
    df["hero"] = df["segment_code"].isin(segments.HERO_SEGMENTS) & df["account_tier"].isin(segments.HERO_TIERS)
    df["day"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]") - start).astype(np.int64) + 1
    parts.append(df.drop(columns=["open_date", "merchant_category_code"]))
    n_acct += len(acct)
    n_cases += len(out["fraud_case"])
df = pd.concat(parts, ignore_index=True)
scale = cfg["n_chunks"] / n_run
print(f"chunks={n_run} secs={time.time() - t0:.0f} scale={scale:.1f}")
print(f"accounts={n_acct} (x{scale:.0f}={n_acct * scale:.0f})  auths={len(df)} (x={len(df) * scale:.0f})  fraud_cases={n_cases}")
span = df["request_timestamp"].max() - df["request_timestamp"].min()
print(f"span={span}  prevalence={df['is_fraud'].mean() * 100:.4f}%  status={df['auth_status'].value_counts(normalize=True).round(4).to_dict()}")

def window(lo, hi):
    return df[(df["day"] >= lo) & (df["day"] <= hi)]

for name in ("validation", "test"):
    w = window(*cfg["splits"][name])
    rows = []
    for label, g in (("hero", w[w["hero"]]), ("rest", w[~w["hero"]])):
        good, fraud = g[~g["is_fraud"]], g[g["is_fraud"]]
        fdr = (good["auth_status"] == "declined").mean()
        catch = (fraud["auth_status"] == "declined").mean() if len(fraud) else float("nan")
        rows.append((label, len(good), len(fraud), fdr, catch))
        print(f"  {name:10s} {label}: good={len(good) * scale:.0f} fraud={len(fraud) * scale:.0f} FDR={fdr:.4f} catch={catch:.3f}")
    print(f"  {name:10s} hero/rest FDR ratio={rows[0][3] / rows[1][3]:.2f}")
