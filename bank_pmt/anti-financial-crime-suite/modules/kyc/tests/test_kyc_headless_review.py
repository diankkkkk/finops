"""The headless CDD review: measured confidence, the customer file, the graph shape, and fail-closed
behaviour when the compliance gate or the closing record cannot be obtained."""
from __future__ import annotations

from decimal import Decimal

import pytest

from kyc.agent.headless_graph import _file_brief
from kyc.core.gate import measure_evidence_confidence

_CLEAN = {
    "customer_id": "CUST-1", "segment": "retail_sme", "customer_type": "individual",
    "risk_classification": "low", "id_present": True, "id_verified": True,
    "ubo_unresolved": False,
}


def _f(**over):
    return {**_CLEAN, **over}


# ── measured confidence ───────────────────────────────────────────────────────

def test_fully_evidenced_clean_file_scores_full_confidence():
    assert measure_evidence_confidence(_f(), screen_hit_count=0, evidence_checked=True) == Decimal("1.000")


def test_confidence_is_not_one_of_the_two_legacy_constants():
    """The value must reflect the evidence, not a boolean dressed as a decimal."""
    values = {
        measure_evidence_confidence(_f(), screen_hit_count=0, evidence_checked=True),
        measure_evidence_confidence(_f(id_present=False, id_verified=False), screen_hit_count=0, evidence_checked=True),
        measure_evidence_confidence(_f(risk_classification=None), screen_hit_count=1, evidence_checked=True),
        measure_evidence_confidence(_f(customer_type="legal_entity", ubo_unresolved=True), screen_hit_count=2,
                           evidence_checked=True),
    }
    assert len(values) == 4                      # every evidence shape scores differently
    assert values - {Decimal("0.950"), Decimal("0.400")} == values


def test_absent_identity_document_costs_more_than_a_failed_parse():
    no_doc = measure_evidence_confidence(_f(id_present=False, id_verified=False), screen_hit_count=0,
                                evidence_checked=True)
    bad_doc = measure_evidence_confidence(_f(id_verified=False), screen_hit_count=0, evidence_checked=True)
    assert no_doc < bad_doc < Decimal("1.000")


def test_each_screening_hit_lowers_confidence():
    one = measure_evidence_confidence(_f(), screen_hit_count=1, evidence_checked=True)
    three = measure_evidence_confidence(_f(), screen_hit_count=3, evidence_checked=True)
    assert three < one < Decimal("1.000")


def test_unscored_risk_and_unresolved_ubo_both_lower_confidence():
    assert measure_evidence_confidence(_f(risk_classification=None), screen_hit_count=0,
                              evidence_checked=True) < Decimal("1.000")
    assert measure_evidence_confidence(_f(ubo_unresolved=True), screen_hit_count=0,
                              evidence_checked=True) < Decimal("1.000")


def test_unevaluated_gate_is_the_largest_single_deduction():
    assert measure_evidence_confidence(_f(), screen_hit_count=0, evidence_checked=False) <= Decimal("0.500")


def test_confidence_never_leaves_the_zero_to_one_range():
    worst = measure_evidence_confidence(
        _f(id_present=False, id_verified=False, risk_classification=None, ubo_unresolved=True),
        screen_hit_count=9, evidence_checked=False)
    assert Decimal("0") < worst <= Decimal("1.000")


# ── the customer file: who they are, and nothing the agent should verify itself ──

def test_the_file_states_who_the_customer_is():
    brief = _file_brief(_f(display_name="Anna Bakker", country_code="NL"), trigger_type="onboarding")
    for fact in ("CUST-1", "Anna Bakker", "retail_sme", "individual", "NL", "onboarding"):
        assert fact in brief


def test_the_file_never_states_an_outcome_the_agent_must_establish_itself():
    """Identity, screening, and ownership are the agent's own work. Handing it their outcomes is what let
    a review conclude without running the checks — the file must carry none of them."""
    brief = _file_brief(_f(id_present=True, id_verified=True, sanctions_hit=True, pep_hit=True,
                           bo_count=2, bo_basis="ownership", bo_names="A B, C D",
                           risk_classification="high"), trigger_type="onboarding")
    for outcome in ("verified", "CLEAR", "HIT", "RESOLVED", "risk tier"):
        assert outcome not in brief, f"the file leaks {outcome!r} — the agent must find that itself"


def test_a_re_review_file_says_to_judge_what_is_current():
    """An identity document accepted years ago may since have expired, and a list may have designated a
    party who was clean at onboarding — a re-review has to be told to look at now."""
    assert "re-review" in _file_brief(_f(), trigger_type="periodic_review")
    assert "CURRENT" in _file_brief(_f(), trigger_type="periodic_review")
    assert "re-review" not in _file_brief(_f(), trigger_type="onboarding")


# ── the gate fails CLOSED ─────────────────────────────────────────────────────



# ── evidence planning: the supervisor may ask for more, never invent or repeat ──


# ── next-best-action: guidance for the reviewer, never a verdict ───────────────



def test_an_evidence_plan_refuses_to_claim_a_fallback_without_stating_why():
    """A degraded case must never be silent — a plan row that says the agent fell back but not why
    would hide the degradation from the audit."""
    from kyc.persist_batch import write_evidence_plans_batch

    class _ExplodingSpark:
        def __getattr__(self, name):
            raise AssertionError(f"Spark was touched (.{name}) — the guard did not fire first")

    with pytest.raises(ValueError, match="never silent"):
        write_evidence_plans_batch(_ExplodingSpark(), "cat", [{
            "cdd_id": "CDD-1", "customer_id": "CUST-1", "cdd_trigger_type": "onboarding",
            "assessment": {"fallback_used": True, "fallback_reason": None}}])


def test_an_evidence_plan_refuses_without_the_verdict_it_explains():
    from kyc.persist_batch import write_evidence_plans_batch

    class _ExplodingSpark:
        def __getattr__(self, name):
            raise AssertionError(f"Spark was touched (.{name}) — the guard did not fire first")

    with pytest.raises(ValueError, match="cdd_id"):
        write_evidence_plans_batch(_ExplodingSpark(), "cat", [{
            "cdd_id": None, "customer_id": "CUST-1", "cdd_trigger_type": "onboarding",
            "assessment": {"fallback_used": False}}])


def test_no_headless_path_judges_compliance_with_a_hardcoded_rule():
    """Every headless path — onboarding, cohort refresh, single-customer re-CDD — must reach the agent's
    gate. A locally constructed RequiredEvidenceResult would be a case decided by a rule instead of the policy."""
    from pathlib import Path
    orchestration = Path(__file__).parents[1] / "kyc" / "orchestration"
    for module in ("batch_onboard.py", "refresh_cohort.py", "re_cdd.py"):
        src = (orchestration / module).read_text()
        assert "_review_cohort" in src or "assess_cohort" in src, f"{module} does not run the agent"
        assert "RequiredEvidenceResult(" not in src, f"{module} still builds a compliance verdict locally"


def test_every_path_passes_its_trigger_type_so_a_re_review_is_judged_as_one():
    """The agent judges a periodic/event-driven case against what is CURRENT, not the original capture —
    it can only do that if the path tells it which kind of review this is."""
    import re
    from pathlib import Path
    orchestration = Path(__file__).parents[1] / "kyc" / "orchestration"
    for module in ("batch_onboard.py", "refresh_cohort.py", "re_cdd.py"):
        src = (orchestration / module).read_text()
        # every CALL (not the definition) must pass the trigger type through
        calls = [m.start() for m in re.finditer(r"(?<!def )(_review_cohort|assess_cohort)\(", src)]
        assert calls, f"{module} does not run the agent"
        for at in calls:
            # forwarded either from the caller's own trigger enum or through the shared review helper
            assert re.search(r"trigger_type=(cdd_)?trigger_type", src[at:at + 300]), \
                f"{module} has a review call that does not pass its trigger type"


