"""The human review surface — the queue, one case pack, and recording what a reviewer decided.

A verdict of ``review`` names a decision a person still has to make. These endpoints are how that person
finds the case, reads the evidence, and closes it; ``POST /decide`` is the only path that writes
``gold.cdd_dispositions`` and therefore the only way a review is ever concluded.

Separate from the onboarding endpoints on purpose: onboarding serves the APPLICANT (or a channel acting for
them), these serve the BANK's reviewer. The two audiences differ in what they may see — a reviewer reads the
screening hits and the gate's reasons, which are never shown to an applicant.

Blocking is deliberate. Recording a decision is the point of the request, so a caller must learn whether it
was recorded; backgrounding it would return 200 for a disposition that then failed to write, and the
reviewer would believe a case was closed that is still open.
"""
from __future__ import annotations

import logging
import os
from contextlib import nullcontext

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/kyc/reviews", tags=["Review"])


class ReviewDecision(BaseModel):
    """What a reviewer concluded about one machine verdict."""

    outcome: str = Field(
        description="concur = agree with the machine verdict, leaving it standing · override = replace it "
                    "(and state `human_decision`) · reroute = hand the case to somebody else WITHOUT "
                    "concluding it · request_info = send the case BACK to the agent for more diligence, "
                    "stating in `rationale` what must be established — the agent re-runs the checks and "
                    "produces a fresh verdict, traced in the same session · senior_approval = a second "
                    "signature on a verdict that requires one (high risk, or correspondent banking under "
                    "AMLR Art. 39). Only concur, override and senior_approval conclude the review.",
        examples=["concur"])
    reviewer: str = Field(
        description="Who is signing this off. An unattributed sign-off is not a sign-off (AMLR Art. 77), "
                    "so this is required and stored verbatim — the accelerator does not own identity, it "
                    "records the string the caller's authentication supplies.",
        examples=["compliance.analyst@bank.example"])
    rationale: str = Field(
        description="Why. Required: a disposition with no stated reason cannot be reviewed by anybody "
                    "afterwards, which is the purpose of recording it. For `request_info` this is also the "
                    "INSTRUCTION the agent is given, so say what must be established rather than only that "
                    "something is missing.",
        examples=["Identity verified against the passport; the PEP match is a namesake with a different "
                  "date of birth. Cleared for onboarding."])
    human_decision: str | None = Field(
        default=None,
        description="REQUIRED when outcome is `override`: the verdict that replaces the machine's, one of "
                    "clear | review | fail. Ignored otherwise — concurring does not restate a verdict. "
                    "There is no default, because an override that does not say what it overrides TO "
                    "would let an unstated intention decide a customer's outcome.",
        examples=[None])

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"outcome": "concur", "reviewer": "compliance.analyst@bank.example",
                 "rationale": "Reviewed the pack; the escalation was correct. Closing as reviewed."},
            ]
        }
    }


def _batch_traces():
    """Send this block's traces to the HEADLESS experiment, where a batch case's pause was written.

    Complains when the deployment has not said where those traces live. Skipping quietly was the alternative
    and it is the worse one: the review still works, so nothing looks wrong, while every batch case's journey
    silently renders in the Agent Ledger as two disconnected graphs — the diligence ending at "escalated" and
    the human decision orphaned beside it. That is precisely the failure the review path exists to remove, so
    its cause has to be stated rather than inferred from a ledger somebody eventually notices is wrong.

    Not fatal, though: the reviewer's decision matters more than where it is traced.
    """
    from agent_framework.mlflow_tracing import traces_to

    experiment = (os.environ.get("KYC_BATCH_MLFLOW_EXPERIMENT") or "").strip()
    if not experiment:
        logger.error("KYC_BATCH_MLFLOW_EXPERIMENT is not set, so this decision cannot be traced into the "
                     "experiment holding the case's pause — it will be recorded correctly, and the Agent "
                     "Ledger will show this journey as two separate graphs. Set it in the app's config.env "
                     "to the same value the headless jobs use.")
        return nullcontext()
    return traces_to(experiment_name=experiment)


