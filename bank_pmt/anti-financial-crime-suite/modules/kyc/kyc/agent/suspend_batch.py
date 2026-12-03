"""Suspend a batch-reviewed case at its human step, so the batch and the live path tell the same story.

A walk-in that the compliance gate escalates suspends inside its own conversation graph: the case pack is
written, the graph pauses, and the reviewer's decision resumes it in the same MLflow session. A batch-reviewed
customer had no equivalent — the cohort's verdicts are written set-based, long after each review's graph ran
to completion — so its Agent Ledger story ended at "escalated", and a reviewer's decision on it appeared
nowhere in the trace.

This closes that gap by opening the pause AFTER the verdicts are written, which is the only point at which it
can be opened: the pause exists to be resumed by a decision about a specific ``cdd_id``, and the batch does not
know a case's cdd_id until its row is INSERTed. So the sequence is: review the cohort → write the verdicts →
for each verdict that needs a person, enter the graph at ``assemble_case_pack`` and let it suspend.

WHY re-entering is sound rather than a second review: the graph's escalated entry point starts at the case
pack and requires the findings to be present, so the diligence is not re-run. The agent writes the briefing
from the transcript its own review produced and the graph stops at the pause. Nothing is re-established, and
nothing can reach a different conclusion about the same file.

Best-effort per case and loud about it. A case whose pause could not be opened is still correctly decided,
still queued, and still fully reviewable — what is lost is the human decision appearing inside the trace. That
is a completeness problem for the Agent Ledger, not a correctness one, so it must never fail a batch run; and
it is logged at ERROR because a ledger that silently stops showing the human half misleads an auditor.
"""
from __future__ import annotations

import asyncio
import logging

logger = logging.getLogger(__name__)


async def _suspend_one(graph, *, thread_id: str, state: dict) -> None:
    """Run the graph until it reaches the human-review pause, then leave it there.

    ``ainvoke`` returns when the graph hits the ``interrupt``, with the state checkpointed under this
    thread — which is exactly the resting position a reviewer's ``Command(resume=...)`` continues from.
    """
    await graph.ainvoke(state, config={"configurable": {"thread_id": thread_id}})


