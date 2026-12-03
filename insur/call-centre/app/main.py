"""
Operator Console -- Databricks App backend (PDR Epic E).

The front end of the application. Serves the console UI and exposes the APIs it
polls: live call state, C360 profile, cross-channel timeline, NBA cards with
their reasoning trace, accept/dismiss, and ask-the-assistant.

Reads from Unity Catalog via the SQL warehouse. In Phase 2 the C360 tables are
produced by CustomerLake instead of the Delta sync -- the queries here do not
change (PDR decision A4).
"""

import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from databricks import sql as dbsql
from databricks.sdk import WorkspaceClient

# All workspace-specific values come from the environment (set in app/app.yaml).
CATALOG = os.environ.get("DB_CATALOG", "")
SP = os.environ.get("DB_SCHEMA_PREFIX", "cc_")
# Single-schema mode (e.g. DB_SINGLE_SCHEMA=call_centre for the FINS gateway
# schema insur.call_centre): every medallion layer resolves to one schema with
# the layer as a table-name prefix. Blank = four schemas <prefix>bronze/.../rag.
SINGLE_SCHEMA = os.environ.get("DB_SINGLE_SCHEMA", "")
WAREHOUSE_ID = os.environ.get("DB_WAREHOUSE", "")
VS_ENDPOINT = os.environ.get("VS_ENDPOINT", "callcentre-vs")
SMART_MODEL = os.environ.get("SMART_MODEL", "databricks-claude-sonnet-5")


def tfqn(layer, name):
    """Fully-qualified table name for a medallion (layer, name)."""
    if SINGLE_SCHEMA:
        return f"{CATALOG}.{SINGLE_SCHEMA}.{layer}_{name}"
    return f"{CATALOG}.{SP}{layer}.{name}"


DOC_INDEX = tfqn('rag', 'policy_documents_index')

app = FastAPI(title="Claims Call Centre Operator Console")
_w = None

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-call-centre", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)


def w():
    global _w
    if _w is None:
        _w = WorkspaceClient()
    return _w


def conn():
    """Open a warehouse connection using the App's service principal."""
    cfg = w().config
    return dbsql.connect(
        server_hostname=cfg.host.replace("https://", ""),
        http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
        credentials_provider=lambda: cfg.authenticate,
    )


def query(statement, params=None):
    """Run a query and return a list of dicts."""
    with conn() as c:
        with c.cursor() as cur:
            cur.execute(statement, params or {})
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]


def execute(statement, params=None):
    with conn() as c:
        with c.cursor() as cur:
            cur.execute(statement, params or {})


# ---------------------------------------------------------------- Lakebase
# The C360 panel and interaction timeline are served from Lakebase (OLTP) rather
# than the warehouse -- that is the "one platform, two latencies" claim. If the
# instance is unreachable we fall back to the Delta source so the demo still
# runs; `served_from` in the response records which path was used.

LB_HOST = os.environ.get("LAKEBASE_HOST", "")
LB_DB = os.environ.get("LAKEBASE_DB", "databricks_postgres")
LB_SCHEMA = os.environ.get("LAKEBASE_SCHEMA", "callcentre")
_lb_failed = False


def lakebase_query(statement, params=None):
    """Query Lakebase over Postgres. Returns None if unavailable."""
    global _lb_failed
    if not LB_HOST or _lb_failed:
        return None
    try:
        import psycopg

        cfg = w().config
        # OAuth token doubles as the Postgres password for Lakebase.
        headers = cfg.authenticate()
        token = headers.get("Authorization", "").replace("Bearer ", "")
        user = os.environ.get("LAKEBASE_USER") or cfg.client_id
        with psycopg.connect(
            host=LB_HOST, port=5432, dbname=LB_DB, user=user,
            password=token, sslmode="require", connect_timeout=10,
        ) as conn_:
            with conn_.cursor() as cur:
                cur.execute(statement, params or ())
                cols = [d.name for d in cur.description]
                return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception:
        _lb_failed = True   # stop retrying for this process
        return None


