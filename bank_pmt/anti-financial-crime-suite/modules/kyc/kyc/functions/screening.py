"""KYC onboarding-time screening — Unity Catalog function DDL over the AFC governed tables.

These are KYC's OWN due-diligence tools: the conversational agent binds them via UCFunctionToolkit,
and they read the effective-dated list/reference tables the deploying institution supplies. Each is a
`RETURNS TABLE` name-match over the governed AFC tables.

Registered by ``modules/kyc/notebooks/setup.py`` into ``{catalog}.{schema}``. Each returns a
uniform ``(matched, match_type, matched_entry_id, detail)`` shape so the orchestration layer can map
the result straight onto a ``screening_checks`` row (list_type + matched_entry_id + match_status).

NOTE these are KYC-OWNED functions. Other modules integrate with KYC through its TABLES
(screening_checks, cdd_records, …), never by calling these functions — the boundary rule holds.

Tables read (all effective-dated; "current" = the *_current view or effective_to IS NULL):
  sanctions:   silver.sanctions_lists  (+ sanctions_list_versions for the active version pin)
  pep:         silver.pep_lists         (current: effective_to IS NULL)
  watchlist:   silver.watchlists        (current: effective_to IS NULL) — also serves fraud checks
  adverse:     silver.adverse_media     (event table)
  country:     reference.v_country_risk_current  (+ country_designations for EU/FATF facts)
"""
from __future__ import annotations

from agent_framework.schema import fq

import re

# The column every screening function returns, and the reason it can be relied on: a screen's answer is
# recorded by pinning the list entry it matched, so a function that cannot name one cannot produce an
# auditable result. The reader of these results uses its presence in a CSV header to tell an EMPTY result set
# apart from a body that is not a result at all (an error string, a truncated response) — so a function whose
# DDL dropped it would make every one of its screens unreadable, which fails closed and blocks every
# customer. Asserted below rather than assumed, so that cannot ship.
MATCH_ID_COLUMN = "matched_entry_id"

# The name-similarity threshold a screening function applies when the caller states none. Read from the
# baseline lane rather than written here, so the SQL default and the lane configuration cannot disagree —
# a function defaulting to its own number would screen at a threshold no policy states.
def _default_name_match_threshold() -> float:
    from kyc.core.policy import name_match_threshold
    return float(name_match_threshold("retail_sme"))


DEFAULT_NAME_MATCH_THRESHOLD = _default_name_match_threshold()