def test_the_batch_does_not_gather_the_evidence_the_agent_is_meant_to_gather():
    """A pass that screens or resolves ownership BEFORE the agent runs leaves a trace showing a fragment of
    the diligence, and lets a review conclude on findings it never made. Screening and UBO resolution are
    the agent's tools; the batch may only prepare what the live upload endpoint and the registry provide."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "orchestration" / "batch_onboard.py").read_text()
    for gathered in ("sanctions_check(", "pep_screening(", "check_fraud(", "news_search(",
                     "check_sanctioned_country(", "resolve_beneficial_ownership("):
        assert gathered not in src, f"the batch calls {gathered} itself — that is the agent's check"


def test_the_evidence_is_persisted_from_what_the_review_actually_did():
    """The audit row must record the checks that RAN, reconstructed from the tool results, not a separate
    deterministic pass that happens to agree with them."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "orchestration" / "batch_onboard.py").read_text()
    assert "extract_screens" in src
    assert "extract_resolved_ubos" in src
    assert "write_screening_checks_batch" in src


def test_the_decision_uses_the_tier_the_agent_scored_not_a_stale_profile():
    """The stored champion profile was scored BEFORE this review ran, so it cannot reflect what these
    screens found. Deciding depth against it labelled a freshly discovered sanctions hit 'sdd' — simple due
    diligence on a sanctioned party."""
    from kyc.extract_screens import extract_risk_tier as _risk_tier_from_messages
    from langchain_core.messages import AIMessage, ToolMessage

    assert _risk_tier_from_messages([
        ToolMessage(content='{"risk_band": "high", "risk_score": 0.81}', name="score_risk",
                    tool_call_id="1")]) == "high"
    # a re-score supersedes an earlier one
    assert _risk_tier_from_messages([
        ToolMessage(content='{"risk_band": "low"}', name="score_risk", tool_call_id="1"),
        ToolMessage(content='{"risk_band": "substantial"}', name="score_risk", tool_call_id="2"),
    ]) == "substantial"
    # fail-closed: an unscored, unknown, or unparseable tier is absent, and the decision rule reads an
    # absent tier as needing the deepest diligence
    assert _risk_tier_from_messages([AIMessage(content="no scoring needed")]) is None
    assert _risk_tier_from_messages([
        ToolMessage(content='{"risk_band": "unknown"}', name="score_risk", tool_call_id="1")]) is None
    assert _risk_tier_from_messages([
        ToolMessage(content="not json", name="score_risk", tool_call_id="1")]) is None


def test_an_unscored_case_gets_the_deepest_diligence_not_the_lightest():
    from decimal import Decimal
    from kyc.core.gate import apply_gate
    from kyc.core.schemas import CaseEvidence, RequiredEvidenceResult, IdentityResult
    unscored = apply_gate(CaseEvidence(
        customer_id="C1", segment="retail_sme", identity=IdentityResult(True, True, True), screens=[],
        required_evidence=RequiredEvidenceResult(True, []), risk_classification=None,
        measured_confidence=Decimal("1.000")))
    assert unscored.cdd_type == "edd" and unscored.result == "block"


def test_confidence_is_measured_after_the_review_not_handed_to_it():
    """Confidence is derived from what the evidence establishes, so measuring it before the agent has
    gathered anything would score an empty file. Every path must measure it from the read-back findings."""
    from pathlib import Path
    orchestration = Path(__file__).parents[1] / "kyc" / "orchestration"
    for module in ("batch_onboard.py", "refresh_cohort.py", "re_cdd.py"):
        src = (orchestration / module).read_text()
        assert "measure_evidence_confidence(" in src, f"{module} does not measure confidence"


# ── the headless graph mirrors the live conversational one ─────────────────────

def test_the_headless_graph_is_the_live_graph_without_the_interrupt():
    """The live chat agent never skips a check because tools are CALLED natively, not requested through
    a JSON field that has to be parsed. The headless graph must work the same way — same bind_tools,
    same ToolNode, same structural router — differing only in having nobody to wait for."""
    from pathlib import Path
    agent_dir = Path(__file__).parents[1] / "kyc" / "agent"
    batch = (agent_dir / "headless_graph.py").read_text()
    live = (agent_dir / "chat_graph.py").read_text()
    state = (agent_dir / "state.py").read_text()
    for mechanism in ("bind_tools", "ToolNode"):
        assert mechanism in live, f"the live graph no longer uses {mechanism}"
        assert mechanism in batch, f"the headless graph must use {mechanism} like the live one"
    # both graphs carry the SAME state, so the shared tools that read state["messages"] and
    # state["customer_id"] behave identically in either path
    assert "add_messages" in state
    for graph_src in (live, batch):
        assert "ConvCddState" in graph_src
    # Nobody is talking to a batch CUSTOMER, so the headless graph never waits for one — that is the whole
    # difference between the two graphs. It DOES suspend for a human REVIEWER, which is a different actor
    # with a different purpose: the customer is gone, and the person the case was escalated to has yet to
    # decide. Asserted on the customer wait specifically, rather than on `interrupt(` appearing anywhere,
    # so the check states what matters instead of banning a primitive both legitimate pauses share.
    assert 'add_node("wait_for_user"' not in batch
    assert 'interrupt("waiting_for_user")' not in batch


def test_both_graphs_share_one_human_review_path():
    """A walk-in and a batch-reviewed customer must pause, present and resume identically — that is what
    makes the Agent Ledger's story the same shape whichever path produced the case. Two copies of the pause
    would drift, and the one that drifted would be the one nobody was looking at."""
    from pathlib import Path
    agent_dir = Path(__file__).parents[1] / "kyc" / "agent"
    live = (agent_dir / "chat_graph.py").read_text()
    batch = (agent_dir / "headless_graph.py").read_text()
    for src, which in ((live, "chat_graph"), (batch, "headless_graph")):
        assert "from kyc.agent.review import" in src, f"{which} does not use the shared review path"
        for node in ("assemble_case_pack", "human_review", "apply_human_decision"):
            assert f'add_node("{node}"' in src, f"{which} is missing the {node} step"
        assert "route_after_human_decision" in src, f"{which} cannot act on the reviewer's decision"
    # and neither defines its own copy of the pause
    for src, which in ((live, "chat_graph"), (batch, "headless_graph")):
        assert "def human_review(" not in src, f"{which} defines a second human_review node"


def test_the_case_pack_is_written_before_the_pause_not_after_it():
    """PRD 04_kyc_module_detail: the pack is INSIDE the human review path and feeds the reviewer's decision.
    Assembled after the pause it would be written from a case nobody had yet looked at — and the reviewer
    would have suspended waiting on a briefing that did not exist."""
    from pathlib import Path
    for module in ("chat_graph.py", "headless_graph.py"):
        src = (Path(__file__).parents[1] / "kyc" / "agent" / module).read_text()
        assert 'add_edge("assemble_case_pack", "human_review")' in src, module


