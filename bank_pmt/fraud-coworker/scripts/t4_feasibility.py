"""T4 feasibility proxy (R4), local and in memory. Never reads the validation or test windows:
trains on days 31-55 and evaluates on days 56-65 (both inside the train split).
Usage: uv run python scripts/t4_feasibility.py [n_chunks]
"""
import sys

import numpy as np
import pandas as pd
import xgboost as xgb
import yaml

sys.path.insert(0, ".")
from src.common import segments  # noqa: E402
from src.data.generator import chunk  # noqa: E402

cfg = yaml.safe_load(open("src/data/config/generator.yml"))
n_run = int(sys.argv[1]) if len(sys.argv) > 1 else 16
start = np.datetime64(cfg["start_date"], "D")
TIER = {"standard": 0, "gold": 1, "platinum": 2, "enterprise": 3}
parts = []
for c in range(n_run):
    o = chunk.generate_chunk(cfg, c)
    a = o["authorization"].merge(o["auth_ground_truth"][["authorization_id", "is_fraud"]], on="authorization_id")
    a["is_cross_border"] = o["payment_txn"]["is_cross_border"].to_numpy()
    a["device_id"] = o["payment_txn"]["device_id"].to_numpy()
    a = a.merge(o["cardholder_account"][["cardholder_account_id", "account_tier", "open_date"]], on="cardholder_account_id")
    a = a.merge(o["account_vendor_inputs"][["cardholder_account_id", "plaid_signal", "ews_signal"]], on="cardholder_account_id")
    nd = o["score_event"].merge(o["score_event_ext"], on="score_event_id")
    nd = nd[nd["score_source"] == "network_di"][["authorization_id", "fraud_score"]].rename(columns={"fraud_score": "network_di"})
    parts.append(a.merge(nd, on="authorization_id"))
df = pd.concat(parts, ignore_index=True).sort_values(["pan_record_id", "request_timestamp"]).reset_index(drop=True)
ts = df["request_timestamp"].to_numpy().astype("datetime64[s]").astype(np.int64)
df["tenure_days"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]") - pd.to_datetime(df["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
df["day"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]") - start).astype(np.int64) + 1
df["mcc_group"] = df["merchant_category_code"].map(segments.mcc_group)
df["segment_code"] = [segments.segment_code(t, ch, x, m) for t, ch, x, m in zip(df["tenure_days"], df["payment_channel"], df["is_cross_border"], df["merchant_category_code"])]
df["hero"] = df["segment_code"].isin(segments.HERO_SEGMENTS) & df["account_tier"].isin(segments.HERO_TIERS)