def _target() -> tuple[str, str]:
    """The catalog and warehouse these reads and writes run against. Fail-loud, no defaults."""
    from agent_framework.warehouses import get_configured_warehouse_id

    catalog = os.environ.get("CATALOG")
    if not catalog:
        raise HTTPException(status_code=503, detail="CATALOG is not configured on this app")
    return catalog, get_configured_warehouse_id()


@router.get("", summary="The cases waiting for a human decision")
async def list_review_queue(
    status: str = Query("pending", description="pending = still owed a decision · resolved = already "
                                              "disposed of · superseded = undecided, but replaced by a "
                                              "later verdict for the same customer · all = every one."),
    limit: int = Query(200, ge=1, le=1000, description="How many cases to return, oldest waiting first."),
):
    """The review queue, oldest waiting first.

    A reviewer working a queue should take the person who has been waiting longest, and a newest-first list
    quietly starves the bottom of it. Both read paths order it that way — the Lakebase work list and the
    governed fallback below — so which case a reviewer is offered does not depend on whether the cache is up.

    A case is PENDING when its verdict routed it to a person and no disposition has concluded it. That is
    derived from the dispositions rather than read from `cdd_status` alone: a status is a single value a
    failed write could leave stale, while the presence of a concluding disposition is the fact that decides
    whether somebody still owes a decision.

    Each entry carries what is needed to CHOOSE what to open — verdict, lane, risk tier, whether the gate
    refused it, how long it has waited. The evidence itself is a separate call, so opening the queue does
    not read every document for every case.
    """
    import asyncio

    from kyc.review_work_list import list_work

    try:
        # Lakebase: the operational read path. A reviewer pages this list, so it must return in
        # milliseconds — the same query against the SQL warehouse costs seconds per call.
        return {"status": status, "source": "lakebase",
                "reviews": await list_work(status=status, limit=limit)}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception:
        # The work list is a CACHE of what Unity Catalog governs, so its being unavailable must not hide the
        # queue: fall back to the governed tables, which are always authoritative. Logged at ERROR because a
        # silent fallback would mean nobody notices the fast path is down until somebody measures latency.
        logger.error("Review work list unavailable in Lakebase — falling back to the governed tables "
                     "(slower). The queue is still correct; the fast path is not.", exc_info=True)
        catalog, warehouse_id = _target()
        from kyc.review_queue import list_reviews
        reviews = await asyncio.to_thread(
            list_reviews, catalog=catalog, warehouse_id=warehouse_id, status=status, limit=limit)
        return {"status": status, "source": "unity_catalog_fallback", "reviews": reviews}