def retrieve_clauses(question, k=3, doc_type="policy_wording"):
    """Vector Search over the clause corpus, with a SQL keyword fallback.

    Mirrors scripts/agents.py so the app and the pipeline retrieve identically.
    """
    try:
        res = w().api_client.do(
            "POST", f"/api/2.0/vector-search/indexes/{DOC_INDEX}/query",
            body={
                "columns": ["doc_id", "clause_id", "doc_title", "content"],
                "query_text": question,
                "num_results": k,
                "filters_json": json.dumps({"doc_type": doc_type}),
            })
        arr = (res.get("result", {}) or {}).get("data_array", []) or []
        if arr:
            return [{"doc_id": r[0], "clause_id": r[1], "doc_title": r[2],
                     "content": r[3]} for r in arr]
    except Exception:
        pass  # fall through to SQL retrieval

    words = [w_ for w_ in re.findall(r"[a-zA-Z]{4,}", question.lower())][:10]
    if not words:
        return []
    score = " + ".join(
        f"(CASE WHEN lower(content) LIKE '%{w_}%' THEN {min(len(w_), 9)} ELSE 0 END)"
        for w_ in dict.fromkeys(words))
    rows = query(f"""
        SELECT doc_id, clause_id, doc_title, content, ({score}) AS s
        FROM {tfqn('rag', 'policy_documents')}
        WHERE doc_type = :dt AND ({score}) > 0
        ORDER BY s DESC, length(content) ASC LIMIT {k}
    """, {"dt": doc_type})
    return rows