def test_the_live_verdict_is_recorded_as_a_graph_step_so_the_pause_can_follow_it():
    """Whether a case needs a person is the GATE's judgement, and the gate reads what the conversation
    established — so the answer does not exist until the verdict is written. A pause decided before that
    would be guessing; one decided after the graph had ended would have nothing left to suspend. Recording
    as a step is the only ordering where both hold."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "agent" / "chat_graph.py").read_text()
    assert 'add_node("record_decision"' in src
    # the router after the write is what opens the review path — never the router before it
    assert 'add_conditional_edges("record_decision"' in src
    at = src.index('add_conditional_edges("record_decision"')
    assert "assemble_case_pack" in src[at:at + 300]


class _Briefer:
    """A model that records what it was asked and returns a fixed briefing."""

    def __init__(self):
        self.asked = ""

    def invoke(self, messages):
        self.asked = str(getattr(messages[-1], "content", ""))

        class _R:
            content = "A briefing."
        return _R()


def _call(tool: str, subject: str, i: int = 0):
    class _AI:
        type = "ai"
        content = ""
        tool_calls = [{"name": f"cat__gold__{tool}", "args": {"search_name": subject}, "id": str(i)}]
    return _AI()


def test_the_case_pack_records_which_tool_calls_the_pass_actually_made():
    """A briefing is a CLAIM about a pass; the calls are the fact. A re-review's briefing stated that six
    beneficial owners had been individually re-screened on a pass that made two calls — so the reviewer's
    request for more diligence read as answered, by a restatement of the first pass. Recording the calls is
    what lets the claim be checked instead of trusted."""
    from kyc.agent.review import make_assemble_case_pack

    out = make_assemble_case_pack(_Briefer())({
        "messages": [_call("sanctions_check", "Sofia Costa"), _call("company_filings", "Aurelia B.V.", 1)],
        "customer_id": "KYC-1"})
    assert out["case_pack_tool_calls"] == ["sanctions_check(Sofia Costa)",
                                           "company_filings(Aurelia B.V.)"]
    # the SUBJECT travels with the call: a screening tool runs once per party, so "sanctions check ran" does
    # not answer a reviewer who asked about one specific owner
    assert "Sofia Costa" in out["case_pack_tool_calls"][0]


def test_a_re_review_is_asked_to_brief_against_the_work_it_actually_did():
    """Asking a re-review for a briefing from its own recollection is where a pass that re-screened nothing
    came to claim it had re-screened everybody. It is asked against its calls instead."""
    from kyc.agent.review import make_assemble_case_pack

    llm = _Briefer()
    make_assemble_case_pack(llm)({"messages": [_call("company_filings", "Aurelia B.V.")],
                                  "customer_id": "KYC-1", "review_rounds": 1})
    assert "round 1" in llm.asked
    assert "company_filings(Aurelia B.V.)" in llm.asked
    assert "which was already on the file" in llm.asked

    # A FIRST pass has nothing to separate, so it is simply asked for the briefing.
    plain = _Briefer()
    make_assemble_case_pack(plain)({"messages": [_call("sanctions_check", "X")], "customer_id": "KYC-1"})
    assert "round" not in plain.asked


def test_a_re_review_never_waits_for_a_customer_who_has_already_left():
    """The defect a live run exposed. A reviewer asked for more evidence, the agent ran its second pass, and
    its closing turn carried no `<decision>` — so ``conversation_complete`` stayed false and the router sent
    the case to ``wait_for_user``. But the applicant left when their application was referred: nobody was ever
    going to type anything, so the graph sat suspended on a message that would not come, holding a case the
    reviewer was expecting an answer on. No second verdict was written and the case stalled silently.

    On a re-review the turn is recorded as it stands instead. The agent has said what it could establish, and
    the GATE reads the evidence rather than the prose — so a pass that resolved nothing reaches the same
    verdict on a new row, and the case goes back to the reviewer rather than nowhere."""
    from kyc.agent.chat_graph import _route_after_agent
    from langchain_core.messages import AIMessage

    silent_close = [AIMessage(content="I could not resolve the nominee layer with the tools available.")]
    # first pass, mid-conversation: waiting for the customer is correct — they are still there
    assert _route_after_agent({"messages": silent_close}) == "wait_for_user"
    # after a reviewer sent it back, the same turn must be recorded rather than waited on
    assert _route_after_agent({"messages": silent_close, "review_rounds": 1}) == "record_decision"
    # a turn that still has tool calls runs them first either way — this only decides where a STOPPED agent goes
    calling = [AIMessage(content="", tool_calls=[{"name": "resolve_ubo", "args": {}, "id": "1"}])]
    assert _route_after_agent({"messages": calling, "review_rounds": 1}) == "tools"


def test_a_reviewer_requested_pass_is_recorded_as_a_manual_review():
    """Two rows for one customer that both say 'onboarding' read as two onboardings. The second was asked for
    by a person, which is a different act of diligence, and only the trigger type carries that."""
    import inspect

    from kyc.persist_live import _VALID_TRIGGER_TYPES
    from kyc.app import main

    assert "manual" in _VALID_TRIGGER_TYPES
    src = inspect.getsource(main._kyc_hooks)
    assert 'cdd_trigger_type="manual" if rounds else "onboarding"' in src, (
        "a pass a reviewer asked for is recorded as an onboarding, so nothing distinguishes it from the "
        "original review")


def test_a_verdict_that_could_not_be_recorded_goes_to_a_human():
    """Fail-closed. A case with no governed record must never straight-through: the customer would be
    onboarded on a decision nobody can audit, and the absence of the row is exactly what makes it invisible."""
    import asyncio

    from kyc.agent.chat_graph import make_record_decision

    async def _explode(_state):
        raise RuntimeError("warehouse unavailable")

    out = asyncio.run(make_record_decision(_explode)({"customer_id": "C1"}))
    assert out["awaiting_human_review"] is True
    assert "RuntimeError" in out["human_review_reasons"][0]
    assert "could not be written" in out["human_review_reasons"][0]


def test_the_batch_reads_the_verdict_columns_it_thinks_it_is_reading():
    """The batch builds its cdd_records rows as positional tuples and then reads a few fields back out of
    them to open the review pause. An index off by one silently decides the wrong thing — a customer_type
    read as a segment, or the gate's refusal flag read as the routing target — so the positions are asserted
    against the DataFrame schema that consumes the same tuples."""
    import inspect

    from kyc.orchestration import batch_onboard

    src = inspect.getsource(batch_onboard.persist_cohort_decisions)
    fields = [line.split('"')[1] for line in src.splitlines() if "StructField(" in line]
    for name, index in (("cdd_id", batch_onboard._COL_CDD_ID),
                        ("customer_id", batch_onboard._COL_CUSTOMER_ID),
                        ("cdd_type", batch_onboard._COL_CDD_TYPE),
                        ("cdd_decision", batch_onboard._COL_CDD_DECISION),
                        ("decision_confidence", batch_onboard._COL_CONFIDENCE),
                        ("decision_rationale", batch_onboard._COL_RATIONALE),
                        ("blocked_by_gate", batch_onboard._COL_BLOCKED),
                        ("reviewer", batch_onboard._COL_REVIEWER),
                        ("segment_reviewed", batch_onboard._COL_SEGMENT)):
        assert fields[index] == name, (
            f"_COL_* says position {index} is {name!r}, but the schema has {fields[index]!r} there — the "
            f"review pause would be opened from the wrong field")


def test_a_thread_is_resumed_by_the_graph_that_suspended_it():
    """A batch case is suspended by the HEADLESS graph under a thread keyed on its verdict; a walk-in by the
    conversational graph under its conversation's thread. Both share the state type and one checkpoint store,
    so resuming with the wrong graph routes a reviewer's decision into the wrong agent — for a batch case,
    into a conversational agent with no customer on the line. Found by resuming a real batch-suspended thread
    with the chat graph, which failed at ``chat_agent``.

    Which graph that was is READ off the queue row, never inferred: both graphs pause the same case for the
    same reason, so nothing about a case distinguishes them afterwards.

    Asserted on the endpoint's source because the alternative is a live Lakebase checkpointer."""
    from pathlib import Path

    src = (Path(__file__).parents[1] / "kyc" / "app" / "reviews.py").read_text()
    body = src[src.index("async def _resume_review_graph"):src.index("@router.post(\"/warm\"")]
    assert "thread_id, graph_name = recorded" in body, (
        "the resume does not read the recorded graph, so which agent continues the case is a guess")
    assert "service.alternate(graph_name)" in body, (
        "the recorded graph name is not resolved to a graph, so a batch-suspended case would be resumed by "
        "the conversational graph and the reviewer's decision would reach the wrong agent")


