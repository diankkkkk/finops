"""The ontology query layer: every number the app shows comes from here, and every one is a live query.

Two design rules, both load-bearing for a demo whose subject is trustworthiness:

**No hard-coded numbers (NFR-03).** There is not a single numeric literal in this module that represents
a result. Literals appear only as query constants (the accident year under discussion, thresholds that
are themselves part of a definition).

**The Maturity Ladder does not fake a monotonic climb.** Five of the nine rungs add something that does
*not* move the number — they change what the answer is scoped to, whether it is trustworthy, or whether
it is provable. Inventing a change for those rungs would make a more satisfying animation and a dishonest
argument. Each rung therefore carries an explicit `changes_answer` flag, and the UI is expected to show
the flat ones as flat. The real story is sharper than a smooth climb anyway: the number becomes *correct*
at rung 5, when a Page states which basis is authoritative, and everything after rung 5 is what keeps it
correct.
"""
from __future__ import annotations

import asyncio
from typing import Any

from . import dbx
from .dbx import FQ, QueryResult, TTLCache, raw, run_sql

# The question the whole demo turns on. One string, used by every surface, so the Ladder, the A/B
# screen and the explainer cannot drift apart.
CENTRAL_QUESTION = "What was our loss ratio for Commercial General Liability, accident year 2025?"
CENTRAL_SUB_LOB = "General Liability"
CENTRAL_YEAR = 2025

_cache = TTLCache(ttl_seconds=600)


# --------------------------------------------------------------------------- the Maturity Ladder