def call_model(system, user, model=None, max_tokens=400):
    """Invoke a serving endpoint, retrying without temperature if rejected."""
    name = model or SMART_MODEL
    body = {
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    try:
        res = w().api_client.do("POST", f"/serving-endpoints/{name}/invocations",
                                body=body)
    except Exception as exc:
        if "temperature" not in str(exc):
            raise
        body.pop("temperature")
        res = w().api_client.do("POST", f"/serving-endpoints/{name}/invocations",
                                body=body)

    content = res["choices"][0]["message"]["content"]
    # Newer models return content as a list of typed blocks.
    if isinstance(content, list):
        content = "".join(b.get("text", "") for b in content
                          if isinstance(b, dict) and b.get("type", "text") == "text")
    return str(content).strip()


def jparse(value, default=None):
    if not value:
        return default if default is not None else []
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default if default is not None else []


# ---------------------------------------------------------------- API

@app.get("/api/health")
def health():
    return {"status": "ok", "catalog": CATALOG,
            "schema_prefix": SP, "single_schema": SINGLE_SCHEMA}


@app.get("/api/calls")
def list_calls():
    """Available demo calls."""
    rows = query(f"""
        SELECT u.call_id, MIN(u.scenario) AS scenario, MIN(u.customer_id) AS customer_id,
               MAX(c.name) AS customer_name, MIN(u.claim_reference) AS claim_reference,
               COUNT(*) AS utterance_count
        FROM {tfqn('bronze', 'raw_utterances')} u
        LEFT JOIN {tfqn('gold', 'c360_profile')} c ON c.customer_id = u.customer_id
        GROUP BY u.call_id ORDER BY u.call_id
    """)
    titles = {
        1: "Escape of water — claim status chase",
        2: "Storm damage + product enquiry",
        3: "Settlement chase + financial hardship",
        4: "Suspicious claim — fraud indicators",
    }

    # Verification schedule: the turn each identity factor is captured at, plus
    # the value to reveal once it is, and the turn the full profile resolves. The
    # console fills the capture fields progressively, then loads C360 at reveal.
    verif = {}
    try:
        for v in query(f"""
            SELECT call_id, reveal_seq, name_seq, name_value, postcode_seq,
                   postcode_value, address_seq, address_value
            FROM {tfqn('gold', 'call_verification')}
        """):
            verif[v["call_id"]] = v
    except Exception:
        pass

    for r in rows:
        r["title"] = titles.get(r["scenario"], "")
        v = verif.get(r["call_id"])
        r["reveal_seq"] = int(v["reveal_seq"]) if v else 0
        # Ordered so the UI can render capture fields top-to-bottom as they fill.
        r["capture"] = [
            {"field": "Name", "seq": int(v["name_seq"]), "value": v["name_value"]},
            {"field": "Postcode", "seq": int(v["postcode_seq"]), "value": v["postcode_value"]},
            {"field": "Address", "seq": int(v["address_seq"]), "value": v["address_value"]},
        ] if v else []
        # Don't leak the caller's identity into the call picker -- the point is
        # that the console does not know who this is until they are verified.
        r["display_label"] = f"Scenario {r['scenario']} — {r['title']}"
    return rows


@app.get("/api/c360/unverified")
def get_c360_unverified(call_id: str = ""):
    """Pre-verification state -- what the handler sees before ID checks pass.

    Only what a real contact centre would know from the inbound call itself: the
    line the customer dialled and whatever the IVR captured. No name, no policy,
    no history. Withholding this until verification is what makes the reveal
    land, and it mirrors how handlers actually work.
    """
    row = None
    if call_id:
        rows = query(f"""
            SELECT call_id, reveal_seq, total_utterances
            FROM {tfqn('gold', 'call_verification')} WHERE call_id = :c
        """, {"c": call_id})
        row = rows[0] if rows else None

    return {
        "verified": False,
        "status": "Unverified caller",
        "detail": "Awaiting identity verification — name, postcode and address.",
        "known": {
            "channel": "Inbound voice",
            "line": "Claims — home",
            "caller_id": "withheld",
        },
        "reveal_seq": int(row["reveal_seq"]) if row else None,
    }


@app.get("/api/c360/{customer_id}")
def get_c360(customer_id: str):
    """C360 panel -- 'it already knows me' (US-A1).

    Served from Lakebase where available; falls back to the Delta read-model.
    """
    served_from = "lakebase"
    rows = lakebase_query(
        f"SELECT * FROM {LB_SCHEMA}.c360_profile WHERE customer_id = %s",
        (customer_id,))
    if rows is None:
        served_from = "delta"
        rows = query(f"""
            SELECT * FROM {tfqn('gold', 'c360_profile')}
            WHERE customer_id = :cid
        """, {"cid": customer_id})
    if not rows:
        raise HTTPException(404, "customer not found")
    p = rows[0]
    p["served_from"] = served_from
    p["verified"] = True
    p["policies"] = jparse(p.get("policies"))
    p["open_claims"] = jparse(p.get("open_claims"))

    claims = query(f"""
        SELECT claim_reference, claim_type, description, status, incident_date,
               date_reported, value_estimate, excess, settlement_authorised,
               sla_breach, sla_breach_days, coverage_issue
        FROM {tfqn('gold', 'claims')}
        WHERE customer_id = :cid ORDER BY date_reported DESC
    """, {"cid": customer_id})
    p["claims"] = claims
    return p


@app.get("/api/timeline/{customer_id}")
def get_timeline(customer_id: str, q: str = "", channel: str = "", journey: str = ""):
    """Cross-channel interaction timeline, searchable (US-A3/A4).

    Carries journey_id/journey_label so the UI can group touchpoints that belong
    to one linked journey (C1). The optional `journey` filter narrows to a single
    linked journey (e.g. the current claim).
    """
    cols = ("interaction_id, channel, ts, summary, outcome, sentiment, handler, "
            "journey_id, journey_label")

    lb_sql = f"SELECT {cols} FROM {LB_SCHEMA}.interaction_history WHERE customer_id = %s"
    lb_params = [customer_id]
    if q:
        lb_sql += " AND lower(summary) LIKE %s"
        lb_params.append(f"%{q.lower()}%")
    if channel:
        lb_sql += " AND channel = %s"
        lb_params.append(channel)
    if journey:
        lb_sql += " AND journey_id = %s"
        lb_params.append(journey)
    lb_rows = lakebase_query(lb_sql + " ORDER BY ts DESC", tuple(lb_params))
    if lb_rows is not None:
        return lb_rows

    sql_text = f"""
        SELECT {cols}
        FROM {tfqn('gold', 'interaction_history')}
        WHERE customer_id = :cid
    """
    params = {"cid": customer_id}
    if q:
        sql_text += " AND lower(summary) LIKE :q"
        params["q"] = f"%{q.lower()}%"
    if channel:
        sql_text += " AND channel = :ch"
        params["ch"] = channel
    if journey:
        sql_text += " AND journey_id = :j"
        params["j"] = journey
    sql_text += " ORDER BY ts DESC"
    return query(sql_text, params)


@app.get("/api/reason/{call_id}")
def get_reason(call_id: str, upto: int = 9999):
    """Call reason + routing check (C2 — Maria).

    Derives the reason from the intents the classifier already produced, then
    maps it to the team it should route to. No new pipeline — this reuses the
    per-utterance intent enrichment.
    """
    # Exclude procedural intents (identity checks, small talk) -- the call reason
    # is *why* they called, not the verification step, which often dominates early.
    rows = query(f"""
        SELECT intent, COUNT(*) AS n
        FROM {tfqn('silver', 'enriched_utterances')}
        WHERE call_id = :cid AND seq <= :upto AND speaker = 'customer'
          AND intent NOT IN ('other', 'smalltalk', 'operator_turn',
                             'identity_verification')
        GROUP BY intent ORDER BY n DESC
    """, {"cid": call_id, "upto": upto})
    if not rows:
        return {"reason": None, "routed_to": None, "routed_correctly": None}

    intent = rows[0]["intent"]
    # Reason label + the queue this call should be in.
    reason_map = {
        "claim_status": ("Claim status enquiry", "Claims"),
        "coverage_query": ("Coverage / policy question", "Claims"),
        "payment_query": ("Payment / settlement", "Claims — Payments"),
        "complaint": ("Complaint", "Complaints"),
        "fraud_related": ("Possible fraud", "Counter-Fraud"),
        "product_enquiry": ("Product enquiry", "Sales / Retention"),
        "hardship_disclosure": ("Financial hardship", "Customer Support"),
        "identity_verification": ("Identity / account", "Claims"),
    }
    label, route = reason_map.get(intent, (intent.replace("_", " ").title(), "Claims"))
    # In this demo every scenario arrives on the Claims line; a call whose reason
    # routes elsewhere (fraud, complaints) is flagged as a mis-route to re-queue.
    landed_on = "Claims"
    routed_correctly = route.startswith(landed_on) or route == "Claims"
    return {
        "reason": label,
        "intent": intent,
        "routed_to": route,
        "landed_on": landed_on,
        "routed_correctly": routed_correctly,
    }


@app.post("/api/outcome")
def post_outcome(payload: dict):
    """Post-call wrap: disposition + summary + (mock) CRM write-back (C3 — Lily)."""
    call_id = payload.get("call_id")
    if not call_id:
        raise HTTPException(400, "call_id required")
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    execute(f"DELETE FROM {tfqn('gold', 'call_outcome')} WHERE call_id = :c",
            {"c": call_id})
    execute(f"""
        INSERT INTO {tfqn('gold', 'call_outcome')}
          (call_id, customer_id, disposition, summary, follow_up, written_back, ts)
        VALUES (:c, :cu, :d, :s, :f, TRUE, :t)
    """, {
        "c": call_id, "cu": payload.get("customer_id"),
        "d": payload.get("disposition", "Resolved"),
        "s": payload.get("summary", ""),
        "f": payload.get("follow_up"), "t": ts,
    })
    return {"ok": True, "call_id": call_id, "written_back": True}


@app.get("/api/wrap/{call_id}")
def get_wrap(call_id: str, upto: int = 9999):
    """Auto-drafted wrap: a summary of the call so far + a suggested disposition.

    The summary is generated from the transcript with the same model the agents
    use — this is the ai_summarize equivalent, surfaced as after-call work (C3).
    """
    turns = query(f"""
        SELECT speaker, text FROM {tfqn('bronze', 'raw_utterances')}
        WHERE call_id = :cid AND seq <= :upto ORDER BY seq
    """, {"cid": call_id, "upto": upto})
    if not turns:
        return {"summary": "", "disposition": "Resolved"}
    transcript = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns)

    # Disposition hint from any risk signals on the call.
    st = query(f"""
        SELECT SUM(CASE WHEN vulnerability_signal THEN 1 ELSE 0 END) AS v,
               SUM(CASE WHEN fraud_signal THEN 1 ELSE 0 END) AS f
        FROM {tfqn('silver', 'enriched_utterances')} WHERE call_id = :cid
    """, {"cid": call_id})
    disp = "Resolved"
    if st and int(st[0].get("f") or 0) >= 2:
        disp = "Escalated — Counter-Fraud"
    elif st and int(st[0].get("v") or 0) >= 1:
        disp = "Follow-up — Customer Support referral"

    try:
        summary = call_model(
            system="You write a concise after-call wrap note for a UK home-insurance "
                   "claims handler. 2-3 sentences: what the customer wanted, what was "
                   "done, and any follow-up. Factual, no fluff.",
            user=f"Call transcript:\n{transcript[:4000]}\n\nWrite the wrap note.")
    except Exception as exc:
        summary = f"(summary unavailable: {str(exc)[:120]})"

    return {"summary": summary, "disposition": disp}