async def _resume_review_graph(*, cdd_id: str, result: dict, decision: "ReviewDecision") -> None:
    """Hand the reviewer's decision back to the graph that suspended waiting for it.

    This is what makes the review a step in the journey rather than a row beside it. The resumed run traces
    under the same ``thread_id``, so the human's judgement — and, where they asked for more evidence, the
    agent's whole second pass — lands in the SAME MLflow session as the original conversation. The Agent
    Ledger then shows one continuous story: the diligence, the escalation, the decision, and whatever followed
    it.

    Best-effort and deliberately so: the governed record already carries the decision, so a case whose graph
    cannot be resumed is still correctly decided — what is lost is the trace's completeness, not the record's
    correctness. Logged at ERROR because a ledger that quietly stops showing the human half would mislead an
    auditor about what happened.

    Nothing is suspended for a case decided before the interrupt existed, for a batch verdict with no
    conversation, or for one already resumed by a colleague's earlier decision; all three return quietly.
    """
    from agent_framework.db import get_conn
    from kyc.app.main import get_chat_service
    from kyc.review_work_list import review_thread

    service = get_chat_service()
    if service is None:
        return
    payload = {
        "outcome": decision.outcome, "reviewer": decision.reviewer,
        "rationale": decision.rationale, "human_decision": decision.human_decision,
        # what the governed record concluded, so the trace shows the OUTCOME and not just the submission
        "verdict": result.get("verdict"), "concluded": result.get("concluded")}
    try:
        # WHICH thread, and WHICH graph, are both read off the queue row this verdict wrote. Neither can be
        # worked out later. A thread can only be resumed by the graph that suspended it, and the two graphs
        # here are different agents — a cohort-reviewed case waits inside the headless graph, a walk-in inside
        # the conversational one — so resuming with the wrong one routes a reviewer's decision to an agent the
        # case was never about. And the thread cannot be found from the customer either: a customer may hold
        # several conversations, and nothing about them says which one produced THIS verdict.
        #
        # A batch case's resume also redirects its TRACES to the headless experiment's tables. The pause was
        # written there by the job, and the Agent Ledger groups a session within ONE source table — so a
        # decision traced to this app's own tables would leave the journey as two graphs, one ending at the
        # escalation and one holding an orphan human decision. Scoped to the attempt, so a walk-in's resume is
        # untouched, and skipped when the deployment has not said where the headless traces live.
        #
        # The SESSION takes care of itself, because the thread carries it: a pause is opened on a thread named
        # after the session the review traced under, and MLflow derives a trace's session from the thread id —
        # so resuming that thread lands in that session with nothing to tag.
        recorded = await review_thread(cdd_id=cdd_id)
        if recorded is None:
            # Nothing recorded a pause for this case. Normal for one decided before the pause existed, and for
            # one whose pause could not be opened. Resuming SOMETHING would mean picking a thread on a hunch,
            # which is how a decision reaches the wrong conversation, so nothing is resumed.
            logger.info("No suspended graph recorded for %s — the disposition stands on the governed record, "
                        "and the trace shows this case ending at the escalation.", cdd_id)
            return
        thread_id, graph_name = recorded
        graph = service.alternate(graph_name) if graph_name else None
        if graph_name:
            with _batch_traces():
                await service.resume_suspended(thread_id=thread_id, payload=payload, graph=graph)
            return

        outcome = await service.resume_suspended(thread_id=thread_id, payload=payload)
        # The session that holds this thread, so one that is no longer waiting can stop saying it is. Found via
        # the THREAD, which this verdict pinned, rather than via the customer, which does not identify a
        # conversation.
        async with get_conn() as conn:
            cur = await conn.execute(
                "SELECT session_id FROM chat_sessions WHERE thread_id = %s", (thread_id,))
            row = await cur.fetchone()
        if not row:
            return
        session_id = row[0]
        # Whether anybody is still owed something here is the GRAPH's answer, not an inference from the
        # disposition's name. A graph that ran to the end is waiting for nobody, whatever the outcome was
        # called; one that stopped at another pause is still waiting, and its status should keep saying so. The
        # vocabulary reading left every rerouted case marked as waiting forever — nothing resumes it again, and
        # the undecided sweep only looks at active sessions, so no later pass could close it.
        if outcome == "finished":
            await service.mark_session_completed(session_id)
    except Exception:
        logger.error("Recorded the disposition for %s but could not resume its graph — the Agent Ledger will "
                     "show this case ending at the escalation, without the human decision that followed. "
                     "The governed record is correct.", cdd_id, exc_info=True)


