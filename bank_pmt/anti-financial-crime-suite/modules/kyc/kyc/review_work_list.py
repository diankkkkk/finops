"""The reviewer's work list, in Lakebase — the fast read path over what Unity Catalog governs.

A reviewer pages a queue, opens a case and files a decision within seconds. Those reads are operational,
not analytical, and the PRD names Lakebase for exactly this (§16, case management: sub-second queries) —
against the SQL warehouse each one costs seconds, which is the difference between a work list and a report.

**This table is a CACHE, never a system of record.** Every row restates facts that live in
``gold.cdd_records``; the governed verdict and the human's disposition are written to Unity Catalog and
stay there. That ordering is what makes the cache safe: it can be dropped and rebuilt from the catalog at
any time (:func:`rebuild_from_catalog`), and a reviewer acting on a stale row still writes their decision
through the governed writer, which re-reads the verdict before recording anything.

Consequences of that choice, stated because they are the reason it is safe rather than fast-and-loose:

  * **A case missing from the queue is not a case that disappeared.** `verify.py` asserts every undecided
    verdict is queued, so the gap is loud rather than silent.
  * **A stale row cannot cause a wrong decision.** ``write_disposition_live`` reads the verdict from the
    catalog and applies the statutory rule there; the queue only decides what a reviewer SEES.
  * **The snapshot records what was shown.** Denormalised into the row so the list renders with no joins,
    and because "what did the reviewer have in front of them" is itself worth keeping.
"""
from __future__ import annotations

from agent_framework.schema import fq

import json
import logging

logger = logging.getLogger(__name__)

# Verdicts that put a case in front of a person. A `clear` that straight-through processed was never routed
# to anybody, which is what STP means.
REVIEWABLE_VERDICTS = ("review", "fail")

# The table itself, defined HERE because every column of it is compliance vocabulary — a verdict id, a CDD
# depth, a segment lane. The framework runs the statement (:func:`agent_framework.db.ensure_schema`, one
# creator for this database and one insufficient-privilege path), but a use case with no verdicts has no use
# for the columns, and a shared library carrying them hands the next use case a table it cannot drop.
QUEUE_DDL = """
-- The human review queue: one row per verdict a person must act on.
--
-- OPERATIONAL state, so it is born here rather than synced from Delta. A reviewer pages this queue, opens
-- a case and files a decision within seconds, which is what Lakebase is for (PRD §16: sub-second queries
-- for case management); the same reads against the warehouse take seconds each. The GOVERNED record of
-- what was decided still goes to Unity Catalog — gold.cdd_dispositions, append-only and FK-validated —
-- so this table is a work list, never the system of record for a compliance decision.
--
-- `case_snapshot` holds the facts the queue list shows (verdict, lane, tier, gate reasons) as they stood
-- when the case was queued. Denormalised on purpose: the list must render without joining seven governed
-- tables per row, and the snapshot is what the reviewer was SHOWN, which is itself worth recording. The
-- authoritative pack is always re-read from Unity Catalog when a case is opened.
CREATE TABLE IF NOT EXISTS review_queue (
    cdd_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    -- the machine's verdict as queued, and the lane whose rules the case was reviewed under
    cdd_decision TEXT NOT NULL,
    segment TEXT,
    cdd_type TEXT,
    -- 'pending' until a disposition concludes it, then 'resolved'. A reroute leaves it pending: the case
    -- changed hands, nobody concluded anything.
    --
    -- 'superseded' is the third: a later verdict for the same customer has replaced this one. That happens
    -- whenever a reviewer sends a case back for more work — the request concludes nothing, so the verdict
    -- correctly stays undecided, and the re-review then writes a FRESH verdict. Both are real rows in the
    -- governed record and both are legitimately undecided, so without this the reviewer's queue offers two
    -- competing entries for one customer and the older one can never be closed.
    status TEXT NOT NULL DEFAULT 'pending',
    -- where the gate sent it (a queue name — machine routing), NOT who signed it off
    routed_to TEXT,
    case_snapshot JSONB,
    -- The full case pack, cached. A pack is assembled from eight Unity Catalog tables on the SQL warehouse,
    -- whose per-query floor makes opening a case ~2s even with the reads issued concurrently — and the facts
    -- in it are SETTLED (screens that ran, a document that was parsed, a tier that was scored do not change
    -- while the case waits). Kept in its own column rather than inside case_snapshot: the two are written by
    -- different events, and sharing one column means a queue refresh silently discards every cached pack.
    -- NULL means "not cached" — the reader falls back to Unity Catalog, which is always authoritative.
    case_pack JSONB,
    -- The LangGraph thread this case's human-review step is suspended on, so a reviewer's decision reaches the
    -- graph that is actually waiting for it. STORED rather than derived: the thread is named after the session
    -- the review traced under — MLflow derives a trace's session from the thread id, which is what puts the
    -- diligence, the pause and the human decision in ONE session — and that id is knowable only to the run
    -- that opened the pause. A reader rebuilding it from a naming convention would silently miss every case
    -- whose convention differed.
    -- NULL for a case decided before the pause existed, or one whose pause could not be opened: the resume
    -- then finds nothing suspended and says so, rather than resuming some other thread.
    review_thread_id TEXT,
    -- WHICH graph is suspended on that thread, by the name it is registered under. A thread can only be
    -- resumed by the graph that suspended it, and the two graphs here are genuinely different agents: a
    -- cohort-reviewed case is waiting inside the headless graph, a walk-in inside the conversational one.
    -- Recorded rather than inferred, because the alternative is a guess — and a resume handed to the wrong
    -- graph delivers a reviewer's decision to an agent the case was never about.
    -- NULL means the service's default graph, which is what a walk-in suspends in.
    review_graph TEXT,
    -- who concluded it and when; mirrors gold.cdd_dispositions, which stays the record of account
    signed_off_by TEXT,
    queued_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

-- the queue's only hot query: pending cases, oldest waiting first
CREATE INDEX IF NOT EXISTS idx_review_queue_status ON review_queue(status, queued_at);
CREATE INDEX IF NOT EXISTS idx_review_queue_customer ON review_queue(customer_id);

-- CREATE TABLE IF NOT EXISTS silently ignores an EXISTING table, so a column added above never reaches a
-- deployment that already ran. Columns added after the first release are therefore ALSO stated as additive
-- ALTERs: a no-op on a fresh table, and the only thing that reaches a live one.
ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS case_pack JSONB;
ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS review_thread_id TEXT;
ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS review_graph TEXT;
"""