@app.get("/api/transcript/{call_id}")
def get_transcript(call_id: str, upto: int = 9999):
    """Rolling transcript with enrichment, revealed up to `upto` (US-A2)."""
    return query(f"""
        SELECT b.seq, b.speaker, b.text, b.duration_seconds, b.audio_file,
               e.sentiment, e.sentiment_score, e.intent, e.is_question,
               e.vulnerability_signal, e.vulnerability_reason,
               e.fraud_signal, e.fraud_reason
        FROM {tfqn('bronze', 'raw_utterances')} b
        LEFT JOIN {tfqn('silver', 'enriched_utterances')} e
               ON e.call_id = b.call_id AND e.seq = b.seq
        WHERE b.call_id = :cid AND b.seq <= :upto
        ORDER BY b.seq
    """, {"cid": call_id, "upto": upto})


@app.get("/api/cards/{call_id}")
def get_cards(call_id: str, upto: int = 9999):
    """NBA suggestion cards with their reasoning trace (US-C0/C2/E2)."""
    cards = query(f"""
        SELECT r.rec_id, r.utterance_seq, r.rec_type, r.action_text,
               r.source_doc, r.source_clause, r.confidence, r.trigger_intent,
               r.warning_flag, r.warning_reason, r.status,
               f.action AS feedback_action, f.rating AS feedback_rating
        FROM {tfqn('gold', 'recommendation_queue')} r
        LEFT JOIN {tfqn('gold', 'suggestion_feedback')} f ON f.rec_id = r.rec_id
        WHERE r.call_id = :cid AND r.utterance_seq <= :upto
        ORDER BY r.utterance_seq DESC, r.confidence DESC
    """, {"cid": call_id, "upto": upto})

    traces = query(f"""
        SELECT utterance_seq, trigger_intent, candidates, guardrails_fired,
               selected_rec_id, reasoning, latency_ms
        FROM {tfqn('gold', 'nba_decision_trace')}
        WHERE call_id = :cid AND utterance_seq <= :upto
        ORDER BY utterance_seq DESC
    """, {"cid": call_id, "upto": upto})
    by_seq = {}
    for t in traces:
        t["candidates"] = jparse(t.get("candidates"))
        t["guardrails_fired"] = jparse(t.get("guardrails_fired"))
        by_seq.setdefault(t["utterance_seq"], t)

    for c in cards:
        c["trace"] = by_seq.get(c["utterance_seq"])
    return cards


