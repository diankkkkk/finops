"""Cardholders for one chunk: profile, account and PAN record (1:1:1), plus the hidden
behaviour attributes the authorization generator needs (activity, channels, trips, devices).
"""
import datetime as dt

import numpy as np
import pandas as pd

from src.common import ids

TZ_BY_CURRENCY = {"USD": (["EST", "CST", "PST"], [-5, -6, -8]), "EUR": (["CET"], [1]),
                  "GBP": (["GMT"], [0]), "CAD": (["EST"], [-5])}
PREMIUM = ("platinum", "enterprise")


def _choice(rng, mix, n):
    keys = list(mix)
    return np.asarray(keys, dtype=object)[rng.choice(len(keys), size=n, p=np.asarray(list(mix.values())) / sum(mix.values()))]


def chunk_bounds(cfg, chunk):
    n = cfg["n_cardholders"]
    return chunk * n // cfg["n_chunks"], (chunk + 1) * n // cfg["n_chunks"]


def generate(cfg, chunk, rng):
    lo, hi = chunk_bounds(cfg, chunk)
    n = hi - lo
    c = cfg["cardholders"]
    start = dt.date.fromisoformat(cfg["start_date"])

    band = _choice(rng, c["tenure_mix"], n)
    tenure0 = np.where(band == "T1", rng.uniform(0, 365, n),
                       np.where(band == "T2", rng.uniform(365, 1826, n), 1826 + rng.exponential(c["t3_extra_years_mean"] * 365.25, n)))
    tenure0 = np.minimum(tenure0, 30 * 365).astype(np.int64)
    traveler = rng.random(n) < np.vectorize(c["traveler_rate"].get)(band)
    tier = np.where(traveler & (band == "T3"), _choice(rng, c["tier_mix_t3_traveler"], n), _choice(rng, c["tier_mix_other"], n))
    card_type = _choice(rng, c["card_type_mix"], n)
    card_type = np.where((tier == "enterprise") & (rng.random(n) < 0.5), "corporate", card_type)
    currency = _choice(rng, c["home_currency_mix"], n)
    tz_idx = np.array([rng.integers(len(TZ_BY_CURRENCY[cur][0])) for cur in currency])
    time_zone = np.array([TZ_BY_CURRENCY[cur][0][i] for cur, i in zip(currency, tz_idx)], dtype=object)
    tz_offset = np.array([TZ_BY_CURRENCY[cur][1][i] for cur, i in zip(currency, tz_idx)], dtype=np.int64)

    channels = list(c["channel_mix"])
    ch_probs = rng.dirichlet(np.asarray(list(c["channel_mix"].values())) * c["channel_concentration"], n)
    activity = rng.gamma(c["activity_gamma_shape"], 1.0 / c["activity_gamma_shape"], n) * np.where(traveler, 1.2, 1.0)

    t = cfg["travel"]
    n_trips = rng.poisson(np.where(traveler, t["trips_mean"]["traveler"], t["trips_mean"]["other"]))
    days = cfg["days"]
    on_trip = np.zeros((n, days), dtype=bool)
    trip_currency = np.empty((n, days), dtype=object)
    others = {cur: [k for k in c["home_currency_mix"] if k != cur] for cur in c["home_currency_mix"]}
    for i in np.nonzero(n_trips)[0]:
        for _ in range(n_trips[i]):
            s = rng.integers(0, days)
            ln = rng.integers(t["trip_days"][0], t["trip_days"][1] + 1)
            on_trip[i, s:s + ln] = True
            trip_currency[i, s:s + ln] = others[currency[i]][rng.integers(3)]

    profile_id = ids.chunk_ids("cardholder_profile", chunk, n)
    account_id = ids.chunk_ids("cardholder_account", chunk, n)
    pan_id = ids.chunk_ids("pan_record", chunk, n)
    device_base = ids.BASE["device"] + chunk * ids.CHUNK_STRIDE + 4 * np.arange(n, dtype=np.int64)
    switch_day = np.where(rng.random(n) < c["device_switch_rate"], rng.integers(0, days, n), days + 1)
    link_age0 = np.where(rng.random(n) < c["plaid_fresh_link_rate"], rng.integers(0, 30, n),
                         30 + rng.exponential(c["plaid_link_age_mean_days"], n)).astype(np.int64)
    open_date = np.array([start - dt.timedelta(days=int(x)) for x in tenure0], dtype=object)
    created = pd.to_datetime([dt.datetime.combine(d, dt.time(9)) for d in open_date])

    hidden = pd.DataFrame({
        "ch": np.arange(n), "cardholder_profile_id": profile_id, "cardholder_account_id": account_id,
        "pan_record_id": pan_id, "open_date": open_date, "account_tier": tier, "card_type": card_type,
        "home_currency": currency, "tz_offset_h": tz_offset, "traveler": traveler, "activity": activity,
        "device_base": device_base, "switch_day": switch_day, "plaid_link_date": [start - dt.timedelta(days=int(x)) for x in link_age0],
        "network": np.where(rng.random(n) < 0.6, "Visa", "Mastercard"),
        "is_t3_premium": (band == "T3") & np.isin(tier, PREMIUM),
    })
    for j, name in enumerate(channels):
        hidden[f"p_{name}"] = ch_probs[:, j]
    hidden["is_young"] = band == "T1"
    # Realism pass (Spencer 2026-10-20): good customers also turn up on new browsers. Drawn last so the
    # other attributes keep their values; no draw at all when the rate is 0.
    rate = c.get("browser_switch_rate", 0.0)
    hidden["browser_switch_day"] = (np.where(rng.random(n) < rate, rng.integers(0, days, n), days + 1)
                                    if rate > 0 else days + 1)

    account_type = np.where(np.isin(card_type, ["commercial", "corporate"]), "credit", card_type)
    tables = {
        "cardholder_profile": pd.DataFrame({
            "cardholder_profile_id": profile_id,
            "cardholder_type": np.where(np.isin(card_type, ["commercial", "corporate"]), "business", "consumer"),
            "lifecycle_status": "active", "risk_level": "low", "is_test_account": False, "time_zone": time_zone,
            "record_audit_created": created}),
        "cardholder_account": pd.DataFrame({
            "cardholder_account_id": account_id, "cardholder_profile_id": profile_id, "account_status": "active",
            "account_tier": tier, "account_type": account_type, "open_date": open_date,
            "currency_conversion_flag": False, "created_timestamp": created}),
        "pan_record": pd.DataFrame({
            "pan_record_id": pan_id, "cardholder_profile_id": profile_id,
            "pan_token": [ids.token("pan", int(x)) for x in pan_id], "pan_type": "fpan", "pan_status": "active",
            "is_primary": True, "currency_code": currency, "record_audit_created": created}),
    }
    return hidden, on_trip, trip_currency, tables