# What QUEUE_DDL must leave behind, so a deployment whose role could not create it fails at STARTUP naming
# the table, rather than later on a read where the reason is no longer obvious.
QUEUE_TABLES = frozenset({"review_queue"})


async def enqueue(*, cdd_id: str, customer_id: str, cdd_decision: str, segment: str | None = None,
                  cdd_type: str | None = None, routed_to: str | None = None,
                  snapshot: dict | None = None) -> bool:
    """Put one verdict on the work list. Returns whether it was queued.

    Idempotent on ``cdd_id``: re-running the review of a customer produces a new verdict with a new id, so a
    conflict means this exact verdict is already queued and the row is refreshed rather than duplicated.

    A verdict nobody needs to act on is not queued — that is not an error, it is what straight-through
    processing means, so the caller is told ``False`` rather than raised at.

    A newer verdict SUPERSEDES the customer's older waiting ones. That is the shape a send-back produces: a
    reviewer asking for more work concludes nothing, so the verdict they acted on correctly stays undecided,
    and the re-review then records a fresh one. Both are genuine rows in the governed record, so nothing here
    resolves the old one — only a disposition does that — but it stops competing for a reviewer's attention,
    because two entries for one customer is the state in which the wrong one gets worked.
    """
    if cdd_decision not in REVIEWABLE_VERDICTS:
        return False
    if not (cdd_id and customer_id):
        raise ValueError("enqueue: cdd_id and customer_id required — a work item must name its case")

    from agent_framework.db import get_conn

    async with get_conn() as conn:
        await conn.execute(
            """INSERT INTO review_queue
                   (cdd_id, customer_id, cdd_decision, segment, cdd_type, routed_to, case_snapshot,
                    status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
               ON CONFLICT (cdd_id) DO UPDATE
                  SET cdd_decision = EXCLUDED.cdd_decision,
                      segment      = EXCLUDED.segment,
                      cdd_type     = EXCLUDED.cdd_type,
                      routed_to    = EXCLUDED.routed_to,
                      case_snapshot = EXCLUDED.case_snapshot""",
            (cdd_id, customer_id, cdd_decision, segment, cdd_type, routed_to,
             json.dumps(snapshot or {})))
        # Ordered by cdd_id, which is a ULID and therefore sorts by the time it was minted — so which verdict
        # is the later one is a fact read off the ids, never an assumption about insert order or clock skew
        # between the writers. Only 'pending' rows move: a resolved case is history and stays resolved.
        await conn.execute(
            """UPDATE review_queue
                  SET status = 'superseded'
                WHERE customer_id = %s AND status = 'pending' AND cdd_id < %s""",
            (customer_id, cdd_id))
        await conn.commit()
    return True