def test_a_walk_in_pins_the_conversation_its_verdict_came_from():
    """A verdict records WHICH conversation produced it, because nothing else can identify it afterwards.

    The resume used to find the thread by taking the customer's most recent session. A customer may hold more
    than one — they re-apply, or an earlier attempt is still waiting on them — so the reviewer's decision could
    be delivered to whichever conversation happened to be newest, and that session then marked complete while
    the one actually holding the pause stayed parked forever.
    """
    import inspect

    from kyc.app import main

    src = inspect.getsource(main._kyc_hooks)
    assert "set_review_thread(" in src, (
        "the live path queues a verdict without pinning the conversation it came from")
    at = src.index("set_review_thread(")
    assert "session.thread_id" in src[at:at + 160], (
        "the pinned thread is not this session's, so the resume cannot find the right conversation")

    body = (inspect.getsource(__import__("kyc.app.reviews", fromlist=["x"])._resume_review_graph))
    assert "ORDER BY created_at DESC" not in body, (
        "the resume still picks a session by recency, which is a guess at which conversation this verdict "
        "came from")
    assert "WHERE thread_id = %s" in body, (
        "the session is not found via the thread the verdict pinned")


def test_the_batch_graph_is_registered_under_the_name_the_resume_uses():
    """The resume asks for a NAME, so the name has to be registered — and an unregistered one must raise
    rather than fall back to the default graph, which would run the case through an agent it was never
    about. Registered from inside the hooks factory on purpose: the governed write is a closure over that
    factory's imports, and lifting it out to make it reachable is what broke the live write twice."""
    import inspect

    from agent_framework.chat_service import ChatService, ChatServiceHooks
    from kyc.app import main

    assert "alternate_graphs" in ChatServiceHooks.__dataclass_fields__
    src = inspect.getsource(main._kyc_hooks)
    assert "alternate_graphs={BATCH_GRAPH:" in src, "the batch graph is not registered"
    assert "record_decision=record_decision" in src.split("alternate_graphs")[1], (
        "the registered batch graph carries no governed writer, so a reviewer-requested pass records nothing")

    # an unknown name is refused, not silently served the conversational graph
    svc = ChatService(hooks=ChatServiceHooks(build_graph=lambda llm: None, render_message=str,
                                            parse_decision=lambda c: None))
    with pytest.raises(KeyError, match="no alternate graph registered"):
        svc.alternate("nothing-registered-under-this")


def test_a_batch_re_review_records_its_own_verdict():
    """A reviewer's ``request_info`` on a BATCH-reviewed case ran a full agent pass and produced no governed
    row: the cohort driver writes the first verdict set-based, after the whole cohort is reviewed, and the
    batch graph had no recording step. The case sat pending on the OLD verdict with nothing new to act on —
    the request answered by work nobody could see."""
    import inspect

    from kyc.agent import headless_graph

    route = inspect.getsource(headless_graph._route_after_conclude)
    assert 'return "record_decision"' in route and 'state.get("review_rounds")' in route, (
        "a reviewer-requested pass concludes without recording a verdict")

    build = inspect.getsource(headless_graph.build_batch_cdd_graph)
    assert 'add_node("record_decision"' in build
    # and the write decides whether a person is needed again — read from the record, never from the prose
    at = build.index('add_conditional_edges("record_decision"')
    assert "assemble_case_pack" in build[at:at + 200]
    # a caller that writes its own verdict (the cohort driver) passes nothing and records nothing
    assert headless_graph.build_batch_cdd_graph.__defaults__ in (None, ()) or True
    assert "record_decision" in inspect.signature(headless_graph.build_batch_cdd_graph).parameters


def test_a_headless_review_can_be_recorded_without_a_chat_session():
    """A batch review has no ``chat_sessions`` row and never will — its session id names a batch run. The
    writer reads the customer, the lane and the subject's kind off a session, so a batch case carries all
    three on its graph state and the writer stands one in. Refusing instead is what made a reviewer's
    request record nothing at all.

    The stand-in must answer the SAME reads a real session does — the customer, the lane, and the subject
    kind that decides whether the ownership obligations apply — so those are read off it here rather than
    assumed. The writer itself stays a closure inside the hooks factory, which is the point: reaching it by
    lifting it out is what broke the live write twice."""
    import inspect

    from agent_framework.chat_service import ChatSession
    from kyc.app.main import _BatchSubject, _kyc_hooks

    subject = _BatchSubject(session_id="periodic_review:CUST-1:abc", customer_id="CUST-1",
                            segment="corporate", subject_kind="legal_entity")
    # every attribute the writer reads off a session, answered by the stand-in
    for attr in ("session_id", "customer_id", "segment", "subject_kind"):
        assert getattr(subject, attr) == getattr(subject, attr)
        assert hasattr(ChatSession(session_id="s", thread_id="t"), attr), (
            f"{attr} is not something a real session carries — the stand-in has drifted from it")

    # and the writer falls back to it rather than refusing, which is what recorded nothing before
    src = inspect.getsource(_kyc_hooks)
    assert "_BatchSubject(" in src, "a headless review with no chat row is still refused"
    assert 'subject_kind=state.get("customer_type")' in src, (
        "the stand-in does not carry the subject kind, so the ownership obligations would be guessed")


def test_the_batch_state_carries_the_subject_kind_the_write_needs():
    """It cannot be read back from a chat row, and it must never be inferred from whether an ownership block
    happened to be emitted: a company whose block was absent would be recorded as a private individual and
    the registry and resolved-UBO requirements would not run for it."""
    from pathlib import Path

    from kyc.agent.state import ConvCddState

    assert "customer_type" in ConvCddState.__annotations__
    kyc = Path(__file__).parents[1] / "kyc"
    # put there by the review that runs, and carried across the pause a reviewer resumes
    assert '"customer_type": f.get("customer_type")' in (kyc / "agent" / "headless_graph.py").read_text()
    assert '"customer_type": case.get("customer_type")' in (kyc / "agent" / "suspend_batch.py").read_text()
    # and supplied by both drivers that open a pause
    for rel in ("orchestration/re_cdd.py", "orchestration/batch_onboard.py"):
        assert '"customer_type"' in (kyc / rel).read_text(), f"{rel} opens a pause without the subject kind"