@router.post("/warm", summary="Pre-build the cached packs for the waiting cases")
async def warm_packs(limit: int = Query(25, ge=1, le=200,
                                       description="How many of the longest-waiting cases to warm.")):
    """Assemble and cache the case packs for the cases a reviewer is most likely to open next.

    A pack read from Unity Catalog costs ~2.4s; the same pack from Lakebase is indistinguishable from an
    empty response. That difference is only felt on the FIRST open of each case, so warming ahead of a
    reviewer means they never pay it — the cases are picked in queue order, which is the order they will be
    worked.

    Runs sequentially and reports what it did. Intended to be called on a schedule (or after a batch), not
    per request: warming inside a request would make the first reviewer pay for everybody.
    """
    import asyncio

    from kyc.review_queue import get_case_pack
    from kyc.review_work_list import cache_pack, cached_pack, list_work

    catalog, warehouse_id = _target()
    warmed = already = failed = 0
    for case in await list_work(status="pending", limit=limit):
        cdd_id = case["cdd_id"]
        try:
            if await cached_pack(cdd_id=cdd_id) is not None:
                already += 1
                continue
            pack = await asyncio.to_thread(
                get_case_pack, catalog=catalog, warehouse_id=warehouse_id, cdd_id=cdd_id)
            await cache_pack(cdd_id=cdd_id, pack=pack)
            warmed += 1
        except Exception:
            # One unbuildable pack must not stop the rest: that case simply stays slow to open.
            logger.warning("Could not warm the pack for %s", cdd_id, exc_info=True)
            failed += 1
    logger.info("Pack warming: %d built, %d already cached, %d failed", warmed, already, failed)
    return {"warmed": warmed, "already_cached": already, "failed": failed}


@router.post("/rebuild", summary="Rebuild the work list from the governed record")
async def rebuild_work_list():
    """Reconstruct the Lakebase work list from Unity Catalog.

    The work list is a cache, and this is what makes that safe: the governed record is the source of truth,
    so the queue can always be rebuilt from it — after a Lakebase instance is replaced, after cases were
    decided before the queue existed, or whenever `verify.py` reports a verdict that should be queued and is
    not.

    Non-destructive. Existing rows are refreshed rather than dropped, and a case the catalog says is decided
    is marked resolved rather than reopened — a case leaves the list only by a disposition.
    """
    import asyncio

    from kyc.review_work_list import rebuild_from_catalog

    catalog, warehouse_id = _target()
    try:
        # The catalog scan is blocking SQL over the whole book; the enqueues are async against Lakebase.
        return await rebuild_from_catalog(catalog=catalog, warehouse_id=warehouse_id)
    except Exception as e:
        logger.error("Work-list rebuild failed", exc_info=True)
        raise HTTPException(status_code=503, detail=f"rebuild failed: {e}") from e