async def set_review_thread(*, cdd_id: str, thread_id: str, graph: str | None = None) -> None:
    """Record which LangGraph thread this case's human-review step is suspended on, and in which graph.

    Written by whatever opened the pause, read by the endpoint that resumes it. The thread is named after the
    session the review traced under — MLflow derives a trace's session from the thread id, so that naming is
    what keeps the diligence, the pause and the human decision in one session — which means the id is knowable
    only to the run that opened it and has to be stored rather than reconstructed.

    ``graph`` is the registered name of the graph holding the pause, or None for the service's default. Only
    the graph that suspended a thread can resume it, and which one that was is a fact about the run rather than
    something a later reader can work out: both graphs pause the same case for the same reason.
    """
    from agent_framework.db import get_conn

    async with get_conn() as conn:
        await conn.execute(
            "UPDATE review_queue SET review_thread_id = %s, review_graph = %s WHERE cdd_id = %s",
            (thread_id, graph, cdd_id))
        await conn.commit()


async def review_thread(*, cdd_id: str) -> tuple[str, str | None] | None:
    """Where this case is suspended, as ``(thread_id, graph_name)``, or ``None`` when nothing recorded a pause.

    A graph name of None means the service's default graph. None for the whole answer is a normal result, not
    an error: a case decided before the pause existed has no thread, and neither has one whose pause could not
    be opened. The caller then resumes nothing rather than guessing — a guess that happened to match another
    case's thread would hand a reviewer's decision to the wrong conversation.
    """
    from agent_framework.db import get_conn

    async with get_conn() as conn:
        cur = await conn.execute(
            "SELECT review_thread_id, review_graph FROM review_queue WHERE cdd_id = %s", (cdd_id,))
        row = await cur.fetchone()
    if not (row and row[0]):
        return None
    return row[0], row[1]


async def mark_resolved(*, cdd_id: str, signed_off_by: str) -> None:
    """Take a case off the work list once a disposition has concluded it.

    Called AFTER the governed disposition is written, never instead of it: this only moves the work list, so
    a failure here leaves a closed case visible in the queue — a reviewer sees it again and the second
    attempt is refused as already decided, which is the harmless direction. Losing it from the queue while
    the catalog thinks it open would be the dangerous one.
    """
    from agent_framework.db import get_conn

    async with get_conn() as conn:
        await conn.execute(
            """UPDATE review_queue
                  SET status = 'resolved', signed_off_by = %s, resolved_at = NOW()
                WHERE cdd_id = %s""",
            (signed_off_by, cdd_id))
        await conn.commit()


async def list_work(*, status: str = "pending", limit: int = 200) -> list[dict]:
    """The work list, oldest waiting first — the queue's one hot query.

    Ordered by how long a case has waited rather than newest-first: a reviewer working a queue should take
    the person who has been waiting longest, and a newest-first list quietly starves the bottom of it.

    ``superseded`` is askable but never in ``pending``: a verdict a later one replaced is still in the
    governed record and still undecided, so it is auditable — it is just not work anybody owes.
    """
    if status not in ("pending", "resolved", "superseded", "all"):
        raise ValueError(f"list_work: status must be pending|resolved|superseded|all — got {status!r}")
    if not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError(f"list_work: limit must be 1-1000 — got {limit!r}")

    from agent_framework.db import get_conn

    where = "" if status == "all" else "WHERE status = %s"
    params: tuple = () if status == "all" else (status,)

    async with get_conn() as conn:
        cur = await conn.execute(
            f"""SELECT cdd_id, customer_id, cdd_decision, segment, cdd_type, status, routed_to,
                       signed_off_by, case_snapshot,
                       to_char(queued_at, 'YYYY-MM-DD"T"HH24:MI:SS') AS queued_at,
                       GREATEST(0, DATE_PART('day', NOW() - queued_at))::int AS days_waiting
                  FROM review_queue {where}
                 ORDER BY queued_at ASC
                 LIMIT {int(limit)}""", params)
        rows = await cur.fetchall()
        names = [d.name for d in cur.description]

    out = []
    for row in rows:
        item = dict(zip(names, row))
        # The snapshot's facts are lifted onto the item so the caller reads one flat shape whether a row was
        # queued with a snapshot or (on an older row) without one.
        snap = item.pop("case_snapshot", None) or {}
        out.append({**snap, **item})
    return out


