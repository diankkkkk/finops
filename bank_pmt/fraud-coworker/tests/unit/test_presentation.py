"""GAPS P0-3: every authorization carries synthetic display names and a city (src/common/presentation.py), the
feed and injector context carry them, and the injector puts the beat 1 story first."""
from pathlib import Path

import yaml

from src.common import presentation as pr
from src.common import segments
from src.sim import injector_pick, live_tables

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "src" / "data" / "config" / "generator.yml").read_text())
REAL_BRANDS = ("marriott", "hilton", "hyatt", "delta", "american", "united", "lufthansa", "amazon", "walmart",
               "target", "starbucks", "expedia", "booking", "carnival", "apple", "google", "netflix")


def view_cols(seed):
    return pr.view_columns_sql(seed, mcc_group_sql=segments.mcc_group_sql("a.merchant_category_code"))


def test_view_columns_cover_the_four_context_fields_and_follow_the_seed():
    sql = view_cols(20261022)
    for c in pr.COLUMNS:
        assert f"AS {c}" in sql
    assert sql == view_cols(20261022)
    assert sql != view_cols(20261020)


def test_every_generator_currency_has_cities_and_every_mcc_group_has_nouns():
    assert set(CFG["cardholders"]["home_currency_mix"]) <= set(pr.CITIES)
    assert set(segments.MCC_RANGES) - {"TRV"} | {"RET"} <= set(pr.NOUNS)
    assert all(-720 <= off <= 840 for cities in pr.CITIES.values() for _, off in cities)


def test_names_are_synthetic():
    words = [w.lower() for w in pr.PREFIXES + tuple(n for v in pr.NOUNS.values() for n in v)]
    assert not [b for b in REAL_BRANDS if any(b in w for w in words)]
    assert all(len(i) == 1 for i in pr.LAST_INITIALS)  # a first name and an initial, never a full name


def test_hotel_codes_read_as_hotels():
    kind = pr.merchant_kind_sql("m", "'X'")
    hotel = kind[kind.index("THEN 'AIR'"):kind.index("THEN 'HOTEL'")]
    assert "BETWEEN 3501 AND 3999" in hotel and "BETWEEN 7011 AND 7011" in hotel


def row(**kw):
    base = {"account_tier": "platinum", "tenure_days": 2900, "is_hero_cohort": True, "is_fraud": False,
            "label_source": "simulator", "amount_requested": 842.0, "payment_channel": "pos", "is_card_present": True,
            "is_cross_border": True, "mcc_group": "TRV"}
    return {**base, **kw}


def test_context_carries_the_view_display_fields():
    resp = {"recommendation": "decline"}
    ctx = live_tables.context_of(row(cardholder_name="Sam K.", merchant_name="Avenida Hotel", merchant_city="Lisbon",
                                     merchant_utc_offset_min=60), resp, None)
    assert (ctx["cardholder_name"], ctx["merchant_name"], ctx["merchant_city"], ctx["merchant_utc_offset_min"]) == \
        ("Sam K.", "Avenida Hotel", "Lisbon", 60)
    bare = live_tables.context_of(row(), resp, None)
    assert bare["cardholder_name"] is None and bare["merchant_utc_offset_min"] == 0


def test_authorizations_sql_selects_the_display_fields():
    sql = live_tables.authorizations_sql("c")
    assert all(f"e.{c}" in sql for c in ("cardholder_name", "merchant_name", "merchant_city"))
    assert "AS merchant_utc_offset_min" in sql


def test_injector_orders_the_beat1_story_before_issuer_score():
    sql = injector_pick.candidates_sql("c", 0.5)
    order = sql[sql.index("ORDER BY"):]
    assert order.index("T3PXTRV") < order.index("w.issuer_inhouse_score")
    assert "e.account_tier = 'platinum'" in order and "e.currency_code = 'EUR'" in order
    assert "e.auth_status = 'declined'" in sql  # the story only reorders; the keep rule is unchanged