@app.get("/api/state/{call_id}")
def get_state(call_id: str, upto: int = 9999):
    """Live call state -- sentiment meter, risk flags, counters."""
    rows = query(f"""
        SELECT
          MAX(CASE WHEN vulnerability_signal THEN 1 ELSE 0 END) AS vuln,
          SUM(CASE WHEN fraud_signal THEN 1 ELSE 0 END) AS fraud_count,
          AVG(sentiment_score) AS avg_sentiment,
          COUNT(*) AS enriched_count,
          SUM(CASE WHEN is_question THEN 1 ELSE 0 END) AS question_count
        FROM {tfqn('silver', 'enriched_utterances')}
        WHERE call_id = :cid AND seq <= :upto
    """, {"cid": call_id, "upto": upto})
    s = rows[0] if rows else {}

    recent = query(f"""
        SELECT sentiment_score FROM {tfqn('silver', 'enriched_utterances')}
        WHERE call_id = :cid AND seq <= :upto AND speaker = 'customer'
        ORDER BY seq DESC LIMIT 5
    """, {"cid": call_id, "upto": upto})
    scores = [float(r["sentiment_score"]) for r in recent
              if r.get("sentiment_score") is not None]

    reasons = query(f"""
        SELECT DISTINCT vulnerability_reason, fraud_reason
        FROM {tfqn('silver', 'enriched_utterances')}
        WHERE call_id = :cid AND seq <= :upto
          AND (vulnerability_reason IS NOT NULL OR fraud_reason IS NOT NULL)
    """, {"cid": call_id, "upto": upto})

    return {
        "vulnerability_flag": bool(s.get("vuln")),
        "fraud_signal_count": int(s.get("fraud_count") or 0),
        "avg_sentiment": float(s["avg_sentiment"]) if s.get("avg_sentiment") is not None else 0.0,
        "current_sentiment": round(sum(scores) / len(scores), 3) if scores else 0.0,
        "question_count": int(s.get("question_count") or 0),
        "enriched_count": int(s.get("enriched_count") or 0),
        "vulnerability_reasons": [r["vulnerability_reason"] for r in reasons
                                  if r.get("vulnerability_reason")],
        "fraud_reasons": [r["fraud_reason"] for r in reasons if r.get("fraud_reason")],
    }