async def open_review_pauses(cases: list[dict], *, llm) -> dict:
    """Open a suspended human-review step for each batch verdict that needs a person.

    ``cases`` carries one entry per escalated verdict: ``cdd_id``, ``customer_id``, ``segment``,
    ``client_name``, the review's ``analyst_findings`` and ``messages``, the gate's ``block_reasons``, and the
    ``session_id`` the review traced under — so the pause joins the SAME trace session as the diligence rather
    than starting a new one.

    Returns ``{"opened": n, "failed": n}``. Never raises: the batch has already decided every case.
    """
    from agent_framework.checkpointer import create_langgraph_checkpointer
    from agent_framework.mlflow_tracing import traced_session

    from kyc.agent.headless_graph import BATCH_GRAPH, build_batch_cdd_graph
    from kyc.review_work_list import enqueue, set_review_thread

    if not cases:
        return {"opened": 0, "failed": 0, "queued": 0}

    opened = failed = queued = 0
    # One checkpointer for the whole pass. A pause is only worth opening if it can be WRITTEN somewhere
    # durable, so a checkpointer that cannot be built means no pause can be opened at all — reported as the
    # whole set failing rather than as each case failing separately, because the cause is one thing.
    try:
        async with create_langgraph_checkpointer() as saver:
            graph = build_batch_cdd_graph(llm).compile(checkpointer=saver)
            for case in cases:
                cdd_id = case.get("cdd_id")
                # The reviewer's work list, from the same pass. The batch had no enqueue of its own — its
                # cases reached the queue only when somebody ran the rebuild — so a cohort's escalations were
                # invisible to reviewers until then. Done here because this is the one place that already
                # holds every escalated verdict with its cdd_id, and it is reached in the same Lakebase
                # connection the pause needs.
                try:
                    if await enqueue(cdd_id=cdd_id, customer_id=case.get("customer_id"),
                                     cdd_decision=case.get("cdd_decision") or "review",
                                     segment=case.get("segment"), cdd_type=case.get("cdd_type"),
                                     routed_to=case.get("routed_to"),
                                     snapshot={"decision_confidence": case.get("confidence"),
                                               "blocked_by_gate": case.get("blocked_by_gate"),
                                               "agent_recommendation":
                                                   (case.get("analyst_findings") or {}).get("recommendation"),
                                               "risk_classification": case.get("risk_rating")}):
                        queued += 1
                except Exception:
                    logger.error("could not queue %s for review — it IS in the governed record, and "
                                 "verify.py will report it as unqueued; run the work-list rebuild to repair",
                                 cdd_id, exc_info=True)
                # THE THREAD ID IS THE REVIEW'S SESSION ID, and that is the whole mechanism. MLflow's LangChain
                # tracer derives a trace's session from LangGraph's ``thread_id``
                # (mlflow/langchain/langchain_tracer.py), so naming the thread after the session the review
                # traced under puts the pause — and every later resume of it — in that same session, with
                # nothing to tag and nothing to keep in step. It is also why the LIVE path never needed any of
                # this: one conversation is one thread, so its whole journey shares a session for free.
                #
                # Tagging the trace instead was the wrong approach, and it failed for a reason worth
                # remembering: the tag was applied before the graph ran, and the tracer then overwrote it from
                # the thread_id.
                #
                # Falling back to the verdict's id keeps the property that matters most when the review's
                # session is unknown: the pause and the decision that resumes it still share a thread, so the
                # human half is one graph even where it cannot be joined to the diligence.
                thread_id = case.get("session_id") or f"cdd:{cdd_id}"
                try:
                    await _suspend_one(graph, thread_id=thread_id, state={
                        # The flag and the findings together are what the escalated entry point keys on: the
                        # flag says a person is needed, the findings prove the diligence already ran. A case
                        # with the flag and no findings would be handed to a reviewer with an empty file, so
                        # the graph refuses that combination and starts a real review instead.
                        "awaiting_human_review": True,
                        "analyst_findings": case.get("analyst_findings") or {},
                        "messages": case.get("messages") or [],
                        "cdd_id": cdd_id,
                        "customer_id": case.get("customer_id"),
                        "client_name": case.get("client_name") or "",
                        "segment": case.get("segment"),
                        # whether the ownership obligations apply: a reviewer who sends this case back makes
                        # it record a fresh verdict, and there is no chat row to read the kind back from
                        "customer_type": case.get("customer_type"),
                        "session_id": thread_id,
                        "recommendation": (case.get("analyst_findings") or {}).get("recommendation"),
                        "risk_rating": case.get("risk_rating"),
                        "evidence_summary": (case.get("analyst_findings") or {}).get("rationale") or "",
                        # The gate's own words for why a person is needed, carried rather than re-derived,
                        # so the reason the pack states is the reason the audit row carries.
                        "human_review_reasons": [str(r) for r in (case.get("block_reasons") or [])],
                        "review_rounds": 0,
                    })
                    # The thread the pause lives on and the graph holding it, recorded so the reviewer's
                    # decision can find both. Derived names were the alternative and they are how a resume
                    # silently misses: neither is knowable anywhere but here, so both are stored rather than
                    # reconstructed. The graph name is what sends the resume to THIS agent — a case suspended
                    # headlessly must not be continued by the conversational one, which holds no customer.
                    try:
                        await set_review_thread(cdd_id=cdd_id, thread_id=thread_id, graph=BATCH_GRAPH)
                    except Exception:
                        logger.error("opened the pause for %s on thread %s but could not record the thread — "
                                     "the reviewer's decision will not find it and will trace separately",
                                     cdd_id, thread_id, exc_info=True)
                    opened += 1
                except Exception:
                    logger.error("could not open the human-review pause for %s — the case IS decided and "
                                 "queued, but the Agent Ledger will show it ending at the escalation without "
                                 "the reviewer's decision", cdd_id, exc_info=True)
                    failed += 1
    except Exception:
        logger.error("could not reach Lakebase for the review pass (%d case(s)) — every one of them is "
                     "decided and in the governed record, but none reached the reviewer's queue and none has "
                     "a human step in its trace. Run the work-list rebuild to repair the queue.",
                     len(cases), exc_info=True)
        return {"opened": 0, "failed": len(cases), "queued": 0}

    logger.info("Human-review pauses: %d opened, %d failed; %d case(s) queued for review",
                opened, failed, queued)
    return {"opened": opened, "failed": failed, "queued": queued}