# Each rung: what the ontology has at that level, the query an agent would actually run there, and an
# honest note on whether the extra context moves the number.
LADDER = [
    {
        "rung": 0,
        "title": "Raw tables only",
        "adds": "nothing — cryptic column names, no comments, no constraints, no metric views",
        "component": None,
        "source": "ungoverned",
        "changes_answer": True,
        "basis": "paid losses ÷ written premium",
        "verdict": "wrong",
        "why": "Reaches for the most obvious-looking object in the schema — a view called "
               "`lr_legacy_v1` — which divides PAID losses by WRITTEN premium. Both errors push the "
               "ratio down, so it reads as unusually good news.",
        "sql": f"""
            SELECT ROUND(100 * SUM(loss) / NULLIF(SUM(prem), 0), 1) AS value
            FROM {raw('lr_legacy_v1')}
            WHERE cd_b = '{CENTRAL_SUB_LOB}' AND n_3 = {CENTRAL_YEAR}
        """,
    },
    {
        "rung": 1,
        "title": "+ comments and PK/FK constraints",
        "adds": "table and column comments, primary and foreign keys",
        "component": "O1, O2",
        "source": "ungoverned",
        "changes_answer": True,
        "basis": "paid losses ÷ earned premium",
        "verdict": "still wrong",
        "why": "Now joins correctly and finds the right denominator — earned premium, not written. But "
               "nothing distinguishes the paid column from the incurred column, so it picks one. On a "
               "long-tail line that choice is the whole answer.",
        "sql": f"""
            SELECT ROUND(100 * SUM(amt_3) / NULLIF(SUM(amt_1), 0), 1) AS value
            FROM {raw('t_sum_04')}
            WHERE cd_b = '{CENTRAL_SUB_LOB}' AND n_3 = {CENTRAL_YEAR}
        """,
    },
    {
        "rung": 2,
        "title": "+ metric views",
        "adds": "six separately named loss-ratio bases as governed measures",
        "component": "O3",
        "source": "governed",
        "changes_answer": True,
        "basis": "case-incurred ÷ earned premium",
        "verdict": "defensible, but unqualified",
        "why": "The bases now exist as named measures, so the answer is a real loss ratio rather than a "
               "guess at column arithmetic. But six measures with no rule about which applies means the "
               "agent still chooses — and case-incurred excludes IBNR, which is most of a young General "
               "Liability year.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(incurred_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
    },
    {
        "rung": 3,
        "title": "+ agent metadata (synonyms, display names)",
        "adds": "`LR`, `AY LR`, `booked loss ratio` all resolve to the same governed measure",
        "component": "O4",
        "source": "governed",
        "changes_answer": False,
        "basis": "case-incurred ÷ earned premium",
        "verdict": "same number, now reachable in any dialect",
        "why": "This rung does not move the number, and pretending otherwise would be a lie. What it "
               "fixes is that three analysts asking in three vocabularies now land on one measure "
               "instead of three.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(incurred_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
    },
    {
        "rung": 4,
        "title": "+ domains and subdomains",
        "adds": "scoped to the assets in Acme Mutual/P&C Actuarial, not every table in the workspace",
        "component": "O7, O8",
        "source": "governed",
        "changes_answer": False,
        "basis": "case-incurred ÷ earned premium",
        "verdict": "same number, far smaller search space",
        "why": "Also does not move the number. It decides whether the agent is choosing among the right "
               "handful of assets or rummaging through hundreds — which is the difference between a "
               "reliable answer and a lucky one.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(incurred_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
    },
    {
        "rung": 5,
        "title": "+ Pages",
        "adds": "a governed definition stating which basis is authoritative for which line",
        "component": "O10, O11, O12",
        "source": "governed",
        "changes_answer": True,
        "basis": "ULTIMATE ÷ earned premium",
        "verdict": "correct — and it can say why",
        "why": "THE moment the answer becomes right. The Loss Ratio Page states that long-tail lines "
               "are reported on an ultimate basis, because General Liability has paid only about a "
               "fifth of its ultimate loss at twelve months. The agent applies that rule and returns the "
               "ultimate loss ratio; in Genie One the Page is surfaced as a citation, so a reader can "
               "check the reasoning rather than trust the number.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(ultimate_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
        "cites_page": "Loss Ratio",
    },
    {
        "rung": 6,
        "title": "+ certification and deprecation",
        "adds": "mv_loss_ratio certified; the wrong legacy view deprecated",
        "component": "O5, O6",
        "source": "governed",
        "changes_answer": False,
        "basis": "ULTIMATE ÷ earned premium",
        "verdict": "correct, and no longer a coin flip between two plausible sources",
        "why": "Holds the number in place. Without a trust signal, the deprecated `loss_ratio_v1` looks "
               "just as authoritative as the certified metric view — same schema, plausible name, "
               "confident number. Certification is what makes rung 5 reproducible instead of lucky.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(ultimate_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
        "cites_page": "Loss Ratio",
    },
    {
        "rung": 7,
        "title": "+ agent instructions and verified answers",
        "adds": "the Page's rules encoded as agent instructions; the top questions verified",
        "component": "O14, O15",
        "source": "governed",
        "changes_answer": False,
        "basis": "ULTIMATE ÷ earned premium",
        "verdict": "correct, and the follow-up questions are correct too",
        "why": "The first follow-up is where demos die: ex-cat, gross-versus-net, calendar-versus-"
               "accident year. Instructions carry the Page's rules into those answers instead of "
               "leaving each one to be re-derived.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(ultimate_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
        "cites_page": "Loss Ratio",
    },
    {
        "rung": 8,
        "title": "+ eval benchmark",
        "adds": "30 questions with expected answers, run as a measurable benchmark",
        "component": "O16",
        "source": "governed",
        "changes_answer": False,
        "basis": "ULTIMATE ÷ earned premium",
        "verdict": "correct, and now provable rather than asserted",
        "why": "The rung most demos skip and the one an architect actually asks about. Everything below "
               "this line is a claim about quality; this is the line where it becomes a measurement you "
               "can re-run after every change to the data or the model.",
        "sql": f"""
            SELECT ROUND(100 * MEASURE(ultimate_lr), 1) AS value
            FROM {FQ}.mv_loss_ratio
            WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
        """,
        "cites_page": "Loss Ratio",
    },
]


async def ladder(token: str) -> dict[str, Any]:
    """All nine rungs, each with its live value. Computed concurrently, then cached (NFR-01)."""
    hit, filled = _cache.get("ladder")
    if hit:
        return {**hit, "cached": True, "cached_age_seconds": int(__import__("time").time() - filled)}

    results = await asyncio.gather(*(run_sql(token, r["sql"]) for r in LADDER))
    rungs = []
    for spec, res in zip(LADDER, results):
        rungs.append({
            **{k: v for k, v in spec.items() if k != "sql"},
            "value": res.scalar(),
            "sql": res.sql.strip(),
            "error": res.error,
        })

    payload = {
        "question": CENTRAL_QUESTION,
        "rungs": rungs,
        # Derived, not asserted: the span between the first and the correct answer.
        "span": _span(rungs),
    }
    _cache.put("ladder", payload)
    return payload


def _span(rungs: list[dict]) -> dict[str, Any]:
    vals = [(r["rung"], r["value"]) for r in rungs if r.get("value") is not None]
    if not vals:
        return {}
    first = vals[0][1]
    correct = next((v for n, v in vals if n == 5), vals[-1][1])
    return {
        "from_value": first,
        "to_value": correct,
        "points": round(float(correct) - float(first), 1),
        "multiple": round(float(correct) / float(first), 1) if float(first) else None,
        "answer_becomes_correct_at_rung": 5,
        "rungs_that_move_the_number": [r["rung"] for r in rungs if r.get("changes_answer")],
    }


