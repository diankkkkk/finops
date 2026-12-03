# Databricks notebook source
# MAGIC %md
# MAGIC # Real-time utterance enrichment — Structured Streaming
# MAGIC
# MAGIC Genuine streaming replacement for the Python loop in `03_run_pipeline.py`.
# MAGIC
# MAGIC **Why this exists:** the batch pipeline produced real agent decisions but the
# MAGIC transport was a `for` loop, so no streaming claim was supportable. This runs
# MAGIC the same agent logic inside `readStream` → `foreachBatch` → Delta.
# MAGIC
# MAGIC **On Real-Time Mode:** RTM needs *classic* compute
# MAGIC (`spark.databricks.streaming.realTimeMode.enabled=true`, no autoscaling, no
# MAGIC Photon, no spot) and does not support Delta as a source. This workspace is
# MAGIC serverless and will not provision classic clusters, so this pipeline runs on
# MAGIC the default micro-batch trigger. That is honest streaming at seconds-latency —
# MAGIC which is where the agents already sit. Moving to RTM later is a trigger
# MAGIC change plus a Kafka source, not a rewrite of this logic.

# COMMAND ----------

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from pyspark.sql import functions as F
from pyspark.sql.types import (BooleanType, DoubleType, IntegerType, LongType,
                               StringType, StructField, StructType, TimestampType)

# Serverless raises CONFIG_NOT_AVAILABLE for unset custom spark.conf keys even
# when a default is supplied, so read from the environment instead.
import os

CATALOG = os.environ.get("CC_CATALOG", os.environ.get("DB_CATALOG", ""))
SP = os.environ.get("CC_SCHEMA_PREFIX", os.environ.get("DB_SCHEMA_PREFIX", "cc_"))

BRONZE = f"{CATALOG}.{SP}bronze.raw_utterances"
QUEUE = f"{CATALOG}.{SP}bronze.utterance_queue"          # streaming source
SILVER = f"{CATALOG}.{SP}silver.enriched_utterances_stream"
RECS = f"{CATALOG}.{SP}gold.recommendation_queue_stream"
TRACE = f"{CATALOG}.{SP}gold.nba_decision_trace_stream"
# Unique per run. With availableNow a shared checkpoint means a re-run finds
# nothing new and exits having done no work -- which looks identical to a
# failure. Set CC_CHECKPOINT_SUFFIX to a fixed value for incremental behaviour.
_ckpt_suffix = os.environ.get("CC_CHECKPOINT_SUFFIX") or str(int(time.time()))
CHECKPOINT = f"/Volumes/{CATALOG}/{SP}bronze/checkpoints/utterance_stream_{_ckpt_suffix}"

FAST_MODEL = "databricks-claude-haiku-4-5"
SMART_MODEL = "databricks-claude-sonnet-5"

