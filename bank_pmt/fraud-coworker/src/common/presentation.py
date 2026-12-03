"""Display fields for every authorization (GAPS P0-3, 2026-10-22): a cardholder display name, a merchant name,
the merchant city and its UTC offset. All synthetic: invented first names with a last initial, invented merchant
names, real city names. No real people, no real brands. Deterministic from the generator seed and the ids, so a
regenerate on the same seed gives the same names, and SQL (the enriched view) and Python (tests) agree.

The city follows the transaction currency, so a cross-border trip lands abroad: EUR in a euro city, GBP in a UK
city, CAD in a Canadian city, USD in a US city. Offsets are summer time, which covers the whole 2026-07-15 to
2026-10-12 window.
"""

FIRST_NAMES = (
    "Sam", "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn", "Robin", "Drew",
    "Reese", "Rowan", "Sage", "Emery", "Hayden", "Parker", "Logan", "Blake", "Cameron", "Dana", "Elliot", "Frankie",
    "Harper", "Jesse", "Kai", "Lee", "Marley", "Noel", "Peyton", "Remy", "Skyler", "Toby", "Val", "Wren",
)
LAST_INITIALS = tuple("ABCDEFGHJKLMNPRSTVW")

# currency -> ((city, utc offset minutes), ...)
CITIES = {
    "USD": (("New York", -240), ("Chicago", -300), ("Denver", -360), ("Los Angeles", -420), ("Miami", -240),
            ("Seattle", -420), ("Austin", -300), ("Boston", -240)),
    "EUR": (("Lisbon", 60), ("Paris", 120), ("Madrid", 120), ("Rome", 120), ("Amsterdam", 120), ("Berlin", 120),
            ("Barcelona", 120), ("Dublin", 60)),
    "GBP": (("London", 60), ("Edinburgh", 60), ("Manchester", 60), ("Bristol", 60)),
    "CAD": (("Toronto", -240), ("Vancouver", -420), ("Montreal", -240), ("Calgary", -360)),
}

# Merchant name = prefix + noun. Travel splits by MCC so a hotel code reads as a hotel.
PREFIXES = ("Harbor", "Avenida", "Northwind", "Bluebell", "Granite", "Juniper", "Meridian", "Saltmarsh", "Copperleaf",
            "Fairmount", "Lindenhall", "Brightwater", "Oakridge", "Silverline", "Kestrel", "Westgate")
NOUNS = {
    "HOTEL": ("Hotel", "Suites", "Inn", "Grand Hotel"),
    "AIR": ("Airways", "Air", "Aviation"),
    "CRUISE": ("Cruises", "Ferries"),
    "AGENCY": ("Travel", "Journeys", "Trips"),
    "GRO": ("Market", "Grocers", "Fresh Foods", "Pantry"),
    "DIG": ("Games", "Apps", "Streaming", "Digital"),
    "RET": ("Outfitters", "Electronics", "Home Goods", "Supply", "Store", "Pharmacy"),
}
TRV_KIND_RANGES = (("AIR", ((3000, 3299), (4511, 4511))), ("HOTEL", ((3501, 3999), (7011, 7011))),
                   ("CRUISE", ((4411, 4411),)), ("AGENCY", ((4722, 4722),)))
HOTEL_MCC_RANGES = dict(TRV_KIND_RANGES)["HOTEL"]


def _pick_sql(values, key_sql, seed, salt):
    """element_at(array(values), pmod(xxhash64(key, seed, salt), n) + 1)."""
    arr = ", ".join("'" + v.replace("'", "''") + "'" if isinstance(v, str) else str(v) for v in values)
    return f"element_at(array({arr}), CAST(pmod(xxhash64({key_sql}, {int(seed)}, '{salt}'), {len(values)}) AS INT) + 1)"


def cardholder_name_sql(account_col, seed):
    return (f"concat({_pick_sql(FIRST_NAMES, account_col, seed, 'first')}, ' ', "
            f"{_pick_sql(LAST_INITIALS, account_col, seed, 'last')}, '.')")


def merchant_kind_sql(mcc_col, mcc_group_sql):
    m = f"CAST({mcc_col} AS INT)"
    whens = " ".join(f"WHEN {' OR '.join(f'{m} BETWEEN {lo} AND {hi}' for lo, hi in ranges)} THEN '{kind}'"
                     for kind, ranges in TRV_KIND_RANGES)
    return f"CASE {whens} ELSE {mcc_group_sql} END"


def merchant_name_sql(merchant_col, kind_sql, seed):
    nouns = " ".join(f"WHEN '{k}' THEN {_pick_sql(v, merchant_col, seed, 'noun-' + k)}" for k, v in NOUNS.items())
    return f"concat({_pick_sql(PREFIXES, merchant_col, seed, 'prefix')}, ' ', CASE {kind_sql} {nouns} END)"


def _city_case(currency_col, merchant_col, seed, index):
    whens = " ".join(f"WHEN '{cur}' THEN {_pick_sql([c[index] for c in cities], merchant_col + ', ' + currency_col, seed, 'city')}"
                     for cur, cities in CITIES.items())
    return f"CASE {currency_col} {whens} END"


def merchant_city_sql(currency_col, merchant_col, seed):
    return _city_case(currency_col, merchant_col, seed, 0)


def merchant_utc_offset_sql(currency_col, merchant_col, seed):
    return f"coalesce({_city_case(currency_col, merchant_col, seed, 1)}, 0)"


def view_columns_sql(seed, *, account_col="a.cardholder_account_id", merchant_col="a.merchant_id",
                     currency_col="a.currency_code", mcc_col="a.merchant_category_code", mcc_group_sql):
    """The four display columns for the enriched view's SELECT list."""
    kind = merchant_kind_sql(mcc_col, mcc_group_sql)
    return ", ".join((f"{cardholder_name_sql(account_col, seed)} AS cardholder_name",
                      f"{merchant_name_sql(merchant_col, kind, seed)} AS merchant_name",
                      f"{merchant_city_sql(currency_col, merchant_col, seed)} AS merchant_city",
                      f"{merchant_utc_offset_sql(currency_col, merchant_col, seed)} AS merchant_utc_offset_min"))


COLUMNS = ("cardholder_name", "merchant_name", "merchant_city", "merchant_utc_offset_min")


def beat1_story_rank_sql(mcc_col="e.merchant_category_code"):
    """Injector order key for the beat 1 story (lower is better): a card-present cross-border hotel stay on a
    long-tenure platinum card abroad in euros, then any card-present cross-border hotel, then the rest. Only an
    ORDER BY; the injector's keep rule (declined now, issuer approves at t*) still decides."""
    m = f"CAST({mcc_col} AS INT)"
    hotel = " OR ".join(f"{m} BETWEEN {lo} AND {hi}" for lo, hi in HOTEL_MCC_RANGES)
    stay = f"e.segment_code = 'T3PXTRV' AND ({hotel})"
    return f"CASE WHEN {stay} AND e.account_tier = 'platinum' AND e.currency_code = 'EUR' THEN 0 WHEN {stay} THEN 1 ELSE 2 END"