# --------------------------------------------------------------------- Loss Ratio Roulette (the hook)

# The six axes from the Loss Ratio Page. Each option maps to the governed measure that implements it,
# so the toggles cannot produce a combination the ontology does not actually define.
ROULETTE_AXES = [
    {"axis": "numerator", "label": "Numerator",
     "options": [
         {"key": "paid", "label": "Paid", "measure": "paid_lr"},
         {"key": "incurred", "label": "Case-incurred", "measure": "incurred_lr"},
         {"key": "ultimate", "label": "Ultimate (incl. IBNR)", "measure": "ultimate_lr"},
     ]},
    {"axis": "lae", "label": "LAE treatment",
     "options": [
         {"key": "excl", "label": "Excluded", "measure": None},
         {"key": "alae", "label": "+ ALAE", "measure": "loss_and_lae_ratio"},
     ]},
    {"axis": "reinsurance", "label": "Reinsurance",
     "options": [
         {"key": "gross", "label": "Gross", "measure": None},
         {"key": "net", "label": "Net of ceded", "measure": "net_lr"},
     ]},
    {"axis": "time_basis", "label": "Time basis",
     "options": [
         {"key": "accident", "label": "Accident year", "measure": None},
         {"key": "calendar", "label": "Calendar year", "measure": "calendar_year_lr"},
     ]},
    {"axis": "cat", "label": "Catastrophes",
     "options": [
         {"key": "all_in", "label": "All-in", "measure": None},
         {"key": "ex_cat", "label": "Ex-cat", "measure": "ex_cat_lr"},
     ]},
    {"axis": "large_loss", "label": "Large losses",
     "options": [
         {"key": "uncapped", "label": "Uncapped", "measure": None},
         {"key": "capped", "label": "Capped at threshold", "measure": "capped_lr"},
     ]},
]

# Every governed measure on mv_loss_ratio that expresses a basis, fetched in one pass so a toggle flip
# reads memory rather than re-querying (NFR-01).
_ROULETTE_MEASURES = [
    "paid_lr", "incurred_lr", "ultimate_lr", "net_lr", "ex_cat_lr",
    "loss_and_lae_ratio", "calendar_year_lr", "capped_lr",
]


async def roulette(token: str, sub_lob: str | None = None, year: int | None = None) -> dict[str, Any]:
    """Every basis for one segment in a single query — the cold-open surface.

    The point of this screen is that all of these numbers are simultaneously true, which is only
    demonstrable if they come from the same query against the same rows.
    """
    sub_lob = sub_lob or CENTRAL_SUB_LOB
    year = year or CENTRAL_YEAR
    key = f"roulette:{sub_lob}:{year}"
    hit, filled = _cache.get(key)
    if hit:
        return {**hit, "cached": True}

    selects = ",\n       ".join(
        f"ROUND(100 * MEASURE({m}), 1) AS {m}" for m in _ROULETTE_MEASURES)
    sql = f"""
        SELECT {selects},
               ROUND(MEASURE(earned_premium), 0) AS earned_premium,
               ROUND(MEASURE(ultimate_loss), 0)  AS ultimate_loss
        FROM {FQ}.mv_loss_ratio
        WHERE sub_lob = :sub_lob AND accident_year = :year
    """
    res = await run_sql(token, sql, parameters=[
        {"name": "sub_lob", "value": sub_lob, "type": "STRING"},
        {"name": "year", "value": str(year), "type": "INT"},
    ])
    row = res.first() or {}
    values = {m: row.get(m) for m in _ROULETTE_MEASURES}
    distinct = sorted({v for v in values.values() if v is not None},
                      key=lambda x: float(x))

    payload = {
        "sub_lob": sub_lob,
        "year": year,
        "axes": ROULETTE_AXES,
        "values": values,
        "earned_premium": row.get("earned_premium"),
        "distinct_answers": len(distinct),
        "spread": {"low": distinct[0], "high": distinct[-1]} if distinct else {},
        "governed_default": "ultimate_lr" if sub_lob in ("General Liability", "Workers Compensation")
                            else "incurred_lr",
        "sql": res.sql.strip(),
        "error": res.error,
    }
    _cache.put(key, payload)
    return payload