async def cache_pack(*, cdd_id: str, pack: dict) -> None:
    """Store a case pack in Lakebase so opening the case again does not re-query the warehouse.

    A pack is assembled from eight tables in Unity Catalog. Those reads are correct but they run on the SQL
    warehouse, whose per-query floor is hundreds of milliseconds — measured at 1.9s server-side for a whole
    pack even with the queries issued concurrently. A reviewer opening cases one after another pays that
    every time, and no amount of parallelism removes it.

    The facts in a pack are also SETTLED: they describe diligence that has already happened. Screens that
    ran, a document that was parsed, a tier that was scored — none of it changes while the case waits for a
    decision. So it is cacheable, and the cache is what makes opening a case feel instant.
    """
    import json as _json

    from agent_framework.db import get_conn

    async with get_conn() as conn:
        await conn.execute(
            """UPDATE review_queue SET case_pack = %s WHERE cdd_id = %s""",
            (_json.dumps(pack, default=str), cdd_id))
        await conn.commit()


async def cached_pack(*, cdd_id: str) -> dict | None:
    """A previously cached pack, or ``None`` — the caller then reads Unity Catalog and caches the result.

    Returns None rather than a partial pack on anything unexpected: a pack missing its screening section
    would show a reviewer a case that looks unremarkable because the adverse facts failed to load, which is
    the one failure mode a review surface must not have. A miss costs a slow read; a wrong pack costs a
    wrong decision.
    """
    from agent_framework.db import get_conn

    async with get_conn() as conn:
        cur = await conn.execute("SELECT case_pack FROM review_queue WHERE cdd_id = %s", (cdd_id,))
        row = await cur.fetchone()
    if not row or not row[0]:
        return None
    pack = row[0]
    # A pack must at least carry the verdict it is about. Anything else is treated as a miss so the caller
    # reads the authoritative version rather than rendering something incomplete.
    if not isinstance(pack, dict) or "verdict" not in pack:
        return None
    return pack


async def invalidate_pack(*, cdd_id: str) -> None:
    """Drop a cached pack because the case changed — a disposition was recorded against it.

    Called after a write rather than relying on a TTL: the one thing that alters a waiting case IS somebody
    acting on it, so the invalidation has an exact trigger and there is no window where a reviewer reads a
    pack that omits a colleague's decision.
    """
    from agent_framework.db import get_conn

    async with get_conn() as conn:
        await conn.execute(
            """UPDATE review_queue SET case_pack = NULL WHERE cdd_id = %s""", (cdd_id,))
        await conn.commit()