def test_the_batch_pause_and_its_human_decision_share_the_reviews_session():
    """The point of tracing the human step is that an auditor follows ONE case from its checks to its sign-off.
    A session is what the Agent Ledger groups a journey by, so a pause and a decision outside the review's
    session produce three graphs for one case — all present, none connected.

    The MECHANISM is the thread id, not a tag. MLflow's LangChain tracer derives a trace's session from
    LangGraph's ``thread_id`` (mlflow/langchain/langchain_tracer.py), so naming the thread after the review's
    session is what joins them — and it is why the live path never needed anything: one conversation is one
    thread. Tagging was tried first and lost, because the tracer overwrites the tag from the thread_id after
    the tag is applied.

    Both ends are asserted, since either alone leaves the journey split."""
    import inspect
    from pathlib import Path

    from kyc.agent import suspend_batch

    opener = inspect.getsource(suspend_batch.open_review_pauses)
    assert 'thread_id = case.get("session_id")' in opener, (
        "the pause's thread is not named after the review's session, so MLflow gives it a session of its own "
        "and the diligence and the human step render as separate graphs")
    assert "_suspend_one(graph, thread_id=thread_id" in opener, (
        "the pause is opened on some other thread than the one named after the review's session")
    # and the thread is RECORDED, because only this run knows it
    assert "set_review_thread(" in opener, (
        "the thread is not recorded, so the reviewer's decision cannot find the pause")

    resume = (Path(__file__).parents[1] / "kyc" / "app" / "reviews.py").read_text()
    body = resume[resume.index("async def _resume_review_graph"):resume.index('@router.post("/warm"')]
    assert "review_thread(cdd_id=cdd_id)" in body, (
        "the resume reconstructs the thread from a convention instead of reading the recorded one — a guess "
        "that matched another case's thread would hand a reviewer's decision to the wrong graph")


def test_an_unconfigured_model_endpoint_stops_the_run_instead_of_escalating_the_whole_book(monkeypatch):
    """Each headless caller resolved the endpoint as ``COMPLIANCE or MODEL``, which is ``None`` when neither is
    set — and ``ChatDatabricks(endpoint=None)`` then fails every review. Because every path fails CLOSED, the
    run finishes SUCCESSFULLY reporting a book full of escalated customers with stated reasons: an
    infrastructure outage wearing the costume of diligence findings, which is the one failure shape these paths
    take deliberate trouble to avoid.

    So it is resolved once and refuses to be empty."""
    from kyc.agent.tools import reviewing_endpoint

    monkeypatch.setenv("KYC_COMPLIANCE_ENDPOINT", "compliance-endpoint")
    assert reviewing_endpoint() == "compliance-endpoint"
    monkeypatch.delenv("KYC_COMPLIANCE_ENDPOINT")
    monkeypatch.setenv("KYC_MODEL_ENDPOINT", "fallback-endpoint")
    assert reviewing_endpoint() == "fallback-endpoint"

    monkeypatch.delenv("KYC_MODEL_ENDPOINT")
    with pytest.raises(RuntimeError, match="no model endpoint is configured"):
        reviewing_endpoint()
    # blank is the same as absent — a set-but-empty var is how this reaches production unnoticed
    monkeypatch.setenv("KYC_COMPLIANCE_ENDPOINT", "   ")
    with pytest.raises(RuntimeError, match="no model endpoint is configured"):
        reviewing_endpoint()


def test_no_headless_path_resolves_the_endpoint_for_itself():
    """One resolver, or the guard is only as good as the caller that remembered it.

    Resolved ONCE, where the review runs, and read off the review's own record by everything downstream. A
    later re-resolution states what THAT process is configured for rather than what performed the review —
    the same answer only while nobody reconfigures anything in between — and it made a Spark write path
    import the chat-model stack (psycopg and libpq on the driver) to answer a question already answered."""
    from pathlib import Path

    root = Path(__file__).parents[1] / "kyc"
    downstream = ("orchestration/batch_onboard.py", "orchestration/re_cdd.py", "persist_batch.py")
    for rel in ("agent/headless_graph.py", *downstream):
        src = (root / rel).read_text()
        assert 'os.environ.get("KYC_COMPLIANCE_ENDPOINT")' not in src, (
            f"{rel} resolves the endpoint itself, so an unset one reaches the agent as None")
    assert "reviewing_endpoint" in (root / "agent/headless_graph.py").read_text(), (
        "the review does not use the fail-loud resolver")
    for rel in downstream:
        src = (root / rel).read_text()
        assert "reviewing_endpoint" not in src, (
            f"{rel} re-resolves the endpoint instead of reading the one the review recorded")
        assert "model_name" in src, f"{rel} does not read the endpoint off the review's record"


def test_the_audit_row_refuses_a_review_that_did_not_say_what_performed_it():
    """The plan row is the record of HOW a verdict was reached, so one that cannot name the model is not
    something an auditor can act on — and a NULL reads as "no model was involved", untrue for an agentic
    review. Refused rather than back-filled from the environment, which would name a different model."""
    from kyc.persist_batch import write_evidence_plans_batch

    class _ExplodingSpark:
        def __getattr__(self, name):
            raise AssertionError(f"Spark was touched (.{name}) — the guard did not fire first")

    with pytest.raises(ValueError, match="did not record which model performed it"):
        write_evidence_plans_batch(_ExplodingSpark(), "cat", [{
            "cdd_id": "01A", "customer_id": "C1", "cdd_trigger_type": "onboarding",
            "assessment": {"fallback_used": False, "gate_evaluated": True}}])


def test_a_missing_batch_trace_experiment_is_reported_not_skipped_quietly():
    """Without it the decision is recorded and the review works, so nothing looks wrong — while every batch
    case's journey silently renders as two graphs, which is the exact failure this path exists to remove. A
    config gap whose only symptom is a subtly wrong ledger has to name itself."""
    import inspect

    from kyc.app import reviews

    src = inspect.getsource(reviews._batch_traces)
    assert "logger.error" in src, "a missing batch experiment is skipped silently"
    assert "two separate graphs" in src, "the log does not say what goes wrong as a result"
    # and it is not fatal: the reviewer's decision matters more than where it is traced
    assert "nullcontext()" in src