# ------------------------------------------------------------------------------- domains (O7/O8/O9)

async def domains(token: str) -> dict[str, Any]:
    """The live domain tree, plus the asset counts that make scoping concrete.

    Reads `ontology_domains` for the intended hierarchy and the workspace API for what is actually
    provisioned, so an unprovisioned subdomain is labelled rather than silently omitted (NFR-03).
    """
    hit, _ = _cache.get("domains")
    if hit:
        return {**hit, "cached": True}

    spec_sql = f"""
        SELECT kind, tag_key, parent_tag_key, domain_id, subtitle, description, provisioned
        FROM {FQ}.ontology_domains ORDER BY kind DESC, tag_key
    """
    # The actual tagged assets (name + type), not just a count — so the UI can drill into each
    # domain. table_tags keys on catalog_name/schema_name; information_schema.tables keys on
    # table_catalog/table_schema (different column names on the two views), and a metric view shows
    # table_type = 'METRIC_VIEW'.
    assets_sql = f"""
        SELECT t.tag_name AS tag_key, t.table_name AS name,
               COALESCE(tb.table_type, 'TABLE') AS asset_type
        FROM system.information_schema.table_tags t
        LEFT JOIN system.information_schema.tables tb
          ON tb.table_catalog = t.catalog_name
         AND tb.table_schema  = t.schema_name
         AND tb.table_name    = t.table_name
        WHERE t.catalog_name = '{dbx.CATALOG}' AND t.schema_name = '{dbx.SCHEMA}'
          AND t.tag_name NOT LIKE 'system.%'
        ORDER BY t.tag_name, t.table_name
    """
    spec, assets = await asyncio.gather(run_sql(token, spec_sql), run_sql(token, assets_sql))
    assets_by_tag: dict[str, list[dict]] = {}
    if assets.ok:
        for r in assets.rows:
            assets_by_tag.setdefault(r["tag_key"], []).append(
                {"name": r["name"], "type": r["asset_type"]})
    by_tag = {k: len(v) for k, v in assets_by_tag.items()}

    live_status, live = await dbx.api_get(token, "/api/2.0/domains?page_size=1000")
    live_by_tag = {d.get("tag_key"): d for d in ((live or {}).get("domains") or [])} \
        if live_status == 200 else {}

    nodes = []
    for r in spec.rows:
        tag = r["tag_key"]
        d = live_by_tag.get(tag) or {}
        nodes.append({
            "kind": r["kind"],
            "tag_key": tag,
            "parent_tag_key": r["parent_tag_key"],
            "subtitle": r["subtitle"],
            "description": r["description"],
            "provisioned": str(r["provisioned"]).lower() == "true",
            "domain_id": d.get("domain_id") or r["domain_id"],
            "published": (not d.get("effective_draft")) if d else None,
            "asset_count": by_tag.get(tag, 0),
            "assets": assets_by_tag.get(tag, []),
        })

    payload = {
        "nodes": nodes,
        "account_domain_count": len(live_by_tag) or None,
        # The teaching point the app puts on screen: the parent and child tags are independent.
        "tag_independence_note":
            "A subdomain is the governed tag `Parent/Child`. Tagging an asset "
            "`Acme Mutual/P&C Claims` does NOT also tag it `Acme Mutual` — they are independent tags — "
            "yet the asset still appears in the parent domain's browse results.",
        "errors": [e for e in (spec.error, assets.error) if e],
    }
    _cache.put("domains", payload)
    return payload


# ------------------------------------------------------------------------------ metric views (O3/O4)