async def _suppress_interrupt_on_this_loop() -> None:
    """Install the GraphInterrupt suppression on the loop that is running right now.

    Suspending a graph raises ``GraphInterrupt`` as control flow, and the framework's suppression is what stops
    MLflow from recording that as a span exception. Part of it attaches to the RUNNING loop, so a pass on its
    own loop has to install it there — reached as a coroutine because ``get_running_loop`` only answers from
    inside one. Failure is logged and tolerated: a noisy trace is better than an unopened pause.
    """
    try:
        from agent_framework.mlflow_tracing import _suppress_graph_interrupt

        _suppress_graph_interrupt()
    except Exception:
        logger.error("could not suppress GraphInterrupt on this loop — the pauses opened below will be traced "
                     "as span exceptions, so a correctly escalated case will read in the Agent Ledger as a "
                     "review that crashed", exc_info=True)


def _flush_traces() -> None:
    """Push out every span still queued, before the loop that would carry it is closed.

    MLflow exports spans asynchronously through a queue bound to the event loop that was running when they
    were created. This pass drives its own loop, so closing it strands whatever has not gone out — and for a
    caller that opens ONE pause per invocation (the periodic review calls this per customer) that means the
    pause is lost from the trace entirely: the case is decided, queued and genuinely suspended, but the Agent
    Ledger shows its journey ending at the escalation. Observed live, where one of two cases had its pause
    traced and the other did not.

    Best-effort: a flush that fails costs the trace, and the trace is not what the reviewer is waiting on.
    """
    try:
        import mlflow

        mlflow.flush_trace_async_logging()
    except Exception:
        logger.error("could not flush the trace queue before closing this pass's event loop — a pause opened "
                     "here may be missing from the Agent Ledger, so a correctly escalated case can read as "
                     "one that ended at the escalation", exc_info=True)


def open_review_pauses_sync(cases: list[dict], *, llm) -> dict:
    """Blocking wrapper for the batch drivers, which are ordinary synchronous notebook code.

    Run on a DEDICATED THREAD with its own event loop. A Databricks notebook driver often already has a loop
    running in the main thread, and ``run_until_complete`` on a second loop there raises — leaving the
    coroutine un-awaited and the whole pass dead. A separate thread has no loop of its own, so a fresh one is
    always safe to create and drive, whether the caller has one or not.

    Never raises. Every case reaching here is already decided and recorded, so a failure costs the reviewer's
    queue and the trace's completeness — worth a loud log, never worth failing a run of real diligence.
    """
    import threading

    result: dict = {"opened": 0, "failed": len(cases), "queued": 0}

    def _run() -> None:
        nonlocal result
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            # The GraphInterrupt suppression installs an asyncio exception handler on whatever loop was
            # running when tracing was configured, and this is a NEW loop — so it starts with none. Without
            # one, the pause every case here is opened to raises GraphInterrupt as an unhandled task
            # exception, and MLflow records a correctly escalated case as a review that crashed.
            loop.run_until_complete(_suppress_interrupt_on_this_loop())
            result = loop.run_until_complete(open_review_pauses(cases, llm=llm))
        except Exception:
            logger.error("the human-review pass could not run for %d case(s) — every one of them is decided "
                         "and in the governed record, but none reached the reviewer's queue and none has a "
                         "human step in its trace. Run the work-list rebuild to repair the queue.",
                         len(cases), exc_info=True)
        finally:
            # FLUSH BEFORE THE LOOP CLOSES. MLflow exports spans asynchronously, and its exporter is bound to
            # the loop that was running when the spans were created — so closing this one first strands
            # whatever has not gone out yet. A single-case caller (the periodic review calls this once per
            # customer) loses its pause entirely that way: the case is decided, queued and genuinely suspended,
            # but the Agent Ledger shows its journey ending at the escalation. Seen on a real run, where one of
            # two cases had a pause and the other did not.
            _flush_traces()
            try:
                loop.close()
            finally:
                asyncio.set_event_loop(None)

    t = threading.Thread(target=_run, name="review-pauses", daemon=True)
    t.start()
    t.join()
    return result