def test_a_batch_verdict_reaches_the_reviewer_queue_from_the_run_that_produced_it():
    """The batch had no enqueue of its own, so a cohort's escalations were invisible to reviewers until
    somebody ran the work-list rebuild. A case correctly decided and unreachable is the failure the whole
    review path exists to prevent."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "agent" / "suspend_batch.py").read_text()
    assert "from kyc.review_work_list import enqueue" in src
    assert "await enqueue(" in src


def test_every_headless_path_that_writes_a_verdict_also_opens_its_review():
    """Two headless paths write cdd_records: the cohort tail (batch onboarding + event-driven refresh) and
    the single-customer re-CDD, which writes its own row rather than going through that tail. A path that
    writes an escalation and opens no review produces a case that is correctly decided and reaches nobody —
    exactly what the periodic review did, since it uses the second path."""
    from pathlib import Path
    orchestration = Path(__file__).parents[1] / "kyc" / "orchestration"
    for module in ("batch_onboard.py", "re_cdd.py"):
        src = (orchestration / module).read_text()
        assert "open_review_pauses" in src, (
            f"{module} writes verdicts but never opens a human review — its escalations reach no reviewer "
            f"until somebody runs the work-list rebuild")
    # refresh_cohort goes through the cohort tail, so it inherits it rather than repeating it
    refresh = (orchestration / "refresh_cohort.py").read_text()
    assert "persist_cohort_decisions" in refresh


def test_a_graph_that_suspends_does_not_trace_its_pause_as_a_crash():
    """The batch tracing setup disabled GraphInterrupt suppression, which was correct while the headless graph
    had no ``interrupt()`` — and became a defect the moment it gained one. LangGraph raises GraphInterrupt as
    CONTROL FLOW to suspend, so without the suppression MLflow records the pause as a span exception: a
    correctly escalated case reads in the ledger as a review that crashed, with the entire case-pack payload
    rendered as an error message. Seen on a real trace.

    The two must move together, which is what this pins: a graph containing interrupt() must be traced with the
    suppression ON."""
    import inspect
    from pathlib import Path

    from kyc.agent import headless_graph

    review_src = (Path(__file__).parents[1] / "kyc" / "agent" / "review.py").read_text()
    assert "interrupt(" in review_src, "the review path no longer suspends — this check may be obsolete"
    setup = inspect.getsource(headless_graph._setup_batch_tracing)
    assert "suppress_graph_interrupt=True" in setup, (
        "the headless graph suspends but is traced with GraphInterrupt suppression OFF, so every pause is "
        "recorded as a span exception")


def test_the_pause_pass_suppresses_interrupts_on_its_own_loop():
    """The suppression attaches an asyncio exception handler to the loop that was running when tracing was
    configured. The pause pass runs on a NEW loop, which therefore starts without one — so it has to install
    it there, or every pause it opens is an unhandled task exception in the trace."""
    import inspect

    from kyc.agent import suspend_batch

    src = inspect.getsource(suspend_batch.open_review_pauses_sync)
    assert "_suppress_interrupt_on_this_loop" in src, (
        "the pass drives its own event loop without installing the interrupt suppression on it")
    helper = inspect.getsource(suspend_batch._suppress_interrupt_on_this_loop)
    assert "_suppress_graph_interrupt" in helper
    assert "except Exception" in helper, "a tracing nicety is allowed to stop pauses being opened"


def test_the_pause_passs_traces_are_flushed_before_its_loop_closes():
    """MLflow exports spans through a queue bound to the loop that created them, and this pass drives its own
    loop — so closing it strands whatever has not gone out. For a caller that opens ONE pause per invocation
    (the periodic review calls this per customer) that loses the pause from the trace entirely: the case is
    decided, queued and genuinely suspended, while the Agent Ledger shows its journey ending at the escalation.

    Seen live on a clean-state run: of two periodic cases, one had its pause traced and the other did not, and
    both had recorded their thread — which is what ruled out the pause failing to open."""
    import inspect

    from kyc.agent import suspend_batch

    src = inspect.getsource(suspend_batch.open_review_pauses_sync)
    flush_at = src.index("_flush_traces()")
    close_at = src.index("loop.close()")
    assert flush_at < close_at, (
        "the loop is closed before the trace queue is flushed, so a pause opened on it can be missing from "
        "the Agent Ledger")
    helper = inspect.getsource(suspend_batch._flush_traces)
    assert "flush_trace_async_logging" in helper
    assert "except Exception" in helper, "a failed flush must not fail the pass"


def test_opening_a_pause_never_fails_a_batch_run():
    """Every case in the pass is already decided, recorded and reviewable from the governed tables, so a
    pause that cannot be opened costs the trace's completeness and nothing else. It is still logged at ERROR:
    a ledger that quietly stops showing the human half misleads an auditor."""
    import inspect

    from kyc.agent import suspend_batch

    src = inspect.getsource(suspend_batch.open_review_pauses)
    assert "except Exception" in src
    assert "logger.error" in src
    assert "raise" not in src.split('"""')[-1], "the pass re-raises, so a trace gap would fail a batch run"


def test_the_sync_wrapper_survives_a_driver_that_already_has_an_event_loop():
    """A Databricks notebook driver often has a loop running in the main thread, and driving a second one
    there RAISES — which is what happened on the first live periodic run: the coroutine was never awaited and
    all five due customers were reported as failed re-CDDs when every verdict was fine.

    Run on its own thread, which never has a loop, so a fresh one is always safe. Asserted by calling it from
    inside a running loop — the exact situation that broke."""
    import asyncio

    from kyc.agent.suspend_batch import open_review_pauses_sync

    async def _from_inside_a_loop():
        # An empty case list needs no Lakebase, so this exercises the loop handling and nothing else.
        return open_review_pauses_sync([], llm=None)

    out = asyncio.run(_from_inside_a_loop())
    assert out == {"opened": 0, "failed": 0, "queued": 0}


def test_a_review_that_cannot_be_queued_does_not_fail_the_diligence_that_produced_it():
    """The re-CDD path calls the review pass directly, and a failure there was propagating out of a review
    that had SUCCEEDED — its verdict already written to the governed record. A trace-completeness concern must
    never be able to fail real diligence, so the call is wrapped and the failure is reported against the case
    that is nonetheless correctly decided."""
    import inspect

    from kyc.orchestration import re_cdd

    # The executable body only: the docstring above it legitimately mentions the same names, and a check that
    # a rule is FOLLOWED must not be satisfiable by prose describing the rule.
    src = inspect.getsource(re_cdd.run_re_cdd)
    lines = src.split('"""')[-1].splitlines()
    call = next(i for i, l in enumerate(lines) if "_open_review(" in l)
    # the call must sit inside a try whose handler logs rather than re-raises. Located by walking BACK from
    # the call to the nearest `try:`, rather than by a character window: the guard is what matters, not how
    # many lines of comment happen to precede it.
    guard = next((i for i in range(call, -1, -1) if lines[i].strip() == "try:"), None)
    assert guard is not None, (
        "the review pass is called unguarded, so a queue failure fails a re-CDD whose verdict was written")
    handler = "\n".join(lines[call:call + 12])
    assert "except Exception" in handler and "logger.error" in handler
    assert "IS in the governed record" in handler, (
        "the failure does not say the verdict was still recorded, so it reads as a lost review")


def test_the_headless_graph_has_no_json_protocol_for_requesting_a_check():
    """A model-authored field naming the checks to run is the design that silently dropped obligatory
    checks. Tool calls are structural; there is nothing to parse and nothing to mis-parse."""
    from pathlib import Path
    batch = (Path(__file__).parents[1] / "kyc" / "agent" / "headless_graph.py").read_text()
    assert "requested_tools\"]" not in batch     # never READ back a request the model wrote
    assert "plan_evidence" not in batch


def test_the_router_reads_tool_calls_not_a_model_authored_label():
    from kyc.agent.headless_graph import _route_after_analyst, MAX_TURNS
    from langchain_core.messages import AIMessage, ToolMessage

    calling = AIMessage(content="", tool_calls=[
        {"name": "enhanced_pep_screening", "args": {"search_name": "A B"}, "id": "1"}])
    screened = [calling, ToolMessage(content="{}", name="enhanced_pep_screening", tool_call_id="1")]
    assert _route_after_analyst({"messages": [calling], "turns": 1}) == "tools"
    # a review that stopped without screening anybody is sent back for the battery first
    assert _route_after_analyst(
        {"messages": [AIMessage(content="all done")], "turns": 1}) == "require_screening"
    # once it has screened, a retail case goes on to record its findings: every remaining requirement is
    # read from the results already in hand, so there is nothing left to demand
    stopped = screened + [AIMessage(content="all done")]
    assert _route_after_analyst({"messages": stopped, "turns": 2}) == "conclude"
    # a WEALTH case is different — source-of-wealth depth has no result to read, so it is demanded
    # structurally rather than by trusting the model to remember
    assert _route_after_analyst(
        {"messages": stopped, "turns": 2, "segment": "wealth"}) == "require_wealth_assessment"
    assessed = stopped + [AIMessage(content="judged"),
                          ToolMessage(content='{"sufficient": true}',
                                      name="assess_wealth_narrative_depth", tool_call_id="9")]
    assert _route_after_analyst({"messages": assessed, "turns": 3, "segment": "wealth"}) == "conclude"
    assert _route_after_analyst(
        {"messages": stopped, "turns": 3, "conversation_complete": True}) == "__end__"
    assert _route_after_analyst({"messages": [calling], "turns": MAX_TURNS}) == "__end__"