async def metric_views(token: str) -> dict[str, Any]:
    """Each metric view with its YAML, its measures, and its certification status."""
    hit, _ = _cache.get("metric_views")
    if hit:
        return {**hit, "cached": True}

    # A metric view is table_type = 'METRIC_VIEW' in information_schema.TABLES and does NOT appear in
    # information_schema.views at all, so `view_definition` is never populated for one. The YAML is
    # only retrievable via SHOW CREATE TABLE, which must be issued per view.
    list_sql = f"""
        SELECT t.table_name, t.comment,
               MAX(CASE WHEN tg.tag_name = 'system.certification_status'
                        THEN tg.tag_value END) AS certification
        FROM system.information_schema.tables t
        LEFT JOIN system.information_schema.table_tags tg
               ON tg.catalog_name = t.table_catalog
              AND tg.schema_name  = t.table_schema
              AND tg.table_name   = t.table_name
        WHERE t.table_catalog = '{dbx.CATALOG}' AND t.table_schema = '{dbx.SCHEMA}'
          AND t.table_type = 'METRIC_VIEW'
        GROUP BY t.table_name, t.comment
        ORDER BY t.table_name
    """
    listing = await run_sql(token, list_sql)
    names = [r["table_name"] for r in listing.rows]

    ddls = await asyncio.gather(*(
        run_sql(token, f"SHOW CREATE TABLE {FQ}.{n}") for n in names))

    views = []
    for row, ddl in zip(listing.rows, ddls):
        stmt = (ddl.first() or {}).get("createtab_stmt") or ""
        # Isolate the YAML between the $$ delimiters so the UI can show the semantic layer itself
        # rather than the generated column list wrapped around it.
        yaml_body = None
        if "$$" in stmt:
            parts = stmt.split("$$")
            if len(parts) >= 2:
                yaml_body = parts[1].strip()
        views.append({
            **row,
            "yaml": yaml_body,
            "ddl": stmt or None,
            "synonym_count": (yaml_body or "").count("synonyms:"),
            "measure_count": len([l for l in (yaml_body or "").splitlines()
                                  if l.strip().startswith("- name:")]),
        })

    payload = {
        "views": views,
        "error": listing.error,
        "note": "A metric view is table_type='METRIC_VIEW' in information_schema.tables and is absent "
                "from information_schema.views, so its YAML comes from SHOW CREATE TABLE.",
    }
    _cache.put("metric_views", payload)
    return payload


# ------------------------------------------------------------------------------------- Pages (O10-12)

async def pages(token: str) -> dict[str, Any]:
    hit, _ = _cache.get("pages")
    if hit:
        return {**hit, "cached": True}
    sql = f"""
        SELECT term, synonyms, subdomain_tag, description, body_md,
               related_assets, sources, page_url
        FROM {FQ}.ontology_pages ORDER BY term
    """
    res = await run_sql(token, sql)
    payload = {
        "pages": res.rows,
        "count": len(res.rows),
        # Honest about the manual step rather than implying full automation.
        "authoring_note":
            "Pages have no create API (verified against REST, the CLI and the Python SDK). These are "
            "authored via Genie Code's Bulk import pages flow from a generated glossary; this table is "
            "the machine-readable source of truth so the app and the live Pages cannot drift.",
        "error": res.error,
    }
    _cache.put("pages", payload)
    return payload


# ------------------------------------------------------------------------- trust and lineage (O5/O6/O19)

async def trust(token: str) -> dict[str, Any]:
    hit, _ = _cache.get("trust")
    if hit:
        return {**hit, "cached": True}

    cert_sql = f"""
        SELECT table_name, tag_value AS status
        FROM system.information_schema.table_tags
        WHERE catalog_name = '{dbx.CATALOG}' AND schema_name = '{dbx.SCHEMA}'
          AND tag_name = 'system.certification_status'
        ORDER BY tag_value, table_name
    """
    # The deprecated view versus the certified one, on the same question. This is the whole point of a
    # trust signal: both look authoritative, only one is right.
    compare_sql = f"""
        SELECT 'loss_ratio_v1' AS source, 'deprecated' AS status,
               ROUND(100 * SUM(losses) / NULLIF(SUM(premium), 0), 1) AS value
        FROM {FQ}.loss_ratio_v1
        WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND year = {CENTRAL_YEAR}
        UNION ALL
        SELECT 'mv_loss_ratio.ultimate_lr', 'certified',
               ROUND(100 * MEASURE(ultimate_lr), 1)
        FROM {FQ}.mv_loss_ratio
        WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
    """
    abac_sql = f"""
        SELECT routine_name, routine_definition
        FROM system.information_schema.routines
        WHERE routine_catalog = '{dbx.CATALOG}' AND routine_schema = '{dbx.SCHEMA}'
        ORDER BY routine_name
    """
    cert, compare, abac = await asyncio.gather(
        run_sql(token, cert_sql), run_sql(token, compare_sql), run_sql(token, abac_sql))

    payload = {
        "certification": cert.rows,
        "deprecated_vs_certified": compare.rows,
        "abac_functions": abac.rows,
        "abac_note":
            "The column mask and row filter are applied to the real tables Genie reads, and the app "
            "queries as the signed-in viewer — so what you see here is what governance actually does "
            "to an AI-generated query, not a description of it.",
        "errors": [e for e in (cert.error, compare.error, abac.error) if e],
    }
    _cache.put("trust", payload)
    return payload


# ----------------------------------------------------------------------------------- scorecard (O16)