@app.post("/api/feedback")
def post_feedback(payload: dict):
    """Accept / dismiss / rate a card (US-E3/E4/E5)."""
    rec_id = payload.get("rec_id")
    action = payload.get("action")
    if not rec_id or action not in ("accepted", "dismissed"):
        raise HTTPException(400, "rec_id and action (accepted|dismissed) required")

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    execute(f"DELETE FROM {tfqn('gold', 'suggestion_feedback')} WHERE rec_id = :r",
            {"r": rec_id})
    execute(f"""
        INSERT INTO {tfqn('gold', 'suggestion_feedback')}
          (rec_id, call_id, operator_id, action, rating, note, ts)
        VALUES (:r, :c, :o, :a, :g, :n, :t)
    """, {
        "r": rec_id, "c": payload.get("call_id"),
        "o": payload.get("operator_id", "demo_operator"),
        "a": action, "g": payload.get("rating"),
        "n": payload.get("note"), "t": ts,
    })
    execute(f"""
        UPDATE {tfqn('gold', 'recommendation_queue')}
        SET status = :s WHERE rec_id = :r
    """, {"s": action, "r": rec_id})

    # Record the operator's decision against any warning that was shown --
    # this is the audit evidence the warning exists to produce (VUL 6.3).
    execute(f"""
        UPDATE {tfqn('gold', 'guardrail_audit')}
        SET operator_action = :a
        WHERE rec_id = :r AND operator_action = 'pending'
    """, {"a": action, "r": rec_id})

    return {"ok": True, "rec_id": rec_id, "action": action}


@app.post("/api/ask")
def ask(payload: dict):
    """Ask-the-assistant -- operator-initiated Q&A with citations (US-C5/E6)."""
    question = (payload.get("question") or "").strip()
    call_id = payload.get("call_id")
    customer_id = payload.get("customer_id")
    if not question:
        raise HTTPException(400, "question required")

    t0 = time.time()

    profile_txt = "no profile"
    if customer_id:
        rows = query(f"""
            SELECT name, policies FROM {tfqn('gold', 'c360_profile')}
            WHERE customer_id = :cid
        """, {"cid": customer_id})
        if rows:
            pols = jparse(rows[0].get("policies"))
            profile_txt = "; ".join(
                f"{p.get('policy_type')} {p.get('cover_level')}" for p in pols) or "none"

    # Retrieve clauses. Restricted to policy wordings so a handler question is
    # never answered out of an internal compliance playbook.
    docs = retrieve_clauses(question, k=3)
    if not docs:
        return {
            "answer": "I couldn't find a relevant policy clause for that.",
            "source_clause": None, "source_doc": None,
            "latency_ms": int((time.time() - t0) * 1000),
        }

    context = "\n\n---\n\n".join(d["content"][:900] for d in docs)
    try:
        answer = call_model(
            system="You answer UK home-insurance handlers' questions strictly from the "
                   "policy clauses given. Be precise, cite the clause id, never invent "
                   "cover, and never promise a settlement or premium outcome.",
            user=f"Handler's question: {question}\n\nCustomer cover: {profile_txt}\n\n"
                 f"Policy clauses:\n{context}\n\n"
                 f"Answer in 1-3 sentences, citing the clause.")
    except Exception as exc:
        return JSONResponse(status_code=200, content={
            "answer": f"Model call failed: {str(exc)[:200]}",
            "source_clause": docs[0]["clause_id"], "source_doc": docs[0]["doc_title"],
            "latency_ms": int((time.time() - t0) * 1000),
        })
    latency = int((time.time() - t0) * 1000)

    qid = f"Q-{uuid.uuid4().hex[:12]}"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        execute(f"""
            INSERT INTO {tfqn('gold', 'operator_queries')}
              (query_id, call_id, operator_id, question, answer, source_doc,
               source_clause, latency_ms, ts)
            VALUES (:q, :c, :o, :qu, :a, :sd, :sc, :l, :t)
        """, {
            "q": qid, "c": call_id, "o": payload.get("operator_id", "demo_operator"),
            "qu": question, "a": answer, "sd": docs[0]["doc_title"],
            "sc": docs[0]["clause_id"], "l": latency, "t": ts,
        })
    except Exception:
        pass  # logging failure must not break the answer

    return {
        "query_id": qid, "answer": answer,
        "source_doc": docs[0]["doc_title"], "source_clause": docs[0]["clause_id"],
        "latency_ms": latency,
    }


