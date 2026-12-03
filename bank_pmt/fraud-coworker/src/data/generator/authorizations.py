"""Authorizations for one chunk: genuine traffic plus the three fraud patterns (BUILD-SPEC
section 2): card testing (small online bursts), account takeover (new device plus high-value
digital goods) and cross-border cash-out (aimed mostly at long-tenure premium cards).
"""
import numpy as np
import pandas as pd

from src.common import ids, segments

COLUMNS = ["ch", "ts", "payment_channel", "mcc_group", "merchant_category_code", "amount_requested",
           "is_cross_border", "currency_code", "merchant_id", "device_id", "is_fraud", "fraud_type"]
MERCHANTS_PER_GROUP = 5000
GROUP_INDEX = {g: i for i, g in enumerate(segments.MCC_GROUPS)}
FRAUD_DEVICE_OFFSET = 50_000_000


def _amounts(rng, cfg, groups, premium):
    m = cfg["mcc"]
    med = np.array([m[g]["median"] for g in groups])
    sig = np.array([m[g]["sigma"] for g in groups])
    amt = med * np.exp(sig * rng.standard_normal(len(groups))) * np.where(premium, m["premium_amount_mult"], 1.0)
    return np.round(np.clip(amt, 1.0, 25000.0), 2)


def _codes(rng, cfg, groups):
    out = np.empty(len(groups), dtype=object)
    for g in segments.MCC_GROUPS:
        sel = groups == g
        codes = cfg["mcc"][g]["codes"]
        out[sel] = np.asarray(codes, dtype=object)[rng.integers(len(codes), size=sel.sum())]
    return out


def _merchants(rng, groups):
    gi = np.array([GROUP_INDEX[g] for g in groups], dtype=np.int64)
    return ids.BASE["merchant"] + gi * MERCHANTS_PER_GROUP + rng.integers(MERCHANTS_PER_GROUP, size=len(groups))


def _foreign(rng, home, cfg):
    cur = list(cfg["cardholders"]["home_currency_mix"])
    out = np.empty(len(home), dtype=object)
    for h in cur:
        sel = home == h
        others = np.asarray([c for c in cur if c != h], dtype=object)
        out[sel] = others[rng.integers(len(others), size=sel.sum())]
    return out


def _local_ts(rng, cfg, day, tz_offset, hour=None):
    start = np.datetime64(cfg["start_date"], "s")
    if hour is None:
        w = np.asarray(cfg["hour_weights_local"], dtype=float)
        hour = rng.choice(24, size=len(day), p=w / w.sum())
    secs = day * 86400 + hour * 3600 + rng.integers(0, 3600, size=len(day)) - tz_offset * 3600
    return start + secs.astype("timedelta64[s]")


def genuine(cfg, hidden, on_trip, trip_currency, rng, n_target):
    n, days = on_trip.shape
    t = cfg["travel"]
    mult = np.where(on_trip, t["trip_activity_mult"], 1.0)
    rate = hidden["activity"].to_numpy()[:, None] * mult
    rate *= n_target / rate.sum()
    counts = rng.poisson(rate)
    ch, day = np.nonzero(counts)
    reps = counts[ch, day]
    ch, day = np.repeat(ch, reps), np.repeat(day, reps)
    m = len(ch)
    trip = on_trip[ch, day]

    probs = hidden[["p_pos", "p_online", "p_mobile"]].to_numpy()[ch]
    u = rng.random(m)
    channel = np.where(u < probs[:, 0], "pos", np.where(u < probs[:, 0] + probs[:, 1], "online", "mobile")).astype(object)
    mix = cfg["mcc"]["home_mix"]
    home_groups = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
    travel_mcc = rng.random(m) < np.where(trip, t["trip_travel_mcc"], t["home_travel_mcc"])
    groups = np.where(travel_mcc, "TRV", home_groups).astype(object)
    xb = np.where(trip, rng.random(m) < t["trip_cross_border"],
                  (channel != "pos") & (rng.random(m) < t["home_cross_border_online"]))
    home = hidden["home_currency"].to_numpy()[ch]
    trip_cur = trip_currency[ch, day]
    currency = np.where(xb, np.where(trip, trip_cur, _foreign(rng, home, cfg)), home)
    currency = np.where(pd.isna(currency), home, currency)

    base = hidden["device_base"].to_numpy()[ch]
    switched = day >= hidden["switch_day"].to_numpy()[ch]
    phone = np.where(switched, base + 2, base)
    browser = np.where(day >= hidden["browser_switch_day"].to_numpy()[ch], base + 3, base + 1)
    device = np.where(channel == "mobile", phone, np.where(rng.random(m) < 0.7, browser, phone))
    device = pd.array(np.where(channel == "pos", 0, device), dtype="Int64")
    device[channel == "pos"] = pd.NA

    premium = np.isin(hidden["account_tier"].to_numpy()[ch], ("platinum", "enterprise"))
    return pd.DataFrame({
        "ch": ch, "ts": _local_ts(rng, cfg, day, hidden["tz_offset_h"].to_numpy()[ch]),
        "payment_channel": channel, "mcc_group": groups, "merchant_category_code": _codes(rng, cfg, groups),
        "amount_requested": _amounts(rng, cfg, groups, premium), "is_cross_border": xb.astype(bool),
        "currency_code": currency, "merchant_id": _merchants(rng, groups), "device_id": device,
        "is_fraud": False, "fraud_type": None})