@router.get("/{cdd_id}", summary="Everything known about one case (the case pack)")
async def get_review(cdd_id: str):
    """The case pack a reviewer decides on (KYC-014), assembled from the governed tables.

    Structured as the reviewer's own questions: the verdict and its rationale · who the customer is ·
    identity verification · every screen with what matched AND which list edition was screened · the risk
    tier with its AMLA decomposition and pinned methodology versions · resolved beneficial owners ·
    documents and how well each parsed · the compliance gate's own record · anybody who has already acted
    on the case.

    Read from `gold` and `audit`, never from the Agent Ledger: the ledger is populated by a separate job
    with its own failure modes, so a pack sourced from it would go blank exactly when that job has not run,
    and a reviewer could not tell an unremarkable case from an unreported one. `trace_key` names the case
    for a deep dive into the ledger, which is the ledger's job.
    """
    import asyncio

    from kyc.review_queue import get_case_pack
    from kyc.review_work_list import cache_pack, cached_pack

    # Lakebase first. A pack is eight Unity Catalog reads on the SQL warehouse — ~1.9s server-side even
    # issued concurrently, because the warehouse's per-query floor is hundreds of milliseconds and no
    # amount of parallelism removes it. The facts are settled (screens that ran, a document that was
    # parsed), so the second open of a case costs one Postgres query instead.
    try:
        hit = await cached_pack(cdd_id=cdd_id)
        if hit is not None:
            return {**hit, "source": "lakebase"}
    except Exception:
        logger.error("Could not read the cached case pack for %s — reading the governed tables instead",
                     cdd_id, exc_info=True)

    catalog, warehouse_id = _target()
    try:
        pack = await asyncio.to_thread(
            get_case_pack, catalog=catalog, warehouse_id=warehouse_id, cdd_id=cdd_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    pack["narrative"] = await _narrative(cdd_id=cdd_id)

    # Cache for the next open. Best-effort: a cache that cannot be written costs the next reader time, and
    # nothing else — the pack just returned is the authoritative one either way.
    try:
        await cache_pack(cdd_id=cdd_id, pack=pack)
    except Exception:
        logger.warning("Could not cache the case pack for %s — every open of this case will re-read the "
                       "warehouse", cdd_id, exc_info=True)

    return {**pack, "source": "unity_catalog"}


async def _narrative(*, cdd_id: str) -> dict:
    """The briefing the agent wrote for this case, from the suspended graph's own state.

    Read from the checkpoint rather than stored in a table, because that is where it already is: the agent
    writes it as a step and the graph is checkpointed at the pause, so a copy in Unity Catalog would be a
    second version of one fact — free to disagree with the trace an auditor reads.

    A missing briefing is normal and is reported as such: a case decided before the review path existed has
    none, a batch case whose pause could not be opened has none, and neither is an error. The reviewer screen
    says which it is, so nobody reads an absent summary as an unremarkable case.
    """
    from kyc.app.main import get_chat_service
    from kyc.review_work_list import review_thread

    service = get_chat_service()
    if service is None:
        return {"text": "", "status": "unavailable: the agent service is not running"}
    try:
        # The pause this case is actually waiting at, read off the queue row the verdict wrote. Both halves
        # matter: the checkpoint is keyed by thread, and a graph reading another graph's thread finds channels
        # it does not define. Neither half is reconstructable — only the run that opened the pause knew the
        # thread, and a customer with several conversations does not identify which one this verdict came from,
        # so a guess returns another case's briefing.
        recorded = await review_thread(cdd_id=cdd_id)
        if recorded is None:
            return {"text": "", "status": ""}
        thread_id, graph_name = recorded
        graph = service.alternate(graph_name) if graph_name else None
        values = await service.suspended_state(thread_id=thread_id, graph=graph)
        if values.get("case_narrative") or values.get("case_narrative_status"):
            return {"text": values.get("case_narrative") or "",
                    "status": values.get("case_narrative_status") or ""}
    except Exception:
        # A briefing is a reading aid. Losing it must not stop a case being reviewed, so this reports rather
        # than raises — but at ERROR, because a pack silently missing its summary looks like a case that
        # simply had nothing to say.
        logger.error("Could not read the agent's briefing for %s — the case is still fully reviewable from "
                     "the governed record", cdd_id, exc_info=True)
        return {"text": "", "status": "unavailable: the briefing could not be read"}
    return {"text": "", "status": ""}


@router.post("/{cdd_id}/decide", summary="Record what a reviewer decided, and close the review")
async def decide_review(cdd_id: str, decision: ReviewDecision, background: BackgroundTasks):
    """Record a disposition against this verdict and, where it concludes the review, close the case.

    This is the closing write of the review path. It appends to `gold.cdd_dispositions` — the machine's
    verdict as-found, the human's verdict, the rationale, who and when — and moves `cdd_status` to
    `complete` where the outcome concludes the review. A `reroute` deliberately does not close it: the case
    changed hands, nobody concluded anything.

    `cdd_records.cdd_decision` is never overwritten. The machine verdict is an as-found record an auditor is
    entitled to see, so a disagreement is expressed by this row carrying a different `human_decision` — the
    two rows together are the audit story.

    **What no signature may do**, each refused with the reason named:

      * override a STATUTORY prohibition — a confirmed active sanctions designation. AMLR forbids the
        relationship, so the reviewer would be overruling the law rather than exercising discretion it
        granted them (422). Everything weaker escalated rather than being prohibited, and resolving it is
        exactly what the escalation exists for.
      * CLEAR a case while part of the CDD minimum was never performed — identity, address, a mandatory
        screen, a risk score, or a legal entity's beneficial ownership (422). Discretion covers what the
        evidence means, not whether it exists.
      * conclude a case somebody has ALREADY concluded (409), or supply a senior signature on one's own
        first-line conclusion (409) — four-eyes needs a second person, not a second click.
    """
    import asyncio

    from kyc.core.disposition import AlreadyDisposed, FourEyesRefusal, MandatoryDiligenceMissing
    from kyc.persist_live import write_disposition_live

    catalog, warehouse_id = _target()
    try:
        # The GOVERNED write first, and on the thread pool because it is blocking SQL. Nothing else happens
        # until this succeeds: the work list is only a view of it.
        result = await asyncio.to_thread(
            write_disposition_live,
            catalog=catalog, warehouse_id=warehouse_id, cdd_id=cdd_id,
            outcome=decision.outcome, reviewer=decision.reviewer, rationale=decision.rationale,
            human_decision=decision.human_decision)
    except AlreadyDisposed as e:
        # 409, not 422: nothing about this reviewer's submission is wrong — somebody else concluded the case
        # while they were reading it. The distinction matters to the person on the screen, who should be told
        # to re-open the case rather than to correct their input.
        raise HTTPException(status_code=409, detail=str(e)) from e
    except FourEyesRefusal as e:
        # 409 as well, but for the opposite reason: the case is NOT settled, it is waiting for a second pair
        # of eyes and was offered the first pair again. The reviewer must fetch a colleague — there is nothing
        # in their submission to correct, which is what separates this from a 422.
        raise HTTPException(status_code=409, detail=str(e)) from e
    except MandatoryDiligenceMissing as e:
        # 422: this submission genuinely cannot be recorded as made. The reviewer's options are to obtain the
        # missing evidence (request_info) or to reject — both of which are changes to what they submitted.
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ValueError as e:
        # Every refusal here is the caller's input or the law, never an internal fault: an unknown outcome,
        # an override with no stated verdict, a missing rationale, a case that does not exist, or a
        # statutory prohibition. 422 with the reason, so the reviewer sees WHY and can correct it.
        detail = str(e)
        if "no cdd_records row" in detail:
            raise HTTPException(status_code=404, detail=detail) from e
        raise HTTPException(status_code=422, detail=detail) from e

    # Resuming the suspended graph is what puts the human's judgement in the SAME MLflow session as the
    # agent's work, so the Agent Ledger shows one continuous journey rather than a story ending at the
    # escalation. It runs in the BACKGROUND, after this response is sent, for one reason: a request_info
    # resume re-runs the whole agent — minutes of model calls — and the gateway kills any HTTP request at
    # about 60 seconds. Waiting for it inside the request made the reviewer's click 502, and a 502 tells them
    # nothing was recorded when in fact the decision above already stands.
    #
    # Safe to defer because the resume is trace-only: the governed record is already written and correct at
    # this point (the write above, which is NOT deferred), so what the background step adds is the trace's
    # completeness, never the decision itself. A failure in it is logged loudly inside _resume_review_graph
    # and leaves the record untouched.
    background.add_task(_resume_review_graph, cdd_id=cdd_id, result=result, decision=decision)

    # The cached pack no longer describes this case: a disposition was just recorded against it. Dropped for
    # EVERY outcome, including a reroute that leaves the case open — the next reviewer must see that a
    # colleague already acted, or two people file conflicting decisions on the same file.
    try:
        from kyc.review_work_list import invalidate_pack
        await invalidate_pack(cdd_id=cdd_id)
    except Exception:
        logger.error("Recorded the disposition for %s but could not invalidate its cached pack — a reviewer "
                     "may see a pack that omits this decision. Governed record is correct.", cdd_id,
                     exc_info=True)

    if result.get("concluded"):
        try:
            from kyc.review_work_list import mark_resolved
            await mark_resolved(cdd_id=cdd_id, signed_off_by=decision.reviewer)
        except Exception:
            logger.error("Recorded the disposition for %s but could not take it off the Lakebase work "
                         "list — it will reappear in the queue and be refused as already decided. The "
                         "governed record is correct.", cdd_id, exc_info=True)

    logger.info("Review %s disposed of by %s: %s", cdd_id, decision.reviewer, decision.outcome)
    return result