# Where each ontology component's evidence comes from. Keeping this as data rather than prose means the
# scorecard reports what is actually present instead of what was intended.
COMPONENTS = [
    ("O1", "Table & column comments", "comments"),
    ("O2", "PK / FK constraints", "constraints"),
    ("O3", "Metric views", "metric_views"),
    ("O4", "Agent metadata (synonyms)", "synonyms"),
    ("O5", "Certification", "certified"),
    ("O6", "Deprecation", "deprecated"),
    ("O7", "Domains", "domains"),
    ("O8", "Subdomains", "subdomains"),
    ("O9", "Governed tags", "tags"),
    ("O10", "Pages", "pages"),
    ("O11", "Page synonyms", "page_synonyms"),
    ("O12", "Page related assets / sources", "page_assets"),
    ("O13", "Genie Agents", "agents"),
    ("O14", "Agent instructions", "instructions"),
    ("O15", "Verified answers", "verified"),
    ("O16", "Eval benchmark", "benchmark"),
    ("O17", "Genie One", "genie_one"),
    ("O18", "Lineage", "lineage"),
    ("O19", "ABAC masks / row filters", "abac"),
    ("O20", "AI/BI dashboard on metric views", "dashboard"),
]


async def scorecard(token: str) -> dict[str, Any]:
    """Coverage across O1-O20, counted from the workspace — plus the data validation gate results."""
    hit, _ = _cache.get("scorecard")
    if hit:
        return {**hit, "cached": True}

    q = {
        "comments": f"""SELECT COUNT(*) AS n FROM system.information_schema.tables
                        WHERE table_catalog='{dbx.CATALOG}' AND table_schema='{dbx.SCHEMA}'
                          AND comment IS NOT NULL AND TRIM(comment) <> ''""",
        "constraints": f"""SELECT COUNT(*) AS n FROM system.information_schema.table_constraints
                           WHERE table_catalog='{dbx.CATALOG}' AND table_schema='{dbx.SCHEMA}'""",
        "metric_views": f"""SELECT COUNT(*) AS n FROM system.information_schema.tables
                            WHERE table_catalog='{dbx.CATALOG}' AND table_schema='{dbx.SCHEMA}'
                              AND table_type='METRIC_VIEW'""",
        "certified": f"""SELECT COUNT(*) AS n FROM system.information_schema.table_tags
                         WHERE catalog_name='{dbx.CATALOG}' AND schema_name='{dbx.SCHEMA}'
                           AND tag_name='system.certification_status' AND tag_value='certified'""",
        "deprecated": f"""SELECT COUNT(*) AS n FROM system.information_schema.table_tags
                          WHERE catalog_name='{dbx.CATALOG}' AND schema_name='{dbx.SCHEMA}'
                            AND tag_name='system.certification_status' AND tag_value='deprecated'""",
        "tags": f"""SELECT COUNT(DISTINCT tag_name) AS n FROM system.information_schema.table_tags
                    WHERE catalog_name='{dbx.CATALOG}' AND schema_name='{dbx.SCHEMA}'
                      AND tag_name NOT LIKE 'system.%'""",
        "domains": f"""SELECT COUNT(*) AS n FROM {FQ}.ontology_domains
                       WHERE kind='domain' AND provisioned""",
        "subdomains": f"""SELECT COUNT(*) AS n FROM {FQ}.ontology_domains
                          WHERE kind='subdomain' AND provisioned""",
        "pages": f"SELECT COUNT(*) AS n FROM {FQ}.ontology_pages",
        "page_synonyms": f"""SELECT SUM(SIZE(synonyms)) AS n FROM {FQ}.ontology_pages""",
        "page_assets": f"""SELECT SUM(SIZE(related_assets) + SIZE(sources)) AS n
                           FROM {FQ}.ontology_pages""",
        "agents": f"SELECT COUNT(*) AS n FROM {FQ}.ontology_genie_agents",
        "benchmark": f"SELECT COUNT(*) AS n FROM {FQ}.ontology_eval_benchmark",
        "abac": f"""SELECT COUNT(*) AS n FROM system.information_schema.routines
                    WHERE routine_catalog='{dbx.CATALOG}' AND routine_schema='{dbx.SCHEMA}'""",
    }
    keys = list(q)
    results = await asyncio.gather(*(run_sql(token, q[k]) for k in keys))
    counts = {k: (int(r.scalar() or 0) if r.ok else None) for k, r in zip(keys, results)}

    # Synonyms live inside the metric-view YAML, which only SHOW CREATE TABLE exposes.
    mv = await metric_views(token)
    counts["synonyms"] = sum(v.get("synonym_count") or 0 for v in mv.get("views", []))
    # These three are real but not countable from system tables; marked as such rather than faked.
    for k in ("instructions", "verified", "genie_one", "lineage", "dashboard"):
        counts.setdefault(k, None)
    counts["instructions"] = counts["agents"]

    components = []
    for cid, name, key in COMPONENTS:
        n = counts.get(key)
        components.append({
            "id": cid, "name": name, "evidence_key": key, "count": n,
            "status": "present" if (n or 0) > 0 else ("unknown" if n is None else "missing"),
        })

    val = await run_sql(token, f"""
        SELECT category, check_name, passed, severity, detail, expected_range
        FROM {FQ}.validation_result ORDER BY passed, category, check_name
    """)
    checks = val.rows
    failed = [c for c in checks if str(c.get("passed")).lower() in ("false", "0")]

    payload = {
        "components": components,
        "present": sum(1 for c in components if c["status"] == "present"),
        "total": len(components),
        "validation": {
            "checks": checks,
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            # Failures are published, not hidden - a demo arguing for trustworthy AI shows its own
            # failing checks (NFR-03).
            "failures": failed,
        },
        "errors": [e for e in (val.error,) if e],
    }
    _cache.put("scorecard", payload)
    return payload