@app.get("/api/analytics")
def analytics():
    """Supervisor view -- suggestion effectiveness + guardrail audit (US-E5)."""
    effectiveness = query(f"""
        SELECT r.rec_type,
               COUNT(*) AS shown,
               SUM(CASE WHEN r.status = 'accepted' THEN 1 ELSE 0 END) AS accepted,
               SUM(CASE WHEN r.status = 'dismissed' THEN 1 ELSE 0 END) AS dismissed,
               SUM(CASE WHEN r.warning_flag THEN 1 ELSE 0 END) AS warned,
               ROUND(AVG(r.confidence), 3) AS avg_confidence
        FROM {tfqn('gold', 'recommendation_queue')} r
        GROUP BY r.rec_type ORDER BY shown DESC
    """)
    guardrails = query(f"""
        SELECT guardrail, COUNT(*) AS fired,
               SUM(CASE WHEN operator_action = 'dismissed' THEN 1 ELSE 0 END) AS then_dismissed,
               SUM(CASE WHEN operator_action = 'accepted' THEN 1 ELSE 0 END) AS then_accepted
        FROM {tfqn('gold', 'guardrail_audit')}
        GROUP BY guardrail ORDER BY fired DESC
    """)
    latency = query(f"""
        SELECT ROUND(AVG(latency_ms)) AS avg_ms,
               MAX(latency_ms) AS max_ms, COUNT(*) AS decisions
        FROM {tfqn('gold', 'nba_decision_trace')}
    """)
    by_call = query(f"""
        SELECT call_id, COUNT(*) AS cards,
               SUM(CASE WHEN warning_flag THEN 1 ELSE 0 END) AS warned
        FROM {tfqn('gold', 'recommendation_queue')}
        GROUP BY call_id ORDER BY call_id
    """)
    # CUJ5 additions -- the deck's Voice-Bot-MI tiles.
    # Call reason mix (customer-turn intents, excluding procedural).
    reason_mix = query(f"""
        SELECT intent AS reason, COUNT(*) AS n
        FROM {tfqn('silver', 'enriched_utterances')}
        WHERE speaker = 'customer'
          AND intent NOT IN ('other','smalltalk','operator_turn','identity_verification')
        GROUP BY intent ORDER BY n DESC
    """)
    # Per-call summary: volume, sentiment arc, risk signals, outcome.
    per_call = query(f"""
        SELECT e.call_id,
               COUNT(*) AS utterances,
               ROUND(AVG(e.sentiment_score), 2) AS avg_sentiment,
               ROUND(MIN(e.sentiment_score), 2) AS worst_sentiment,
               SUM(CASE WHEN e.is_question THEN 1 ELSE 0 END) AS questions,
               SUM(CASE WHEN e.vulnerability_signal THEN 1 ELSE 0 END) AS vuln,
               SUM(CASE WHEN e.fraud_signal THEN 1 ELSE 0 END) AS fraud
        FROM {tfqn('silver', 'enriched_utterances')} e
        GROUP BY e.call_id ORDER BY e.call_id
    """)
    # Outcomes written back (C3). Sparse until operators wrap calls.
    outcomes = query(f"""
        SELECT disposition, COUNT(*) AS n
        FROM {tfqn('gold', 'call_outcome')}
        GROUP BY disposition ORDER BY n DESC
    """)
    # Q&A effectiveness: how many customer questions produced a cited answer.
    qa = query(f"""
        SELECT
          (SELECT COUNT(*) FROM {tfqn('silver', 'enriched_utterances')}
             WHERE is_question = TRUE) AS questions_asked,
          (SELECT COUNT(*) FROM {tfqn('gold', 'recommendation_queue')}
             WHERE rec_type = 'resolution' AND source_clause IS NOT NULL) AS answered_cited
    """)
    return {"effectiveness": effectiveness, "guardrails": guardrails,
            "latency": latency[0] if latency else {}, "by_call": by_call,
            "reason_mix": reason_mix, "per_call": per_call,
            "outcomes": outcomes, "qa": qa[0] if qa else {}}


@app.get("/api/links")
def links():
    """External BI assets the console links out to (the real Lakeview dashboard)."""
    host = w().config.host.rstrip("/")
    dash_id = os.environ.get("DB_DASH_ID", "")
    return {
        "supervisor_dashboard":
            f"{host}/dashboardsv3/{dash_id}/published" if dash_id else "",
    }