async def rebuild_from_catalog(*, catalog: str, warehouse_id: str, workspace_client=None) -> dict:
    """Rebuild the work list from Unity Catalog — the reason the cache is safe to have.

    The governed record is the source of truth, so the queue can always be reconstructed from it: after a
    Lakebase instance is replaced, after a backfill, or whenever `verify.py` reports a case that should be
    queued and is not. Existing rows are refreshed rather than dropped, so a resolved case is not silently
    reopened — a case is taken off the list only by a disposition.

    Runs against the warehouse (an analytical read over the whole book, which is what a warehouse is for)
    and writes into Lakebase (the operational store). Returns what it found and what it queued.
    """
    from agent_framework.db import get_conn
    from agent_framework.sql import result_columns, safe_identifier

    cat = safe_identifier(catalog, what="catalog")
    verdicts = ", ".join(f"'{v}'" for v in REVIEWABLE_VERDICTS)

    # Undecided means "no disposition has concluded it" — derived from the dispositions rather than from
    # cdd_status alone, for the same reason the API does: a status is a single value a failed write could
    # leave stale, while a concluding disposition is the fact that decides whether somebody still owes a
    # decision.
    cols, rows = result_columns(
        f"""SELECT r.cdd_id, r.customer_id, r.cdd_decision, r.segment_reviewed, r.cdd_type, r.reviewer,
                   r.decision_confidence, r.blocked_by_gate, r.agent_recommendation,
                   d.cdd_id IS NOT NULL AS resolved, d.reviewed_by,
                   p.risk_classification
              FROM {fq(cat, 'gold', 'cdd_records')} r
              LEFT JOIN (SELECT cdd_id, min(reviewed_by) AS reviewed_by
                           FROM {fq(cat, 'gold', 'cdd_dispositions')}
                          WHERE disposition_outcome IN ('concur','override','senior_approval')
                          GROUP BY cdd_id) d ON d.cdd_id = r.cdd_id
              LEFT JOIN (SELECT customer_id, risk_classification,
                                row_number() OVER (PARTITION BY customer_id
                                                   ORDER BY scored_at DESC) AS rn
                           FROM {fq(cat, 'gold', 'customer_risk_profiles')}
                          WHERE scoring_role = 'champion') p
                     ON p.customer_id = r.customer_id AND p.rn = 1
             WHERE r.cdd_decision IN ({verdicts})""",
        warehouse_id=warehouse_id, workspace_client=workspace_client)

    found = [dict(zip(cols, r)) for r in rows]
    queued = 0
    # Oldest verdict first, so a customer's later verdict supersedes the earlier ones as ``enqueue`` inserts
    # them rather than the arbitrary warehouse order deciding which entry a reviewer is left with. ``cdd_id``
    # is a ULID, so this is chronological.
    for c in sorted(found, key=lambda r: str(r["cdd_id"])):
        ok = await enqueue(
            cdd_id=c["cdd_id"], customer_id=c["customer_id"], cdd_decision=c["cdd_decision"],
            segment=c["segment_reviewed"], cdd_type=c["cdd_type"], routed_to=c["reviewer"],
            snapshot={"decision_confidence": c["decision_confidence"],
                      "blocked_by_gate": c["blocked_by_gate"],
                      "agent_recommendation": c["agent_recommendation"],
                      "risk_classification": c["risk_classification"]})
        if ok:
            queued += 1
        # A case the catalog says is decided must not sit on the work list. Reconciled here rather than left
        # to the next disposition, so a rebuild converges on the catalog in one pass.
        if str(c["resolved"]).lower() == "true":
            await mark_resolved(cdd_id=c["cdd_id"], signed_off_by=c["reviewed_by"] or "unknown")

    # Queue rows naming a verdict the catalog does not have. The catalog is the record, so such a row is not a
    # case — a reviewer offered one gets an error where the pack should be, because there is nothing to read.
    # Dropped rather than resolved: resolving asserts somebody decided it, and nobody did.
    #
    # They exist because a write can be REPORTED without landing, which is how three walk-ins reached this
    # queue with no governed row behind them. The write path no longer does that, so this converges an
    # already-drifted queue rather than papering over a live defect.
    orphaned = 0
    known = {str(c["cdd_id"]) for c in found}
    async with get_conn() as conn:
        cur = await conn.execute("SELECT cdd_id FROM review_queue WHERE status = 'pending'")
        phantom = [r[0] for r in await cur.fetchall() if r[0] not in known]
        if phantom:
            logger.error("%d queue row(s) name a verdict absent from %s.gold.cdd_records and are being "
                         "dropped — a reviewer opening one saw an error where the case should be: %s",
                         len(phantom), catalog, ", ".join(phantom[:10]))
            await conn.execute("DELETE FROM review_queue WHERE cdd_id = ANY(%s)", (phantom,))
            await conn.commit()
            orphaned = len(phantom)

    logger.info("Review work list rebuilt from %s: %d reviewable verdicts, %d queued, %d phantom row(s) "
                "dropped", catalog, len(found), queued, orphaned)
    return {"found": len(found), "queued": queued, "dropped": orphaned}