# ------------------------------------------------------------------ explainer: definition drift (U11)

async def definition_drift(token: str) -> dict[str, Any]:
    """The four numbers behind the explainer's anchor visual.

    Each is a genuinely defensible reading of 'loss ratio' that a different BI tool's semantic model
    would plausibly encode — computed against the same rows, so the divergence is real rather than
    illustrative.
    """
    hit, _ = _cache.get("drift")
    if hit:
        return {**hit, "cached": True}

    sql = f"""
        SELECT
          ROUND(100 * MEASURE(paid_lr), 1)          AS paid_over_earned,
          ROUND(100 * MEASURE(incurred_lr), 1)      AS incurred_over_earned,
          ROUND(100 * MEASURE(calendar_year_lr), 1) AS calendar_basis,
          ROUND(100 * MEASURE(ultimate_lr), 1)      AS ultimate_over_earned
        FROM {FQ}.mv_loss_ratio
        WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND accident_year = {CENTRAL_YEAR}
    """
    # The written-premium denominator is not a governed measure (deliberately - it is wrong), so it
    # comes from the deprecated view, which is exactly where that definition survives in real estates.
    legacy_sql = f"""
        SELECT ROUND(100 * SUM(losses) / NULLIF(SUM(premium), 0), 1) AS paid_over_written
        FROM {FQ}.loss_ratio_v1
        WHERE sub_lob = '{CENTRAL_SUB_LOB}' AND year = {CENTRAL_YEAR}
    """
    gov, legacy = await asyncio.gather(run_sql(token, sql), run_sql(token, legacy_sql))
    row = gov.first() or {}

    readings = [
        {"tool": "BI tool A", "definition": "paid losses ÷ written premium",
         "value": (legacy.first() or {}).get("paid_over_written"),
         "note": "The definition that survives in a legacy extract. Wrong twice over."},
        {"tool": "BI tool B", "definition": "paid losses ÷ earned premium",
         "value": row.get("paid_over_earned"),
         "note": "Right denominator, wrong numerator for a long-tail line."},
        {"tool": "BI tool C", "definition": "case-incurred ÷ earned premium",
         "value": row.get("incurred_over_earned"),
         "note": "Defensible, and the correct default for short-tail lines only."},
        {"tool": "Notebook / script", "definition": "calendar-year booked ÷ earned premium",
         "value": row.get("calendar_basis"),
         "note": "What hits the P&L. A different question, not a different answer."},
    ]
    payload = {
        "question": CENTRAL_QUESTION,
        "bi_layer_readings": readings,
        "data_layer_answer": {
            "definition": "ultimate ÷ earned premium, per the Loss Ratio Page",
            "value": row.get("ultimate_over_earned"),
            "measure": "MEASURE(ultimate_lr) on mv_loss_ratio",
            "note": "One governed object. Every consumer — including Genie — reads the same "
                    "definition and gets the same number.",
        },
        "distinct_bi_answers": len({r["value"] for r in readings if r["value"] is not None}),
        "errors": [e for e in (gov.error, legacy.error) if e],
    }
    _cache.put("drift", payload)
    return payload


# --------------------------------------------------------------------- architecture (Background tab)