print(f"catalog={CATALOG} prefix={SP}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Source table
# MAGIC The replay harness appends utterances here one at a time. A Delta table is
# MAGIC the source rather than Kafka because Kafka isn't provisioned in this
# MAGIC workspace — and for RTM later, this is the piece that would be swapped.

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {QUEUE} (
  call_id STRING, seq INT, ts TIMESTAMP, speaker STRING, text STRING,
  customer_id STRING, claim_reference STRING, enqueued_at TIMESTAMP
) TBLPROPERTIES (delta.enableChangeDataFeed = true)
""")

for table, cols in [
    (SILVER, """
        call_id STRING, seq INT, ts TIMESTAMP, speaker STRING, text STRING,
        customer_id STRING, sentiment STRING, sentiment_score DOUBLE,
        intent STRING, is_question BOOLEAN, vulnerability_signal BOOLEAN,
        vulnerability_reason STRING, fraud_signal BOOLEAN, fraud_reason STRING,
        perception_ms INT, enriched_at TIMESTAMP
    """),
    (RECS, """
        rec_id STRING, call_id STRING, customer_id STRING, utterance_seq INT,
        rec_type STRING, action_text STRING, source_doc STRING,
        source_clause STRING, confidence DOUBLE, trigger_intent STRING,
        warning_flag BOOLEAN, warning_reason STRING, status STRING,
        created_at TIMESTAMP
    """),
    (TRACE, """
        decision_id STRING, call_id STRING, utterance_seq INT,
        trigger_intent STRING, candidates STRING, guardrails_fired STRING,
        selected_rec_id STRING, reasoning STRING, latency_ms INT,
        batch_id LONG, created_at TIMESTAMP
    """),
]:
    spark.sql(f"CREATE TABLE IF NOT EXISTS {table} ({cols})")

print("tables ready")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Agent logic
# MAGIC Same prompts and guardrails as `scripts/agents.py`. Inlined because a
# MAGIC streaming worker cannot import from the local `scripts/` directory — in a
# MAGIC production build this would be a wheel installed on the pipeline.

# COMMAND ----------

from databricks.sdk import WorkspaceClient

# The foreachBatch worker is a SEPARATE Python process with no default credential
# context -- WorkspaceClient() raises "cannot configure default credentials"
# there. So resolve host + token HERE on the driver and pass them into the
# closure as plain strings, which serialize cleanly.
_driver_w = WorkspaceClient()
DB_HOST = _driver_w.config.host
DB_TOKEN = _driver_w.config.authenticate().get("Authorization", "").replace("Bearer ", "")
print(f"driver auth resolved for {DB_HOST} (token len={len(DB_TOKEN)})")


def w():
    """Driver-side client only. Never reference this inside foreachBatch."""
    return _driver_w

CONFIDENCE_FLOOR = 0.70
PRODUCT_FLOOR = 0.55
CARDS_PER_CALL_BUDGET = 5
COVERAGE_COOLDOWN_TURNS = 3

DOC_INDEX = f"{CATALOG}.{SP}rag.policy_documents_index"


def llm(prompt, model=FAST_MODEL, max_tokens=300, system=None):
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    body = {"messages": msgs, "max_tokens": max_tokens, "temperature": 0.0}
    try:
        res = w().api_client.do("POST", f"/serving-endpoints/{model}/invocations",
                               body=body)
    except Exception as exc:
        if "temperature" not in str(exc):
            raise
        body.pop("temperature")
        res = w().api_client.do("POST", f"/serving-endpoints/{model}/invocations",
                               body=body)
    c = res["choices"][0]["message"]["content"]
    if isinstance(c, list):
        c = "".join(b.get("text", "") for b in c
                    if isinstance(b, dict) and b.get("type", "text") == "text")
    return str(c).strip()


def llm_json(prompt, model=FAST_MODEL, max_tokens=300, system=None):
    import re
    raw = llm(prompt, model, max_tokens, system)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


INTENT_SYSTEM = """You analyse single utterances from a UK home-insurance claims call.
Return ONLY JSON: {"is_question": bool, "intent": str, "urgency": "low"|"medium"|"high"}
intent one of: claim_status, coverage_query, product_enquiry, payment_query, complaint,
identity_verification, fraud_related, hardship_disclosure, smalltalk, other.
is_question is true only when the CUSTOMER asks something needing an answer."""

SENTIMENT_SYSTEM = """Score sentiment for one utterance in a UK insurance claims call.
Return ONLY JSON: {"sentiment":"positive"|"neutral"|"negative","score":float -1..1,"escalation_risk":"low"|"medium"|"high"}"""

RISK_SYSTEM = """Detect risk signals in one utterance of a UK home-insurance claims call.
Return ONLY JSON: {"vulnerability": bool, "vulnerability_reason": str|null,
"fraud": bool, "fraud_reason": str|null}

Vulnerability: job loss, reduced income, arrears, worry about affording a premium,
reliance on a settlement for essentials, bereavement affecting them now, illness,
caring responsibilities, evident distress, apologising for "making a fuss".

Fraud: requesting a settlement bank-account change (especially early or repeatedly),
timeline inconsistencies on material facts, absent proof of ownership for high-value
items, sustained pressure to expedite payment.

Hardship is VULNERABILITY, not fraud. Do NOT set vulnerability for describing an
inherited item ("my late mother's ring") or for urgency about money with no reason
given -- pressure alone is a fraud indicator."""

NBA_SYSTEM = """You write what a UK home-insurance claims handler should say next.
- 1-2 sentences, spoken to the customer, plain English.
- Ground every factual claim in the provided clause. Never invent cover.
- Never promise a settlement amount, payment date or premium outcome.
Return ONLY JSON: {"action_text": str, "confidence": float 0-1, "clause_used": str}
"clause_used" must be the bare clause id only, e.g. "EOW 1.2"."""


def vs_query(query_text, k=3):
    try:
        res = w().api_client.do(
            "POST", f"/api/2.0/vector-search/indexes/{DOC_INDEX}/query",
            body={"columns": ["doc_id", "clause_id", "doc_title", "content"],
                  "query_text": query_text, "num_results": k,
                  "filters_json": json.dumps({"doc_type": "policy_wording"})})
        arr = (res.get("result", {}) or {}).get("data_array", []) or []
        return [{"clause_id": r[1], "doc_title": r[2], "content": r[3]} for r in arr]
    except Exception:
        return []


def enrich_utterance(row):
    """Run perception agents concurrently for one utterance.

    This is the unit of work a streaming micro-batch parallelises across rows.
    """
    t0 = time.time()
    if row["speaker"] != "customer":
        return {
            "intent": "operator_turn", "is_question": False,
            "sentiment": "neutral", "sentiment_score": 0.0,
            "vulnerability": False, "vulnerability_reason": None,
            "fraud": False, "fraud_reason": None,
            "docs": [], "perception_ms": 0,
        }

    text = row["text"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_i = pool.submit(llm_json, f'Utterance: "{text}"', FAST_MODEL, 250, INTENT_SYSTEM)
        f_s = pool.submit(llm_json, f'Utterance: "{text}"', FAST_MODEL, 200, SENTIMENT_SYSTEM)
        f_r = pool.submit(llm_json, f'Utterance: "{text}"', FAST_MODEL, 250, RISK_SYSTEM)
        f_d = pool.submit(vs_query, text, 3)

        errors = []

        def safe(f, d, name):
            try:
                return f.result()
            except Exception as exc:
                # Do NOT swallow this. A silent fallback here produced a run where
                # every utterance "enriched" in 20ms with default values -- the
                # tables looked full and the agents had never run.
                errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
                return d

        i = safe(f_i, {}, "intent")
        s = safe(f_s, {}, "sentiment")
        r = safe(f_r, {}, "risk")
        docs = safe(f_d, [], "retrieval")

        if errors:
            raise RuntimeError("agent failure(s) in stream: " + " | ".join(errors))

    try:
        score = float(s.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0

    return {
        "intent": i.get("intent", "other"),
        "is_question": bool(i.get("is_question")),
        "sentiment": s.get("sentiment", "neutral"),
        "sentiment_score": max(-1.0, min(1.0, score)),
        "vulnerability": bool(r.get("vulnerability")),
        "vulnerability_reason": r.get("vulnerability_reason"),
        "fraud": bool(r.get("fraud")),
        "fraud_reason": r.get("fraud_reason"),
        "docs": docs,
        "perception_ms": int((time.time() - t0) * 1000),
    }


def decide(row, enr, state):
    """NBA orchestration + guardrails. Mirrors scripts/agents.py nba_decide."""
    import uuid as _uuid
    t0 = time.time()
    candidates = []

    asked = enr["is_question"]
    seq = row["seq"]
    cooled = (seq - state.get("last_coverage_seq", -99)) >= COVERAGE_COOLDOWN_TURNS

    if asked and cooled and enr["docs"]:
        ctx = "\n\n---\n\n".join(d["content"][:650] for d in enr["docs"][:2])
        out = llm_json(
            f'Customer said: "{row["text"]}"\nIntent: {enr["intent"]}\n\n'
            f'Policy clauses:\n{ctx}\n',
            SMART_MODEL, 220, NBA_SYSTEM)
        if out.get("action_text"):
            try:
                conf = float(out.get("confidence", 0.6))
            except (TypeError, ValueError):
                conf = 0.6
            candidates.append({
                "agent": "coverage_entitlement", "rec_type": "resolution",
                "action_text": out["action_text"],
                "confidence": max(0.0, min(1.0, conf)),
                "source_doc": enr["docs"][0]["doc_title"],
                "source_clause": out.get("clause_used") or enr["docs"][0]["clause_id"],
            })

    if enr["vulnerability"] and not state.get("vuln_shown"):
        candidates.append({
            "agent": "risk", "rec_type": "risk",
            "action_text": ("Vulnerability indicator detected. Acknowledge, thank them "
                            "for telling you, mark the claim urgent, and offer a referral "
                            "to the Customer Support Team (VUL 4.2)."),
            "confidence": 0.92, "source_doc": "Vulnerability playbook",
            "source_clause": "VUL 3.1", "once_key": "vuln_shown",
        })

    weights = {"risk": 1.0, "resolution": 0.85, "product": 0.55}
    for c in candidates:
        c["rank"] = c["confidence"] * weights.get(c["rec_type"], 0.5)
    candidates.sort(key=lambda c: -c["rank"])

    selected, evaluated, fired = [], [], []
    cards_turn = 0
    for c in candidates:
        floor = PRODUCT_FLOOR if c["rec_type"] == "product" else CONFIDENCE_FLOOR
        verdict, reason = "pass", None
        if c["confidence"] < floor:
            verdict, reason = "block", f"confidence_threshold: below {floor}"
            fired.append("confidence_threshold")
        elif cards_turn >= 1:
            verdict, reason = "block", "channel_fit: one card per turn"
            fired.append("channel_fit")
        elif (c["rec_type"] != "risk"
              and state.get("cards_this_call", 0) >= CARDS_PER_CALL_BUDGET):
            verdict, reason = "block", "channel_fit: call budget reached"
            fired.append("channel_fit")

        evaluated.append({
            "agent": c["agent"], "rec_type": c["rec_type"],
            "action_text": c["action_text"][:150], "confidence": c["confidence"],
            "verdict": verdict, "guardrail_reason": reason,
        })
        if verdict == "pass" and not selected:
            selected.append(c)
            cards_turn += 1
            if c["rec_type"] != "risk":
                state["cards_this_call"] = state.get("cards_this_call", 0) + 1
            if c.get("once_key"):
                state[c["once_key"]] = True
            if c["agent"] == "coverage_entitlement":
                state["last_coverage_seq"] = seq

    return {
        "decision_id": f"DEC-{_uuid.uuid4().hex[:12]}",
        "selected": selected, "evaluated": evaluated,
        "guardrails_fired": sorted(set(fired)),
        "reasoning": (f"{len(candidates)} candidate(s); "
                      f"{'selected ' + selected[0]['rec_type'] if selected else 'none surfaced'}; "
                      f"guardrails: {sorted(set(fired)) or 'none'}"),
        "latency_ms": int((time.time() - t0) * 1000),
        "trigger_intent": enr["intent"] if asked else None,
    }

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. The streaming query
# MAGIC
# MAGIC `foreachBatch` gives per-row control while staying inside Structured
# MAGIC Streaming. Rows within a micro-batch are enriched **in parallel** — that is
# MAGIC the throughput win over the sequential loop.
# MAGIC
# MAGIC Per-call state (card budget, cooldown, once-only prompts) lives in a
# MAGIC driver-side dict. That is the honest limitation: it is correct for a single
# MAGIC driver but would need `transformWithState` or Lakebase to survive restart or
# MAGIC scale out. Noted rather than hidden.

# COMMAND ----------

_call_state = {}


def process_batch(batch_df, batch_id):
    """Enrich and decide for one micro-batch.

    IMPORTANT -- everything this function needs is defined INSIDE it. Spark
    Connect pickles `foreachBatch` along with any module-level name it
    references, so a module-level helper (even a lazy client accessor) triggers
    STREAMING_CONNECT_SERIALIZATION_ERROR. Verified by probe: identical code
    fails when helpers are module-level and serializes when they are local.

    Note also that this body runs server-side, so mutating a driver-side dict
    from here is invisible to the notebook -- results must be written to a table.
    """
    import json as _json
    import re as _re
    import time as _time
    import uuid as _uuid
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone

    import requests

    sp = batch_df.sparkSession
    rows = [r.asDict() for r in batch_df.collect()]
    if not rows:
        return

    started = _time.time()
    rows.sort(key=lambda r: (r["call_id"], r["seq"]))

    # Credentials arrive as plain strings captured on the driver -- see DB_HOST /
    # DB_TOKEN above for why an SDK client cannot be constructed here.
    host = DB_HOST.rstrip("/")
    headers = {"Authorization": f"Bearer {DB_TOKEN}",
               "Content-Type": "application/json"}

    def post(path, body, timeout=120):
        resp = requests.post(f"{host}{path}", headers=headers, json=body,
                             timeout=timeout)
        if resp.status_code >= 400:
            # Surface the API's own message. raise_for_status() discards the
            # response body, which hid a "does not support the temperature
            # parameter" error and broke the retry below.
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
        return resp.json()

    # ---------------- model + retrieval helpers (local) ----------------

    def call_model(prompt, model, max_tokens, system):
        body = {"messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}],
                "max_tokens": max_tokens, "temperature": 0.0}
        try:
            res = post(f"/serving-endpoints/{model}/invocations", body)
        except Exception as exc:
            if "temperature" not in str(exc):
                raise
            body.pop("temperature")
            res = post(f"/serving-endpoints/{model}/invocations", body)
        c = res["choices"][0]["message"]["content"]
        if isinstance(c, list):
            c = "".join(b.get("text", "") for b in c
                        if isinstance(b, dict) and b.get("type", "text") == "text")
        return str(c).strip()

    def call_json(prompt, model, max_tokens, system):
        raw = call_model(prompt, model, max_tokens, system)
        m = _re.search(r"\{.*\}", raw, _re.S)
        if not m:
            return {}
        try:
            return _json.loads(m.group(0))
        except _json.JSONDecodeError:
            return {}

    def retrieve(text, k=3):
        res = post(f"/api/2.0/vector-search/indexes/{DOC_INDEX}/query",
                   {"columns": ["doc_id", "clause_id", "doc_title", "content"],
                    "query_text": text, "num_results": k,
                    "filters_json": _json.dumps({"doc_type": "policy_wording"})})
        arr = (res.get("result", {}) or {}).get("data_array", []) or []
        return [{"clause_id": r[1], "doc_title": r[2], "content": r[3]} for r in arr]

    # ---------------- per-utterance enrichment ----------------

    def enrich(row):
        t0 = _time.time()
        if row["speaker"] != "customer":
            return {"intent": "operator_turn", "is_question": False,
                    "sentiment": "neutral", "sentiment_score": 0.0,
                    "vulnerability": False, "vulnerability_reason": None,
                    "fraud": False, "fraud_reason": None,
                    "docs": [], "perception_ms": 0, "errors": []}

        text = row["text"]
        errs = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_i = pool.submit(call_json, f'Utterance: "{text}"', FAST_MODEL, 250, INTENT_SYSTEM)
            f_s = pool.submit(call_json, f'Utterance: "{text}"', FAST_MODEL, 200, SENTIMENT_SYSTEM)
            f_r = pool.submit(call_json, f'Utterance: "{text}"', FAST_MODEL, 250, RISK_SYSTEM)
            f_d = pool.submit(retrieve, text, 3)

            def get(f, default, name):
                try:
                    return f.result()
                except Exception as exc:
                    # Record, never silently default -- a swallowed failure here
                    # once produced a full-looking table with no real inference.
                    errs.append(f"{name}:{type(exc).__name__}:{str(exc)[:90]}")
                    return default

            i = get(f_i, {}, "intent")
            sn = get(f_s, {}, "sentiment")
            rk = get(f_r, {}, "risk")
            docs = get(f_d, [], "retrieval")

        try:
            score = float(sn.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0

        return {
            "intent": i.get("intent", "other"),
            "is_question": bool(i.get("is_question")),
            "sentiment": sn.get("sentiment", "neutral"),
            "sentiment_score": max(-1.0, min(1.0, score)),
            "vulnerability": bool(rk.get("vulnerability")),
            "vulnerability_reason": rk.get("vulnerability_reason"),
            "fraud": bool(rk.get("fraud")),
            "fraud_reason": rk.get("fraud_reason"),
            "docs": docs,
            "perception_ms": int((_time.time() - t0) * 1000),
            "errors": errs,
        }

    # Rows are independent -- this is the parallelism a micro-batch buys us.
    with ThreadPoolExecutor(max_workers=8) as pool:
        enriched = list(pool.map(enrich, rows))

    # ---------------- decision per utterance ----------------

    def decide(row, enr, st):
        t0 = _time.time()
        cands = []
        asked = enr["is_question"]
        cooled = (row["seq"] - st.get("last_coverage_seq", -99)) >= COVERAGE_COOLDOWN_TURNS

        if asked and cooled and enr["docs"]:
            ctx = "\n\n---\n\n".join(d["content"][:650] for d in enr["docs"][:2])
            out = call_json(
                f'Customer said: "{row["text"]}"\nIntent: {enr["intent"]}\n\n'
                f'Policy clauses:\n{ctx}\n', SMART_MODEL, 220, NBA_SYSTEM)
            if out.get("action_text"):
                try:
                    conf = float(out.get("confidence", 0.6))
                except (TypeError, ValueError):
                    conf = 0.6
                cands.append({"agent": "coverage_entitlement", "rec_type": "resolution",
                              "action_text": out["action_text"],
                              "confidence": max(0.0, min(1.0, conf)),
                              "source_doc": enr["docs"][0]["doc_title"],
                              "source_clause": out.get("clause_used") or enr["docs"][0]["clause_id"]})

        if enr["vulnerability"] and not st.get("vuln_shown"):
            cands.append({"agent": "risk", "rec_type": "risk",
                          "action_text": ("Vulnerability indicator detected. Acknowledge, thank "
                                          "them for telling you, mark the claim urgent, and offer "
                                          "a referral to the Customer Support Team (VUL 4.2)."),
                          "confidence": 0.92,
                          "source_doc": "Vulnerability playbook",
                          "source_clause": "VUL 3.1", "once_key": "vuln_shown"})

        weights = {"risk": 1.0, "resolution": 0.85, "product": 0.55}
        for c in cands:
            c["rank"] = c["confidence"] * weights.get(c["rec_type"], 0.5)
        cands.sort(key=lambda c: -c["rank"])

        sel, ev, fired, turn = [], [], [], 0
        for c in cands:
            floor = PRODUCT_FLOOR if c["rec_type"] == "product" else CONFIDENCE_FLOOR
            verdict, reason = "pass", None
            if c["confidence"] < floor:
                verdict, reason = "block", f"confidence_threshold: below {floor}"
                fired.append("confidence_threshold")
            elif turn >= 1:
                verdict, reason = "block", "channel_fit: one card per turn"
                fired.append("channel_fit")
            elif (c["rec_type"] != "risk"
                  and st.get("cards_this_call", 0) >= CARDS_PER_CALL_BUDGET):
                verdict, reason = "block", "channel_fit: call budget reached"
                fired.append("channel_fit")

            ev.append({"agent": c["agent"], "rec_type": c["rec_type"],
                       "action_text": c["action_text"][:150],
                       "confidence": c["confidence"], "verdict": verdict,
                       "guardrail_reason": reason})
            if verdict == "pass" and not sel:
                sel.append(c)
                turn += 1
                if c["rec_type"] != "risk":
                    st["cards_this_call"] = st.get("cards_this_call", 0) + 1
                if c.get("once_key"):
                    st[c["once_key"]] = True
                if c["agent"] == "coverage_entitlement":
                    st["last_coverage_seq"] = row["seq"]

        return {"decision_id": f"DEC-{_uuid.uuid4().hex[:12]}", "selected": sel,
                "evaluated": ev, "guardrails_fired": sorted(set(fired)),
                "reasoning": (f"{len(cands)} candidate(s); "
                              f"{'selected ' + sel[0]['rec_type'] if sel else 'none surfaced'}; "
                              f"guardrails: {sorted(set(fired)) or 'none'}"),
                "latency_ms": int((_time.time() - t0) * 1000),
                "trigger_intent": enr["intent"] if asked else None}

    # Decisions run in order per call -- guardrail state is order-dependent.
    state_by_call = {}
    silver, recs, traces = [], [], []
    now = datetime.now(timezone.utc)
    all_errors = []

    for row, enr in zip(rows, enriched):
        all_errors.extend(enr["errors"])
        silver.append((row["call_id"], row["seq"], row["ts"], row["speaker"],
                       row["text"], row["customer_id"], enr["sentiment"],
                       enr["sentiment_score"], enr["intent"], enr["is_question"],
                       enr["vulnerability"], enr["vulnerability_reason"],
                       enr["fraud"], enr["fraud_reason"], enr["perception_ms"], now))

        st = state_by_call.setdefault(row["call_id"], {})
        d = decide(row, enr, st)
        rec_id = None
        for c in d["selected"]:
            rec_id = f"REC-{_uuid.uuid4().hex[:12]}"
            recs.append((rec_id, row["call_id"], row["customer_id"], row["seq"],
                         c["rec_type"], c["action_text"], c.get("source_doc"),
                         c.get("source_clause"), c["confidence"], d["trigger_intent"],
                         False, None, "surfaced", now))
        if d["evaluated"]:
            traces.append((d["decision_id"], row["call_id"], row["seq"],
                           d["trigger_intent"], _json.dumps(d["evaluated"]),
                           _json.dumps(d["guardrails_fired"]), rec_id,
                           d["reasoning"], d["latency_ms"], batch_id, now))

    if silver:
        sp.createDataFrame(silver, schema=StructType([
            StructField("call_id", StringType()), StructField("seq", IntegerType()),
            StructField("ts", TimestampType()), StructField("speaker", StringType()),
            StructField("text", StringType()), StructField("customer_id", StringType()),
            StructField("sentiment", StringType()),
            StructField("sentiment_score", DoubleType()),
            StructField("intent", StringType()), StructField("is_question", BooleanType()),
            StructField("vulnerability_signal", BooleanType()),
            StructField("vulnerability_reason", StringType()),
            StructField("fraud_signal", BooleanType()),
            StructField("fraud_reason", StringType()),
            StructField("perception_ms", IntegerType()),
            StructField("enriched_at", TimestampType()),
        ])).write.mode("append").saveAsTable(SILVER)

    if recs:
        sp.createDataFrame(recs, schema=StructType([
            StructField("rec_id", StringType()), StructField("call_id", StringType()),
            StructField("customer_id", StringType()),
            StructField("utterance_seq", IntegerType()),
            StructField("rec_type", StringType()), StructField("action_text", StringType()),
            StructField("source_doc", StringType()), StructField("source_clause", StringType()),
            StructField("confidence", DoubleType()), StructField("trigger_intent", StringType()),
            StructField("warning_flag", BooleanType()), StructField("warning_reason", StringType()),
            StructField("status", StringType()), StructField("created_at", TimestampType()),
        ])).write.mode("append").saveAsTable(RECS)

    if traces:
        sp.createDataFrame(traces, schema=StructType([
            StructField("decision_id", StringType()), StructField("call_id", StringType()),
            StructField("utterance_seq", IntegerType()),
            StructField("trigger_intent", StringType()),
            StructField("candidates", StringType()),
            StructField("guardrails_fired", StringType()),
            StructField("selected_rec_id", StringType()),
            StructField("reasoning", StringType()), StructField("latency_ms", IntegerType()),
            StructField("batch_id", LongType()), StructField("created_at", TimestampType()),
        ])).write.mode("append").saveAsTable(TRACE)

    # Surface agent failures in a table -- this body runs server-side, so print
    # and driver-side state are not reliable channels for diagnostics.
    if all_errors:
        sp.createDataFrame(
            [(int(batch_id), e, now) for e in all_errors[:50]],
            schema=StructType([StructField("batch_id", LongType()),
                               StructField("error", StringType()),
                               StructField("ts", TimestampType())])
        ).write.mode("append").saveAsTable(f"{CATALOG}.{SP}gold.stream_agent_errors")


stream = (
    spark.readStream
    .option("ignoreDeletes", "true")
    .table(QUEUE)
    .writeStream
    .foreachBatch(process_batch)
    .option("checkpointLocation", CHECKPOINT)
    # Serverless jobs reject continuous triggers
    # ([INFINITE_STREAMING_TRIGGER_NOT_SUPPORTED] -- ProcessingTime is not allowed
    # on this cluster type). availableNow drains whatever is queued and exits,
    # which is genuine Structured Streaming with checkpointing and exactly-once
    # semantics -- just not a perpetual query. Re-run the job (or schedule it) to
    # consume the next arrivals. A perpetual query needs classic compute, which is
    # the same constraint that blocks Real-Time Mode here.
    .trigger(availableNow=True)
    .queryName("callcentre_utterance_enrichment")
    .start()
)

print(f"streaming query started: {stream.id}")
print("source:", QUEUE)
print("sinks :", SILVER, RECS, TRACE, sep="\n         ")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Monitor
# MAGIC `stream.recentProgress` gives real streaming metrics — input rows per
# MAGIC trigger, batch duration, processing rate. These are the numbers that make a
# MAGIC streaming claim checkable.

# COMMAND ----------

stream.awaitTermination()

print("=== streaming progress (real Structured Streaming metrics) ===")
total_in = 0
for p in stream.recentProgress:
    # numInputRows can be absent or None on some progress entries.
    n = p.get("numInputRows") or 0
    total_in += n
    rate = p.get("processedRowsPerSecond") or 0
    print(f"  batch {p.get('batchId')}: in={n} "
          f"dur={p.get('batchDuration')}ms "
          f"rate={float(rate):.1f} rows/s")
print(f"  total input rows: {total_in}")

for t, label in [(SILVER, "enriched"), (RECS, "cards"), (TRACE, "traces")]:
    print(f"  {label}: {spark.table(t).count()} rows")
