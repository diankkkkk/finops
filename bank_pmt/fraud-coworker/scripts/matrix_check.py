"""Four-source matrix (each source held to the baseline's catch in the segment, as AC-25 / Genie C14; TARGET=90 for a fixed 90%) on the in-training proxy window (local, in memory; never the validation or
test windows). For every segment with enough fraud, each source's threshold is set so it catches
CATCH of that segment's fraud, and the false-decline rate at that threshold is compared.
Usage: uv run python scripts/matrix_check.py [n_chunks] [overrides.yml] [--vendor-features]
Generator realism pass (Genie N6 / A12, Spencer 2026-10-20).
"""
import copy
import sys

import numpy as np
import pandas as pd
import xgboost as xgb
import yaml

sys.path.insert(0, ".")
from src.common import segments  # noqa: E402
from src.data.generator import chunk  # noqa: E402

CATCH, MIN_FRAUD = 0.90, 25
args = [a for a in sys.argv[1:] if not a.startswith("--")]
n_run = int(args[0]) if args else 16
cfg = yaml.safe_load(open("src/data/config/generator.yml"))


def merge(d, o):
    for k, v in o.items():
        d[k] = merge(d.get(k, {}), v) if isinstance(v, dict) and isinstance(d.get(k), dict) else v
    return d


if len(args) > 1:
    cfg = merge(copy.deepcopy(cfg), yaml.safe_load(open(args[1])))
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
    se = o["score_event"].merge(o["score_event_ext"], on="score_event_id")
    for src, name in (("network_di", "network"), ("plaid", "consortium"), ("ews", "bureau")):
        s = se[se["score_source"] == src][["authorization_id", "fraud_score"]].rename(columns={"fraud_score": name})
        a = a.merge(s, on="authorization_id")
    parts.append(a)
df = pd.concat(parts, ignore_index=True).sort_values(["pan_record_id", "request_timestamp"]).reset_index(drop=True)
for k in ("network", "consortium", "bureau"):
    df[k] = df[k].astype(float)