# point-in-time per card features (strictly before the auth)
card = df["pan_record_id"].to_numpy()
amt = df["amount_requested"].to_numpy()
xb = df["is_cross_border"].to_numpy().astype(float)
feats = {k: np.zeros(len(df)) for k in ["txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "xb_count_24h", "xb_travel_count_30d", "avg_amount_30d", "seconds_since_last_txn", "new_device_7d", "device_seen_before"]}
bounds = np.r_[0, np.nonzero(np.diff(card))[0] + 1, len(df)]
trv = (df["mcc_group"].to_numpy() == "TRV") & (xb > 0)
dev = df["device_id"].to_numpy()
for b0, b1 in zip(bounds[:-1], bounds[1:]):
    t = ts[b0:b1]
    ca = np.r_[0, np.cumsum(amt[b0:b1])]
    cx = np.r_[0, np.cumsum(xb[b0:b1])]
    ct = np.r_[0, np.cumsum(trv[b0:b1])]
    idx = np.arange(b1 - b0)
    for name, w in (("txn_count_10m", 600), ("txn_count_1h", 3600), ("txn_count_24h", 86400)):
        feats[name][b0:b1] = idx - np.searchsorted(t, t - w, side="left")
    lo24 = np.searchsorted(t, t - 86400, side="left")
    feats["amount_sum_24h"][b0:b1] = ca[idx] - ca[lo24]
    feats["xb_count_24h"][b0:b1] = cx[idx] - cx[lo24]
    lo30 = np.searchsorted(t, t - 30 * 86400, side="left")
    feats["xb_travel_count_30d"][b0:b1] = ct[idx] - ct[lo30]
    n30 = idx - lo30
    feats["avg_amount_30d"][b0:b1] = np.where(n30 > 0, (ca[idx] - ca[lo30]) / np.maximum(n30, 1), 0)
    feats["seconds_since_last_txn"][b0:b1] = np.r_[1e7, np.diff(t)]
    first_seen = {}
    d = dev[b0:b1]
    for i in range(b1 - b0):
        if pd.isna(d[i]):
            continue
        fs = first_seen.setdefault(int(d[i]), t[i])
        feats["device_seen_before"][b0 + i] = float(fs < t[i])
        feats["new_device_7d"][b0 + i] = float(t[i] - fs < 7 * 86400)
for k, v in feats.items():
    df[k] = v
df["amount_to_avg_30d"] = np.where(df["avg_amount_30d"] > 0, df["amount_requested"] / df["avg_amount_30d"].clip(lower=1), 0)
df["log_amount"] = np.log1p(df["amount_requested"])
df["account_tier_ord"] = df["account_tier"].map(TIER)
df["hour_of_day"] = df["request_timestamp"].dt.hour
for g in segments.MCC_GROUPS:
    df[f"mcc_{g}"] = (df["mcc_group"] == g).astype(float)
for ch in ("pos", "online", "mobile"):
    df[f"ch_{ch}"] = (df["payment_channel"] == ch).astype(float)
base = ["tenure_days", "account_tier_ord", "amount_requested", "log_amount", "is_cross_border", "hour_of_day",
        "txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "xb_travel_count_30d", "avg_amount_30d",
        "amount_to_avg_30d", "seconds_since_last_txn", "new_device_7d", "plaid_signal", "ews_signal"] + \
       [f"mcc_{g}" for g in segments.MCC_GROUPS] + [f"ch_{c}" for c in ("pos", "online", "mobile")]
extra = base + ["xb_count_24h", "device_seen_before"]
tr, ev = df[(df["day"] >= 31) & (df["day"] <= 55)], df[(df["day"] >= 56) & (df["day"] <= 65)]
print(f"chunks={n_run} train={len(tr)} (fraud {tr['is_fraud'].sum()}) eval={len(ev)}; eval hero good={(ev['hero'] & ~ev['is_fraud']).sum()} fraud={(ev['hero'] & ev['is_fraud']).sum()}")
h = ev[ev["hero"]]
good, fr = h[~h["is_fraud"]], h[h["is_fraud"]]
bfdr, bcatch = (good["auth_status"] == "declined").mean(), (fr["auth_status"] == "declined").mean()
print(f"baseline hero FDR={bfdr:.4f} catch={bcatch:.3f}")
for name, cols in (("base", base), ("extra", extra)):
    X = tr[cols].astype(float).to_numpy()
    y = tr["is_fraud"].to_numpy().astype(int)
    m = xgb.XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.08, scale_pos_weight=(1 - y.mean()) / y.mean() ** 1,
                          subsample=0.9, colsample_bytree=0.9, tree_method="hist", eval_metric="aucpr")
    m.fit(X, y)
    p = m.predict_proba(h[cols].astype(float).to_numpy())[:, 1]
    hf, hg = p[h["is_fraud"].to_numpy()], p[~h["is_fraud"].to_numpy()]
    for target in (bcatch, 0.95, 0.98):
        thr = np.quantile(hf, 1 - target)
        print(f"  {name}: at catch>={target:.3f} thr={thr:.4f} FDR={(hg >= thr).mean():.4f} ratio={(hg >= thr).mean() / bfdr:.3f}")
    imp = sorted(zip(m.feature_importances_, cols), reverse=True)[:8]
    print("   top:", [(c, round(float(v), 3)) for v, c in imp])