def _incidents(rng, f, n_ch, victims_pool=None, pool_share=0.0):
    k = rng.poisson(f["rate"] * n_ch)
    victims = rng.integers(n_ch, size=k)
    if victims_pool is not None and len(victims_pool):
        use_pool = rng.random(k) < pool_share
        victims[use_pool] = victims_pool[rng.integers(len(victims_pool), size=use_pool.sum())]
    sizes = f["min_auths"] + rng.poisson(f["extra_auths"], size=k)
    return victims, sizes


def fraud(cfg, hidden, chunk, rng):
    """Fraud auths. Times are uniform over the window and hours uniform (the fraudster's clock)."""
    n_ch = len(hidden)
    fc = cfg["fraud"]
    window_s = cfg["days"] * 86400
    start = np.datetime64(cfg["start_date"], "s")
    home = hidden["home_currency"].to_numpy()
    frames, inc_no = [], 0
    pool = np.nonzero(hidden["is_t3_premium"].to_numpy())[0]
    young = np.nonzero(hidden["is_young"].to_numpy())[0]
    kinds = ("card_testing", "account_takeover", "cross_border_cashout") + (("synthetic_identity",) if "synthetic_identity" in fc else ())
    for kind in kinds:
        f = fc[kind]
        if kind == "synthetic_identity":
            # Realism pass (Spencer 2026-10-20): the account holder is the fraudster (synthetic or bust-out),
            # on a young account, own devices, domestic, ordinary merchants. The issuer's behaviour
            # features see nothing unusual; identity and consortium data are what catch it.
            k = rng.poisson(f["rate"] * len(young)) if len(young) else 0
            victims = young[rng.integers(len(young), size=k)] if k else np.zeros(0, dtype=np.int64)
            sizes = f["min_auths"] + rng.poisson(f["extra_auths"], size=len(victims))
        else:
            victims, sizes = _incidents(rng, f, n_ch, pool if kind == "cross_border_cashout" else None,
                                        f.get("victim_t3_premium_share", 0.0))
        mult = fc.get("hero_fraud_mult", 1.0)
        if kind == "cross_border_cashout" and mult > 1.0 and len(pool):
            # T4 knob (iteration 1, Spencer 2026-10-20): more cash-out incidents on 5y+ premium cards, spread
            # uniformly over all days like the rest, so validation and test keep the same fraud mix.
            k = rng.poisson(f["rate"] * n_ch * f.get("victim_t3_premium_share", 0.0) * (mult - 1.0))
            victims = np.r_[victims, pool[rng.integers(len(pool), size=k)]]
            sizes = np.r_[sizes, f["min_auths"] + rng.poisson(f["extra_auths"], size=k)]
        if not len(victims):
            continue
        ch = np.repeat(victims, sizes)
        inc = np.repeat(np.arange(len(victims)) + inc_no, sizes)
        inc_no += len(victims)
        first = np.repeat(rng.integers(0, window_s, size=len(victims)), sizes)
        gaps = rng.integers(f["gap_s"][0], f["gap_s"][1] + 1, size=len(ch))
        starts = np.r_[0, np.cumsum(sizes)[:-1]]
        csum = np.cumsum(gaps)
        offset = csum - np.repeat(csum[starts], sizes)
        ts = start + (first + offset).astype("timedelta64[s]")
        m = len(ch)
        if kind == "card_testing":
            channel = np.full(m, "online", dtype=object)
            groups = np.where(rng.random(m) < 0.5, "DIG", "RET").astype(object)
            amount = np.round(rng.uniform(*f["amount"], size=m), 2)
            xb = np.repeat(rng.random(len(victims)) < f["cross_border"], sizes)
        elif kind == "account_takeover":
            channel = np.where(rng.random(m) < 0.5, "online", "mobile").astype(object)
            groups = np.where(rng.random(m) < f["digital"], "DIG", "RET").astype(object)
            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
            xb = np.zeros(m, dtype=bool)
        elif kind == "synthetic_identity":
            mix = f["channel_mix"]
            channel = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
            groups = np.asarray(list(f["mcc_mix"]), dtype=object)[rng.choice(len(f["mcc_mix"]), size=m, p=np.asarray(list(f["mcc_mix"].values())))]
            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
            xb = np.zeros(m, dtype=bool)
        else:
            mix = f["channel_mix"]
            channel = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
            groups = np.where(rng.random(m) < f["travel_mcc"], "TRV", "RET").astype(object)
            # P2-18: cash-out at a retail merchant runs nearer a good basket than travel cash-out does.
            median = np.where(groups == "RET", f.get("ret_median", f["median"]), f["median"])
            amount = np.round(median * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
            xb = np.ones(m, dtype=bool)
        fraud_device = ids.BASE["device"] + chunk * ids.CHUNK_STRIDE + FRAUD_DEVICE_OFFSET + inc
        own_phone = hidden["device_base"].to_numpy()[ch]
        # P2-18: a takeover often rides the victim's own session, so the new-device share is per fraud type.
        new_dev = rng.random(m) < f.get("new_device", fc["new_device_cnp"])
        if kind == "synthetic_identity":
            new_dev[:] = False  # the fraudster is the account holder, on the devices the account always used
        device = np.where(new_dev, fraud_device, own_phone)
        device = pd.array(device, dtype="Int64")
        device[channel == "pos"] = pd.NA
        frames.append(pd.DataFrame({
            "ch": ch, "ts": ts, "payment_channel": channel, "mcc_group": groups,
            "merchant_category_code": _codes(rng, cfg, groups), "amount_requested": np.maximum(amount, 0.5),
            "is_cross_border": xb, "currency_code": np.where(xb, _foreign(rng, home[ch], cfg), home[ch]),
            "merchant_id": _merchants(rng, groups), "device_id": device, "is_fraud": True, "fraud_type": kind}))
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    return out[out["ts"] < start + np.timedelta64(window_s, "s")]


def generate(cfg, hidden, on_trip, trip_currency, chunk, rng, n_target):
    auths = pd.concat([genuine(cfg, hidden, on_trip, trip_currency, rng, n_target), fraud(cfg, hidden, chunk, rng)],
                      ignore_index=True)
    start = np.datetime64(cfg["start_date"], "s")
    end = start + np.timedelta64(cfg["days"] * 86400, "s")
    auths = auths[(auths["ts"] >= start) & (auths["ts"] < end)]
    auths = auths.sort_values(["ch", "ts", "is_fraud", "amount_requested"], kind="stable").reset_index(drop=True)
    auths["authorization_id"] = ids.chunk_ids("authorization", chunk, len(auths))
    auths["day"] = (  # 1-based like the Splits
        (auths["ts"].to_numpy() - start) // np.timedelta64(1, "D")).astype(np.int64) + 1
    return auths