ts = df["request_timestamp"].to_numpy().astype("datetime64[s]").astype(np.int64)
df["tenure_days"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]") - pd.to_datetime(df["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
df["day"] = (df["request_timestamp"].to_numpy().astype("datetime64[D]") - start).astype(np.int64) + 1
df["mcc_group"] = df["merchant_category_code"].map(segments.mcc_group)
df["segment_code"] = [segments.segment_code(t, ch, x, m) for t, ch, x, m in zip(df["tenure_days"], df["payment_channel"], df["is_cross_border"], df["merchant_category_code"])]
df["hero"] = df["segment_code"].isin(segments.HERO_SEGMENTS) & df["account_tier"].isin(segments.HERO_TIERS)
card, amt = df["pan_record_id"].to_numpy(), df["amount_requested"].to_numpy()
xb = df["is_cross_border"].to_numpy().astype(float)
trv = (df["mcc_group"].to_numpy() == "TRV") & (xb > 0)
dev = df["device_id"].to_numpy()
F = {k: np.zeros(len(df)) for k in ["txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "xb_travel_count_30d", "avg_amount_30d", "seconds_since_last_txn", "new_device_7d"]}
bounds = np.r_[0, np.nonzero(np.diff(card))[0] + 1, len(df)]
for b0, b1 in zip(bounds[:-1], bounds[1:]):
    t = ts[b0:b1]; ca = np.r_[0, np.cumsum(amt[b0:b1])]; ct = np.r_[0, np.cumsum(trv[b0:b1])]; idx = np.arange(b1 - b0)
    for name, w in (("txn_count_10m", 600), ("txn_count_1h", 3600), ("txn_count_24h", 86400)):
        F[name][b0:b1] = idx - np.searchsorted(t, t - w, side="left")
    lo24 = np.searchsorted(t, t - 86400, side="left"); F["amount_sum_24h"][b0:b1] = ca[idx] - ca[lo24]
    lo30 = np.searchsorted(t, t - 30 * 86400, side="left"); F["xb_travel_count_30d"][b0:b1] = ct[idx] - ct[lo30]
    n30 = idx - lo30; F["avg_amount_30d"][b0:b1] = np.where(n30 > 0, (ca[idx] - ca[lo30]) / np.maximum(n30, 1), 0)
    F["seconds_since_last_txn"][b0:b1] = np.r_[1e7, np.diff(t)]
    seen = {}
    for i in range(b1 - b0):
        d = dev[b0 + i]
        if pd.isna(d):
            continue
        fs = seen.setdefault(int(d), t[i]); F["new_device_7d"][b0 + i] = float(t[i] - fs < 7 * 86400)
for k, v in F.items():
    df[k] = v
df["amount_to_avg_30d"] = np.where(df["avg_amount_30d"] > 0, df["amount_requested"] / df["avg_amount_30d"].clip(lower=1), 0)
df["log_amount"] = np.log1p(df["amount_requested"]); df["account_tier_ord"] = df["account_tier"].map(TIER)
df["hour_of_day"] = df["request_timestamp"].dt.hour
for g in segments.MCC_GROUPS:
    df[f"mcc_{g}"] = (df["mcc_group"] == g).astype(float)
for ch in ("pos", "online", "mobile"):
    df[f"ch_{ch}"] = (df["payment_channel"] == ch).astype(float)
cols = ["tenure_days", "account_tier_ord", "amount_requested", "log_amount", "is_cross_border", "hour_of_day",
        "txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h", "xb_travel_count_30d", "avg_amount_30d",
        "amount_to_avg_30d", "seconds_since_last_txn", "new_device_7d"] + [f"mcc_{g}" for g in segments.MCC_GROUPS] + [f"ch_{c}" for c in ("pos", "online", "mobile")]
if "--vendor-features" in sys.argv:  # the issuer model excludes them (definitions.MODEL_EXCLUDE)
    cols += ["plaid_signal", "ews_signal"]
import os
T0, T1_, E0, E1 = (int(x) for x in os.environ.get("WINDOWS", "31,55,56,65").split(","))
assert E1 <= 65, "proxy eval must stay inside the train split (days <= 65)"
tr, ev = df[(df["day"] >= T0) & (df["day"] <= T1_)].copy(), df[(df["day"] >= E0) & (df["day"] <= E1)].copy()
y = tr["is_fraud"].to_numpy().astype(int)
m = xgb.XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.08, scale_pos_weight=(1 - y.mean()) / y.mean(),
                      subsample=0.9, colsample_bytree=0.9, tree_method="hist", eval_metric="aucpr")
m.fit(tr[cols].astype(float).to_numpy(), y)
ev["issuer"] = m.predict_proba(ev[cols].astype(float).to_numpy())[:, 1]
print(f"chunks={n_run} prevalence={df['is_fraud'].mean():.4%} hero fraud rate={df.loc[df.hero,'is_fraud'].mean():.3%} "
      f"vendor features in issuer model={'--vendor-features' in sys.argv}")
print("top features:", [(c, round(float(v), 3)) for v, c in sorted(zip(m.feature_importances_, cols), reverse=True)[:6]])
SRC = ("network", "consortium", "bureau", "issuer")
rows = []
for seg, g in ev.groupby("segment_code"):
    fr, gd = g[g["is_fraud"]], g[~g["is_fraud"]]
    if len(fr) < MIN_FRAUD:
        continue
    target = (fr["auth_status"] == "declined").mean() if os.environ.get("TARGET", "baseline") == "baseline" else float(os.environ["TARGET"]) / 100
    r = {"segment": seg, "n_fraud": len(fr), "target_catch": target}
    for s in SRC:
        thr = np.quantile(fr[s], 1 - target)
        r[s] = (gd[s] >= thr).mean()
    r["winner"] = min(SRC, key=lambda s: r[s])
    rows.append(r)
t = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(t.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
nh = t[~t.segment.isin(segments.HERO_SEGMENTS)]
print(f"SUMMARY non-hero issuer FDR median={nh.issuer.median():.4f} min={nh.issuer.min():.4f}; "
      f"segments where issuer is not best: {list(t[t.winner != 'issuer'].segment)}; "
      f"hero winners: {list(t[t.segment.isin(segments.HERO_SEGMENTS)].winner)}")