@app.get("/api/architecture")
def architecture():
    """Deep-links from the architecture view to each component in the workspace.

    Every URL is built from the deployment's own host/catalog/env, so the diagram
    always points at the resources of the workspace it is running in. Optional
    resources (Genie, streaming job, Lakebase) link only when their id is set.
    """
    host = w().config.host.rstrip("/")

    def schema(layer):
        sch = SINGLE_SCHEMA or f"{SP}{layer}"
        return f"{host}/explore/data/{CATALOG}/{sch}"

    def table(layer, name):
        if SINGLE_SCHEMA:
            return f"{host}/explore/data/{CATALOG}/{SINGLE_SCHEMA}/{layer}_{name}"
        return f"{host}/explore/data/{CATALOG}/{SP}{layer}/{name}"

    def serving(ep):
        return f"{host}/ml/endpoints/{ep}"

    dash_id = os.environ.get("DB_DASH_ID", "")
    genie_id = os.environ.get("DB_GENIE_ID", "")
    job_id = os.environ.get("DB_STREAM_JOB_ID", "")
    app_name = os.environ.get("DB_APP_NAME", "callcentre-console")
    lakebase = os.environ.get("LAKEBASE_HOST", "")
    fast = os.environ.get("FAST_MODEL", "databricks-claude-haiku-4-5")
    smart = os.environ.get("SMART_MODEL", "databricks-claude-sonnet-5")

    return {
        "host": host,
        "catalog": CATALOG,
        "schema_prefix": SP,
        "urls": {
            # 1. Capture
            "bronze": schema("bronze"),
            "raw_utterances": table("bronze", "raw_utterances"),
            # 2. Enrichment
            "silver": schema("silver"),
            "enriched": table("silver", "enriched_utterances"),
            "model_fast": serving(fast),
            "model_smart": serving(smart),
            "ai_functions": table("gold", "ai_function_demo"),
            # 3. NBA + guardrails
            "nba_trace": table("gold", "nba_decision_trace"),
            "guardrail_audit": table("gold", "guardrail_audit"),
            "recommendation_queue": table("gold", "recommendation_queue"),
            # 4. Customer 360
            "c360": table("gold", "c360_profile"),
            "history": table("gold", "interaction_history"),
            # 5. Gold + serving
            "gold": schema("gold"),
            "lakebase": f"{host}/compute/database-instances" if lakebase else "",
            # 6. Console
            "app": f"{host}/apps/{app_name}",
            # 7. Analytics
            "dashboard": f"{host}/dashboardsv3/{dash_id}/published" if dash_id else "",
            "genie": f"{host}/genie/rooms/{genie_id}" if genie_id else "",
            # Foundation
            "catalog_root": f"{host}/explore/data/{CATALOG}",
            "vector_search": f"{host}/compute/vector-search",
            "serving_root": f"{host}/ml/endpoints",
            "streaming_job": f"{host}/jobs/{job_id}" if job_id else "",
        },
    }


@app.get("/api/ai-functions")
def ai_functions():
    """CUJ6 -- the SQL ai_* functions showcase (input -> function -> output)."""
    return query(f"""
        SELECT ord, label, function_name, purpose, input_text, output_text, sql
        FROM {tfqn('gold', 'ai_function_demo')} ORDER BY ord
    """)


@app.get("/api/compliance")
def compliance():
    """Compliance-Officer tab: vulnerability evidence with PII masked (ai_mask)."""
    kpi = query(f"SELECT * FROM {tfqn('gold', 'vp_compliance_kpi')}")
    evidence = query(f"""
        SELECT call_id, customer_masked, masked_text, reason
        FROM {tfqn('gold', 'compliance_evidence')} ORDER BY call_id, seq
    """)
    guardrails = query(f"""
        SELECT guardrail, COUNT(*) AS fired
        FROM {tfqn('gold', 'guardrail_audit')} GROUP BY guardrail ORDER BY fired DESC
    """)
    return {"kpi": kpi[0] if kpi else {}, "evidence": evidence, "guardrails": guardrails}


@app.get("/api/complaints")
def complaints():
    """Call-Centre-Manager tab: complaint flags with PII masked, plus ops KPIs."""
    kpi = query(f"SELECT * FROM {tfqn('gold', 'vp_manager_kpi')}")
    rows = query(f"""
        SELECT call_id, sentiment, masked_text, intent
        FROM {tfqn('gold', 'complaint_flags')} ORDER BY sentiment ASC LIMIT 50
    """)
    return {"kpi": kpi[0] if kpi else {}, "rows": rows}


# ---------------------------------------------------------------- static

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