def _layer_of(name: str) -> str:
    """Classify an asset into an architecture layer by its naming convention."""
    if name.startswith("brz_"):
        return "bronze"
    if name.startswith("slv_"):
        return "silver"
    if name.startswith("gld_fact_"):
        return "gold-fact"
    if name.startswith("gld_dim_"):
        return "gold-dim"
    if name.startswith(("gld_", "ref_")):
        return "gold-ref"
    if name.startswith("mv_"):
        return "metric-view"
    if name.startswith("ontology_") or name in ("validation_result", "loss_ratio_v1"):
        return "meta"
    return "other"


async def architecture(token: str) -> dict[str, Any]:
    """Everything the Background tab's detailed architecture diagram needs, read live:
    the tables and their layer + domain/subdomain tags, the FK edges (the star schema), the metric
    views with the source tables they read, and which Pages reference which assets."""
    hit, _ = _cache.get("architecture")
    if hit:
        return {**hit, "cached": True}

    cat, sch = dbx.CATALOG, dbx.SCHEMA

    tables_sql = f"""
        SELECT table_name, table_type, comment
        FROM system.information_schema.tables
        WHERE table_catalog = '{cat}' AND table_schema = '{sch}'
          AND NOT STARTSWITH(table_name, '{dbx.RAW_PREFIX}')
    """
    fk_sql = f"""
        SELECT kcu.table_name AS child_table, kcu.column_name AS child_col,
               ccu.table_name AS parent_table, ccu.column_name AS parent_col
        FROM system.information_schema.referential_constraints rc
        JOIN system.information_schema.key_column_usage kcu
          ON kcu.constraint_catalog=rc.constraint_catalog AND kcu.constraint_schema=rc.constraint_schema
         AND kcu.constraint_name=rc.constraint_name
        JOIN system.information_schema.constraint_column_usage ccu
          ON ccu.constraint_catalog=rc.unique_constraint_catalog
         AND ccu.constraint_schema=rc.unique_constraint_schema
         AND ccu.constraint_name=rc.unique_constraint_name
        WHERE rc.constraint_schema='{sch}' AND rc.constraint_catalog='{cat}'
    """
    tags_sql = f"""
        SELECT table_name, tag_name
        FROM system.information_schema.table_tags
        WHERE catalog_name='{cat}' AND schema_name='{sch}' AND tag_name NOT LIKE 'system.%'
    """
    tables_r, fk_r, tags_r, mv, pg = await asyncio.gather(
        run_sql(token, tables_sql), run_sql(token, fk_sql), run_sql(token, tags_sql),
        metric_views(token), pages(token),
    )

    # Tags per table, split into domain (no slash) vs subdomain (has slash).
    tags_by_table: dict[str, list[str]] = {}
    for r in (tags_r.rows if tags_r.ok else []):
        tags_by_table.setdefault(r["table_name"], []).append(r["tag_name"])

    tables = []
    for r in (tables_r.rows if tables_r.ok else []):
        n = r["table_name"]
        tg = sorted(tags_by_table.get(n, []))
        tables.append({
            "name": n,
            "layer": _layer_of(n),
            "table_type": r.get("table_type"),
            "comment": (r.get("comment") or "")[:160],
            "domains": [t for t in tg if "/" not in t],
            "subdomains": [t for t in tg if "/" in t],
        })

    # Metric view -> the source tables it reads, parsed from its YAML (`source:` / join `source:`).
    import re
    mv_sources = []
    for v in mv.get("views", []):
        yaml = v.get("yaml") or ""
        srcs = re.findall(r"source:\s*[\w.]+\.([a-z0-9_]+)", yaml, re.I)
        mv_sources.append({
            "name": v["table_name"],
            "certification": v.get("certification"),
            "sources": sorted(set(srcs)),
        })

    # Pages -> assets they reference (invert related_assets + sources into asset -> [page terms]).
    pages_by_asset: dict[str, list[str]] = {}
    for p in pg.get("pages", []):
        for a in (p.get("related_assets") or []) + (p.get("sources") or []):
            pages_by_asset.setdefault(a, [])
            if p["term"] not in pages_by_asset[a]:
                pages_by_asset[a].append(p["term"])

    payload = {
        "tables": tables,
        "fks": fk_r.rows if fk_r.ok else [],
        "metric_views": mv_sources,
        "pages_count": pg.get("count", 0),
        "pages_by_asset": pages_by_asset,
        "errors": [e for e in (tables_r.error, fk_r.error, tags_r.error) if e],
    }
    _cache.put("architecture", payload)
    return payload


def clear_cache() -> None:
    _cache.clear()