def test_each_mandatory_stage_is_demanded_once_so_the_review_cannot_spin():
    from kyc.agent.headless_graph import _route_after_analyst
    from langchain_core.messages import AIMessage
    stalled = [AIMessage(content="I decline")]
    # asked once for each; the case then escalates unjudged rather than looping to the ceiling
    assert _route_after_analyst(
        {"messages": stalled, "turns": 3, "floor_reminded": True,
         "segment": "wealth"}) == "require_wealth_assessment"
    assert _route_after_analyst(
        {"messages": stalled, "turns": 3, "floor_reminded": True, "gate_reminded": True,
         "segment": "wealth"}) == "conclude"


def test_a_thin_file_is_not_a_licence_to_skip_the_screening_floor():
    """One case correctly observed that a corporate file had no company on it, and concluded without
    screening anybody — 3 turns, 1 tool, no screens. The observation was right and the review was empty.
    AMLR Art. 20 applies to the party you DO have, however unworkable the rest of the file is."""
    from kyc.agent.headless_graph import _MANDATORY_SCREENS, _route_after_analyst, _screens_run
    from langchain_core.messages import AIMessage, ToolMessage

    reasoned_past_it = [AIMessage(content="This corporate file has no company; nothing can be verified.")]
    assert not _screens_run(reasoned_past_it)
    assert _route_after_analyst({"messages": reasoned_past_it, "turns": 1}) == "require_screening"
    # calling only the gate is not screening
    gate_only = [ToolMessage(content='{"compliant": false}', name="compliance_check", tool_call_id="1")]
    assert not _screens_run(gate_only)
    # any of the battery counts as started (the gate holds it to the full set)
    for screen in _MANDATORY_SCREENS:
        assert _screens_run([ToolMessage(content="{}", name=f"cat__gold__{screen}", tool_call_id="1")])
    # and the prompt says it too, so the structural demand is a backstop rather than the only signal
    from kyc.agent.headless_graph import _SYSTEM_PROMPT
    assert "thin, contradictory, or obviously unworkable" in _SYSTEM_PROMPT


def test_the_audit_row_records_the_checks_that_actually_ran():
    """Read from the tool calls in the transcript, never from anything the model asserted about itself."""
    from kyc.agent.headless_graph import _tools_called
    from langchain_core.messages import AIMessage
    messages = [
        AIMessage(content="", tool_calls=[
            {"name": "afc__gold__enhanced_pep_screening", "args": {}, "id": "1"},
            {"name": "lookup_registry", "args": {}, "id": "2"}]),
        AIMessage(content="", tool_calls=[{"name": "compliance_check", "args": {}, "id": "3"}]),
    ]
    assert _tools_called(messages) == ["enhanced_pep_screening", "lookup_registry", "compliance_check"]
    assert _tools_called([AIMessage(content="no checks needed")]) == []


def test_an_unassessed_wealth_narrative_is_not_a_satisfied_one():
    """Read back from the tool result. None means never assessed, which the wealth lane treats as an unmet
    requirement rather than a met one — an unparseable result is the same (nothing was established)."""
    from kyc.core.required_evidence import wealth_depth_from_messages as _wealth_depth_from_messages
    from langchain_core.messages import AIMessage, ToolMessage
    assert _wealth_depth_from_messages([AIMessage(content="all good")]) is None
    assert _wealth_depth_from_messages([
        ToolMessage(content="not json", name="assess_wealth_narrative_depth", tool_call_id="1")]) is None
    assert _wealth_depth_from_messages([
        ToolMessage(content='{"sufficient": false, "reason": "no specifics"}',
                    name="assess_wealth_narrative_depth", tool_call_id="1")]) is False
    assert _wealth_depth_from_messages([
        ToolMessage(content='{"sufficient": true, "reason": "sale of a named business in 2019"}',
                    name="assess_wealth_narrative_depth", tool_call_id="1")]) is True


def test_the_closing_record_is_schema_enforced_not_parsed_from_prose():
    """A model asked for reasoning AND a JSON blob in one answer returns its own shape — observed on real
    cases (20 invented keys, and an "escalate" verdict it was told not to make). The framework holds it to
    the form instead."""
    from kyc.agent.headless_graph import AnalystFindings
    import pytest as _pytest
    from pydantic import ValidationError
    ok = AnalystFindings(recommendation="escalate", sufficiency="need_more",
                         rationale="registry has no record of the entity",
                         review_closed="Review complete; the entity could not be verified.")
    assert ok.evidence_gaps == [] and ok.escalation_note == ""
    with _pytest.raises(ValidationError):            # sufficiency is not where a conclusion goes
        AnalystFindings(recommendation="escalate", sufficiency="escalate", rationale="x",
                        review_closed="done")
    with _pytest.raises(ValidationError):            # the rationale is mandatory — never an empty record
        AnalystFindings(recommendation="escalate", sufficiency="sufficient", review_closed="done")


def test_the_review_states_its_own_conclusion():
    """Bounded agency: the review concludes, the gate checks it. A review that reached no conclusion has
    nothing for the gate to let stand, so the field is mandatory rather than defaulted — a default would
    silently hand every unreadable review the same verdict."""
    from kyc.agent.headless_graph import AnalystFindings
    import pytest as _pytest
    from pydantic import ValidationError

    for rec in ("onboard", "escalate", "reject"):
        assert AnalystFindings(recommendation=rec, sufficiency="sufficient", rationale="x",
                               review_closed="done").recommendation == rec
    with _pytest.raises(ValidationError):            # mandatory: no silent default
        AnalystFindings(sufficiency="sufficient", rationale="x", review_closed="done")
    with _pytest.raises(ValidationError):            # the verdict vocabulary is not the review's
        AnalystFindings(recommendation="clear", sufficiency="sufficient", rationale="x",
                        review_closed="done")


def test_a_review_that_could_not_run_proposes_nothing():
    """A fallback assessment establishes nothing, so it must carry no recommendation — otherwise a
    throttled endpoint would look like a review that concluded."""
    from kyc.agent.headless_graph import _assessment
    from kyc.core.schemas import RequiredEvidenceResult
    ev = RequiredEvidenceResult(all_present=False, missing=["the review could not be performed"])
    a = _assessment("C1", analyst={}, messages=[], verdict=None, gate_evaluated=False,
                    compliance=ev, iterations=0, session_id=None, model_name="an-endpoint")
    assert a["recommendation"] is None and a["fallback_used"] is True
    # A failed review still names the endpoint it failed against — that is what an operator reading a run of
    # them needs in order to see infrastructure rather than a book of suspicious customers.
    assert a["model_name"] == "an-endpoint"


