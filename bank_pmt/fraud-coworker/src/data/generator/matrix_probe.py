"""Offline matrix probe (GAPS P2-18): generate a few chunks locally and read each simulated source's false-decline
rate per segment at 80% fraud catch, plus the routing v1 hero and rest baselines. An approximation of the T4 source
matrix (one sample, no validation/test split, no issuer model), fast enough for a unit test. The issuer column needs a
trained model, so only T4 on workspace data measures it.

    python -m src.data.generator.matrix_probe [n_chunks]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.common import segments
from src.data.generator import chunk as ck
from src.data.generator import scores

CONFIG = Path(__file__).resolve().parents[1] / "config" / "generator.yml"
SOURCES = ("network_di", "plaid", "ews")
MATRIX_CATCH = 0.80


def frame(cfg, n_chunks):
    cap, status = [], []
    orig = scores.vendor_scores

    def capture(p, a):
        s = orig(p, a)
        f = a[["authorization_id", "segment_code", "is_fraud", "account_tier"]].copy()
        for k, (v, _) in s.items():
            f[k] = v
        cap.append(f)
        return s

    ck.scores.vendor_scores = capture
    try:
        for c in range(n_chunks):
            status.append(ck.generate_chunk(cfg, c)["authorization"][["authorization_id", "auth_status"]])
    finally:
        ck.scores.vendor_scores = orig
    df = pd.concat(cap, ignore_index=True).merge(pd.concat(status, ignore_index=True), on="authorization_id")
    df["hero"] = df.segment_code.isin(segments.HERO_SEGMENTS) & df.account_tier.isin(segments.HERO_TIERS)
    return df


def fdr_at_catch(g, col, catch=MATRIX_CATCH):
    fraud, good = g.loc[g.is_fraud, col].to_numpy(), g.loc[~g.is_fraud, col].to_numpy()
    return float((good >= np.quantile(fraud, 1.0 - catch)).mean())


def matrix(df, min_fraud=40):
    """{segment: {source: fdr}} for segments with at least min_fraud fraud rows."""
    out = {}
    for seg, g in df.groupby("segment_code"):
        if g.is_fraud.sum() >= min_fraud:
            out[seg] = {s: fdr_at_catch(g, s) for s in SOURCES}
    return out


def baseline(df):
    """Routing v1 false-decline rate and catch, hero cohort vs the rest."""
    res = {}
    for name, h in (("hero", True), ("rest", False)):
        g = df[df.hero == h]
        res[name] = {"fdr": float((g.loc[~g.is_fraud, "auth_status"] == "declined").mean()),
                     "catch": float((g.loc[g.is_fraud, "auth_status"] == "declined").mean())}
    return res


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 32
    df = frame(yaml.safe_load(CONFIG.read_text()), n)
    for seg, row in sorted(matrix(df).items()):
        print(seg.ljust(9), "  ".join(f"{s} {100 * v:5.1f}%" for s, v in row.items()))
    print({k: {m: round(100 * v, 1) for m, v in d.items()} for k, d in baseline(df).items()},
          f"prevalence {100 * df.is_fraud.mean():.3f}%")


if __name__ == "__main__":
    main()


# ---- Issuer proxy (P2-18b): the T4 numbers offline, with the gate's own math ------------------------------------

def _window(ts, values, lo_s):
    """Per sorted ts array: sum of values (or count when values is None) over [t - lo_s, t - 1], strictly before."""
    left = np.searchsorted(ts, ts - lo_s, side="left")
    right = np.searchsorted(ts, ts - 1, side="right")
    if values is None:
        return (right - left).astype(float)
    c = np.r_[0.0, np.cumsum(values)]
    return c[right] - c[left]


def card_state(a):
    """pandas mirror of build_training_features.card_state (distinct_mcc_24h approximated by txn_count_24h)."""
    from src.features import definitions as D
    a = a.sort_values(["pan_record_id", "ts"], kind="stable").reset_index(drop=True)
    out = {k: np.zeros(len(a)) for k in ("txn_count_10m", "txn_count_1h", "txn_count_24h", "amount_sum_24h",
                                          "xb_travel_count_30d", "avg_amount_30d", "seconds_since_last_txn")}
    xb_trv = (a.is_cross_border & (a.mcc_grp == "TRV")).to_numpy(float)
    amt = a.amount_requested.to_numpy(float)
    for _, idx in a.groupby("pan_record_id").indices.items():
        ts = a.ts.to_numpy()[idx]
        out["txn_count_10m"][idx] = _window(ts, None, 600)
        out["txn_count_1h"][idx] = _window(ts, None, 3600)
        out["txn_count_24h"][idx] = _window(ts, None, 86400)
        out["amount_sum_24h"][idx] = _window(ts, amt[idx], 86400)
        out["xb_travel_count_30d"][idx] = _window(ts, xb_trv[idx], 30 * 86400)
        n30 = _window(ts, None, 30 * 86400)
        out["avg_amount_30d"][idx] = np.where(n30 > 0, _window(ts, amt[idx], 30 * 86400) / np.maximum(n30, 1), 0.0)
        out["seconds_since_last_txn"][idx] = np.r_[D.DEFAULTS["seconds_since_last_txn"], np.diff(ts)]
    for k, v in out.items():
        a[k] = v
    a["distinct_mcc_24h"] = np.minimum(a.txn_count_24h, 5)
    first = a.groupby(["pan_record_id", "device_id"], dropna=False).ts.transform("min")
    a["new_device_7d"] = np.where(a.device_id.isna(), 0, ((a.ts - first) < D.NEW_DEVICE_WINDOW_S).astype(int))
    return a


def issuer_frame(cfg, n_chunks):
    """Authorizations of the first n_chunks with the four source scores, the split, the hero flag, the chargeback
    training label and the model features; the issuer column is filled by issuer_proxy()."""
    from src.data.generator import chargebacks as cb
    from src.features import definitions as D
    from src.features import labels
    frames = []
    for c in range(n_chunks):
        o = ck.generate_chunk(cfg, c)
        se = o["score_event"].merge(o["score_event_ext"], on="score_event_id")
        w = se.pivot(index="authorization_id", columns="score_source", values="fraud_score").reset_index()
        a = (o["authorization"].merge(o["payment_txn"][["payment_txn_id", "is_cross_border", "device_id"]], on="payment_txn_id")
             .merge(o["cardholder_account"][["cardholder_account_id", "account_tier", "open_date"]], on="cardholder_account_id")
             .merge(o["cardholder_profile"][["cardholder_profile_id", "time_zone"]], on="cardholder_profile_id")
             .merge(o["account_vendor_inputs"][["cardholder_account_id", "plaid_signal", "ews_signal"]], on="cardholder_account_id")
             .merge(o["auth_ground_truth"][["authorization_id", "is_fraud"]], on="authorization_id")
             .merge(w, on="authorization_id"))
        frames.append(a)
    a = pd.concat(frames, ignore_index=True)
    ts = pd.to_datetime(a.request_timestamp)
    a["ts"] = ((ts - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")).astype("int64")  # any datetime64 unit
    day0 = np.datetime64(cfg["start_date"], "D")
    a["day"] = (ts.to_numpy().astype("datetime64[D]") - day0).astype(int) + 1
    a["split"] = None
    for name in ("warmup", "train", "validation", "test"):
        lo, hi = cfg["splits"][name]
        a.loc[a.day.between(lo, hi), "split"] = name
    a["tenure_days"] = (ts.to_numpy().astype("datetime64[D]") - pd.to_datetime(a.open_date).to_numpy().astype("datetime64[D]")).astype(int)
    a["mcc_grp"] = [segments.mcc_group(m) for m in a.merchant_category_code]
    a["segment_code"] = [segments.segment_code(t, ch, x, m) for t, ch, x, m in
                         zip(a.tenure_days, a.payment_channel, a.is_cross_border, a.merchant_category_code)]
    a["is_hero_cohort"] = a.segment_code.isin(segments.HERO_SEGMENTS) & a.account_tier.isin(segments.HERO_TIERS)
    a["account_tier_ord"] = a.account_tier.map(D.ENCODINGS["account_tier_ord"])
    a["tz_offset_h"] = a.time_zone.map(D.TZ_OFFSET_H).fillna(0)
    # Chargeback label (labels.label_sql): an approved train fraud counts only if its chargeback is filed by the
    # cutoff; the lag is the derive_chargebacks lognormal (median, sigma, clipped), drawn here per row.
    c = cfg.get("chargebacks", {})
    rng = np.random.default_rng(cfg["seed"])
    lag = np.array([cb.truncated_lag_days(u, float(c.get("lag_median_days", 35)), float(c.get("lag_sigma", 0.8)),
                                          int(c.get("max_filing_window_days", 120))) for u in rng.random(len(a))])
    approved_train = (a.split == "train") & (a.auth_status == "approved")
    a["label"] = np.where(approved_train, a.is_fraud & (a.day + lag <= labels.cutoff_day(cfg)), a.is_fraud)
    a = card_state(a)
    feats = D.derive(a.assign(request_timestamp=pd.to_datetime(a.request_timestamp)))
    return a, feats[list(D.MODEL_FEATURE_NAMES)]


def trainer_constants():
    """PARAMS, NUM_BOOST_ROUND and EARLY_STOPPING_ROUNDS read from src/model/train_xgb_air.py's source (importing it
    needs ray and mlflow)."""
    import ast
    tree = ast.parse((Path(__file__).resolve().parents[2] / "model" / "train_xgb_air.py").read_text())
    want = {"PARAMS", "NUM_BOOST_ROUND", "EARLY_STOPPING_ROUNDS"}
    return {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
            for t in n.targets if isinstance(t, ast.Name) and t.id in want}


def issuer_proxy(a, X, seed=7):
    """XGBoost with the trainer's parameters on the train split (chargeback label), early-stopped on validation."""
    import xgboost as xgb
    T = trainer_constants()
    tr, va = (a.split == "train").to_numpy(), (a.split == "validation").to_numpy()
    pos = float(a.label[tr].sum())
    params = dict(T["PARAMS"], scale_pos_weight=(tr.sum() - pos) / max(pos, 1.0), seed=seed)
    dtr = xgb.DMatrix(X[tr], label=a.label[tr].astype(int))
    dva = xgb.DMatrix(X[va], label=a.is_fraud[va].astype(int))
    booster = xgb.train(params, dtr, num_boost_round=T["NUM_BOOST_ROUND"], evals=[(dva, "validation")],
                        early_stopping_rounds=T["EARLY_STOPPING_ROUNDS"], verbose_eval=False)
    return booster.predict(xgb.DMatrix(X), iteration_range=(0, booster.best_iteration + 1)) * 999.0


def t4_offline(a, min_fraud):
    """The gate's own math (src/gates/t4_offline_eval.py): hero cut at equal catch, and the source matrix."""
    from src.gates import t4_offline_eval as G
    hero = a[a.is_hero_cohort & a.split.isin(["validation", "test"])].assign(
        baseline_declined=lambda d: d.auth_status == "declined", score=lambda d: d.issuer_inhouse)
    res = G.evaluate(hero[hero.split == "validation"], hero[hero.split == "test"])
    rows = G.source_matrix(a[a.split.isin(["validation", "test"])], min_fraud=min_fraud)
    return res, rows