def screening_function_ddl(catalog: str, schema: str) -> list[str]:
    """Return the CREATE FUNCTION statements for KYC's onboarding screening tools, bound to
    ``{catalog}`` tables. Caller executes each (idempotent CREATE OR REPLACE)."""
    c = catalog
    statements = [
        # ── sanctions_screened_versions → the list editions a sanctions screen runs against ──
        # A CLEAN screen is a positive claim: "we looked and this person is not designated". That claim is
        # only auditable if the record says WHAT was looked at — a screen against a current list and one
        # against a stale edition are the same empty result, and nobody can tell them apart afterwards.
        # A hit carries its own entry's list_version; a clean screen has no row to carry anything, so the
        # versions have to be readable independently of whether anything matched. Read from the same
        # effective-dated table the screen reads, in one place, so the version recorded is the version
        # screened rather than a caller's idea of what is current.
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'sanctions_screened_versions')}()
        RETURNS STRING
        COMMENT 'The sanctions list editions currently in force, as "source:version" joined by commas (e.g. eu:eu-2026-06-01,ofac:ofac-2026-06-01,un:un-2026-06-01) — what a sanctions screen run now is screening against. Recorded as screening_checks.screened_against_version on a CLEAN screen, where no matched entry exists to carry its own version; a hit pins the matched entry version instead. NULL only if no list version is in force, which is itself a finding.'
        RETURN
            SELECT array_join(
                       array_sort(collect_set(concat(list_source, ':', list_version))), ',')
            FROM {fq(c, 'silver', 'sanctions_list_versions')}
            WHERE effective_to IS NULL
        """,
        # ── sanctions_check → silver.sanctions_lists (exact/active vs alias/near-miss) ──
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'sanctions_check')}(
            search_name STRING COMMENT 'Name of the person or entity to screen against sanctions lists'
        )
        RETURNS TABLE(
            matched_entry_id STRING, designated_name STRING, list_source STRING, list_version STRING,
            match_type STRING, exact_active BOOLEAN, screened_versions STRING
        )
        COMMENT 'KYC onboarding screen against the current EU/UN/OFAC sanctions lists (silver.sanctions_lists). ALWAYS returns at least one row: a match carries matched_entry_id + the entry list_version, and a CLEAN screen returns one row with matched_entry_id NULL. Either way screened_versions names every list edition the screen ran against, so a clean result is as auditable as a hit — that string is recorded as screening_checks.screened_against_version. match_type: exact | alias | partial, NULL when clean. exact_active=true is a confirmed live designation (the auto-reject signal).'
        -- The screened-versions row drives the query and the list is LEFT JOINed to it, so the row naming
        -- the editions exists whether or not anything matched: a clean screen reports what it was screened
        -- against, and matched_entry_id being NULL is what marks the row clean rather than a hit. The match
        -- predicate belongs in the join because a UC SQL function's parameter is not in scope inside a
        -- correlated subquery.
        RETURN
            SELECT s.entry_id AS matched_entry_id,
                   s.designated_name,
                   v.list_source,
                   s.list_version,
                   CASE WHEN s.entry_id IS NULL THEN NULL
                        WHEN lower(s.designated_name) = lower(search_name) THEN 'exact'
                        WHEN exists(s.aliases, x -> lower(x) = lower(search_name)) THEN 'alias'
                        ELSE 'partial' END AS match_type,
                   (s.entry_id IS NOT NULL
                    AND lower(s.designated_name) = lower(search_name)) AS exact_active,
                   scr.screened_versions
            FROM (SELECT {fq(c, schema, 'sanctions_screened_versions')}() AS screened_versions) scr
            LEFT JOIN (
                SELECT s2.entry_id, s2.designated_name, s2.aliases, s2.list_version, v2.list_source
                FROM {fq(c, 'silver', 'sanctions_lists')} s2
                JOIN {fq(c, 'silver', 'sanctions_list_versions')} v2 ON s2.list_version = v2.list_version
                WHERE v2.effective_to IS NULL
            ) s
              ON (lower(s.designated_name) LIKE lower(concat('%', search_name, '%'))
                  OR lower(search_name) LIKE lower(concat('%', s.designated_name, '%'))
                  OR exists(s.aliases, x -> lower(search_name) LIKE lower(concat('%', x, '%'))))
            LEFT JOIN {fq(c, 'silver', 'sanctions_list_versions')} v
              ON v.list_version = s.list_version AND v.effective_to IS NULL
        """,
        # ── pep_screening → silver.pep_lists (current versions), similarity-scored (KYC-020) ──
        # Substring matching alone answers "is this string inside a list entry", which is not the question a
        # screen asks. A name reaches this function having been read off a document, transliterated by a
        # machine-readable zone, or typed — so one differing letter is the normal case, not the exotic one,
        # and an exact-substring screen reports nothing for it. A live walk-in in this repo missed a sitting
        # finance minister that way, on a single misread character. Similarity is therefore the baseline for
        # every lane, at the lane's configured threshold (kyc.core.policy.name_match_threshold); the wealth
        # lane's wider radius becomes a lower NUMBER rather than a different function.
        #
        # Normalised Levenshtein over the whole name, so the score reads as "how much of the name agrees"
        # and a threshold is comparable across names of different lengths. A substring match scores 1.0: an
        # entry that contains the searched name exactly is not a near-miss.
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'pep_screening')}(
            search_name STRING COMMENT 'Name of the person to screen against the PEP list',
            match_threshold DOUBLE DEFAULT {DEFAULT_NAME_MATCH_THRESHOLD} COMMENT
                'Minimum name similarity (0-1) for an entry to be reported. The caller passes its lane threshold from kyc.core.policy.name_match_threshold; the default is the baseline lane value.'
        )
        RETURNS TABLE(
            matched_entry_id STRING, entry_name STRING, public_function STRING,
            jurisdiction STRING, pep_status STRING, entry_type STRING,
            match_score DOUBLE, match_type STRING
        )
        COMMENT 'KYC onboarding PEP screen against the current pep_lists (KYC-020/028) — includes family members and close associates (AMLR Art. 46). Similarity-scored: an entry is reported when its name similarity to search_name reaches match_threshold, so a document misreading or a transliteration does not hide an exposure. match_type: exact | partial | fuzzy. Empty result = cleared at that threshold. matched_entry_id is the pep_entry_version_id (pins the exact version).'
        RETURN
            SELECT pep_entry_version_id AS matched_entry_id,
                   entry_name, public_function, jurisdiction, pep_status, entry_type,
                   CASE WHEN lower(entry_name) LIKE lower(concat('%', search_name, '%'))
                          OR lower(search_name) LIKE lower(concat('%', entry_name, '%')) THEN 1.0
                        ELSE round(1.0 - (levenshtein(lower(entry_name), lower(search_name))
                                          / greatest(length(entry_name), length(search_name), 1)), 2)
                   END AS match_score,
                   CASE WHEN lower(entry_name) = lower(search_name) THEN 'exact'
                        WHEN lower(entry_name) LIKE lower(concat('%', search_name, '%'))
                          OR lower(search_name) LIKE lower(concat('%', entry_name, '%')) THEN 'partial'
                        ELSE 'fuzzy' END AS match_type
            FROM {fq(c, 'silver', 'pep_lists')}
            WHERE effective_to IS NULL AND length(trim(search_name)) > 0
              AND (lower(entry_name) LIKE lower(concat('%', search_name, '%'))
                   OR lower(search_name) LIKE lower(concat('%', entry_name, '%'))
                   OR 1.0 - (levenshtein(lower(entry_name), lower(search_name))
                             / greatest(length(entry_name), length(search_name), 1))
                      >= match_threshold)
        """,
        # ── enhanced_pep_screening (wealth lane) → wider fuzzy match with a score ──
        #
        # Takes the caller's threshold, exactly as pep_screening does. Without the parameter the screen ran at
        # a number written here (0.7) while the wealth lane states 0.75, so the ENHANCED screen was the only
        # one in the battery not screening at its own lane's threshold — and a caller passing the lane value
        # it was told to use had its call REJECTED, which is a screen that did not run at all.
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'enhanced_pep_screening')}(
            search_name STRING COMMENT 'Name to screen against the PEP list with wider fuzzy matching (wealth lane)',
            match_threshold DOUBLE DEFAULT {DEFAULT_NAME_MATCH_THRESHOLD} COMMENT
                'Minimum name similarity (0-1) for an entry to be reported. The caller passes its lane threshold from kyc.core.policy.name_match_threshold; the default is the baseline lane value.'
        )
        RETURNS TABLE(
            matched_entry_id STRING, entry_name STRING, public_function STRING,
            jurisdiction STRING, match_score DOUBLE, match_type STRING
        )
        COMMENT 'Wealth-lane ENHANCED PEP screen: wider Levenshtein fuzzy match with a 0-1 score, catching near-miss name variants exact matching misses. An entry is reported when its similarity reaches match_threshold, OR when it is within a 3-edit typo distance — the wider radius is what makes this the enhanced screen. Use in place of pep_screening in the wealth lane.'
        RETURN
            SELECT pep_entry_version_id AS matched_entry_id, entry_name, public_function, jurisdiction,
                   round(1.0 - (levenshtein(lower(entry_name), lower(search_name))
                                / greatest(length(entry_name), length(search_name), 1)), 2) AS match_score,
                   CASE WHEN lower(entry_name) = lower(search_name) THEN 'exact'
                        WHEN lower(entry_name) LIKE lower(concat('%', search_name, '%'))
                          OR lower(search_name) LIKE lower(concat('%', entry_name, '%')) THEN 'partial'
                        ELSE 'fuzzy' END AS match_type
            FROM {fq(c, 'silver', 'pep_lists')}
            WHERE effective_to IS NULL AND length(trim(search_name)) > 0
              AND (lower(entry_name) LIKE lower(concat('%', search_name, '%'))
                   OR lower(search_name) LIKE lower(concat('%', entry_name, '%'))
                   OR 1.0 - (levenshtein(lower(entry_name), lower(search_name))
                             / greatest(length(entry_name), length(search_name), 1)) >= match_threshold
                   -- The enhanced screen's wider radius, kept BESIDE the threshold rather than folded into
                   -- it: a short name three typos out scores below any sane threshold, and it is exactly the
                   -- near-miss variant this screen exists to catch.
                   OR levenshtein(lower(entry_name), lower(search_name)) <= 3)
            ORDER BY match_score DESC
        """,
        # ── check_fraud → silver.watchlists (internal/external watch entries) ──
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'check_fraud')}(
            search_name STRING COMMENT 'Name of the person or entity to screen against the watchlist'
        )
        RETURNS TABLE(
            matched_entry_id STRING, entry_name STRING, entry_type STRING, watch_reason STRING
        )
        COMMENT 'KYC onboarding screen against the current watchlists — internal + external watch entries (also serves fraud checks). Empty result = cleared.'
        RETURN
            SELECT watchlist_entry_version_id AS matched_entry_id, entry_name, entry_type, watch_reason
            FROM {fq(c, 'silver', 'watchlists')}
            WHERE effective_to IS NULL
              AND lower(entry_name) LIKE lower(concat('%', search_name, '%'))
        """,
        # ── news_search → silver.adverse_media ──
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'news_search')}(
            search_name STRING COMMENT 'Name of the person or entity to search adverse media for'
        )
        RETURNS TABLE(
            matched_entry_id STRING, subject_name STRING, headline STRING,
            publisher STRING, published_date DATE, risk_category STRING
        )
        COMMENT 'KYC adverse-media screen against adverse_media. Returns negative-news articles about the subject; empty = cleared. matched_entry_id is the article_id.'
        RETURN
            SELECT article_id AS matched_entry_id, subject_name, headline, publisher,
                   published_date, risk_category
            FROM {fq(c, 'silver', 'adverse_media')}
            WHERE lower(subject_name) LIKE lower(concat('%', search_name, '%'))
        """,
        # ── check_sanctioned_country → reference.v_country_risk_current + country_designations ──
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'check_sanctioned_country')}(
            search_country STRING COMMENT 'ISO 3166-1 alpha-2 country code to screen'
        )
        RETURNS TABLE(
            matched_entry_id STRING, country_code STRING, risk_level STRING,
            eu_high_risk_listed BOOLEAN, on_fatf_grey_list BOOLEAN, on_fatf_black_list BOOLEAN
        )
        COMMENT 'KYC geographic screen (KYC-023, AMLR Arts. 29-31): resolves a country to its current risk tier (reference.v_country_risk_current) and EU/FATF list designations. Returns a row only for medium/high/prohibited countries; empty for a low-risk country. matched_entry_id is the country_risk_id (pins the tier version).'
        RETURN
            SELECT r.country_risk_id AS matched_entry_id, r.country_code, r.risk_level,
                   coalesce(d.eu_high_risk_listed, false) AS eu_high_risk_listed,
                   coalesce(d.on_fatf_grey_list, false) AS on_fatf_grey_list,
                   coalesce(d.on_fatf_black_list, false) AS on_fatf_black_list
            FROM {fq(c, 'reference', 'v_country_risk_current')} r
            LEFT JOIN {fq(c, 'reference', 'country_designations')} d
                   ON r.country_code = d.country_code AND d.effective_to IS NULL
            WHERE upper(r.country_code) = upper(search_country)
              AND r.risk_level <> 'low'
        """,
    ]
    # Every function that returns SCREEN RESULTS must name the matched entry, because that column is how the
    # reader tells a real result set from a body that is not one (see MATCH_ID_COLUMN). A function returning a
    # scalar is not a screen — it reports a property of the screening run, such as which list editions are in
    # force — so it is checked for being scalar rather than exempted by name: a screen that accidentally
    # returned a scalar would otherwise slip through an allow-list.
    for ddl in statements:
        name = re.search(r"CREATE OR REPLACE FUNCTION\s+\S+?\.(\w+)\(", ddl)
        returns = re.search(r"RETURNS TABLE\((.*?)\)\s*\n", ddl, re.DOTALL)
        if returns is None:
            if re.search(r"RETURNS\s+(STRING|INT|BIGINT|DOUBLE|BOOLEAN|DECIMAL|DATE|TIMESTAMP)\b", ddl):
                continue                    # a scalar helper, not a screen
            raise ValueError(
                f"function {name.group(1) if name else '?'} returns neither a table nor a scalar — "
                f"a screening DDL that declares no result shape cannot be read at all")
        if MATCH_ID_COLUMN not in returns.group(1):
            raise ValueError(
                f"screening function {name.group(1) if name else '?'} does not return "
                f"{MATCH_ID_COLUMN!r} — its results would be unreadable, so every screen it performs "
                f"would fail closed and block the customer")
    return statements