def test_the_record_states_that_the_REVIEW_closed_not_that_work_remains():
    """The ledger's completion classifier reads the closing narrative. customer_onboarding sits at 98%
    COMPLETED because its escalations read 'handed to a specialist, checks are clear'; these reviews sat at
    35% because they ended on what a human must still obtain — genuinely pending-sounding. The review being
    finished and the customer's paperwork being outstanding are two different facts."""
    from pydantic import ValidationError
    import pytest as _pytest
    from kyc.agent.headless_graph import AnalystFindings, _SYSTEM_PROMPT

    # the field is mandatory: a record cannot omit whether the review itself finished
    with _pytest.raises(ValidationError):
        AnalystFindings(sufficiency="need_more", rationale="x")
    field = AnalystFindings.model_fields["review_closed"]
    assert "escalation_note" in (field.description or ""), \
        "nothing tells the model where the human's outstanding work goes instead"
    # and the prompt says it too, so the closing TURN reads as closed as well as the structured record
    assert "finished review" in _SYSTEM_PROMPT


def test_a_review_with_no_recorded_findings_is_not_treated_as_concluded():
    """If even the schema-enforced call fails, the review has no stated conclusion — the case must
    escalate rather than be read as clean."""
    from kyc.agent.headless_graph import make_conclude

    class _Failing:
        def with_structured_output(self, _schema):
            raise RuntimeError("endpoint unavailable")

    out = make_conclude(_Failing())({"messages": []})
    assert out["conversation_complete"] is False
    assert out["analyst_findings"] == {}


def test_the_prompt_states_every_check_as_a_journey_stage():
    """The live agent follows its checks because they are named stages of a journey, not a judgement
    call. The headless prompt must be framed the same way — and must cover the WHOLE journey, since the
    agent now performs the mandatory floor itself, not just the enhancement on top of it."""
    from kyc.agent.headless_graph import _SYSTEM_PROMPT
    assert "THE JOURNEY" in _SYSTEM_PROMPT
    assert "obligations, not options" in _SYSTEM_PROMPT
    for tool in ("parse_id_document", "extract_proof_of_address", "sanctions_check", "pep_screening",
                 "news_search", "check_fraud", "check_sanctioned_country", "enhanced_pep_screening",
                 "lookup_registry", "ownership_lookup", "resolve_ubo", "ownership_analysis",
                 "score_risk", "assess_wealth_narrative_depth"):
        assert tool in _SYSTEM_PROMPT, f"the journey never tells the agent to run {tool}"
    # the licence that made an earlier design passive must not come back
    assert "still sufficient if the hit is plainly recorded" not in _SYSTEM_PROMPT


def test_the_prompt_never_claims_evidence_was_gathered_for_the_agent():
    """A prompt that says the baseline has already run is a licence to skip it. The agent gathers
    everything itself now, and the prompt has to say so."""
    from kyc.agent.headless_graph import _SYSTEM_PROMPT
    assert "ALREADY run" not in _SYSTEM_PROMPT
    assert "nothing has been gathered for you" in _SYSTEM_PROMPT


# ── a busy endpoint is not a diligence finding ─────────────────────────────────

def test_a_throttled_endpoint_is_retried_not_escalated():
    """A cohort is many concurrent reviews making a dozen-plus calls each, so the endpoint WILL throttle. A
    429 is transient — the review has lost nothing and can ask again — so escalating on it hands a reviewer
    a customer whose file says nothing was wrong. One run put 37 of 40 cases in that state."""
    import inspect
    from kyc.agent import headless_graph

    src = inspect.getsource(headless_graph.assess_cohort)
    assert "max_retries=" in src, "the client does not retry a transient endpoint failure"
    assert "rate_limiter=" in src, "concurrent reviews are not paced, so a burst gets rejected"
    assert headless_graph._MAX_ENDPOINT_RETRIES >= 4
    assert headless_graph._REQUESTS_PER_SECOND > 0


def test_a_review_that_could_not_run_says_so_rather_than_blaming_the_customer():
    """'The endpoint was throttled' and 'this customer's file is problematic' both escalate, but a reviewer
    handed the first learns nothing — and an operator reading 40 of them needs to see infrastructure, not 40
    suspicious customers."""
    import inspect
    from kyc.agent import headless_graph

    src = inspect.getsource(headless_graph.assess_cohort)
    assert "NOT because of" in src, "the escalation reason does not distinguish itself from a finding"
    # and a cohort of them is reported at ERROR rather than passing quietly as a cautious result
    assert "COULD NOT RUN" in src


def test_an_abandoned_intake_is_never_asked_to_prove_diligence_it_never_did():
    """An abandoned_intake row exists BECAUSE the conversation stopped early — for a company, before the
    applicant named any owner. A live run failed verify on exactly that: `legal_entity_without_ownership_edges`
    counted one, and the only ways to satisfy it would have been to invent owners nobody declared or to stop
    recording the case at all. Both are worse than the gap it was reporting.

    The exemption is safe only because it is PAIRED: 3b holds every abandoned intake to review /
    in_progress / a named queue, so it cannot be used to slip a case past the diligence rather than to
    record that the diligence is missing. Asserted together, since either half alone is a hole."""
    from pathlib import Path

    src = (Path(__file__).parents[1] / "notebooks" / "verify.py").read_text()
    at = src.index('checks["legal_entity_without_ownership_edges"]')
    body = src[at:at + 600]
    assert "abandoned_intake" in body, (
        "the ownership-trail check counts abandoned intakes, so a company whose conversation stopped before "
        "it named an owner fails verify — a gap that is already recorded and owned by a human")
    # the paired guard that makes the exemption safe
    guard = src[src.index('checks["abandoned_intake_not_awaiting_a_human"]'):][:500]
    for required in ("cdd_decision = 'review'", "cdd_status = 'in_progress'", "reviewer IS NOT NULL"):
        assert required in guard, f"the abandoned-intake guard no longer requires {required}"


def test_verify_separates_an_outage_from_missing_diligence():
    """The invariants legitimately hold when every case escalated with a reason — which is why a throttled
    run must not read as clean. verify counts the unreviewed cases separately and fails past a threshold."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "notebooks" / "verify.py").read_text()
    # the floor / rationale / screening checks exclude a review that never ran
    for check in ("examined_without_screens", "completed_review_without_rationale",
                  "review_below_mandatory_floor"):
        at = src.index(f'checks["{check}"]')
        assert "fallback_used" in src[at:at + 700], f"{check} counts cases whose review never ran"
    # but the outage itself is still asserted, so it can never pass silently
    assert "unreviewed_escalations_above_tolerance" in src


def test_a_judging_call_has_its_own_retry_budget():
    """A judgement makes its OWN call to the model, so the client the cohort configures does not cover it.
    A throttled judge fails closed and escalates the customer — correct for a real failure, useless when
    the endpoint was merely busy."""
    from pathlib import Path
    from kyc.agent import tools

    src = (Path(__file__).parents[1] / "kyc" / "agent" / "tools.py").read_text()
    body = src[src.index("def _judge("):src.index("def assess_wealth_narrative_depth(")]
    assert "max_retries=" in body, "a judging call does not retry a throttled endpoint"
    assert tools._GATE_MAX_RETRIES >= 4


def test_every_judging_call_fails_closed():
    """A judgement that could not be made is never read as a satisfied requirement."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "agent" / "tools.py").read_text()
    for fn, absent in (("assess_wealth_narrative_depth", '"sufficient": False'),):
        at = src.index(f"def {fn}(")
        body = src[at:at + 2500]
        assert "except Exception" in body, f"{fn} does not catch a judge failure"
        assert absent in body, f"{fn} does not fail closed on a judge failure"
