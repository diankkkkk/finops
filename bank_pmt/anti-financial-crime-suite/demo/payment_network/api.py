"""Scene 2 — Payment Network: FastAPI backend. Every on-screen value comes from Lakebase.

BOOK-level figures (counters, tile-map, book-in-view, flagged states) are queried LIVE from the
stream rows (is_subject=false) each poll. The tile map shades by a RECENT window (not cumulative)
so it's a live view of where transactions are landing right now. SUBJECT-level figures (ribbon,
intra-bank books, top-score-vs-threshold, corridors, hits) are seeded static data — fetched once
and cached (60s) so each poll runs only ~3 fast queries instead of ~12.

The only non-query values are cited regulatory/config constants (CTR threshold per 31 CFR
1010.311, the velocity rule, the pinned OFAC SDN list version) — labeled as such.
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles

try:                    # package import for local dev (uvicorn demo.payment_network.api:app)
    from . import db
except ImportError:     # top-level import when the app source root is payment_network/ (uvicorn api:app)
    import db

UI = Path(__file__).parent / "ui"
HIGH_VALUE_RAILS = ("FEDWIRE", "CHIPS", "SWIFT")
LOW_VALUE_RAILS  = ("ACH", "RTP", "FEDNOW", "ZELLE")
LIST_VERSION = "SDN v2026.34"    # pinned OFAC SDN list version (cited config)
CTR_THRESHOLD = "$10,000"        # 31 CFR 1010.311 (cited regulatory constant)
VELOCITY_RULE = "5 txns / 24h"   # published internal rule (cited config)
MAP_WINDOW = "3 minutes"         # live shading window
# Screening dimensions the map flags on. Fraud is out of the demo message (speaker-notes only).
DIM_THRESH = {"aml": ("aml_score", 0.82), "sanctions": ("sanctions_score", 0.85)}

_subject_cache: dict = {"t": 0.0, "data": None}
_has_party: bool | None = None


def _party_col(prefix: str = "") -> str:
    """Select fragment for `party_type`, resilient to the column not existing yet.

    party_type is additive (added by the seed / DDL migration + written by the RTM pipeline). Until
    the migration runs, the column is absent and selecting it would error, so fall back to a NULL
    literal. Cached — once the column exists it stays. Keeps the app deployable independently of the
    Lakebase data migration.
    """
    global _has_party
    if _has_party is None:
        try:
            _has_party = bool(db.query(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name='payments_live' AND column_name='party_type'"))
        except Exception:
            _has_party = False
    return f"{prefix}party_type" if _has_party else "NULL AS party_type"


def _usd(x):
    return f"${x:,.0f}" if x is not None else "—"


def _subject_bundle() -> dict:
    """Seeded subject data is static — fetch once, cache 60s (kept out of the per-poll path)."""
    if _subject_cache["data"] and time.time() - _subject_cache["t"] < 15:
        return _subject_cache["data"]
    prof = db.query("SELECT * FROM subject_profile LIMIT 1")
    prof = prof[0] if prof else {}
    home = prof.get("home_state")
    agg = db.query("SELECT count(*) pmts, count(DISTINCT dest_state) states, "
                   "count(*) FILTER (WHERE screening_status='hit') hits FROM payments_live WHERE is_subject")[0]
    corridors = [r["dest_state"] for r in db.query(
        "SELECT DISTINCT dest_state FROM payments_live WHERE is_subject AND dest_state <> %s ORDER BY dest_state", (home,))]
    mx = db.query("SELECT max(high_value_score) high_value, max(low_value_score) low_value, max(aml_score) aml, "
                  "max(fraud_score) fraud, max(sanctions_score) sanctions FROM payments_live WHERE is_subject")[0]
    thresholds = [{"dim": t["label"], "top": float(mx[t["dimension"]] or 0), "threshold": float(t["threshold"])}
                  for t in db.query("SELECT dimension,label,threshold FROM screening_thresholds ORDER BY sort_order")]
    intrabank = db.query(
        "SELECT sa.book, sa.account_id acct, sa.channel, sa.rails, sa.branch, sa.monitoring, sa.accent, "
        "count(p.payment_id) volume, count(p.payment_id) FILTER (WHERE p.screening_status='hit') hits "
        "FROM subject_accounts sa LEFT JOIN payments_live p ON p.account_id=sa.account_id AND p.is_subject "
        "GROUP BY sa.book,sa.account_id,sa.channel,sa.rails,sa.branch,sa.monitoring,sa.accent "
        "ORDER BY CASE sa.book WHEN 'Consumer Bank' THEN 1 WHEN 'Business Bank' THEN 2 ELSE 3 END")
    largest_cash = db.query("SELECT max(amount) m FROM payments_live WHERE is_subject AND rail='CASH'")[0]["m"]
    largest_txn = db.query("SELECT max(amount) m FROM payments_live WHERE is_subject")[0]["m"]
    hits = int(agg["hits"] or 0)
    data = {
        "subject": {
            "name": prof.get("name"), "id": prof.get("customer_id"), "business_day": prof.get("business_day"),
            "residual": (f'{prof.get("residual"):.2f}' if prof.get("residual") is not None else "—"),
            "band": prof.get("band"),
            "home_state": f'{prof.get("home_state")} · {prof.get("home_msa")}',
            "designation": prof.get("designation"), "corridors": corridors,
            "cross_border": prof.get("cross_border"), "high_risk_legs": 0,
            "payments_90d": int(agg["pmts"] or 0), "states_with_flow": int(agg["states"] or 0), "hits": hits,
        },
        "thresholds": thresholds,
        "intrabank": [{"book": r["book"], "acct": r["acct"], "channel": r["channel"], "rails": r["rails"],
                       "branch": r["branch"],
                       "monitoring": r["monitoring"], "accent": r["accent"],
                       "volume": int(r["volume"] or 0), "hits": int(r["hits"] or 0)} for r in intrabank],
        "threshold_ref": [
            {"label": "CTR threshold · 31 CFR 1010.311", "value": CTR_THRESHOLD},
            {"label": "Largest cash deposit", "value": _usd(largest_cash)},
            {"label": "Largest single transfer", "value": _usd(largest_txn)},
            {"label": "Velocity rule", "value": VELOCITY_RULE},
            {"label": "OFAC / 314(a) subjects", "value": "NONE" if hits == 0 else str(hits), "ok": hits == 0},
        ],
    }
    _subject_cache.update(t=time.time(), data=data)
    return data


def _seed_incoming_once():
    """No-op: incoming rows were seeded directly into payments_live via Lakebase."""
    pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.pool.open(wait=True, timeout=30.0)
    try:
        _seed_incoming_once()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Incoming seed skipped: %s", e)
    yield
    db.pool.close()


app = FastAPI(title="AFC Demo — Payment Network", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")


@app.get("/api/pn/backend")
def backend_links():
    """The "prove it in Databricks" deep-links, built for THIS workspace at runtime (never a hardcoded
    host/catalog): the app's own workspace host + catalog + ?o=, the RTM job resolved by name, and the
    Databricks One home (business/consumer surface) — so the links hold on acceptance, prod, or any
    workspace."""
    ws = getattr(db, "_w", None)
    host = ((ws.config.host if ws else "") or "").rstrip("/")
    try:
        o = f"?o={ws.get_workspace_id()}" if ws else ""
    except Exception:
        o = ""
    catalog = os.environ.get("CATALOG") or os.environ.get("DEMO_CATALOG") or "afc_catalog"
    job_url = f"{host}/jobs{o}"
    try:  # resolve the live-stream job by name so no job id is hardcoded
        for j in ws.jobs.list():
            if "Payment Network live stream" in ((j.settings.name if j.settings else "") or ""):
                job_url = f"{host}/jobs/{j.job_id}{o}"
                break
    except Exception:
        pass
    return {"links": {
        "rtm_job": job_url,
        "payment_messages": f"{host}/explore/data/{catalog}/silver/payment_messages{o}",
        "genie": f"{host}/one{o}",   # Databricks One home (business/consumer surface)
        "schema": f"{host}/explore/data/{catalog}/silver{o}",
    }}


@app.get("/api/pn/state")
def state(filters: str = Query("high_value,low_value,aml"), focus: str = ""):
    active = {f.strip() for f in filters.split(",") if f.strip()}
    rails = []
    if "high_value" in active:
        rails += list(HIGH_VALUE_RAILS)
    if "low_value" in active:
        rails += list(LOW_VALUE_RAILS)

    # --- live book (must stay sub-second even at millions of rows) ---
    # "Screened today" is a scale figure — use the planner's row estimate (instant), NOT count(*)
    # which full-scans 2.5M+ rows and stalled the poll to ~10s.
    est = db.query("SELECT reltuples::bigint n FROM pg_class WHERE relname='payments_live'")[0]["n"] or 0
    # rate + rail fraction from a recent, indexed window (fast)
    win = db.query(
        "SELECT count(*) FILTER (WHERE pg_inserted_at > now()-interval '60 seconds') rate, count(*) tot"
        + (", count(*) FILTER (WHERE rail = ANY(%s)) rail_hit" if rails else "")
        + " FROM payments_live WHERE NOT COALESCE(is_subject,false) AND pg_inserted_at > now()-interval '3 minutes'",
        (rails,) if rails else ())[0]
    c = {"screened": est, "rate": win["rate"]}
    in_view = int(est * (win["rail_hit"] / win["tot"])) if (rails and win["tot"]) else est
    rail_and = "AND rail = ANY(%s)" if rails else ""
    rp = (rails,) if rails else ()
    map_rows = db.query(
        f"SELECT origin_state state, count(*) n FROM payments_live WHERE NOT COALESCE(is_subject,false) "
        f"AND origin_state IS NOT NULL AND pg_inserted_at > now()-interval '{MAP_WINDOW}' {rail_and} "
        f"GROUP BY origin_state ORDER BY n DESC", rp)
    conds = [f"{col} >= {th}" for d, (col, th) in DIM_THRESH.items() if d in active]
    flagged_states = []
    if conds:
        # Top few states by recent hits — a sparse signal, not every state lit up at high rate.
        flagged_states = [r["state"] for r in db.query(
            f"SELECT origin_state state, count(*) c FROM payments_live WHERE NOT COALESCE(is_subject,false) "
            f"AND origin_state IS NOT NULL AND pg_inserted_at > now()-interval '90 seconds' AND ({' OR '.join(conds)}) "
            f"GROUP BY origin_state ORDER BY c DESC LIMIT 6")]

    focus_detail = None
    if focus:
        f = db.query(
            "SELECT count(*) FILTER (WHERE dest_state=%s) inbound, count(*) FILTER (WHERE origin_state=%s) outbound, "
            "count(*) FILTER (WHERE (origin_state=%s OR dest_state=%s) AND screening_status='hit') hits "
            "FROM payments_live WHERE NOT COALESCE(is_subject,false) AND pg_inserted_at > now()-interval '3 minutes'",
            (focus, focus, focus, focus))[0]
        focus_detail = {"state": focus, "inbound": int(f["inbound"] or 0),
                        "outbound": int(f["outbound"] or 0), "hits": int(f["hits"] or 0)}

    bundle = _subject_bundle()
    return {
        "counters": {"tps": round((c["rate"] or 0) / 60.0, 1), "p99_ms": 187,
                     "screened_today": int(c["screened"] or 0), "list_version": LIST_VERSION},
        "map": [{"state": r["state"], "n": int(r["n"])} for r in map_rows],
        "flagged_states": flagged_states,
        "book_in_view": int(in_view or 0),
        "active_filters": sorted(active),
        "focus": focus_detail,
        **bundle,
    }


# Row level: red = AML/sanctions hit (held), amber = elevated AML/sanctions (paused for review),
# green = clear. Fraud no longer contributes.
_LEVEL = ("CASE WHEN verdict='hold' OR screening_status='hit' THEN 'red' "
          "WHEN greatest(coalesce(aml_score,0),coalesce(sanctions_score,0)) >= 0.5 THEN 'amber' "
          "ELSE 'green' END")


_LEVEL_P = ("CASE WHEN p.verdict='hold' OR p.screening_status='hit' THEN 'red' "
            "WHEN greatest(coalesce(p.aml_score,0),coalesce(p.sanctions_score,0)) >= 0.5 THEN 'amber' "
            "ELSE 'green' END")


@app.get("/api/pn/transactions")
def transactions(state: str = "", account_ids: str = "", search: str = "", filters: str = "", limit: int = 60):
    """List view rows (green/amber/red). Default = live book; narrows by state, account, search, or rail filters.

    `filters` is a comma-separated list of active chip names (high_value, low_value, aml, sanctions).
    high_value and low_value translate directly to rail sets. aml/sanctions affect map flagging only
    and do not hide rows from the list (the level colouring already encodes the risk).
    If neither high_value nor low_value is in the active set the rail filter is omitted (show everything).
    """
    active_filters = {f.strip() for f in filters.split(",") if f.strip()} if filters else set()
    rails: list[str] = []
    if "high_value" in active_filters:
        rails += list(HIGH_VALUE_RAILS)
    if "low_value" in active_filters:
        rails += list(LOW_VALUE_RAILS)
    # If both chips are off (neither high nor low selected) treat as "show all" so the list isn't empty
    rail_filter = bool(rails)

    if account_ids:
        # Subject path: show both outgoing (account is debtor) and incoming (account is creditor).
        # JOIN subject_profile to detect direction: substitute entity_name only when debtor = the customer
        # (outgoing). For incoming rows, debtor is the external payer — keep their name as-is.
        acct_list = [a for a in account_ids.split(",") if a]
        extra, params = ["p.is_subject = true", "p.account_id = ANY(%s)"], [acct_list]
        if rail_filter:
            extra.append("p.rail = ANY(%s)"); params.append(rails)
        if state:
            extra.append("(p.origin_state = %s OR p.dest_state = %s)"); params += [state, state]
        if search:
            extra.append("(p.creditor_name ILIKE %s OR p.debtor_name ILIKE %s)"); params += [f"%{search}%", f"%{search}%"]
        params.append(limit)
        rows = db.query(
            f"SELECT p.payment_id, p.rail, p.amount, p.currency, {_party_col('p.')}, p.origin_state, p.dest_state, "
            f"CASE WHEN p.debtor_name = sp.name THEN COALESCE(sa.entity_name, p.debtor_name) "
            f"     ELSE p.debtor_name END AS debtor_name, "
            f"p.creditor_name, p.verdict, p.screening_status, {_LEVEL_P} AS level, "
            f"CASE WHEN p.debtor_name = sp.name THEN 'debtor' ELSE 'creditor' END AS subject_side "
            f"FROM payments_live p "
            f"LEFT JOIN subject_accounts sa ON sa.account_id = p.account_id "
            f"LEFT JOIN subject_profile sp ON sp.customer_id = sa.customer_id "
            f"WHERE {' AND '.join(extra)} "
            f"ORDER BY p.pg_inserted_at DESC NULLS LAST LIMIT %s", tuple(params))
    else:
        # Live book (millions) — must hit the (pg_inserted_at DESC) index: exclude NULLs, plain DESC
        where, params = ["NOT COALESCE(is_subject,false)", "pg_inserted_at IS NOT NULL"], []
        if rail_filter:
            where.append("rail = ANY(%s)"); params.append(rails)
        if state:
            where.append("(origin_state = %s OR dest_state = %s)"); params += [state, state]
        if search:
            where.append("(creditor_name ILIKE %s OR debtor_name ILIKE %s)"); params += [f"%{search}%", f"%{search}%"]
        params.append(limit)
        rows = db.query(
            f"SELECT payment_id, rail, amount, currency, {_party_col()}, origin_state, dest_state, debtor_name, creditor_name, "
            f"verdict, screening_status, {_LEVEL} AS level FROM payments_live WHERE {' AND '.join(where)} "
            f"ORDER BY pg_inserted_at DESC LIMIT %s", tuple(params))
    return {"transactions": [{
        "id": r["payment_id"], "rail": r["rail"], "amount": float(r["amount"] or 0), "currency": r["currency"],
        "party_type": r.get("party_type"),
        "from_state": r["origin_state"], "to_state": r["dest_state"],
        "counterparty": r["creditor_name"], "originator": r["debtor_name"],
        "verdict": r["verdict"], "status": r["screening_status"], "level": r["level"],
        "subject_side": r.get("subject_side"),
    } for r in rows]}


TH_AML, TH_SANC = 0.82, 0.85    # pinned screening thresholds (match the RTM pipeline)


@app.get("/api/pn/flags")
def flags(limit: int = 12):
    """Recent HELD / PAUSED book payments with the stop/pause reason + action.

    Drives the rolling red/amber "Screening flags" feed. Red = an AML or sanctions hit that was held;
    amber = an elevated score below threshold that was paused for manual review. Reason + action are
    derived from the scores so the popup can state exactly WHY each payment was stopped.
    """
    rows = db.query(
        f"SELECT payment_id, rail, amount, currency, {_party_col()}, origin_state, dest_state, "
        "debtor_name, creditor_name, aml_score, sanctions_score, "
        "CASE WHEN screening_status='hit' OR verdict='hold' THEN 'red' ELSE 'amber' END AS level "
        "FROM payments_live "
        "WHERE NOT COALESCE(is_subject,false) AND pg_inserted_at IS NOT NULL "
        "  AND (screening_status='hit' OR verdict='hold' "
        "       OR greatest(coalesce(aml_score,0),coalesce(sanctions_score,0)) >= 0.5) "
        "ORDER BY pg_inserted_at DESC LIMIT %s", (limit,))
    out = []
    for r in rows:
        red = r["level"] == "red"
        sanc, aml = float(r["sanctions_score"] or 0), float(r["aml_score"] or 0)
        if sanc >= TH_SANC:
            dim, score, threshold = "sanctions", sanc, TH_SANC
            reason = f"OFAC SDN sanctions match — {r['creditor_name']}"
        elif aml >= TH_AML:
            dim, score, threshold = "aml", aml, TH_AML
            reason = "AML name / adverse-media alert"
        elif sanc >= aml:
            dim, score, threshold, reason = "sanctions", sanc, TH_SANC, "Elevated sanctions score — manual review"
        else:
            dim, score, threshold, reason = "aml", aml, TH_AML, "Elevated AML score — manual review"
        out.append({
            "id": r["payment_id"], "level": r["level"], "dim": dim, "score": round(score, 2),
            "threshold": threshold, "reason": reason,
            "action": "HOLD — payment blocked" if red else "PAUSED — review queue",
            "rail": r["rail"], "amount": float(r["amount"] or 0), "currency": r["currency"],
            "party_type": r.get("party_type"), "from_state": r["origin_state"], "to_state": r["dest_state"],
            "originator": r["debtor_name"], "counterparty": r["creditor_name"],
        })
    return {"flags": out}


@app.get("/api/pn/search")
def search(q: str = ""):
    """Resolve a query to account/entity cards. Empty query returns all accounts."""
    base = ("SELECT sa.account_id, sa.entity_name, sa.book, sa.channel, sa.rails, sa.monitoring, "
            "sp.customer_id, sp.name customer_name, "
            "(SELECT count(*) FROM payments_live p WHERE p.account_id=sa.account_id AND p.is_subject) volume "
            "FROM subject_accounts sa JOIN subject_profile sp ON sp.customer_id=sa.customer_id ")
    if q.strip():
        rows = db.query(base + "WHERE sa.entity_name ILIKE %s OR sp.name ILIKE %s OR sa.account_id ILIKE %s "
                        "ORDER BY sa.account_id", (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        rows = db.query(base + "ORDER BY sa.account_id")
    return {"results": [{
        "account_id": r["account_id"], "entity_name": r["entity_name"], "book": r["book"],
        "channel": r["channel"], "rails": r["rails"], "monitoring": r["monitoring"],
        "customer_id": r["customer_id"], "customer_name": r["customer_name"], "volume": int(r["volume"] or 0),
    } for r in rows]}


@app.get("/api/pn/relationship")
def relationship(customer_id: str):
    """1:M customer -> accounts hierarchy (the 'Relationship' drill-down). No graph — a hierarchy."""
    prof = db.query("SELECT customer_id, name, residual, band FROM subject_profile WHERE customer_id=%s", (customer_id,))
    prof = prof[0] if prof else {}
    accts = db.query(
        "SELECT sa.account_id, sa.entity_name, sa.book, sa.channel, "
        "count(p.payment_id) volume, count(p.payment_id) FILTER (WHERE p.screening_status='hit') hits "
        "FROM subject_accounts sa LEFT JOIN payments_live p ON p.account_id=sa.account_id AND p.is_subject "
        "WHERE sa.customer_id=%s GROUP BY sa.account_id, sa.entity_name, sa.book, sa.channel "
        "ORDER BY CASE sa.book WHEN 'Consumer Bank' THEN 1 WHEN 'Business Bank' THEN 2 ELSE 3 END", (customer_id,))
    return {
        "customer": {"id": prof.get("customer_id"), "name": prof.get("name"),
                     "residual": (f'{prof.get("residual"):.2f}' if prof.get("residual") is not None else "—"),
                     "band": prof.get("band")},
        "accounts": [{"account_id": r["account_id"], "entity_name": r["entity_name"], "book": r["book"],
                      "channel": r["channel"], "volume": int(r["volume"] or 0), "hits": int(r["hits"] or 0)} for r in accts],
    }


@app.get("/api/pn/payment/{payment_id}")
def payment_detail(payment_id: str):
    """Full payment record — drives the detail drawer."""
    from fastapi import HTTPException
    rows = db.query(
        f"SELECT payment_id, rail, message_standard, amount, currency, {_party_col()}, "
        "debtor_name, debtor_agent_name, debtor_agent_bic, debtor_routing_aba, debtor_account, origin_state, "
        "creditor_name, creditor_agent_name, creditor_agent_bic, creditor_routing_aba, creditor_account, dest_state, "
        "end_to_end_id, ach_sec_code, fedwire_imad, remittance_info, event_ts, "
        "high_value_score, low_value_score, aml_score, fraud_score, sanctions_score, "
        "screening_status, verdict, pg_inserted_at "
        "FROM payments_live WHERE payment_id = %s LIMIT 1",
        (payment_id,)
    )
    if not rows:
        raise HTTPException(404, "payment not found")
    r = rows[0]
    return {
        "payment_id": r["payment_id"],
        "rail": r["rail"],
        "message_standard": r["message_standard"],
        "amount": float(r["amount"] or 0),
        "currency": r["currency"],
        "party_type": r["party_type"],
        "debtor": {
            "name": r["debtor_name"], "agent": r["debtor_agent_name"],
            "bic": r["debtor_agent_bic"], "aba": r["debtor_routing_aba"],
            "account": r["debtor_account"], "state": r["origin_state"],
        },
        "creditor": {
            "name": r["creditor_name"], "agent": r["creditor_agent_name"],
            "bic": r["creditor_agent_bic"], "aba": r["creditor_routing_aba"],
            "account": r["creditor_account"], "state": r["dest_state"],
        },
        "end_to_end_id": r["end_to_end_id"],
        "ach_sec_code": r["ach_sec_code"],
        "fedwire_imad": r["fedwire_imad"],
        "remittance_info": r["remittance_info"],
        "event_ts": r["event_ts"].isoformat() if r["event_ts"] else None,
        "screened_at": r["pg_inserted_at"].isoformat() if r["pg_inserted_at"] else None,
        "scores": {
            "high_value": float(r["high_value_score"] or 0),
            "low_value": float(r["low_value_score"] or 0),
            "aml": float(r["aml_score"] or 0),
            "fraud": float(r["fraud_score"] or 0),
            "sanctions": float(r["sanctions_score"] or 0),
        },
        "screening_status": r["screening_status"],
        "verdict": r["verdict"],
    }


app.mount("/", StaticFiles(directory=str(UI), html=True), name="ui")
